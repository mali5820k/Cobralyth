// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package lsp

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestInstalledImportsUseTargetAndDeclaringScope(t *testing.T) {
	root := t.TempDir()
	home := filepath.Join(root, "store")
	t.Setenv("CLYTH_HOME", home)
	write := func(path, content string) {
		t.Helper()
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	module := func(name, version, metadata, source string) string {
		t.Helper()
		dir := filepath.Join(home, "packages", name, version, "source")
		write(filepath.Join(dir, "project.json"), `{"ProjectName":"`+name+`","Version":"`+version+`","ProjectType":"Module"`+metadata+`}`)
		path := filepath.Join(dir, "src", "module.clyth")
		write(path, source)
		return path
	}
	native := module("api-x86", "1.0.0", `,"ImportBindings":{"util":{"Variants":[{"Package":"child-util"}]}}`,
		"import util\nextern C int32 native_one()\nextern C int32 native_two()\nint32 chosen() {\n    return helper() + native_one()\n}")
	gnu := module("api-gnu", "1.0.0", "", "int32 chosen() { return 99 }")
	other := module("root-util", "1.0.0", "", "int32 chosen() { return 3 }")
	ignored := module("child-util", "2.0.0", `,"Sources":{"Clyth":["api source","api source/child.clyth"]}`,
		"int32 unrelated() { return 27 }")
	child := filepath.Join(filepath.Dir(filepath.Dir(ignored)), "api source", "child.clyth")
	write(child, "int32 helper() { return 7 }")
	write(filepath.Join(filepath.Dir(filepath.Dir(native)), "package.json"), `{"Dependencies":[{"Name":"child-util","Version":"2.0.0"}]}`)
	app := filepath.Join(root, "app")
	manifest := filepath.Join(app, "project.json")
	const project = `{"ProjectName":"app","DefaultTarget":"x86_64","ImportBindings":{
		"api":{"Variants":[{"Target":"x86_64","Package":"api-x86"},{"Target":"x86_64","CLib":"glibc","Package":"api-gnu"}]},
		"util":{"Variants":[{"Package":"root-util"}]}}}`
	write(manifest, project)
	write(filepath.Join(app, "package.json"), `{"Dependencies":[{"Name":"api-x86","Version":"1.0.0"},{"Name":"api-gnu","Version":"1.0.0"},{"Name":"root-util","Version":"1.0.0"}]}`)
	path := filepath.Join(app, "src", "main.clyth")
	source := "import util as root_util\nimport api as selected\nint32 main() { return selected.chosen() + root_util.chosen() }\n"
	write(path, source)
	d := document{URI: pathToFileURI(path), Text: source}
	s := &server{docs: map[string]document{d.URI: d}}
	seen := map[string]bool{}
	for _, visible := range s.visibleDocuments(d) {
		seen[visible.URI] = true
	}
	for _, required := range []string{native, other, child} {
		if !seen[pathToFileURI(required)] {
			t.Fatalf("missing exact installed source %s", required)
		}
	}
	if seen[pathToFileURI(gnu)] || seen[pathToFileURI(ignored)] || len(s.importDiagnostics(d)) != 0 {
		t.Fatal("an unmatched or undeclared source became visible, or the resolved imports were diagnosed")
	}
	_, selection := wordAt(source, posAt(source, strings.Index(source, "selected.chosen")+len("selected.")))
	visible, qualified := s.symbolDocuments(d, selection)
	if !qualified || len(visible) != 1 || visible[0].URI != pathToFileURI(native) {
		t.Fatalf("qualified lookup selected the wrong package: %#v", visible)
	}
	if defined, _, ok := definitionSymbol(d, "chosen", visible); !ok || defined.URI != pathToFileURI(native) {
		t.Fatal("an extern declaration must not swallow the following exported function")
	}
	s.moduleBuild.CLib = "glibc"
	visible, _ = s.symbolDocuments(d, selection)
	if len(visible) != 1 || visible[0].URI != pathToFileURI(gnu) {
		t.Fatalf("the more specific libc binding should win: %#v", visible)
	}
	s.moduleBuild = moduleBuildOptions{Target: "aarch64"}
	if diagnostics := s.importDiagnostics(d); len(diagnostics) != 1 || !strings.Contains(diagnostics[0]["message"].(string), "no import binding for api") {
		t.Fatalf("missing target variant should be diagnosed: %#v", diagnostics)
	}
	s.moduleBuild = moduleBuildOptions{}
	write(manifest, strings.Replace(project, `{"Target":"x86_64","CLib":"glibc","Package":"api-gnu"}`,
		`{"Target":"x86_64","Package":"api-gnu"}`, 1))
	if diagnostics := s.importDiagnostics(d); len(diagnostics) != 1 || !strings.Contains(diagnostics[0]["message"].(string), "ambiguous import binding") {
		t.Fatalf("equally specific variants should fail closed: %#v", diagnostics)
	}
}
