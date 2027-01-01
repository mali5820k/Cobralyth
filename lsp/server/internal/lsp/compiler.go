// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package lsp

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

// Select the executable from the editor process environment. A project file
// cannot select a program to execute when an editor opens a document.
func (s *server) configureCompiler(bindings []string) {
	path := os.Getenv("CLYTH_LSP_COMPILER")
	if path == "" {
		if exe, err := os.Executable(); err == nil {
			sibling := filepath.Join(filepath.Dir(exe), "clythc")
			if fi, err := os.Stat(sibling); err == nil && fi.Mode().IsRegular() && fi.Mode()&0111 != 0 {
				path = sibling
			}
		}
		if path == "" {
			path, _ = exec.LookPath("clythc")
		}
	}
	if !filepath.IsAbs(path) {
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	raw, err := exec.CommandContext(ctx, path, "--metadata").Output()
	var metadata struct{ DiagnosticsSchemaVersion int }
	if err == nil && json.Unmarshal(raw, &metadata) == nil && metadata.DiagnosticsSchemaVersion == 1 {
		s.compiler = path
		s.compilerModules = bindings
	}
}

// Follow the same source manifest as the public CLI. The editor can replace
// member contents, while the compiler still authenticates the input paths.
func projectMembers(path string) (string, []string) {
	for dir := filepath.Dir(path); ; dir = filepath.Dir(dir) {
		data, err := os.ReadFile(filepath.Join(dir, "sources.txt"))
		if err == nil {
			var members []string
			found := false
			for _, name := range strings.Split(strings.TrimSuffix(string(data), "\n"), "\n") {
				if filepath.IsAbs(name) || strings.Contains(name, "..") || !strings.HasSuffix(name, ".clyth") {
					return "", nil
				}
				member := filepath.Join(dir, name)
				if member == path {
					found = true
				}
				members = append(members, member)
			}
			if found {
				return dir, members
			}
			return "", nil
		}
		if filepath.Dir(dir) == dir {
			return "", nil
		}
	}
}

func (s *server) checkBuffer(d document) ([]map[string]any, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	path := fileURIToPath(d.URI)
	argv := []string{"check", path, "--stdin"}
	input := []byte(d.Text)
	if dir, members := projectMembers(path); dir != "" {
		overlays := map[string]string{path: d.Text}
		for _, member := range members {
			if member != path {
				if other, ok := s.get(pathToFileURI(member)); ok && other.Version != 0 {
					overlays[member] = other.Text
				}
			}
		}
		var err error
		input, err = json.Marshal(overlays)
		if err != nil {
			return nil, err
		}
		argv = []string{"check", dir, "--buffers-stdin"}
	}
	for _, b := range s.compilerModules {
		argv = append(argv, "--module", b)
	}
	cmd := exec.CommandContext(ctx, s.compiler, argv...)
	cmd.Dir = buildDirectory(path)
	cmd.Stdin = bytes.NewReader(input)
	raw, err := cmd.Output()
	var exit *exec.ExitError
	if err != nil && (!errors.As(err, &exit) || exit.ExitCode() != 1) {
		return nil, fmt.Errorf("clythc check: %w", err)
	}
	var result struct {
		SchemaVersion int
		Diagnostics   []map[string]any
	}
	if err := json.Unmarshal(raw, &result); err != nil || result.SchemaVersion != 1 {
		if exit != nil {
			return nil, fmt.Errorf("clythc check: %s", exit.Stderr)
		}
		return nil, errors.New("invalid clythc diagnostic response")
	}
	return result.Diagnostics, nil
}

func utf16Offset(line string, column int) (int, bool) {
	units := 0
	for i, r := range line {
		if units >= column {
			return i, units == column
		}
		if r > 0xffff {
			units++
		}
		units++
	}
	return len(line), units == column
}

func (s *server) compilerCodeActions(q request) error {
	type fix struct {
		Title, URI, ExpectedText, NewText string
		Range                             rng
	}
	var p struct {
		TextDocument struct{ URI string }
		Context      struct {
			Diagnostics []struct {
				Code  string
				Range rng
			}
		}
	}
	if err := json.Unmarshal(q.Params, &p); err != nil {
		return err
	}
	actions := []any{}
	d, ok := s.get(p.TextDocument.URI)
	if !ok || s.compiler == "" {
		return s.reply(q.ID, actions)
	}
	lines := strings.Split(d.Text, "\n")
	// The editor may be showing stale diagnostics. Resolve edits from the
	// current compiler response rather than trusting edit text in the request.
	selected := map[struct {
		code string
		at   rng
	}]bool{}
	for _, diag := range p.Context.Diagnostics {
		selected[struct {
			code string
			at   rng
		}{diag.Code, diag.Range}] = true
	}
	if len(selected) == 0 {
		return s.reply(q.ID, actions)
	}
	current, err := s.checkBuffer(d)
	if err != nil {
		return s.reply(q.ID, actions)
	}
	for _, record := range current {
		if record["uri"] != d.URI {
			continue
		}
		var diag struct {
			Code  string
			Range rng
			Data  struct{ Suggestions []fix }
		}
		raw, err := json.Marshal(record)
		if err != nil || json.Unmarshal(raw, &diag) != nil || !selected[struct {
			code string
			at   rng
		}{diag.Code, diag.Range}] {
			continue
		}
		for _, fix := range diag.Data.Suggestions {
			p, q := fix.Range.Start, fix.Range.End
			if fix.URI != d.URI || p.Line != q.Line || p.Line < 0 || p.Line >= len(lines) {
				continue
			}
			line := lines[p.Line]
			start, okStart := utf16Offset(line, p.Character)
			end, okEnd := utf16Offset(line, q.Character)
			if !okStart || !okEnd || end < start || line[start:end] != fix.ExpectedText {
				continue
			}
			updated := append([]string{}, lines...)
			updated[p.Line] = line[:start] + fix.NewText + line[end:]
			check, err := s.checkBuffer(document{d.URI, strings.Join(updated, "\n"), d.Version})
			if err != nil {
				continue
			}
			valid := true
			for _, item := range check {
				if item["severity"] == float64(1) {
					valid = false
				}
			}
			if !valid {
				continue
			}
			edit := map[string]any{"range": fix.Range, "newText": fix.NewText}
			actions = append(actions, map[string]any{"title": fix.Title, "kind": "quickfix", "edit": map[string]any{"documentChanges": []any{map[string]any{"textDocument": map[string]any{"uri": d.URI, "version": d.Version}, "edits": []any{edit}}}}})
		}
	}
	return s.reply(q.ID, actions)
}
