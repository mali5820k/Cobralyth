"""Single-owner placement over tree or explicit region constraints."""

from dataclasses import dataclass

from transport import BackingInstance
from witnesses import strongly_connected
from worklist import Work


@dataclass(frozen=True, order=True)
class Owner:
    identity: str
    region: str
    kind: str
    existing: bool = False


@dataclass(frozen=True)
class Placement:
    owner: Owner | None
    custody: str
    reason: str | None = None
    required_region: str | None = None
    guard_obligation: "GuardObligation | None" = None


@dataclass(frozen=True)
class GuardObligation:
    endpoint: str
    retirement_boundary: str


class TreeRegions:
    def __init__(self, root: str):
        self.root = root
        self.depth = {root: 0}
        self.jumps = {root: (root,)}

    def add(self, name: str, parent: str) -> None:
        if name in self.depth:
            raise ValueError("duplicate region")
        self.depth[name] = depth = self.depth[parent] + 1
        ancestors = [parent]
        for level in range(1, depth.bit_length()):
            ancestors.append(self.jumps[ancestors[-1]][level - 1])
        self.jumps[name] = tuple(ancestors)

    def common(self, a: str, b: str) -> str:
        if self.depth[a] < self.depth[b]:
            a, b = b, a
        difference = self.depth[a] - self.depth[b]
        while difference:
            level = difference.bit_length() - 1
            a = self.jumps[a][level]
            difference -= 1 << level
        if a == b:
            return a
        for level in reversed(range(self.depth[a].bit_length())):
            if level < len(self.jumps[a]) and self.jumps[a][level] != self.jumps[b][level]:
                a, b = self.jumps[a][level], self.jumps[b][level]
        return self.jumps[a][0]


class RegionOrder:
    """Frozen explicit outlives graph, with equal lifetimes condensed into SCCs."""

    def __init__(self, regions, outlives):
        self.work = Work(full_scans=1)
        edges = {region: set() for region in regions}
        for longer, shorter in outlives:
            if longer not in edges or shorter not in edges:
                raise ValueError("unknown region in outlives constraint")
            edges[longer].add(shorter)
        ordered = {region: sorted(targets) for region, targets in edges.items()}
        self.classes = {}
        for component in strongly_connected(sorted(edges), ordered, self.work):
            self.classes.update((region, component[0]) for region in component)
        self.shorter = {region: set() for region in self.classes.values()}
        self.longer = {region: set() for region in self.classes.values()}
        for longer, targets in ordered.items():
            for shorter in targets:
                self.work.edge_visits += 1
                a, b = self.classes[longer], self.classes[shorter]
                if a != b:
                    self.shorter[a].add(b)
                    self.longer[b].add(a)
        self._ancestors = {}

    def ancestors(self, region):
        if region not in self._ancestors:
            self.work.reachability_traversals += 1
            visited = {region}
            queue = [region]
            for current in queue:
                for parent in self.longer[current]:
                    self.work.edge_visits += 1
                    if parent not in visited:
                        visited.add(parent)
                        queue.append(parent)
            self._ancestors[region] = frozenset(visited)
        return self._ancestors[region]

    def eligible(self, requirements):
        required = sorted({self.classes[region] for region in requirements})
        ancestor_sets = sorted((self.ancestors(region) for region in required), key=len)
        return frozenset.intersection(*ancestor_sets)

    def minimum(self, eligible):
        minimal = []
        for region in eligible:
            for shorter in self.shorter[region]:
                self.work.edge_visits += 1
                if shorter in eligible:
                    break
            else:
                minimal.append(region)
        return minimal


@dataclass(frozen=True)
class EntityFacts:
    origin: str
    owners: frozenset[Owner]
    borrows: frozenset[str | None] = frozenset()
    moves: frozenset[Owner] = frozenset()
    published: bool = False
    copied_from: BackingInstance | None = None
    guard_obligation: GuardObligation | None = None


RANK = {"container": 2, "estate": 2, "scalar": 1, "temporary": 0}


