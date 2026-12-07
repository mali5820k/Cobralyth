// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package lsp

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
)

type moduleBuildOptions struct {
	Target string `json:"target"`
	CLib   string `json:"clib"`
	CxxLib string `json:"cxxLib"`
}

type importBinding struct {
	Variants []importVariant `json:"Variants"`
}

type importVariant struct {
	Target  string `json:"Target"`
	CLib    string `json:"CLib"`
	CxxLib  string `json:"CxxLib"`
	Package string `json:"Package"`
}

func (s *server) moduleBuildFor(source string) moduleBuildOptions {
	options := s.moduleBuild
	if options.Target == "" {
		project, _, _ := projectManifestForPath(source)
		options.Target = project.DefaultTarget
	}
	if options.Target == "" {
		options.Target = runtime.GOARCH
	}
	if options.CLib == "" {
		options.CLib = "musl-libc"
		if strings.Contains(options.Target, "-linux-gnu") {
			options.CLib = "glibc"
		}
	}
	if options.CxxLib == "" {
		options.CxxLib = "libc++"
	}
	arch, _, _ := strings.Cut(options.Target, "-")
	switch arch {
	case "amd64":
		arch = "x86_64"
	case "arm64":
		arch = "aarch64"
	}
	options.Target = arch
	return options
}

func (v importVariant) specificity(options moduleBuildOptions) (int, bool) {
	choices := [][2]string{{v.Target, options.Target}, {v.CLib, options.CLib}, {v.CxxLib, options.CxxLib}}
	score := 0
	for _, choice := range choices {
		if choice[0] == "" {
			continue
		}
		if choice[0] != choice[1] {
			return 0, false
		}
		score++
	}
	return score, true
}

func selectImportPackage(binding importBinding, name string, options moduleBuildOptions) (string, error) {
	best, selected, ambiguous := -1, "", false
	for _, variant := range binding.Variants {
		if !validModuleSegment(variant.Package) {
			return "", fmt.Errorf("invalid package in import binding %s", name)
		}
		score, match := variant.specificity(options)
		if !match {
			continue
		}
		if score == best {
			ambiguous = true
		}
		if score > best {
			best, selected, ambiguous = score, variant.Package, false
		}
	}
	if best < 0 {
		return "", fmt.Errorf("no import binding for %s on %s %s %s", name, options.Target, options.CLib, options.CxxLib)
	}
	if ambiguous {
		return "", fmt.Errorf("ambiguous import binding for %s on %s %s %s", name, options.Target, options.CLib, options.CxxLib)
	}
	return selected, nil
}

func validModuleSegment(value string) bool {
	return value != "" && value != "." && value != ".." && filepath.Base(value) == value
}

func installedModuleStore() string {
	home := os.Getenv("CLYTH_HOME")
	if home == "" {
		user, _ := os.UserHomeDir()
		home = filepath.Join(user, ".clyth")
	}
	store := filepath.Join(home, "packages")
	if absolute, err := filepath.Abs(store); err == nil {
		return absolute
	}
	return store
}

func isInstalledModuleDocument(uri string) bool {
	store, err := filepath.EvalSymlinks(installedModuleStore())
	return err == nil && withinDirectory(store, fileURIToPath(uri))
}

