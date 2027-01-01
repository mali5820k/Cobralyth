// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package lsp

import "testing"

func TestImplicitProductionPrelude(t *testing.T) {
	present := map[string]bool{}
	for _, sym := range standardCompletionSymbols("int32 main() { return 0; }") {
		present[sym.Name] = true
	}
	for _, name := range []string{"Routine", "PosixThread", "FileStream", "JSON", "JSONModel", "Vector", "List", "Map", "Set"} {
		if !present[name] {
			t.Errorf("missing prelude declaration %s", name)
		}
	}
	for _, name := range []string{"Promise", "WorkerPool", "JSONReader", "with_lock"} {
		if present[name] {
			t.Errorf("unshipped declaration %s", name)
		}
	}
	if docs["in"] == "" {
		t.Fatal("membership and iteration help missing")
	}
}

func TestCompletionBinding(t *testing.T) {
	for _, c := range []struct {
		source, name, expected string
		indices                int
	}{
		{"int32 f(view<Map<int32,Vector<int32>>> counts) { counts.", "counts", "Map", 0},
		{"Vector<Vector<Item>> rows; rows[0][1].", "rows", "Item", 2},
		{"Item[] rows; rows[0].", "rows", "Item", 1},
		{"List<int32> q; { Set<string> q; } q.", "q", "List", 0},
		{"Set<string> a; // Vector<int32> a;\na.", "a", "Set", 0},
		{"int32 f(Vector<int32> x){return 2;} int32 g(){x.", "x", "", 0},
		{"int32 main(){ Foo first; Foo other = view first; other.", "other", "Foo", 0},
	} {
		if got := completionType(c.source, c.name, c.indices); got != c.expected {
			t.Errorf("%q got %s, want %s", c.source, got, c.expected)
		}
	}
}
func TestCompletionVisibility(t *testing.T) {
	src := "import stuff\nstruct Index<T> : Protocols(Copyable<Index<T>>) { private int32 token; T item; intrinsic_for_plain(T) { void put(T value) { int32 hidden=0; } } bool empty(){ return false; } }"
	for _, approved := range []bool{false, true} {
		items := map[string]bool{}
		indexMembers(src, "Index", approved, func(n string, k int, detail string) { items[n] = true })
		if items["token"] || items["hidden"] || !items["item"] || !items["empty"] || items["put"] != approved {
			t.Fatalf("unexpected members %v", items)
		}
	}
}
