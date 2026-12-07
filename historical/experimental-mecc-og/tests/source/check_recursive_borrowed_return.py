"""Check native ownership lowering for the recursive production fixture."""

import argparse
from pathlib import Path
import re
import sys


FUNCTIONS = ("main", "make_transfer_result", "transfer_relay", "transfer_bounce")
TRANSPORT = re.compile(
    r"@(?:clyth_estate_|clyth_og_|og_|clyth_ec_|ec_)[A-Za-z0-9_]+\b"
)
HIDDEN_OWNER = re.compile(r"%(?:custody|estate|mecc)[\w.]*\b")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ir", type=Path)
    args = parser.parse_args()
    text = args.ir.read_text()
    definitions = dict(re.findall(
        r"^define [^\n]*?@([\w.]+)\(([^\n]*\{\n.*?^})",
        text, re.MULTILINE | re.DOTALL,
    ))
    errors = []
    for function in FUNCTIONS:
        # During migration a native unique entry can coexist with a wrapper.
        body = definitions.get(function + ".og.unique") or definitions.get(function)
        if body is None:
            errors.append(f"missing definition: {function}")
            continue
        if TRANSPORT.search(body):
            errors.append(f"{function} still references ownership transport")
        if HIDDEN_OWNER.search(body.splitlines()[0]):
            errors.append(f"{function} still receives hidden ownership state")
    for caller, callee in (("main", "transfer_relay"), ("transfer_relay", "make_transfer_result"),
                           ("transfer_relay", "transfer_bounce"),
                           ("transfer_bounce", "transfer_relay")):
        body = definitions.get(caller + ".og.unique") or definitions.get(caller, "")
        native = callee + ".og.unique"
        if native in definitions and re.search(r"\bcall\b[^\n]*@" + callee + r"\(", body):
            errors.append(f"{caller} still calls compatibility entry {callee}")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
