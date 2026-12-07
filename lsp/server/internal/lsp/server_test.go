// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package lsp

import (
	"os"
	"path/filepath"
	"testing"
)

func TestDiagnoseBalanced(t *testing.T) {
	got := diagnose("int32 main(string[] args) { return 0 }\n")
	if len(got) != 0 {
		t.Fatalf("expected no diagnostics, got %#v", got)
	}
}

func TestDiagnoseUnclosedDelimiter(t *testing.T) {
	got := diagnose("int32 main() {\n")
	if len(got) != 1 {
		t.Fatalf("expected one diagnostic, got %#v", got)
	}
}

func TestScanSymbols(t *testing.T) {
	d := document{URI: "file:///test.clyth", Text: "struct Point {\n}\nint32 add(int32 a, int32 b) { return a + b }\n"}
	got := scanSymbols(d)
	names := map[string]bool{}
	for _, x := range got {
		names[x.Name] = true
	}
	if !names["Point"] || !names["add"] {
		t.Fatalf("missing symbols: %#v", got)
	}
}

func TestSemanticCallableTypeVsCall(t *testing.T) {
	text := "bool(Request, Response)[] filters\nauthenticate(request, response)\nPoint(1, 2)\n"
	toks := scanSemanticTokens(text)
	seen := map[string]bool{}
	for _, tok := range toks {
		lines := []string{"bool(Request, Response)[] filters", "authenticate(request, response)", "Point(1, 2)"}
		if tok.line < len(lines) && tok.start+tok.length <= len(lines[tok.line]) {
			lex := lines[tok.line][tok.start : tok.start+tok.length]
			seen[lex+":"+semanticTokenTypes[tok.typ]] = true
		}
	}
	for _, want := range []string{"bool:type", "Request:type", "Response:type", "filters:variable", "authenticate:function", "Point:type"} {
		if !seen[want] {
			t.Fatalf("missing semantic token %s: %#v", want, seen)
		}
	}
}

func TestSemanticImportKinds(t *testing.T) {
	text := "import file-io\nimport \"support/helper.clyth\"\n"
	toks := scanSemanticTokens(text)
	seenNamespace, seenString := false, false
	for _, tok := range toks {
		if semanticTokenTypes[tok.typ] == "namespace" {
			seenNamespace = true
		}
		if semanticTokenTypes[tok.typ] == "string" {
			seenString = true
		}
	}
	if !seenNamespace || !seenString {
		t.Fatalf("expected module namespace and source path tokens: %#v", toks)
	}
}

func TestSemanticExplicitLambdaSignature(t *testing.T) {
	text := "auto callback = void(int32 value) => { print(value) }\n"
	toks := scanSemanticTokens(text)
	seen := map[string]bool{}
	for _, tok := range toks {
		if tok.line == 0 && tok.start+tok.length <= len(text) {
			lex := text[tok.start : tok.start+tok.length]
			seen[lex+":"+semanticTokenTypes[tok.typ]] = true
		}
	}
	for _, want := range []string{"void:type", "int32:type", "value:variable"} {
		if !seen[want] {
			t.Fatalf("missing semantic token %s: %#v", want, seen)
		}
	}
}

