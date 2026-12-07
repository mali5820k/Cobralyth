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
