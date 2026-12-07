// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package lsp

import "testing"

func TestUTF16Navigation(t *testing.T) {
	text := "first\n界😀 value"
	start := len("first\n界😀 ")
	want := position{1, 4}
	if p := posAt(text, start); p != want {
		t.Fatal(p)
	}
	if off := offsetAt(text, want); off != start {
		t.Fatal(off)
	}
	word, r := wordAt(text, position{1, 6})
	if word != "value" || r.Start != want || r.End.Character != 9 {
		t.Fatal(word, r)
	}
	var tokens []semanticTok
	semanticAdd(&tokens, text, len("first\n"), start-1, "string", 0)
	if len(tokens) != 1 || tokens[0].length != 3 {
		t.Fatal(tokens)
	}
	if got := offsetAt(text, position{0, 200}); got != 5 {
		t.Fatal(got)
	}
}

func TestActiveCallIgnoresNestedAndQuotedCommas(t *testing.T) {
	for _, tt := range []struct {
		text, name string
		index      int
	}{
		{"outer(inner(1,2), array[0], ", "outer", 2},
		{"outer(\"a,b)\", inner(0, ", "inner", 1},
		{"outer(0, // ignored , )\n", "outer", 1},
	} {
		name, index := activeCall(tt.text, len(tt.text))
		if name != tt.name || index != tt.index {
			t.Fatalf("%s: got %q, %d", tt.text, name, index)
		}
	}
}
