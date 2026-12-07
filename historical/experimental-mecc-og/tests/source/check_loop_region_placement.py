"""Check the production region plans, LLVM lowering, and shutdown audits."""

import json
from pathlib import Path
import re
import sys


def records(path, prefix):
    return [json.loads(line.removeprefix(prefix)) for line in path.read_text().splitlines()
            if line.startswith(prefix)]


def check(work, case, callee, promotion):
    plans = {row["function"]: row for row in records(work / f"{case}-ir.log", "CLYTH_OG_REGION_PLAN ")}
    allocations = {row["type"]: row["allocation"]
                   for row in records(work / f"{case}-ir.log", "CLYTH_OG_CLOSURE_ALLOCATION ")}
    caller_classes = dict(plans["main"]["classes"])
    assert caller_classes[allocations["Left*"]] != caller_classes[allocations["Right*"]]

    plan = plans[callee]
    classes = dict(plan["classes"])
    cache_write, = [field for field in plan["fields"]
                    if field["writes"] and field["slot"].endswith("|Left|cache")]
    left, entry = cache_write["owner"], cache_write["value"]
    assert entry == allocations["Entry*"]
    assert [left, entry] in plan["edges"]
    assert ([entry, left] in plan["edges"]) == promotion
    assert (classes[left] == classes[entry]) == promotion

    llvm = (work / f"{case}.ll").read_text()
    function = re.search(rf"^define \w+ @{callee}\(([^\n]+)\) \{{\n(.*?)^}}", llvm, re.M | re.S)
    assert function, f"missing LLVM definition for {callee}"
    operands, body = function.groups()
    assert re.findall(r"%estate\.\d+", operands) == (["%estate.0"] if promotion else [])
    assert ("call ptr @clyth_estate_adopt(ptr %estate.0," in body) == promotion

    for phase in ("ir", "build", "run"):
        audit, = records(work / f"{case}-{phase}.log", "OG_AUDIT ")
        for key in ("liveEntities", "liveRegions", "dynamicGuards"):
            assert audit[key] == 0, (case, phase, key)
    assert audit["entitiesCreated"] == audit["entitiesDestroyed"] == 3
    assert audit["regionsCreated"] == (2 if promotion else 3)
    print(f"{case}: caller regions distinct, placement and cleanup verified")


if __name__ == "__main__":
    work = Path(sys.argv[1])
    check(work, "loop_independent_regions", "populate", False)
    check(work, "loop_required_promotion", "populate_cycle", True)