// A declared exact dependency shadows the workspace and bundled fallbacks.
// Resolve it in the manifest that owns the importing source.
func installedModule(source, name string, options moduleBuildOptions) ([]string, error) {
	project, root, ok := projectManifestForPath(source)
	if !ok || name == "clyth-core" {
		return nil, nil
	}
	binding, explicit := project.ImportBindings[name]
	selected := name
	if explicit {
		var err error
		selected, err = selectImportPackage(binding, name, options)
		if err != nil {
			return nil, err
		}
	}
	var packages lspPackageManifest
	manifestPath := filepath.Join(root, "package.json")
	if content, err := os.ReadFile(manifestPath); err == nil {
		if err := json.Unmarshal(content, &packages); err != nil {
			return nil, fmt.Errorf("invalid dependency metadata: %s", manifestPath)
		}
	} else if !os.IsNotExist(err) {
		return nil, fmt.Errorf("cannot read dependency metadata: %s", manifestPath)
	}
	version := ""
	for _, dependency := range packages.Dependencies {
		if dependency.Name != selected {
			continue
		}
		if version != "" {
			return nil, fmt.Errorf("duplicate dependency %s in %s", selected, manifestPath)
		}
		if !validModuleSegment(dependency.Version) {
			return nil, fmt.Errorf("invalid version for dependency %s", selected)
		}
		version = dependency.Version
	}
	if version == "" {
		if explicit {
			return nil, fmt.Errorf("import %s selects undeclared package %s", name, selected)
		}
		return nil, nil
	}
	if !validModuleSegment(selected) {
		return nil, fmt.Errorf("invalid dependency name %s", selected)
	}
	store := installedModuleStore()
	directory := filepath.Join(store, selected, version, "source")
	rootPath, err := filepath.EvalSymlinks(store)
	if err != nil {
		return nil, fmt.Errorf("import %s requires installed package %s@%s", name, selected, version)
	}
	real, err := filepath.EvalSymlinks(directory)
	if err != nil {
		return nil, fmt.Errorf("import %s requires installed package %s@%s", name, selected, version)
	}
	if !withinDirectory(rootPath, real) {
		return nil, fmt.Errorf("installed package escapes its store: %s", real)
	}
	metadata, actualRoot, ok := projectManifestForPath(filepath.Join(real, "src.clyth"))
	if !ok || actualRoot != real || metadata.ProjectName != selected || metadata.Version != version || metadata.ProjectType != "Module" {
		return nil, fmt.Errorf("installed identity does not match %s@%s", selected, version)
	}
	return moduleSourcePaths(real, metadata.Sources.Clyth)
}

func moduleSourcePaths(root string, layout []string) ([]string, error) {
	if layout == nil {
		layout = []string{"src"}
	}
	seen := make(map[string]bool)
	add := func(path string) error {
		real, err := filepath.EvalSymlinks(path)
		if err != nil {
			return fmt.Errorf("invalid Clyth source path: %s", path)
		}
		if !withinDirectory(root, real) {
			return fmt.Errorf("Clyth source escapes its project: %s", real)
		}
		if info, err := os.Stat(real); err == nil && info.Mode().IsRegular() {
			seen[real] = true
		}
		return nil
	}
	for _, entry := range layout {
		if entry == "" || filepath.IsAbs(entry) {
			return nil, fmt.Errorf("Clyth source requires a relative path in %s", root)
		}
		path, err := filepath.EvalSymlinks(filepath.Join(root, entry))
		if err != nil {
			return nil, fmt.Errorf("invalid Clyth source path: %s", entry)
		}
		if !withinDirectory(root, path) {
			return nil, fmt.Errorf("Clyth source escapes its project: %s", path)
		}
		info, err := os.Stat(path)
		if err != nil {
			return nil, err
		}
		if info.IsDir() {
			files, err := os.ReadDir(path)
			if err != nil {
				return nil, err
			}
			for _, file := range files {
				if filepath.Ext(file.Name()) == ".clyth" {
					if err := add(filepath.Join(path, file.Name())); err != nil {
						return nil, err
					}
				}
			}
		} else if info.Mode().IsRegular() && filepath.Ext(path) == ".clyth" {
			seen[path] = true
		} else {
			return nil, fmt.Errorf("invalid Clyth source path: %s", path)
		}
	}
	paths := make([]string, 0, len(seen))
	for path := range seen {
		paths = append(paths, path)
	}
	if len(paths) == 0 {
		return nil, fmt.Errorf("no Clyth source files declared in %s", root)
	}
	sort.Strings(paths)
	return paths, nil
}

func withinDirectory(root, path string) bool {
	relative, err := filepath.Rel(root, path)
	return err == nil && relative != "." && relative != ".." && !strings.HasPrefix(relative, ".."+string(filepath.Separator))
}
