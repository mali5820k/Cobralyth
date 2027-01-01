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
	case ".git", ".build", ".clythp", "build", "dist", "node_modules", "toolchains", "profiling":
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
	paths, err := s.resolveSources(source, name, options)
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
		paths, err := s.resolveSources(path, name, options)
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

// Clyth 1.1 ships module sources alongside the verified compiler. Editor
// requests only read this catalog and the project's active installation.
func (s *server) libraryRoot() string {
	if !filepath.IsAbs(s.compiler) {
		return ""
	}
	dir := filepath.Dir(s.compiler)
	if p, err := filepath.EvalSymlinks(s.compiler); err == nil {
		release := filepath.Dir(filepath.Dir(p))
		if filepath.Base(filepath.Dir(release)) == "releases" {
			dir = filepath.Join(release, "..", "..", "..", "..", "bin")
		}
	}
	return filepath.Join(dir, "..", "share", "clyth", "stdlib")
}

func buildDirectory(path string) string {
	if !filepath.IsAbs(path) {
		return ""
	}
	first := filepath.Dir(path)
	for dir := first; ; dir = filepath.Dir(dir) {
		for _, marker := range []string{"project.json", "clyth.lock", ".clythp/current/lock", "sources.txt"} {
			if info, err := os.Stat(filepath.Join(dir, marker)); err == nil && info.Mode().IsRegular() {
				return dir
			}
		}
		if dir == filepath.Dir(dir) {
			break
		}
	}
	if info, err := os.Stat(first); err == nil && info.IsDir() {
		return first
	}
	return ""
}

var catalogName = regexp.MustCompile("^[A-Za-z_][A-Za-z_0-9]*(-[A-Za-z_0-9]+)*$")

type moduleEntry struct{ path, detail string }

func (s *server) catalog(path string) map[string]moduleEntry {
	entries := map[string]moduleEntry{}
	if root := s.libraryRoot(); root != "" {
		var modules []struct{ Name, Version string }
		if raw, err := os.ReadFile(filepath.Join(root, "modules.json")); err == nil && json.Unmarshal(raw, &modules) == nil {
			for _, m := range modules {
				if catalogName.MatchString(m.Name) {
					entries[m.Name] = moduleEntry{filepath.Join(root, "modules", m.Name), "Bundled " + m.Name + " " + m.Version}
				}
			}
		}
	}
	root := buildDirectory(path)
	// Transitive imports inside an installed package use its enclosing
	// snapshot. Legacy manifests resolve in their own declaring scope.
	for dir := filepath.Dir(path); filepath.IsAbs(dir) && dir != filepath.Dir(dir); dir = filepath.Dir(dir) {
		if filepath.Base(dir) == ".clythp" && withinDirectory(filepath.Join(dir, "releases"), path) {
			root = filepath.Dir(dir)
			break
		}
	}
	if root == "" {
		return entries
	}
	current, err := filepath.EvalSymlinks(filepath.Join(root, ".clythp", "current"))
	releases, baseErr := filepath.EvalSymlinks(filepath.Join(root, ".clythp", "releases"))
	if err != nil || baseErr != nil || filepath.Dir(current) != releases {
		return entries
	}
	active, err := os.ReadFile(filepath.Join(current, "lock"))
	if err != nil {
		return entries
	}
	lock, err := os.ReadFile(filepath.Join(root, "clyth.lock"))
	if os.IsNotExist(err) {
		lock, err = active, nil
	}
	if err != nil || string(active) != string(lock) {
		return entries
	}
	for _, line := range strings.Split(string(lock), "\n") {
		key, _, ok := strings.Cut(line, "\t")
		name, version, hasVersion := strings.Cut(key, "@")
		if !ok || !hasVersion || !catalogName.MatchString(name) || filepath.Base(key) != key {
			continue
		}
		dir := filepath.Join(current, key)
		if _, exists := entries[name]; exists {
			continue
		}
		if info, err := os.Lstat(dir); err == nil && info.IsDir() {
			entries[name] = moduleEntry{dir, "Installed " + name + " " + version}
		}
	}
	return entries
}

