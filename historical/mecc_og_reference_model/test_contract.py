"""Hand-checked fixtures and seeded comparison against a simple sweep."""

import json
import random
import unittest
from dataclasses import replace

from placement import EntityFacts, GuardObligation, Owner, Placement, PlacementSolver, TreeRegions
from transport import CallerObligation, Projection, ReturnPlan, Slots, borrowed_return
from worklist import Propagation
from witnesses import EstateWitnesses


class TransportTests(unittest.TestCase):
    def test_activation_projection_and_generation(self):
        slots = Slots()
        first = slots.allocate("factory:7", "call:11", ("record", "ptr"))
        other = slots.allocate("factory:7", "call:14", ("record", "ptr"))
        stale = Projection(first).project("items", "0")
        fresh = slots.allocate("factory:7", "call:11", ("record", "ptr"))
        self.assertEqual((first.generation, other.generation, fresh.generation), (1, 1, 2))
        self.assertEqual(len({first, other, fresh}), 3)
        self.assertEqual(stale, Projection(first, ("items", "0")))
        self.assertFalse(slots.current(stale.backing))
        self.assertTrue(slots.current(other))

    def test_borrowed_result_cleanup_and_fallbacks(self):
        slots = Slots()
        source = slots.allocate("source:1", "caller", ("source",))
        result = slots.allocate("leaf:8", "call:10", ("result",))
        replacement = slots.allocate("source:1", "caller", ("source",))
        origin = Projection(source)

        def plan(origins=(origin,), live=frozenset({source}), published=frozenset(),
                 target=("ptr",), outlives=True):
            return borrowed_return(result, (("nested", "leaf"), ("alias",), ("alias",)),
                                   target, origins, live=live, published=published,
                                   source_outlives_cleanup=outlives)

        expected = ReturnPlan("native", (CallerObligation(
            result, (("alias",), ("nested", "leaf")), ("ptr",), origin),))
        self.assertEqual(plan((origin, origin)), expected)
        self.assertEqual(plan(live=frozenset({replacement})).diagnostic, "invalid-backing")
        self.assertEqual(plan((origin, Projection(replacement))).diagnostic, "ambiguous-backing")
        self.assertEqual(plan(target=("nested", "ptr")).diagnostic, "unsupported-borrow-path")
        self.assertEqual(plan((origin.project("nested"),)).diagnostic, "unsupported-borrow-path")
        self.assertEqual(plan(outlives=False).diagnostic, "insufficient-lifetime")
        self.assertEqual(plan(published=frozenset({result})).diagnostic, "external-publication")


class PropagationTests(unittest.TestCase):
    def test_incremental_recursion_explicit_facts_and_duplicates(self):
        graph = Propagation()
        graph.seed("a", "backing")
        graph.connect("a", "b")
        graph.connect("b", "a")
        graph.drain()
        self.assertEqual((graph.work.queue_pops, graph.work.edge_visits), (2, 2))
        self.assertTrue(graph.seed("b", "backing"))
        self.assertEqual(graph.revision, 4)
        self.assertFalse(graph.seed("b", "backing"))
        self.assertFalse(graph.connect("a", "b"))
        self.assertEqual(graph.revision, 4)
        graph.connect("b", "c")
        graph.drain()
        self.assertEqual(graph.facts("c"), ("backing",))
        self.assertEqual((graph.work.queue_pops, graph.work.edge_visits), (3, 3))

    def test_seeded_against_whole_graph_sweep(self):
        for seed in range(512):
            rng = random.Random(seed)
            nodes = [str(i) for i in range(1, rng.randint(2, 16))]
            edges = [(rng.choice(nodes), rng.choice(nodes)) for _ in range(35)]
            seeds = [(rng.choice(nodes), rng.choice("abcd")) for _ in range(10)]
            expected = {node: set() for node in nodes}
            for node, fact in seeds:
                expected[node].add(fact)
            changed = True
            while changed:
                changed = False
                for source, target in edges:
                    before = len(expected[target])
                    expected[target].update(expected[source])
                    changed |= len(expected[target]) != before
            replay = json.dumps(dict(seed=seed, edges=edges, seeds=seeds))
            for order in (edges, list(reversed(edges))):
                with self.subTest(replay=replay):
                    graph = Propagation()
                    for node, fact in seeds:
                        graph.seed(node, fact)
                    for source, target in order:
                        graph.connect(source, target)
                        if rng.randrange(3) == 0:
                            graph.drain()
                    graph.drain()
                    self.assertEqual({node: set(graph.facts(node)) for node in nodes}, expected)
                    self.assertEqual(graph.work.queue_pops, sum(map(len, expected.values())))
                    self.assertEqual(graph.work.edge_visits,
                                     sum(len(expected[src]) for src, _ in set(edges)))


