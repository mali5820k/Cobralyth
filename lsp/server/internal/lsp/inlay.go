// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package lsp

import (
	"encoding/json"
	"strings"
	"unicode"
)

type identifierSegmentationSettings struct {
	Enabled   *bool  `json:"enabled"`
	Separator string `json:"separator"`
}

func (s *server) applyIdentifierSegmentationSettings(enabled *bool, separator string) {
	if enabled != nil {
		s.identifierSegmentationEnabled = *enabled
	}
	if separator != "" {
		switch separator {
		case "-", "·", " ":
			s.identifierSegmentationSeparator = separator
		}
	}
	if s.identifierSegmentationSeparator == "" {
		s.identifierSegmentationSeparator = "-"
	}
}

func identifierBoundaries(name string) []int {
	if name == "" || strings.ContainsRune(name, '_') {
		return nil
	}
	rs := []rune(name)
	if len(rs) < 2 {
		return nil
	}

	byteOffsets := make([]int, len(rs)+1)
	off := 0
	for i, r := range rs {
		byteOffsets[i] = off
		off += len(string(r))
	}
	byteOffsets[len(rs)] = off

	var out []int
	for i := 1; i < len(rs); i++ {
		prev, cur := rs[i-1], rs[i]
		var next rune
		hasNext := i+1 < len(rs)
		if hasNext {
			next = rs[i+1]
		}

		lowerToUpper := (unicode.IsLower(prev) || unicode.IsDigit(prev)) && unicode.IsUpper(cur)
		acronymToWord := unicode.IsUpper(prev) && unicode.IsUpper(cur) && hasNext && unicode.IsLower(next)
		if lowerToUpper || acronymToWord {
			out = append(out, byteOffsets[i])
		}
	}
	return out
}

func identifierSpans(text string) [][2]int {
	spans := make([][2]int, 0)
	inString := false
	escaped := false
	lineComment := false
	blockComment := false

	for i := 0; i < len(text); {
		if lineComment {
			if text[i] == '\n' {
				lineComment = false
			}
			i++
			continue
		}
		if blockComment {
			if i+1 < len(text) && text[i] == '*' && text[i+1] == '/' {
				blockComment = false
				i += 2
				continue
			}
			i++
			continue
		}
		if inString {
			if escaped {
				escaped = false
				i++
				continue
			}
			if text[i] == '\\' {
				escaped = true
				i++
				continue
			}
			if text[i] == '"' {
				inString = false
			}
			i++
			continue
		}
		if i+1 < len(text) && text[i] == '/' && text[i+1] == '/' {
			lineComment = true
			i += 2
			continue
		}
		if i+1 < len(text) && text[i] == '/' && text[i+1] == '*' {
			blockComment = true
			i += 2
			continue
		}
		if text[i] == '"' {
			inString = true
			i++
			continue
		}

		r := rune(text[i])
		if (r == '_' || unicode.IsLetter(r)) && r < 128 {
			start := i
			i++
			for i < len(text) {
				rr := rune(text[i])
				if rr >= 128 || !(rr == '_' || unicode.IsLetter(rr) || unicode.IsDigit(rr)) {
					break
				}
				i++
			}
			spans = append(spans, [2]int{start, i})
			continue
		}
		i++
	}
	return spans
}

func (s *server) inlayHints(q request) error {
	var p struct {
		TextDocument struct {
			URI string `json:"uri"`
		} `json:"textDocument"`
		Range rng `json:"range"`
	}
	_ = json.Unmarshal(q.Params, &p)
	d, ok := s.get(p.TextDocument.URI)
	if !ok || !s.identifierSegmentationEnabled {
		return s.reply(q.ID, []any{})
	}

	start := offsetAt(d.Text, p.Range.Start)
	end := offsetAt(d.Text, p.Range.End)
	if end <= start || end > len(d.Text) {
		end = len(d.Text)
	}
	separator := s.identifierSegmentationSeparator
	if separator == "" {
		separator = "-"
	}

	hints := make([]map[string]any, 0)
	for _, span := range identifierSpans(d.Text) {
		if span[1] <= start || span[0] >= end {
			continue
		}
		name := d.Text[span[0]:span[1]]
		for _, rel := range identifierBoundaries(name) {
			pos := span[0] + rel
			if pos < start || pos > end {
				continue
			}
			hints = append(hints, map[string]any{
				"position": posAt(d.Text, pos),
				"label":    separator,
				"tooltip": map[string]any{
					"kind":  "markdown",
					"value": "Clyth identifier segmentation hint. The separator is visual only and is not part of the source identifier.",
				},
				"paddingLeft":  false,
				"paddingRight": false,
			})
		}
	}
	return s.reply(q.ID, hints)
}
