
from model import build_default_solver, OGError


def test_aggregate_copy():
    s = build_default_solver()
    b = s.allocate("Index", "a.index", "function", "result.index")
    s.bind_view("a.index", b, "function", 2)
    s.copy_view("a.index", "b.index", "function", 5)
    s.assert_same_backing("a.index", "b.index")
    s.promote_if_needed(b)
    s.finalize_cleanup()
    assert len(s.entities) == 1
    assert s.runtime_state_required() is False
    assert s.cleanup[0].after_step == 5


def test_returned_aggregate_field():
    s = build_default_solver()
    b = s.allocate("Backing", "local.index", "function", "result.index")
    s.bind_view("local.index", b, "function", 2)
    s.return_view("local.index", "return.index", "return", 9)
    s.assert_same_backing("local.index", "return.index")
    s.promote_if_needed(b)
    ent = s.entities[("Backing", 1)]
    assert ent.owner_lifetime == "global"
    s.finalize_cleanup()
    assert s.cleanup[0].after_step == 9


def test_generation_does_not_retarget():
    s = build_default_solver()
    g1 = s.allocate("Node", "holder.ptr", "function", "slot.ptr")
    s.bind_view("holder.ptr", g1, "function", 3)
    s.copy_view("holder.ptr", "copy.ptr", "function", 8)

    g2 = s.replace_slot("Node", "holder.ptr", "function", "slot.ptr")
    s.bind_view("holder.ptr.g2", g2, "function", 6)

    assert s.views["copy.ptr"].backing.generation == 1
    assert s.views["holder.ptr.g2"].backing.generation == 2
    assert s.views["copy.ptr"].backing != s.views["holder.ptr.g2"].backing

    s.finalize_cleanup()
    cleanups = {(c.generation, c.after_step) for c in s.cleanup}
    assert (1, 8) in cleanups
    assert (2, 6) in cleanups


def test_nested_projection_preserves_backing():
    s = build_default_solver()
    b = s.allocate("Buffer", "result.items", "function", "result.items.backing")
    s.bind_view("result.items", b, "function", 2)
    s.project_view("result.items", "result.items[0]", "function", 4)
    s.copy_view("result.items[0]", "copy.items[0]", "function", 7)
    s.assert_same_backing("result.items", "result.items[0]", "copy.items[0]")
    s.finalize_cleanup()
    assert s.cleanup[0].after_step == 7


def test_ambiguous_generation_rejected():
    s = build_default_solver()
    g1 = s.allocate("Node", "slot.ptr", "function", "slot.ptr")
    s.bind_view("v1", g1, "function", 2)
    g2 = s.replace_slot("Node", "slot.ptr", "function", "slot.ptr")
    s.bind_view("v2", g2, "function", 3)
    assert s.resolve_current_slot("slot.ptr") is None
    assert s.runtime_state_required() is True


def test_publication_blocks_native_cleanup():
    s = build_default_solver()
    b = s.allocate("Buffer", "local.buf", "function", "buf")
    s.bind_view("local.buf", b, "function", 2)
    s.publish(b)
    s.finalize_cleanup()
    assert s.cleanup == []
    assert s.runtime_state_required() is True


def test_one_owner_invariant():
    s = build_default_solver()
    b = s.allocate("X", "a.field", "function", "a.field")
    s.bind_view("a.field", b, "function", 2)
    s.copy_view("a.field", "b.field", "function", 3)
    ent = s.entities[("X", 1)]
    assert ent.owner == "a.field"
    assert len(ent.views) == 2


if __name__ == "__main__":
    tests = [
        test_aggregate_copy,
        test_returned_aggregate_field,
        test_generation_does_not_retarget,
        test_nested_projection_preserves_backing,
        test_ambiguous_generation_rejected,
        test_publication_blocks_native_cleanup,
        test_one_owner_invariant,
    ]
    for t in tests:
        t()
        print("PASS", t.__name__)
