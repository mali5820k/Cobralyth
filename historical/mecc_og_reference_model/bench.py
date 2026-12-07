"""Run the deterministic structural-work benchmarks and print JSON lines."""

import argparse
from dataclasses import asdict
import json
from time import perf_counter

from placement import EntityFacts, Owner, PlacementSolver, RegionOrder, TreeRegions
from transport import BackingInstance, CallTransfers, ReturnSource
from witnesses import EstateWitnesses
from worklist import Propagation


def interprocedural(family, size):
    nodes = [f"f{i:08}" for i in range(size)]
    if family == "fanout":
        edges = [(nodes[0], node) for node in nodes[1:]]
        edges.extend((node, nodes[-1]) for node in nodes[1:-1])
    else:
        edges = list(zip(nodes, nodes[1:]))
        if family == "recursive":
            edges.append((nodes[-1], nodes[0]))
    graph = Propagation()
    attempts = 0
    for source, target in edges:
        for _ in range(4 if family == "duplicates" else 1):
            graph.connect(source, target)
            attempts += 1
    for fact in ("borrow", "publication", "fresh"):
        graph.seed(nodes[0], fact)
    graph.drain()
    assert graph.facts(nodes[-1]) == ("borrow", "fresh", "publication")
    assert graph.work.edge_visits == len(edges) * 3
    return dict(nodes=size, edges=len(edges), edge_attempts=attempts, work=asdict(graph.work))


def witnesses(size, overlapping=False):
    graph = EstateWitnesses()
    for i in range(size):
        a, b = (0, i + 1) if overlapping else (2 * i, 2 * i + 1)
        graph.add([(a, b), (b, a)])
    graph.drain()
    assert graph.work.queue_pops == graph.work.fact_changes == size
    return dict(domains=size + 1 if overlapping else 2 * size,
                witnesses=size, edges=2 * size, work=asdict(graph.work))


def candidates(size):
    graph = PlacementSolver(TreeRegions("entry"))
    source = BackingInstance("source", "entry", ("source",), 1)
    graph.put(source, EntityFacts("entry", frozenset({Owner("source", "entry", "scalar")})))
    for i in range(size):
        backing = BackingInstance("copy", "entry", ("result",), i + 1)
        facts = EntityFacts("entry", frozenset({Owner("result", "entry", "scalar")}),
                            copied_from=source)
        graph.try_copy(backing, facts, cleanup_slot=("owner", str(i // 2)))
    assert len(graph.inputs) == (size + 1)//2 + 1
    assert graph.work.candidate_checks == size
    assert graph.work.solution_rebuilds == (size + 1)//2
    return dict(candidates=size, committed_entities=len(graph.inputs), work=asdict(graph.work))


def non_tree(size):
    regions = RegionOrder(("top", "a", "b", "left", "right"),
                          (("top", "a"), ("top", "b"), ("a", "left"), ("a", "right"),
                           ("b", "left"), ("b", "right")))
    solver = PlacementSolver(regions)
    facts = EntityFacts("left", frozenset(), frozenset({"right"}))
    for i in range(size):
        backing = BackingInstance("new", str(i), ("result",), 1)
        solver.put(backing, facts)
        assert solver.solve(backing).required_region == "a"
    return dict(entities=size, regions=5, topology_work=asdict(regions.work),
                work=asdict(solver.work))


def calls(size):
    names = [f"f{i:08}" for i in range(size)]
    rules = [(caller, callee, (0,)) for callee, caller in zip(names, names[1:])]
    rules.append((names[0], names[-1], (0,)))
    transfers = CallTransfers([(names[0], ReturnSource("new", ("view",), 0))], rules)
    assert transfers.work.queue_pops == transfers.work.edge_visits == size
    return dict(functions=size, call_edges=len(rules), work=asdict(transfers.work))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sizes", nargs="*", type=int, default=[128, 512, 2048, 8192])
    args = parser.parse_args()
    for size in args.sizes:
        if size < 2:
            parser.error("sizes must be at least two")
        for family in ("chain", "fanout", "recursive", "duplicates", "witnesses",
                       "overlapping-witnesses", "candidates", "non-tree", "call-transfer"):
            start = perf_counter()
            if family.endswith("witnesses"):
                result = witnesses(size, overlapping=family == "overlapping-witnesses")
            elif family == "candidates":
                result = candidates(size)
            elif family == "non-tree":
                result = non_tree(size)
            elif family == "call-transfer":
                result = calls(size)
            else:
                result = interprocedural(family, size)
            print(json.dumps(dict(family=family, size=size, wall_s=perf_counter()-start,
                                  **result), sort_keys=True))


if __name__ == "__main__":
    main()