func catalogSources(dir string) []string {
	files := []string{}
	real, err := filepath.EvalSymlinks(dir)
	if err != nil {
		return files
	}
	manifest := filepath.Join(real, "sources.txt")
	if fi, err := os.Lstat(manifest); err != nil || !fi.Mode().IsRegular() || fi.Size() > 1024*1024 {
		return files
	}
	raw, err := os.ReadFile(manifest)
	if err != nil {
		return files
	}
	for _, name := range strings.Fields(string(raw)) {
		if !strings.HasSuffix(name, ".clyth") || filepath.IsAbs(name) {
			return []string{}
		}
		path, err := filepath.EvalSymlinks(filepath.Join(real, name))
		if err != nil || !withinDirectory(real, path) {
			return []string{}
		}
		files = append(files, path)
	}
	return files
}

func (s *server) resolveSources(path, name string, opts moduleBuildOptions) ([]string, error) {
	if m, ok := s.catalog(path)[name]; ok {
		return catalogSources(m.path), nil
	}
	return installedModule(path, name, opts)
}

func (s *server) managedDocument(source, uri string) bool {
	path := fileURIToPath(uri)
	if isInstalledModuleDocument(uri) {
		return true
	}
	for _, m := range s.catalog(source) {
		if withinDirectory(m.path, path) {
			return true
		}
	}
	return false
}

var modeLine = regexp.MustCompile("(?m)^[ \\t]*module-semantics:[ \\t]*(share-by-default|copy-by-default)[ \\t]*\\r?$")

func modeHint(d document) string {
	mode := ""
	if m := modeLine.FindStringSubmatch(d.Text); m != nil {
		mode = m[1]
	} else if root := buildDirectory(fileURIToPath(d.URI)); root != "" {
		var conf struct {
			Build struct{ ModuleSemantics string }
		}
		if b, err := os.ReadFile(filepath.Join(root, "project.json")); err == nil && json.Unmarshal(b, &conf) == nil {
			mode = conf.Build.ModuleSemantics
		}
	}
	if mode == "share-by-default" {
		return "share-by-default · Experimental. Eligible object assignments share. Use deepCopy() for an independent value. A view makes borrowing explicit."
	}
	return "copy-by-default · Assignment copies copyable values. Use view to borrow the same object."
}

func (s *server) workspaceModules() []string {
	s.mu.RLock()
	paths := map[string]bool{}
	for _, d := range s.docs {
		paths[filepath.Dir(fileURIToPath(d.URI))] = true
	}
	s.mu.RUnlock()
	var names []string
	for path := range paths {
		if m, _, ok := projectManifestForPath(filepath.Join(path, "module.clyth")); ok && catalogName.MatchString(m.ProjectName) {
			names = append(names, m.ProjectName)
		}
	}
	return names
}

// Use the installed, version-matched prelude. Never expose storage helpers.
func (s *server) preludeMembers(receiver string, add func(string, int, string)) {
	file := map[string]string{
		"Map": "collections/map", "Set": "collections/set", "List": "collections/list",
		"FileStream": "file", "ProcessControl": "net", "TcpSocket": "net", "PosixPoller": "net",
		"PosixTerminal": "net", "ChildProcess": "process", "SupervisorControl": "process",
		"PosixThread": "thread", "SecretBytes": "secret_bytes", "JSONModel": "json_model",
		"JSONValue": "json_model", "JSONEntry": "json_model", "StringRange": "strings",
	}[receiver]
	if root := s.libraryRoot(); file != "" && root != "" {
		if doc, ok := s.documentAtPath(filepath.Join(root, "src", file+".clyth")); ok {
			indexMembers(doc.Text, receiver, true, add)
		}
	}
}
