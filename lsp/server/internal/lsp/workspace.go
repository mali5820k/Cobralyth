// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package lsp

import (
	"encoding/json"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
)

func fileURIToPath(uri string) string {
	u, err := url.Parse(uri)
	if err != nil || u.Scheme != "file" {
		return ""
	}
	return filepath.FromSlash(u.Path)
}

func pathToFileURI(path string) string {
	abs, err := filepath.Abs(path)
	if err != nil {
		return ""
	}
	u := url.URL{Scheme: "file", Path: filepath.ToSlash(abs)}
	return u.String()
}

func shouldSkipWorkspaceDir(name string) bool {
	switch name {
	case ".git", ".build", "build", "dist", "node_modules", "toolchains", "profiling":
		return true
	}
	return false
}

func (s *server) indexWorkspace(root string) {
	if root == "" {
		return
	}
	_ = filepath.WalkDir(root, func(path string, entry os.DirEntry, err error) error {
		if err != nil {
			return nil
		}
		if entry.IsDir() {
			if path != root && shouldSkipWorkspaceDir(entry.Name()) {
				return filepath.SkipDir
			}
			return nil
		}
		if !strings.HasSuffix(strings.ToLower(entry.Name()), ".clyth") {
			return nil
		}
		info, err := entry.Info()
		if err != nil || info.Size() > 2*1024*1024 {
			return nil
		}
		data, err := os.ReadFile(path)
		if err != nil {
			return nil
		}
		uri := pathToFileURI(path)
		if uri == "" {
			return nil
		}
		s.put(document{URI: uri, Text: string(data), Version: 0})
		return nil
	})
}

func (s *server) restoreWorkspaceDocument(uri string) bool {
	path := fileURIToPath(uri)
	if path == "" {
		return false
	}
	data, err := os.ReadFile(path)
	if err != nil {
		return false
	}
	s.put(document{URI: uri, Text: string(data), Version: 0})
	return true
}

func projectManifestForPath(path string) (lspProjectManifest, string, bool) {
	if path == "" {
		return lspProjectManifest{}, "", false
	}
	path, err := filepath.Abs(path)
	if err != nil {
		return lspProjectManifest{}, "", false
	}
	dir := filepath.Dir(path)
	for {
		manifestPath := filepath.Join(dir, "project.json")
		data, err := os.ReadFile(manifestPath)
		if err == nil {
			var m lspProjectManifest
			if json.Unmarshal(data, &m) == nil && m.ProjectName != "" {
				return m, dir, true
			}
		}
		parent := filepath.Dir(dir)
		if parent == dir {
			break
		}
		dir = parent
	}
	return lspProjectManifest{}, "", false
}

func importedModuleNames(text string) map[string]bool {
	out := map[string]bool{}
	for _, m := range moduleImportRE.FindAllStringSubmatch(text, -1) {
		if len(m) > 1 && m[1] != "" {
			out[m[1]] = true
		}
	}
	return out
}

func isStandardModule(name string) bool {
	for _, module := range standardModules {
		if module == name {
			return true
		}
	}
	return false
}

func (s *server) moduleDocuments(name string) []document {
	out := []document{}
	s.mu.RLock()
	documents := make([]document, 0, len(s.docs))
	for _, d := range s.docs {
		documents = append(documents, d)
	}
	s.mu.RUnlock()
	for _, d := range documents {
		path := fileURIToPath(d.URI)
		manifest, _, ok := projectManifestForPath(path)
		if ok && manifest.ProjectName == name {
			out = append(out, d)
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].URI < out[j].URI })
	return out
}

func (s *server) documentAtPath(path string) (document, bool) {
	uri := pathToFileURI(path)
	if d, ok := s.get(uri); ok {
		return d, true
	}
	info, err := os.Stat(path)
	if err != nil || !info.Mode().IsRegular() || info.Size() > 2*1024*1024 {
		return document{}, false
	}
	data, err := os.ReadFile(path)
	return document{URI: uri, Text: string(data)}, err == nil
}

func (s *server) installedModuleDocuments(paths []string) []document {
	out := make([]document, 0, len(paths))
	for _, path := range paths {
		if d, ok := s.documentAtPath(path); ok {
			out = append(out, d)
		}
	}
	return out
}

func sourceImportPath(path, target string) string {
	if filepath.IsAbs(target) {
		return filepath.Clean(target)
	}
	return filepath.Join(filepath.Dir(path), target)
}

func (s *server) importedModuleDocuments(source, name string, options moduleBuildOptions) []document {
	paths, err := installedModule(source, name, options)
	if err != nil {
		return nil
	}
	if paths != nil {
		return s.installedModuleDocuments(paths)
	}
	return s.moduleDocuments(name)
}