class WitnessTests(unittest.TestCase):
    def test_alternatives_do_not_form_a_cycle(self):
        graph = EstateWitnesses()
        graph.add([(1, 2)])
        graph.add([(2, 1)])
        graph.drain()
        self.assertEqual([graph.representative(i) for i in (1, 2)], [1, 2])

    def test_merge_wakes_dependent_witness(self):
        graph = EstateWitnesses()
        graph.add([(1, 2), (2, 3)])
        graph.add([(1, 3), (3, 1)])
        graph.drain()
        self.assertEqual([graph.representative(i) for i in (1, 2, 3)], [1, 1, 1])
        self.assertEqual((graph.work.fact_changes, graph.work.queue_pops), (2, 3))
        self.assertFalse(graph.add([(3, 1), (1, 3), (1, 3)]))
        graph.drain()
        self.assertEqual(graph.work.queue_pops, 3)

    def test_seeded_against_reachability_sweep(self):
        for seed in range(512, 768):
            rng = random.Random(seed)
            witnesses = [[(rng.randrange(6), rng.randrange(6)) for _ in range(rng.randrange(1, 9))]
                         for _ in range(rng.randrange(1, 9))]
            classes = list(range(6))
            changed = True
            while changed:
                changed = False
                for witness in witnesses:
                    closure = {(classes[a], classes[b]) for a, b in witness}
                    for through in range(6):
                        closure |= {(a, b) for a in range(6) for b in range(6)
                                    if (a, through) in closure and (through, b) in closure}
                    for a, b in sorted(closure):
                        if (b, a) in closure and classes[a] != classes[b]:
                            low, high = sorted((classes[a], classes[b]))
                            classes = [low if value == high else value for value in classes]
                            changed = True
            for order in (witnesses, list(reversed(witnesses))):
                graph = EstateWitnesses()
                for witness in order:
                    graph.add(witness)
                graph.drain()
                present = sorted({node for edges in witnesses for edge in edges for node in edge})
                with self.subTest(seed=seed, witnesses=witnesses):
                    self.assertEqual([graph.representative(node) for node in present],
                                     [classes[node] for node in present])


class PlacementTests(unittest.TestCase):
    def test_owner_order_move_promotion_and_explicit_socket(self):
        regions = TreeRegions("root")
        regions.add("outer", "root")
        regions.add("local", "outer")
        regions.add("sibling", "outer")
        solver = PlacementSolver(regions)
        backing = Slots().allocate("new", "f:1", ("local",))
        scalar = Owner("a", "local", "scalar", True)
        container = Owner("b", "local", "container")
        facts = EntityFacts("local", frozenset({scalar, container}))
        self.assertTrue(solver.put(backing, facts))
        self.assertEqual(solver.solve(backing), Placement(container, "local"))
        self.assertFalse(solver.put(backing, facts))
        solver.solve(backing)
        self.assertEqual((solver.revision, solver.work.solution_rebuilds), (1, 1))
        solver.put(backing, replace(facts, moves=frozenset({scalar})))
        self.assertEqual(solver.solve(backing), Placement(scalar, "move"))
        longer = replace(facts, borrows=frozenset({"sibling"}))
        solver.put(backing, replace(longer, moves=frozenset({scalar})))
        self.assertEqual(solver.solve(backing).reason, "explicit-move-insufficient-lifetime")
        solver.put(backing, longer)
        inferred = Owner("inferred:outer", "outer", "estate")
        self.assertEqual(solver.solve(backing), Placement(inferred, "promotion", "use-outlives-origin", "outer"))
        self.assertTrue(solver.put(backing, replace(longer, owners=longer.owners | {inferred})))
        self.assertIn(inferred, solver.inputs[backing].owners)
        self.assertEqual(solver.revision, 5)

    def test_copy_keeps_independent_custody_and_rejection_isolated(self):
        regions = TreeRegions("root")
        solver = PlacementSolver(regions)
        slots = Slots()
        original = slots.allocate("new", "f:1", ("source",))
        copied = slots.allocate("copy", "f:1", ("result",))
        source = EntityFacts("root", frozenset({Owner("a", "root", "scalar")}))
        solver.put(original, source)
        original_plan = solver.solve(original)
        candidate = EntityFacts("root", frozenset({Owner("b", "root", "scalar")}),
                                copied_from=original)
        self.assertEqual(solver.try_copy(copied, replace(candidate, published=True)).reason,
                         "external-publication")
        self.assertEqual(solver.inputs, {original: source})
        self.assertEqual(solver.revision, 1)
        self.assertIs(solver.solve(original), original_plan)
        self.assertEqual(solver.try_copy(copied, candidate), Placement(Owner("b", "root", "scalar"), "local"))
        self.assertEqual(solver.inputs[copied].copied_from, original)
        self.assertEqual(solver.revision, 2)
        self.assertEqual((solver.work.candidate_copies, solver.work.candidate_resolves), (0, 0))

    def test_local_cleanup_and_ec_guard_obligation(self):
        solver = PlacementSolver(TreeRegions("entry"))
        backing = Slots().allocate("new", "f:1", ("value",))
        facts = EntityFacts("entry", frozenset(), frozenset({"entry"}))
        solver.put(backing, facts)
        self.assertEqual(solver.solve(backing), Placement(Owner("inferred:entry", "entry", "scalar"),
                                                        "local"))
        unknown = replace(facts, borrows=frozenset({None}))
        solver.put(backing, unknown)
        self.assertEqual(solver.solve(backing).custody, "unresolved")
        obligation = GuardObligation("callback:7", "owner-cleanup:12")
        solver.put(backing, replace(unknown, guard_obligation=obligation))
        plan = solver.solve(backing)
        self.assertEqual((plan.custody, plan.guard_obligation), ("ec-guard", obligation))


if __name__ == "__main__":
    unittest.main()