func TestVisibleDocumentsFollowFileAndModuleImports(t *testing.T) {
	root := t.TempDir()
	appDir := filepath.Join(root, "app")
	modDir := filepath.Join(root, "module-src", "runtime", "collections")
	if err := os.MkdirAll(filepath.Join(appDir, "support"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(filepath.Join(modDir, "src"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(appDir, "project.json"), []byte(`{"ProjectName":"app","Entry":"main.clyth"}`), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(modDir, "project.json"), []byte(`{"ProjectName":"collections","Entry":"src/collections.clyth"}`), 0o644); err != nil {
		t.Fatal(err)
	}
	mainPath := filepath.Join(appDir, "main.clyth")
	helperPath := filepath.Join(appDir, "support", "helper.clyth")
	modulePath := filepath.Join(modDir, "src", "collections.clyth")
	otherPath := filepath.Join(root, "other.clyth")
	mainText := "import collections\nimport \"support/helper.clyth\"\nint32 main() { return helper() }\n"

	s := &server{docs: map[string]document{}}
	for path, text := range map[string]string{
		mainPath:   mainText,
		helperPath: "int32 helper() { return 1 }\n",
		modulePath: "int32 collectionHelper() { return 2 }\n",
		otherPath:  "int32 unrelated() { return 3 }\n",
	} {
		s.docs[pathToFileURI(path)] = document{URI: pathToFileURI(path), Text: text}
	}
	visible := s.visibleDocuments(s.docs[pathToFileURI(mainPath)])
	seen := map[string]bool{}
	for _, d := range visible {
		seen[d.URI] = true
	}
	for _, path := range []string{mainPath, helperPath, modulePath} {
		if !seen[pathToFileURI(path)] {
			t.Fatalf("expected imported document %s in %#v", path, seen)
		}
	}
	if seen[pathToFileURI(otherPath)] {
		t.Fatalf("unrelated workspace document should not be visible")
	}
}

func TestVisibleDocumentsFollowTransitiveImports(t *testing.T) {
	root := t.TempDir()
	app := filepath.Join(root, "app")
	if err := os.MkdirAll(app, 0o755); err != nil {
		t.Fatal(err)
	}
	mainPath := filepath.Join(app, "main.clyth")
	midPath := filepath.Join(app, "mid.clyth")
	leafPath := filepath.Join(app, "leaf.clyth")
	for path, text := range map[string]string{
		mainPath: "import \"mid.clyth\"\nint32 main() { return mid() }\n",
		midPath:  "import \"leaf.clyth\"\nint32 mid() { return leaf() }\n",
		leafPath: "int32 leaf() { return 7 }\n",
	} {
		if err := os.WriteFile(path, []byte(text), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	s := &server{docs: map[string]document{}}
	for _, path := range []string{mainPath, midPath, leafPath} {
		data, _ := os.ReadFile(path)
		uri := pathToFileURI(path)
		s.docs[uri] = document{URI: uri, Text: string(data)}
	}
	visible := s.visibleDocuments(s.docs[pathToFileURI(mainPath)])
	seen := map[string]bool{}
	for _, d := range visible {
		seen[d.URI] = true
	}
	if !seen[pathToFileURI(leafPath)] {
		t.Fatalf("expected transitive leaf import in %#v", seen)
	}
}

func TestImportDiagnosticsReportMissingFileAndModule(t *testing.T) {
	root := t.TempDir()
	path := filepath.Join(root, "main.clyth")
	text := "import missing-module\nimport \"missing.clyth\"\nint32 main() { return 0 }\n"
	if err := os.WriteFile(path, []byte(text), 0o644); err != nil {
		t.Fatal(err)
	}
	d := document{URI: pathToFileURI(path), Text: text}
	s := &server{docs: map[string]document{d.URI: d}}
	diags := s.importDiagnostics(d)
	if len(diags) != 2 {
		t.Fatalf("expected two import diagnostics, got %#v", diags)
	}
}

func TestImportDiagnosticsAcceptStandardModule(t *testing.T) {
	root := t.TempDir()
	path := filepath.Join(root, "main.clyth")
	text := "import json\nint32 main() { return 0 }\n"
	if err := os.WriteFile(path, []byte(text), 0o644); err != nil {
		t.Fatal(err)
	}
	d := document{URI: pathToFileURI(path), Text: text}
	s := &server{docs: map[string]document{d.URI: d}}
	if diags := s.importDiagnostics(d); len(diags) != 0 {
		t.Fatalf("expected standard module import to resolve, got %#v", diags)
	}
}

func TestDependencyAwareReferencesExcludeUnrelatedWorkspaceFiles(t *testing.T) {
	root := t.TempDir()
	app := filepath.Join(root, "app")
	lib := filepath.Join(root, "lib")
	other := filepath.Join(root, "other")
	for _, dir := range []string{app, lib, other} {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			t.Fatal(err)
		}
	}
	_ = os.WriteFile(filepath.Join(lib, "project.json"), []byte(`{"ProjectName":"lib","ProjectType":"Module","Version":"1.0.0","Build":{"BuildTool":"Clyth"}}`), 0o644)
	mainPath := filepath.Join(app, "main.clyth")
	libPath := filepath.Join(lib, "lib.clyth")
	otherPath := filepath.Join(other, "other.clyth")
	mainText := "import lib\nint32 main(){ return shared() }\n"
	libText := "int32 shared(){ return 7 }\n"
	otherText := "int32 unrelated(){ return shared() }\n"
	s := &server{docs: map[string]document{}}
	for path, text := range map[string]string{mainPath: mainText, libPath: libText, otherPath: otherText} {
		uri := pathToFileURI(path)
		s.docs[uri] = document{URI: uri, Text: text}
	}
	from := s.docs[pathToFileURI(mainPath)]
	defDoc, _, ok := definitionSymbol(from, "shared", s.visibleDocuments(from))
	if !ok || defDoc.URI != pathToFileURI(libPath) {
		t.Fatalf("definition not resolved through import graph: %#v", defDoc)
	}
	seeing := s.documentsSeeing(defDoc)
	seen := map[string]bool{}
	for _, d := range seeing {
		seen[d.URI] = true
	}
	if !seen[pathToFileURI(mainPath)] || !seen[pathToFileURI(libPath)] {
		t.Fatalf("expected importer and defining module in %#v", seen)
	}
	if seen[pathToFileURI(otherPath)] {
		t.Fatalf("unrelated file must not participate in rename/reference scope")
	}
}

func TestManifestDiagnosticsProjectAndPackage(t *testing.T) {
	root := t.TempDir()
	projectPath := filepath.Join(root, "project.json")
	projectText := `{"ProjectName":"demo","ProjectType":"Program","Version":"1.0.0","Entry":"missing.clyth","Build":{"BuildTool":"Bogus","Environment":{"CC":"clang"}},"LicensePath":"missing-license"}`
	if err := os.WriteFile(projectPath, []byte(projectText), 0o644); err != nil {
		t.Fatal(err)
	}
	pdiags := manifestDiagnostics(pathToFileURI(projectPath), projectText)
	if len(pdiags) < 3 {
		t.Fatalf("expected project manifest diagnostics, got %#v", pdiags)
	}
	packagePath := filepath.Join(root, "package.json")
	packageText := `{"Dependencies":[{"Name":"demo","Version":"1.0.0","SHA256":"abc","URL":"git+https://example.invalid/repo"},{"Name":"demo","Version":"1.0.0","SHA256":"abc","URL":"https://example.invalid/demo.tar.gz"}]}`
	if err := os.WriteFile(packagePath, []byte(packageText), 0o644); err != nil {
		t.Fatal(err)
	}
	diags := manifestDiagnostics(pathToFileURI(packagePath), packageText)
	if len(diags) < 2 {
		t.Fatalf("expected git SourceRevision and duplicate diagnostics, got %#v", diags)
	}
}

func TestIdentifierBoundariesCamelCaseAndAcronyms(t *testing.T) {
	cases := map[string][]int{
		"parseHTTP2Response":                  {5, 10},
		"getAuthenticatedUserSessionMetadata": {3, 16, 20, 27},
		"NullPointerException":                {4, 11},
		"ThreadPoolWorker":                    {6, 10},
		"loadUTF8File":                        {4, 8},
		"snake_case":                          nil,
		"simple":                              nil,
	}
	for input, want := range cases {
		got := identifierBoundaries(input)
		if len(got) != len(want) {
			t.Fatalf("%s: got %#v, want %#v", input, got, want)
		}
		for i := range want {
			if got[i] != want[i] {
				t.Fatalf("%s: got %#v, want %#v", input, got, want)
			}
		}
	}
}

func TestIdentifierSpansIgnoreCommentsAndStrings(t *testing.T) {
	text := "parseHTTP2Response(); // skipCommentName\nstring s = \"skipStringName\"; NullPointerException e;\n"
	spans := identifierSpans(text)
	seen := map[string]bool{}
	for _, span := range spans {
		seen[text[span[0]:span[1]]] = true
	}
	for _, want := range []string{"parseHTTP2Response", "string", "s", "NullPointerException", "e"} {
		if !seen[want] {
			t.Fatalf("missing identifier %s in %#v", want, seen)
		}
	}
	for _, unwanted := range []string{"skipCommentName", "skipStringName"} {
		if seen[unwanted] {
			t.Fatalf("unexpected identifier %s in %#v", unwanted, seen)
		}
	}
}

func TestRoutineAndIntrinsicSymbols(t *testing.T) {
	symbols := scanSymbols(document{Text: "clythroutine worker(int32 id) -> int32 { return id; }\nintrinsic_struct Handle {}\n"})
	if len(symbols) != 2 || symbols[0].Name != "worker" || symbols[0].Detail != "clythroutine" ||
		symbols[1].Name != "Handle" || symbols[1].Kind != 23 {
		t.Fatalf("unexpected symbols: %#v", symbols)
	}
}