var moduleAliasRE = regexp.MustCompile(`(?m)^[ \t]*import[ \t]+([A-Za-z_][A-Za-z0-9_-]*(?:/[A-Za-z0-9_.-]+)*)[ \t]+as[ \t]+([A-Za-z_]\w*)`)

func (s *server) symbolDocuments(from document, selection rng) ([]document, bool) {
	offset := offsetAt(from.Text, selection.Start)
	for offset > 0 && (from.Text[offset-1] == ' ' || from.Text[offset-1] == '\t') {
		offset--
	}
	if offset == 0 || from.Text[offset-1] != '.' {
		return s.visibleDocuments(from), false
	}
	end := offset - 1
	for end > 0 && (from.Text[end-1] == ' ' || from.Text[end-1] == '\t') {
		end--
	}
	start := end
	for start > 0 && isWord(rune(from.Text[start-1])) {
		start--
	}
	for _, imported := range moduleAliasRE.FindAllStringSubmatch(from.Text, -1) {
		if imported[2] == from.Text[start:end] {
			path := fileURIToPath(from.URI)
			return s.importedModuleDocuments(path, imported[1], s.moduleBuildFor(path)), true
		}
	}
	return s.visibleDocuments(from), false
}

func (s *server) visibleDocuments(from document) []document {
	// Resolve the explicit import graph transitively. This keeps tooling aligned
	// with project/module visibility rather than treating the workspace as one
	// giant namespace.
	seen := map[string]bool{}
	queue := []document{from}
	// A source manifest makes siblings one compilation unit. Open buffers
	// take precedence over the corresponding disk contents for navigation.
	_, members := projectMembers(fileURIToPath(from.URI))
	for _, member := range members {
		if pathToFileURI(member) != from.URI {
			if peer, ok := s.documentAtPath(member); ok {
				queue = append(queue, peer)
			}
		}
	}
	out := []document{}
	options := s.moduleBuildFor(fileURIToPath(from.URI))

	for len(queue) > 0 {
		d := queue[0]
		queue = queue[1:]
		if seen[d.URI] {
			continue
		}
		seen[d.URI] = true
		out = append(out, d)

		fromPath := fileURIToPath(d.URI)
		for _, m := range fileImportRE.FindAllStringSubmatch(d.Text, -1) {
			if len(m) < 2 || fromPath == "" {
				continue
			}
			path := sourceImportPath(fromPath, m[1])
			uri := pathToFileURI(path)
			if uri == "" || seen[uri] {
				continue
			}
			if imported, ok := s.documentAtPath(path); ok {
				queue = append(queue, imported)
			}
		}

		var modules []string
		for module := range importedModuleNames(d.Text) {
			modules = append(modules, module)
		}
		sort.Strings(modules)
		for _, module := range modules {
			for _, imported := range s.importedModuleDocuments(fromPath, module, options) {
				if !seen[imported.URI] {
					queue = append(queue, imported)
				}
			}
		}
	}
	return out
}

func (s *server) documentsSeeing(target document) []document {
	// A document may reference symbols from itself or from anything reachable
	// through its explicit import graph.  Reverse this relation for references
	// and rename so unrelated workspace files are never edited accidentally.
	out := []document{}
	s.mu.RLock()
	docs := make([]document, 0, len(s.docs))
	for _, d := range s.docs {
		docs = append(docs, d)
	}
	s.mu.RUnlock()
	for _, d := range docs {
		for _, visible := range s.visibleDocuments(d) {
			if visible.URI == target.URI {
				out = append(out, d)
				break
			}
		}
	}
	return out
}

func definitionSymbol(from document, name string, visible []document) (document, symbol, bool) {
	for _, d := range visible {
		for _, sym := range scanSymbols(d) {
			if sym.Name == name {
				return d, sym, true
			}
		}
	}
	return document{}, symbol{}, false
}

func (s *server) importDiagnostics(d document) []map[string]any {
	out := []map[string]any{}
	path := fileURIToPath(d.URI)
	options := s.moduleBuildFor(path)
	for _, m := range fileImportRE.FindAllStringSubmatchIndex(d.Text, -1) {
		if m[2] < 0 || path == "" {
			continue
		}
		rel := d.Text[m[2]:m[3]]
		candidate := sourceImportPath(path, rel)
		if _, err := os.Stat(candidate); err != nil {
			out = append(out, diag(d.Text, m[2], m[3], 1, "imported source file not found: "+rel))
		}
	}
	for _, m := range moduleImportRE.FindAllStringSubmatchIndex(d.Text, -1) {
		if m[2] < 0 {
			continue
		}
		name := d.Text[m[2]:m[3]]
		paths, err := installedModule(path, name, options)
		if err != nil {
			out = append(out, diag(d.Text, m[2], m[3], 1, err.Error()))
		} else if paths != nil {
			if len(s.installedModuleDocuments(paths)) == 0 {
				out = append(out, diag(d.Text, m[2], m[3], 1, "installed module has no readable Clyth sources: "+name))
			}
		} else if !isStandardModule(name) && len(s.moduleDocuments(name)) == 0 {
			out = append(out, diag(d.Text, m[2], m[3], 1, "imported module not found in workspace or standard library: "+name))
		}
	}
	return out
}

