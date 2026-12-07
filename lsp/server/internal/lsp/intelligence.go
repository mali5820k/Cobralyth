// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package lsp

import (
	"encoding/json"
	"sort"
	"strings"
)

func (s *server) workspaceSymbols(q request) error {
	var p struct {
		Query string `json:"query"`
	}
	_ = json.Unmarshal(q.Params, &p)
	needle := strings.ToLower(strings.TrimSpace(p.Query))
	res := []map[string]any{}
	s.mu.RLock()
	for _, d := range s.docs {
		for _, sym := range scanSymbols(d) {
			if needle != "" && !strings.Contains(strings.ToLower(sym.Name), needle) {
				continue
			}
			res = append(res, map[string]any{"name": sym.Name, "kind": sym.Kind, "location": location{sym.URI, sym.SelectionRange}, "containerName": sym.Detail})
		}
	}
	s.mu.RUnlock()
	sort.Slice(res, func(i, j int) bool { return res[i]["name"].(string) < res[j]["name"].(string) })
	return s.reply(q.ID, res)
}

// Track incomplete calls while editing. Commas in nested delimiters and
// literals belong to their own expression.
func activeCall(text string, off int) (string, int) {
	type group struct {
		opener   byte
		name     string
		argument int
	}
	var stack []group
	var quote byte
	comment := false
	for i := 0; i < off && i < len(text); i++ {
		c := text[i]
		if comment {
			if c == '\n' {
				comment = false
			}
			continue
		}
		if quote != 0 {
			if c == '\\' {
				i++
			} else if c == quote {
				quote = 0
			}
			continue
		}
		if c == '/' && i+1 < len(text) && text[i+1] == '/' {
			comment = true
			i++
			continue
		}
		if c == '"' || c == '\'' {
			quote = c
			continue
		}
		switch c {
		case '(', '[', '{':
			g := group{opener: c}
			if c == '(' {
				j := i
				for j > 0 && strings.ContainsRune(" \t\r\n", rune(text[j-1])) {
					j--
				}
				begin := j
				for begin > 0 && isWord(rune(text[begin-1])) {
					begin--
				}
				g.name = text[begin:j]
			}
			stack = append(stack, g)
		case ')', ']', '}':
			if len(stack) > 0 {
				stack = stack[:len(stack)-1]
			}
		case ',':
			if len(stack) > 0 {
				stack[len(stack)-1].argument++
			}
		}
	}
	for i := len(stack) - 1; i >= 0; i-- {
		if stack[i].name != "" {
			return stack[i].name, stack[i].argument
		}
	}
	return "", 0
}

func (s *server) signatureHelp(q request) error {
	uri, p := docPos(q.Params)
	d, ok := s.get(uri)
	if !ok {
		return s.reply(q.ID, nil)
	}
	name, parameter := activeCall(d.Text, offsetAt(d.Text, p))
	if name == "" {
		return s.reply(q.ID, nil)
	}
	if sym, ok := stdSymbolByName(name); ok && (sym.Module == "" || moduleImported(d.Text, sym.Module)) {
		return s.reply(q.ID, map[string]any{"signatures": []map[string]any{{"label": sym.Signature, "documentation": sym.Doc}}, "activeSignature": 0, "activeParameter": parameter})
	}
	for _, dd := range s.visibleDocuments(d) {
		for _, sym := range scanSymbols(dd) {
			if sym.Name == name {
				label := declarationLine(dd.Text, sym.SelectionRange.Start.Line)
				if label == "" {
					label = sym.Detail + " " + sym.Name + "(...)"
				}
				return s.reply(q.ID, map[string]any{"signatures": []map[string]any{{"label": label}}, "activeSignature": 0, "activeParameter": parameter})
			}
		}
	}
	return s.reply(q.ID, nil)
}
