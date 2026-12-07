"""Source facts for backing identity and native borrowed-result transport."""

from dataclasses import dataclass
from collections import defaultdict, deque

from worklist import Work


Path = tuple[str, ...]


@dataclass(frozen=True, order=True)
class BackingInstance:
    allocation_site: str
    activation: str
    slot_path: Path
    generation: int


@dataclass(frozen=True, order=True)
class Projection:
    backing: BackingInstance
    path: Path = ()

    def project(self, *path: str) -> "Projection":
        return Projection(self.backing, self.path + path)


class Slots:
    """Slot writes are ordered events. A captured projection retains its token."""

    def __init__(self):
        self._current: dict[tuple[str, Path], BackingInstance] = {}
        self.revision = 0

    def next_backing(self, site: str, activation: str, slot: Path) -> BackingInstance:
        previous = self._current.get((activation, slot))
        return BackingInstance(site, activation, slot,
                               1 if previous is None else previous.generation + 1)

    def allocate(self, site: str, activation: str, slot: Path) -> BackingInstance:
        backing = self.next_backing(site, activation, slot)
        self._current[activation, slot] = backing
        self.revision += 1
        return backing

    def current(self, backing: BackingInstance) -> bool:
        return self._current.get((backing.activation, backing.slot_path)) == backing


@dataclass(frozen=True)
class CallerObligation:
    """One fresh result owner and the borrowed field paths omitted from cleanup."""

    backing: BackingInstance
    result_paths: tuple[Path, ...]
    borrowed_field: Path
    source: Projection
    cleanup_step: int | None = None
    source_live_until: int | None = None


@dataclass(frozen=True)
class ReturnPlan:
    diagnostic: str
    obligations: tuple[CallerObligation, ...] = ()


def borrowed_return(result: BackingInstance, result_paths: tuple[Path, ...],
                    target: Path, origins: tuple[Projection, ...], *,
                    live: frozenset[BackingInstance], published: frozenset[BackingInstance],
                    source_outlives_cleanup: bool) -> ReturnPlan:
    """Model the validated direct-field certificate with an explicit fallback.

    The caller supplies the temporal liveness proof. Overwriting a slot does
    not by itself prove that a retained old generation has already died.
    """
    paths = tuple(sorted(set(result_paths)))
    if not paths or not origins:
        return ReturnPlan("unproven-backing")
    sources = set(origins)
    if len(sources) != 1:
        return ReturnPlan("ambiguous-backing")
    source = next(iter(sources))
    if len(target) != 1 or source.path:
        return ReturnPlan("unsupported-borrow-path")
    if source.backing == result or source.backing not in live:
        return ReturnPlan("invalid-backing")
    if result in published or source.backing in published:
        return ReturnPlan("external-publication")
    if not source_outlives_cleanup:
        return ReturnPlan("insufficient-lifetime")
    return ReturnPlan("native", (CallerObligation(result, paths, target, source),))


@dataclass(frozen=True, order=True)
class ReturnSource:
    allocation_site: str
    borrowed_field: Path
    parameter: int


class CallTransfers:
    """Solve forwarding summaries before instantiating a concrete call.

    Each rule maps a callee formal back to the caller formal passed to it.
    The finite summary keys contain no unbounded recursive activation chain.
    """

    def __init__(self, producers, forwarding):
        self.work = Work()
        callers = defaultdict(set)
        for caller, callee, bindings in forwarding:
            callers[callee].add((caller, bindings))
        callers = {callee: sorted(uses) for callee, uses in callers.items()}
        self._facts = defaultdict(set)
        queue = deque()

        def add(function, source):
            if source.parameter < 0:
                raise ValueError("negative borrowed formal")
            if source not in self._facts[function]:
                self._facts[function].add(source)
                queue.append((function, source))
                self.work.fact_changes += 1

        for function, source in sorted(set(producers)):
            add(function, source)
        while queue:
            function, source = queue.popleft()
            self.work.queue_pops += 1
            for caller, bindings in callers.get(function, ()):
                self.work.edge_visits += 1
                if source.parameter >= len(bindings) or bindings[source.parameter] < 0:
                    raise ValueError("forwarded backing needs a formal binding")
                add(caller, ReturnSource(source.allocation_site, source.borrowed_field,
                                         bindings[source.parameter]))

    def receive(self, function, activation, slots, actuals, *, cleanup_step,
                live_until, published=frozenset(), result_paths=((),)):
        sources = self._facts.get(function, ())
        if not sources:
            return ReturnPlan("unproven-backing")
        shapes = {(source.allocation_site, source.borrowed_field) for source in sources}
        if len(shapes) != 1:
            return ReturnPlan("ambiguous-result-shape")
        if any(source.parameter >= len(actuals) for source in sources):
            return ReturnPlan("unproven-backing")
        site, field = next(iter(shapes))
        origins = tuple(sorted({actuals[source.parameter] for source in sources}))
        # A rejected plan must not register a fresh result generation.
        probe = slots.next_backing(site, activation, ("result",))
        plan = borrowed_return(probe, result_paths, field, origins,
                               live=frozenset(origin.backing for origin in origins
                                              if origin.backing in live_until),
                               published=published,
                               source_outlives_cleanup=all(
                                   live_until.get(origin.backing, -1) > cleanup_step
                                   for origin in origins))
        if plan.diagnostic != "native":
            return plan
        result = slots.allocate(site, activation, ("result",))
        return ReturnPlan("native", (CallerObligation(
            result, plan.obligations[0].result_paths, field, origins[0],
            cleanup_step, live_until[origins[0].backing]),))
