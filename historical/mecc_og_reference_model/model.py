
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Set


@dataclass(frozen=True)
class Lifetime:
    name: str
    parent: Optional[str] = None
    depth: int = 0


@dataclass(frozen=True)
class BackingIdentity:
    entity: str
    owner: str
    slot: str
    generation: int


@dataclass
class View:
    name: str
    backing: BackingIdentity
    lifetime: str
    last_use: int


@dataclass
class Entity:
    name: str
    owner: str
    owner_lifetime: str
    slot: str
    generation: int
    cleanup_after: Optional[int] = None
    views: List[str] = field(default_factory=list)


@dataclass
class CleanupAction:
    entity: str
    generation: int
    owner: str
    after_step: int


class OGError(Exception):
    pass


class OGSolver:
    """
    Small reference model for MECC OG semantics.

    Core invariants:
    - exactly one owner per Entity
    - copies create views, not owners
    - backing identity includes slot + generation
    - a view never silently retargets to a later generation
    - solved entities lower to deterministic cleanup with no runtime ownership state
    """

    def __init__(self):
        self.lifetimes: Dict[str, Lifetime] = {}
        self.entities: Dict[Tuple[str, int], Entity] = {}
        self.views: Dict[str, View] = {}
        self.current_generation: Dict[str, int] = {}
        self.cleanup: List[CleanupAction] = []
        self.unresolved: List[str] = []
        self.published: Set[Tuple[str, int]] = set()

    def add_lifetime(self, name: str, parent: Optional[str] = None):
        if parent is not None and parent not in self.lifetimes:
            raise OGError(f"unknown parent lifetime {parent}")
        depth = 0 if parent is None else self.lifetimes[parent].depth + 1
        self.lifetimes[name] = Lifetime(name, parent, depth)

    def _ancestors(self, lifetime: str) -> List[str]:
        if lifetime not in self.lifetimes:
            raise OGError(f"unknown lifetime {lifetime}")
        out = []
        cur = lifetime
        while cur is not None:
            out.append(cur)
            cur = self.lifetimes[cur].parent
        return out

    def nearest_common_lifetime(self, *lifetimes: str) -> str:
        if not lifetimes:
            raise OGError("no lifetimes")
        chains = [self._ancestors(x) for x in lifetimes]
        common = set(chains[0])
        for c in chains[1:]:
            common &= set(c)
        if not common:
            raise OGError("no common lifetime")
        return max(common, key=lambda x: self.lifetimes[x].depth)

    def allocate(self, entity: str, owner: str, owner_lifetime: str, slot: str) -> BackingIdentity:
        g = self.current_generation.get(slot, 0) + 1
        self.current_generation[slot] = g
        key = (entity, g)
        self.entities[key] = Entity(entity, owner, owner_lifetime, slot, g)
        return BackingIdentity(entity, owner, slot, g)

    def copy_view(self, src_view: str, dst_view: str, lifetime: str, last_use: int):
        if src_view not in self.views:
            raise OGError(f"unknown source view {src_view}")
        src = self.views[src_view]
        self.views[dst_view] = View(dst_view, src.backing, lifetime, last_use)
        self._entity_for(src.backing).views.append(dst_view)

    def bind_view(self, name: str, backing: BackingIdentity, lifetime: str, last_use: int):
        self.views[name] = View(name, backing, lifetime, last_use)
        self._entity_for(backing).views.append(name)

    def project_view(self, src_view: str, dst_view: str, lifetime: str, last_use: int):
        self.copy_view(src_view, dst_view, lifetime, last_use)

    def return_view(self, src_view: str, dst_view: str, return_lifetime: str, last_use: int):
        self.copy_view(src_view, dst_view, return_lifetime, last_use)

    def replace_slot(self, entity: str, owner: str, owner_lifetime: str, slot: str) -> BackingIdentity:
        return self.allocate(entity, owner, owner_lifetime, slot)

    def publish(self, backing: BackingIdentity):
        self.published.add((backing.entity, backing.generation))

    def resolve_current_slot(self, slot: str, generation: Optional[int] = None) -> Optional[BackingIdentity]:
        current = self.current_generation.get(slot)
        if current is None:
            self.unresolved.append(f"slot {slot}: no generation")
            return None
        if generation is None and current > 1:
            self.unresolved.append(f"slot {slot}: ambiguous generation")
            return None
        g = current if generation is None else generation
        for (entity, gen), ent in self.entities.items():
            if ent.slot == slot and gen == g:
                return BackingIdentity(entity, ent.owner, slot, gen)
        self.unresolved.append(f"slot {slot}: generation {g} missing")
        return None

    def assert_same_backing(self, *view_names: str):
        identities = [self.views[v].backing for v in view_names]
        first = identities[0]
        if any(x != first for x in identities[1:]):
            raise OGError(f"views do not share backing: {view_names}")

    def _entity_for(self, b: BackingIdentity) -> Entity:
        key = (b.entity, b.generation)
        if key not in self.entities:
            raise OGError(f"missing entity generation {key}")
        ent = self.entities[key]
        if ent.slot != b.slot:
            raise OGError("slot identity mismatch")
        return ent

    def promote_if_needed(self, backing: BackingIdentity):
        ent = self._entity_for(backing)
        relevant = [self.views[v] for v in ent.views]
        if not relevant:
            return
        lifetimes = [ent.owner_lifetime] + [v.lifetime for v in relevant]
        target = self.nearest_common_lifetime(*lifetimes)
        if target != ent.owner_lifetime:
            ent.owner_lifetime = target
            ent.owner = f"promoted@{target}"

    def finalize_cleanup(self):
        self.cleanup.clear()
        for ent in self.entities.values():
            key = (ent.name, ent.generation)
            if key in self.published:
                self.unresolved.append(f"{ent.name}@G{ent.generation}: externally published")
                ent.cleanup_after = None
                continue
            if not ent.views:
                after = 0
            else:
                after = max(self.views[v].last_use for v in ent.views)
            ent.cleanup_after = after
            self.cleanup.append(CleanupAction(ent.name, ent.generation, ent.owner, after))
        self.cleanup.sort(key=lambda x: (x.after_step, x.entity, x.generation))

    def lower_plan(self) -> List[str]:
        out = []
        for (name, gen), ent in sorted(self.entities.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            out.append(f"ALLOC {name}@G{gen}")
            out.append(f"OWNER {name}@G{gen} = {ent.owner} [{ent.owner_lifetime}]")
            for vname in ent.views:
                out.append(f"BORROW {vname} -> {name}@G{gen}")
            if ent.cleanup_after is not None:
                out.append(f"CLEANUP {name}@G{gen} after step {ent.cleanup_after}")
        return out

    def runtime_state_required(self) -> bool:
        return bool(self.unresolved)


def build_default_solver() -> OGSolver:
    s = OGSolver()
    s.add_lifetime("global")
    s.add_lifetime("function", "global")
    s.add_lifetime("inner", "function")
    s.add_lifetime("return", "global")
    return s
