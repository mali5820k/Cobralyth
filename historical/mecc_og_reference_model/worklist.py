"""Deterministic finite set propagation for interprocedural source facts."""

from collections import defaultdict, deque
from dataclasses import dataclass


@dataclass
class Work:
    queue_pops: int = 0
    edge_visits: int = 0
    fact_changes: int = 0
    full_scans: int = 0
    solution_rebuilds: int = 0
    witness_rebuilds: int = 0
    reachability_traversals: int = 0
    candidate_copies: int = 0
    candidate_resolves: int = 0
    candidate_checks: int = 0


class Propagation:
    """Each (node, fact) is inserted once and sent over each dependent edge once.

    Nodes represent summary ports, not whole functions. Call edges encode
    bindings before propagation. Cycles require no repeated summary scans.
    """

    def __init__(self):
        self._users: dict[str, set[str]] = defaultdict(set)
        self._facts: dict[str, set[str]] = defaultdict(set)
        self._sent: dict[str, set[str]] = defaultdict(set)
        self._seeds: set[tuple[str, str]] = set()
        self._queue: deque[tuple[str, str]] = deque()
        self.work = Work()
        self.revision = 0

    def _insert(self, node: str, fact: str) -> bool:
        facts = self._facts[node]
        if fact in facts:
            return False
        facts.add(fact)
        self._queue.append((node, fact))
        self.work.fact_changes += 1
        return True

    def seed(self, node: str, fact: str) -> bool:
        # Explicit evidence remains an input even if propagation inferred it.
        key = node, fact
        if key in self._seeds:
            return False
        self._seeds.add(key)
        self.revision += 1
        self._insert(node, fact)
        return True

    def connect(self, source: str, dependent: str) -> bool:
        if dependent in self._users[source]:
            return False
        self._users[source].add(dependent)
        self.revision += 1
        # Pending facts will visit this edge during drain. Replay only facts
        # that already left the source before this edge was installed.
        for fact in sorted(self._sent[source]):
            self.work.edge_visits += 1
            self._insert(dependent, fact)
        return True

    def drain(self) -> None:
        dependents: dict[str, tuple[str, ...]] = {}
        while self._queue:
            node, fact = self._queue.popleft()
            self.work.queue_pops += 1
            self._sent[node].add(fact)
            if node not in dependents:
                dependents[node] = tuple(sorted(self._users[node]))
            for dependent in dependents[node]:
                self.work.edge_visits += 1
                self._insert(dependent, fact)

    def facts(self, node: str) -> tuple[str, ...]:
        return tuple(sorted(self._facts.get(node, ())))
