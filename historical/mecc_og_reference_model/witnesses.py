"""Close feasible Estate cycles without combining incompatible witnesses."""

from collections import defaultdict
from heapq import heappop, heappush

from worklist import Work


def strongly_connected(vertices, edges, work):
    """Iterative Kosaraju. Both traversals use adjacency indexes."""
    reverse = {node: [] for node in vertices}
    for node in vertices:
        for target in edges[node]:
            reverse[target].append(node)
            work.edge_visits += 1
    order = []
    seen = set()
    work.reachability_traversals += 2
    for node in vertices:
        if node in seen:
            continue
        seen.add(node)
        stack = [(node, iter(edges[node]))]
        while stack:
            current, children = stack[-1]
            target = next(children, None)
            if target is None:
                order.append(current)
                stack.pop()
            else:
                work.edge_visits += 1
                if target not in seen:
                    seen.add(target)
                    stack.append((target, iter(edges[target])))
    seen.clear()
    for node in reversed(order):
        if node in seen:
            continue
        seen.add(node)
        component = [node]
        for current in component:
            for predecessor in reverse[current]:
                work.edge_visits += 1
                if predecessor not in seen:
                    seen.add(predecessor)
                    component.append(predecessor)
        yield sorted(component)


class EstateWitnesses:
    def __init__(self):
        self.work = Work()
        self._parents: dict[int, int] = {}
        self._incident: dict[int, set[int]] = defaultdict(set)
        self._edges: list[tuple[tuple[int, int], ...]] = []
        self._witness_ids: set[tuple[tuple[int, int], ...]] = set()
        self._pending: set[int] = set()
        self._queue: list[int] = []
        self.revision = 0

    def representative(self, domain: int) -> int:
        while self._parents[domain] != domain:
            parent = self._parents[domain]
            self._parents[domain] = self._parents[parent]
            domain = parent
        return domain

    def _schedule(self, witness: int) -> None:
        if witness not in self._pending:
            self._pending.add(witness)
            heappush(self._queue, witness)

    def add(self, edges) -> bool:
        key = tuple(sorted(set(edges)))
        if key in self._witness_ids:
            return False
        self._witness_ids.add(key)
        witness = len(self._edges)
        self._edges.append(key)
        for source, target in key:
            for domain in (source, target):
                self._parents.setdefault(domain, domain)
                self._incident[self.representative(domain)].add(witness)
        self.revision += 1
        self._schedule(witness)
        return True

    def drain(self) -> None:
        while self._queue:
            witness = heappop(self._queue)
            self._pending.remove(witness)
            self.work.queue_pops += 1
            self.work.witness_rebuilds += 1
            adjacency: dict[int, list[int]] = defaultdict(list)
            for source, target in self._edges[witness]:
                source, target = self.representative(source), self.representative(target)
                adjacency[source].append(target)
                adjacency[target]
                self.work.edge_visits += 1
            for head, *members in strongly_connected(sorted(adjacency), adjacency, self.work):
                affected = self._incident[head]
                for member in members:
                    self._parents[member] = head
                    dependents = self._incident.pop(member)
                    self.work.fact_changes += 1
                    # Seeing just one merged class amounts to a vertex rename.
                    # The witness changes topology only if it saw both classes.
                    for dependent in affected & dependents:
                        if dependent != witness:
                            self._schedule(dependent)
                    affected.update(dependents)
