// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package lsp

import "strings"

type stdSymbol struct {
	Name       string
	Module     string
	Kind       int
	Detail     string
	Signature  string
	Doc        string
	Receiver   string
	Deprecated bool
}

var standardModules = []string{"json"}

var standardSymbols = []stdSymbol{
	{Name: "TcpSocket", Kind: 7, Signature: "TcpSocket"},
	{Name: "PosixPoller", Kind: 7, Signature: "PosixPoller"},
	{Name: "ChildProcess", Kind: 7, Signature: "ChildProcess"},
	{Name: "reserve", Kind: 2, Receiver: "Vector", Signature: "Vector<T>.reserve(int32 count)", Doc: "Reserve storage without changing the length."},
	{Name: "resize", Kind: 2, Receiver: "Vector", Signature: "Vector<T>.resize(int32 count)"},
	{Name: "transfer", Kind: 2, Receiver: "Vector", Signature: "Vector<T>.transfer(int32 index)", Doc: "Remove and transfer ownership of an element."},

	{Name: "readTextFile", Kind: 3, Signature: "string readTextFile(string path)", Doc: "Read a text file."},
	{Name: "writeTextFile", Kind: 3, Signature: "void writeTextFile(string path, string text)", Doc: "Write text directly to a file."},
	{Name: "emitText", Kind: 3, Signature: "void emitText(string text)", Doc: "Write to standard output."},
	{Name: "writeLine", Kind: 2, Receiver: "FileStream", Signature: "FileStream.writeLine(string text)", Doc: "Write a line of text."},
	{Name: "size", Kind: 2, Receiver: "Vector", Signature: "Vector<T>.size()", Doc: "Number of live elements."},
	{Name: "push", Kind: 2, Receiver: "Vector", Signature: "Vector<T>.push(T item)", Doc: "Append an element. Growth can invalidate an element view."},
	{Name: "clear", Kind: 2, Receiver: "Vector", Signature: "Vector<T>.clear()", Doc: "Remove all elements. Existing element views expire."},
	{Name: "Vector", Kind: 7, Signature: "Vector<T>", Doc: "Growable sequence with checked element access."},
	{Name: "List", Kind: 7, Signature: "List<T>", Doc: "Doubly linked sequence."},
	{Name: "Map", Kind: 7, Signature: "Map<K,V>", Doc: "Associative collection with independent copy and value ownership."},
	{Name: "Set", Kind: 7, Signature: "Set<T>", Doc: "Unique-key membership collection."},
	{Name: "FileStream", Kind: 7, Signature: "FileStream(string path, string mode)", Doc: "Native counted file reads and writes with deterministic close."},
	{Name: "ProcessControl", Kind: 7, Signature: "ProcessControl", Doc: "Process arguments and cooperative termination signals."},
	{Name: "Routine", Kind: 7, Signature: "Routine<R>", Doc: "A unique native worker handle. Join once to obtain the result."},
	{Name: "PosixThread", Kind: 7, Signature: "PosixThread", Doc: "Explicit native pthread adapter."},
	{Name: "JSON", Kind: 7, Signature: "JSON", Doc: "Compiler-owned JSON codec."},
	{Name: "JSONValue", Kind: 7, Signature: "JSONValue", Doc: "Owned JSON value with indexing and serialization."},
	{Name: "JSONModel", Kind: 7, Signature: "JSONModel", Doc: "Parsed document with validity and root access."},
	{Name: "JSONEntry", Kind: 7, Signature: "JSONEntry", Doc: "Independent key and value for object iteration."},
	{Name: "JsonDocument", Kind: 7, Signature: "JsonDocument", Doc: "Counted incremental parser and compact writer."},
	{Name: "StringRange", Kind: 7, Signature: "StringRange", Doc: "Start and end positions for a counted string operation."},
	{Name: "parse", Kind: 2, Signature: "JSONModel JSON.parse(string text)", Doc: "Build an owning JSON document.", Receiver: "JSON"},
	{Name: "stringify", Kind: 2, Signature: "string JSON.stringify(view<JSONModel> model)", Doc: "Serialize the model to a counted string.", Receiver: "JSON"},
	{Name: "entries", Kind: 2, Signature: "Vector<JSONEntry> JSONValue.entries()", Doc: "Return independent entries in logical order.", Receiver: "JSONValue"},
	{Name: "values", Kind: 2, Signature: "Vector<JSONValue> JSONValue.values()", Doc: "Return independent array values.", Receiver: "JSONValue"},
	{Name: "keys", Kind: 2, Signature: "Vector<string> JSONValue.keys()", Doc: "Return independent object keys.", Receiver: "JSONValue"},
	{Name: "join", Kind: 2, Signature: "R Routine<R>.join()", Doc: "Consume the join obligation or propagate the worker exception.", Receiver: "Routine"},
	{Name: "slice", Kind: 2, Signature: "string string.slice(int64 offset, int64 length)", Doc: "Construct an independent counted slice.", Receiver: "string"},
}

func stdSymbolByName(name string) (stdSymbol, bool) {
	for _, sym := range standardSymbols {
		if sym.Name == name {
			return sym, true
		}
	}
	return stdSymbol{}, false
}

func moduleImported(text, module string) bool {
	needle := "import " + module
	for _, line := range strings.Split(text, "\n") {
		if strings.TrimSpace(line) == needle {
			return true
		}
	}
	return false
}

func standardCompletionSymbols(text string) []stdSymbol {
	out := []stdSymbol{}
	for _, sym := range standardSymbols {
		if sym.Module == "" || sym.Module == "clyth-core" || moduleImported(text, sym.Module) {
			out = append(out, sym)
		}
	}
	return out
}