class PlacementSolver:
    def __init__(self, regions: TreeRegions | RegionOrder):
        self.regions = regions
        self.inputs: dict[BackingInstance, EntityFacts] = {}
        self._solutions: dict[BackingInstance, Placement] = {}
        self.revision = 0
        self.work = Work()
        self._copy_slots: dict[tuple[str, tuple[str, ...]], BackingInstance] = {}

    def put(self, identity: BackingInstance, facts: EntityFacts) -> bool:
        if self.inputs.get(identity) == facts:
            return False
        self.inputs[identity] = facts
        self._solutions.pop(identity, None)
        self.revision += 1
        self.work.fact_changes += 1
        return True

    def solve(self, identity: BackingInstance) -> Placement:
        if identity not in self._solutions:
            self._solutions[identity] = self._place(self.inputs[identity])
        return self._solutions[identity]

    def _place(self, facts: EntityFacts) -> Placement:
        self.work.solution_rebuilds += 1
        if isinstance(self.regions, RegionOrder):
            return self._place_order(facts, self.regions)
        required = facts.origin
        for region in (owner.region for owner in facts.owners):
            self.work.edge_visits += 1
            required = self.regions.common(required, region)
        for region in facts.borrows:
            self.work.edge_visits += 1
            if region is not None:
                required = self.regions.common(required, region)
        if len(facts.moves) > 1:
            return Placement(None, "invalid", "conflicting-moves")
        if facts.moves:
            selected = next(iter(facts.moves))
            if selected not in facts.owners or selected.region != required:
                return Placement(None, "invalid", "explicit-move-insufficient-lifetime")
        else:
            # Nonselected sockets become borrows. An explicit socket is
            # sufficient iff its region equals the join of all uses.
            choices = (owner for owner in facts.owners if owner.region == required)
            self.work.edge_visits += len(facts.owners)
            selected = min(choices, key=lambda o: (-RANK[o.kind], not o.existing, o),
                           default=None)
        if selected is None:
            kind = "scalar" if required == facts.origin else "estate"
            selected = Owner("inferred:" + required, required, kind)
        return self._finish(facts, selected, required, required != facts.origin)

    def _place_order(self, facts: EntityFacts, regions: RegionOrder) -> Placement:
        known_borrows = {region for region in facts.borrows if region is not None}
        required = regions.eligible({facts.origin, *known_borrows,
                                     *(owner.region for owner in facts.owners)})
        if len(facts.moves) > 1:
            return Placement(None, "invalid", "conflicting-moves")
        if facts.moves:
            selected = next(iter(facts.moves))
            if selected not in facts.owners or regions.classes[selected.region] not in required:
                return Placement(None, "invalid", "explicit-move-insufficient-lifetime")
        else:
            if not required:
                return Placement(None, "invalid", "no-common-lifetime")
            # Prefer a legal source socket. All eligible sockets have equal
            # lifetime because each socket's region is itself a requirement.
            selected = min((owner for owner in facts.owners
                            if regions.classes[owner.region] in required),
                           key=lambda o: (-RANK[o.kind], not o.existing, o), default=None)
            if selected is None:
                region = min(regions.minimum(required))
                kind = "scalar" if region == regions.classes[facts.origin] else "estate"
                selected = Owner("inferred:" + region, region, kind)
        return self._finish(facts, selected, selected.region,
                            regions.classes[selected.region] != regions.classes[facts.origin])

    @staticmethod
    def _finish(facts, selected, required, promoted):
        if facts.published or None in facts.borrows:
            reason = "external-publication" if facts.published else "unknown-borrow-endpoint"
            obligation = facts.guard_obligation
            if obligation is None or not obligation.endpoint or not obligation.retirement_boundary:
                return Placement(selected, "unresolved", reason)
            return Placement(selected, "ec-guard", reason, required, obligation)
        if promoted:
            return Placement(selected, "promotion", "use-outlives-origin", required)
        # The source socket kind ranks candidates. Custody selects storage.
        return Placement(selected, "move" if facts.moves else "local")

    def try_copy(self, identity: BackingInstance, facts: EntityFacts, *,
                 cleanup_slot: tuple[str, ...] | None = None) -> Placement:
        """Check a candidate and its exclusive cleanup destination before commit."""
        if identity in self.inputs or facts.copied_from not in self.inputs:
            return Placement(None, "invalid", "invalid-copy-lineage")
        self.work.candidate_checks += 1
        slot = (identity.activation, cleanup_slot) if cleanup_slot is not None else None
        if slot is not None and slot in self._copy_slots:
            return Placement(None, "invalid", "cleanup-slot-already-owned")
        plan = self._place(facts)
        if plan.custody in {"invalid", "unresolved", "ec-guard"}:
            return plan
        self.put(identity, facts)
        self._solutions[identity] = plan
        if slot is not None:
            self._copy_slots[slot] = identity
        return plan