type lspBuildConfig struct {
	BuildTool   string            `json:"BuildTool"`
	Environment map[string]string `json:"Environment,omitempty"`
}
type lspProjectManifest struct {
	ProjectName    string                   `json:"ProjectName"`
	ProjectType    string                   `json:"ProjectType"`
	Version        string                   `json:"Version"`
	Entry          string                   `json:"Entry,omitempty"`
	Build          lspBuildConfig           `json:"Build"`
	LicensePath    string                   `json:"LicensePath"`
	DefaultTarget  string                   `json:"DefaultTarget"`
	ImportBindings map[string]importBinding `json:"ImportBindings"`
	Sources        struct {
		Clyth []string `json:"Clyth"`
	} `json:"Sources"`
}
type lspDependency struct {
	Name           string `json:"Name"`
	Version        string `json:"Version"`
	SHA256         string `json:"SHA256"`
	URL            string `json:"URL"`
	SourceRevision string `json:"SourceRevision,omitempty"`
}
type lspPackageManifest struct {
	Dependencies []lspDependency `json:"Dependencies"`
}

func jsonDocumentDiagnostic(text, message string) map[string]any {
	end := 1
	if len(text) == 0 {
		end = 0
	}
	return diag(text, 0, end, 1, message)
}

func manifestDiagnostics(uri string, text string) []map[string]any {
	path := fileURIToPath(uri)
	base := strings.ToLower(filepath.Base(path))
	out := []map[string]any{}
	if base == "project.json" {
		var p lspProjectManifest
		if err := json.Unmarshal([]byte(text), &p); err != nil {
			return []map[string]any{jsonDocumentDiagnostic(text, "invalid project.json: "+err.Error())}
		}
		if p.ProjectName == "" || p.Version == "" {
			out = append(out, jsonDocumentDiagnostic(text, "project.json requires ProjectName and Version"))
		}
		if !strings.EqualFold(p.ProjectType, "Program") && !strings.EqualFold(p.ProjectType, "Module") {
			out = append(out, jsonDocumentDiagnostic(text, "ProjectType must be Program or Module"))
		}
		switch p.Build.BuildTool {
		case "", "Clyth", "CMake", "Make":
		default:
			out = append(out, jsonDocumentDiagnostic(text, "BuildTool must be Clyth, CMake, or Make"))
		}
		for key := range p.Build.Environment {
			u := strings.ToUpper(key)
			if u == "CC" || u == "CXX" || u == "AR" {
				out = append(out, jsonDocumentDiagnostic(text, "project.json may not override reserved toolchain variable "+u))
			}
		}
		root := filepath.Dir(path)
		if p.Entry != "" {
			if _, err := os.Stat(filepath.Join(root, p.Entry)); err != nil {
				out = append(out, jsonDocumentDiagnostic(text, "project Entry does not exist: "+p.Entry))
			}
		}
		if p.LicensePath != "" {
			if _, err := os.Stat(filepath.Join(root, p.LicensePath)); err != nil {
				out = append(out, jsonDocumentDiagnostic(text, "LicensePath does not exist: "+p.LicensePath))
			}
		}
		return out
	}
	if base == "package.json" {
		var p lspPackageManifest
		if err := json.Unmarshal([]byte(text), &p); err != nil {
			return []map[string]any{jsonDocumentDiagnostic(text, "invalid package.json: "+err.Error())}
		}
		seen := map[string]bool{}
		for _, dep := range p.Dependencies {
			if dep.Name == "" || dep.Version == "" || dep.SHA256 == "" || dep.URL == "" {
				out = append(out, jsonDocumentDiagnostic(text, "each package dependency requires Name, Version, SHA256, and URL"))
				continue
			}
			if seen[dep.Name] {
				out = append(out, jsonDocumentDiagnostic(text, "duplicate dependency in package.json: "+dep.Name))
			}
			seen[dep.Name] = true
			if strings.HasPrefix(dep.URL, "git+") && dep.SourceRevision == "" {
				out = append(out, jsonDocumentDiagnostic(text, "Git dependency "+dep.Name+" requires SourceRevision"))
			}
		}
		return out
	}
	return out
}
