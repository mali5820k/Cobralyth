"""Hand-checked outcomes spanning facts, ownership planning, and obligations."""

import unittest

from placement import EntityFacts, Owner, Placement, PlacementSolver, RegionOrder, TreeRegions
from transport import BackingInstance, CallTransfers, CallerObligation, Projection, ReturnSource, Slots


class EndToEndTests(unittest.TestCase):
    def test_non_tree_selects_one_minimal_owner_or_rejects(self):
        names = ["root", "a", "b", "left", "right", "isolated"]
        edges = [(a, b) for a in ("a", "b") for b in ("left", "right")]
        edges += [("root", "a"), ("root", "b")]
        backing = BackingInstance("new", "entry", ("value",), 1)
        facts = EntityFacts("left", frozenset(), frozenset({"right"}))
        for order in (edges, edges[::-1]):
            regions = RegionOrder(names, order)
            solver = PlacementSolver(regions)
            solver.put(backing, facts)
            # a and b both cover the two uses and neither outlives the other.
            # The stable region key selects a. Root is strictly too long.
            self.assertEqual(solver.solve(backing),
                             Placement(Owner("inferred:a", "a", "estate"),
                                       "promotion", "use-outlives-origin", "a"))
            solver.put(backing, EntityFacts("left", frozenset(), frozenset({"isolated"})))
            self.assertEqual(solver.solve(backing), Placement(None, "invalid", "no-common-lifetime"))
        equivalent = PlacementSolver(RegionOrder(names, edges + [("a", "b"), ("b", "a")]))
        scalar, container = Owner("prior", "a", "scalar", True), Owner("field", "b", "container")
        equivalent.put(backing, EntityFacts("left", frozenset({scalar, container}),
                                           frozenset({"right"})))
        self.assertEqual(equivalent.solve(backing).owner, container)
        short = Owner("short", "left", "scalar")
        equivalent.put(backing, EntityFacts("left", frozenset({short}), frozenset({"right"}),
                                           moves=frozenset({short})))
        self.assertEqual(equivalent.solve(backing).reason, "explicit-move-insufficient-lifetime")

    def test_individually_legal_copies_compete_for_one_cleanup_slot(self):
        source = BackingInstance("new", "entry", ("source",), 1)
        a = BackingInstance("copy_a", "entry", ("result",), 1)
        b = BackingInstance("copy_b", "entry", ("result",), 2)
        slot = ("holder", "field")

        def setup():
            solver = PlacementSolver(TreeRegions("local"))
            solver.put(source, EntityFacts("local", frozenset({Owner("source", "local", "scalar")})))
            return solver

        def candidate(solver, backing, dest=slot):
            owner = Owner(".".join(dest), "local", "container")
            facts = EntityFacts("local", frozenset({owner}), copied_from=source)
            return solver.try_copy(backing, facts, cleanup_slot=dest)

        for first, second in ((a, b), (b, a)):
            self.assertEqual(candidate(setup(), second).custody, "local")
            solver = setup()
            self.assertEqual(candidate(solver, first).custody, "local")
            inputs, revision, rebuilds = dict(solver.inputs), solver.revision, solver.work.solution_rebuilds
            plan = solver.solve(first)
            self.assertEqual(candidate(solver, second).reason, "cleanup-slot-already-owned")
            self.assertEqual((solver.inputs, solver.revision, solver.work.solution_rebuilds),
                             (inputs, revision, rebuilds))
            self.assertIs(solver.solve(first), plan)
            self.assertEqual(candidate(solver, second, ("holder", "other")).custody, "local")
            self.assertEqual(solver.inputs[second].copied_from, source)

    def test_recursive_forwarding_preserves_pre_overwrite_backing(self):
        leaf = ReturnSource("make:new", ("view",), 0)
        rules = [("relay", "make", (1,)), ("bounce", "relay", (1, 0)),
                 ("relay", "bounce", (1, 0)), ("entry", "relay", (0, 1))]
        for rule_order in (rules, rules[::-1]):
            slots = Slots()
            spare = slots.allocate("spare", "entry", ("spare",))
            old = slots.allocate("source", "entry", ("holder", "source"))
            transfers = CallTransfers([("make", leaf)], rule_order)
            self.assertEqual(transfers.work.queue_pops, 4)
            plan = transfers.receive("entry", "first", slots, (Projection(spare), Projection(old)),
                                     cleanup_step=8, live_until={old: 9},
                                     result_paths=(("result", "alias"), ("result", "leaf")))
            new = slots.allocate("source", "entry", ("holder", "source"))
            self.assertEqual(plan.diagnostic, "native")
            self.assertEqual(plan.obligations, (CallerObligation(
                BackingInstance("make:new", "first", ("result",), 1),
                (("result", "alias"), ("result", "leaf")), ("view",), Projection(old), 8, 9),))
            self.assertFalse(slots.current(old))
            self.assertEqual(new.generation, 2)
            revision = slots.revision
            rejected = transfers.receive("entry", "second", slots,
                                         (Projection(spare), Projection(old)),
                                         cleanup_step=10, live_until={old: 9, new: 12})
            self.assertEqual(rejected.diagnostic, "insufficient-lifetime")
            self.assertEqual(slots.revision, revision)
            accepted = transfers.receive("entry", "second", slots,
                                         (Projection(spare), Projection(new)),
                                         cleanup_step=10, live_until={new: 12})
            self.assertEqual(accepted.obligations[0].source, Projection(new))
            self.assertEqual(accepted.obligations[0].backing.generation, 1)
        ambiguous = CallTransfers([("make", leaf)], [("entry", "make", (0,)),
                                                     ("entry", "make", (1,))])
        self.assertEqual(ambiguous.receive("entry", "ambiguous", slots,
                                          (Projection(old), Projection(new)), cleanup_step=8,
                                          live_until={old: 9, new: 12}).diagnostic, "ambiguous-backing")


if __name__ == "__main__":
    unittest.main()
