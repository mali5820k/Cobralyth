// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package lsp

import (
	"bufio"
	"encoding/json"
	"fmt"
	"io"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"sync"
	"unicode"
)

type request struct {
	JSONRPC string          `json:"jsonrpc"`
	ID      json.RawMessage `json:"id,omitempty"`
	Method  string          `json:"method"`
	Params  json.RawMessage `json:"params,omitempty"`
}
type response struct {
	JSONRPC string          `json:"jsonrpc"`
	ID      json.RawMessage `json:"id,omitempty"`
	Result  any             `json:"result"`
	Error   any             `json:"error,omitempty"`
}
type position struct {
	Line      int `json:"line"`
	Character int `json:"character"`
}
type rng struct {
	Start position `json:"start"`
	End   position `json:"end"`
}
type location struct {
	URI   string `json:"uri"`
	Range rng    `json:"range"`
}
type document struct {
	URI     string
	Text    string
	Version int
}
type symbol struct {
	Name           string
	Kind           int
	Detail         string
	Range          rng
	SelectionRange rng
	URI            string
}
type server struct {
	mu              sync.RWMutex
	docs            map[string]document
	out             io.Writer
	shutdown        bool
	moduleBuild     moduleBuildOptions
	compiler        string
	compilerModules []string

	identifierSegmentationEnabled   bool
	identifierSegmentationSeparator string
}

var declRE = regexp.MustCompile(`(?m)^[ \t]*(?:extern[ \t]+C[ \t]+)?(?:(intrinsic_struct|struct|protocol|enum|module|exception|clythroutine)[ \t]+([A-Za-z_]\w*)|(?:[A-Za-z_]\w*(?:<[A-Za-z_0-9,< >]+>)?(?:[ \t]*\[[ \t]*\])*(?:[ \t]*\*)?[ \t]+)+([A-Za-z_]\w*)(?:[ \t]*<[A-Za-z_\w, \t]+>)?[ \t]*\([^;{}\n]*\)[ \t]*(?:\{|$))`)
var localRE = regexp.MustCompile(`(?m)^\s*(?:const\s+)?[A-Za-z_]\w*(?:\s*<[^>]+>)?(?:[ \t]*\[[ \t]*\])*(?:\s*\*)?\s+([A-Za-z_]\w*)\s*(?:=|$)`)

var keywords = []string{"clythroutine", "run", "view", "auto", "break", "case", "cast", "const", "continue", "default", "else", "enum", "extern", "false", "for", "in", "if", "import", "module", "new", "private", "protocol", "public", "return", "exception", "try", "catch", "raise", "struct", "switch", "this", "true", "while", "C"}
var types = []string{"Routine", "bool", "char", "float32", "float64", "int8", "int16", "int32", "int64", "string", "uint8", "uint16", "uint32", "uint64", "void"}
var docs = map[string]string{
	"exception":    "Declares a nominal exception family. A catch on a parent category also accepts its descendants.",
	"try":          "Establishes an exceptional continuation. Exited scopes release their owners before the handler runs.",
	"catch":        "Handles the first matching category and binds the original identity and counted message.",
	"raise":        "Raises a declared exception leaf with a string message.",
	"clythroutine": "Declares a typed concurrent callable. The compiler checks argument lifetimes, result ownership and transitive worker effects.",
	"run":          "Starts a declared Clythroutine and returns a uniquely owned completion handle.",
	"Routine":      "A completion handle. join() yields the worker result once. Scope cleanup joins an unobserved worker.",
	"view":         "Borrows an existing allocation for its valid lifetime.",
	"in":           "Membership (value in collection) or foreach (for (value in collection)). Map/object iteration requires explicit keys(), values(), or entries().",
	"auto":         "Infers a variable type from its initializer.", "enum": "Declares a scoped nominal enumeration.", "struct": "Declares a Clyth value type.", "protocol": "Declares a compile-time conformance contract.", "new": "Constructs an owned managed value. Kite chooses its storage.",
	"cast": "Explicitly converts a value to the requested destination type.", "private": "Restricts a struct member to the declaring struct.", "public": "Explicitly exposes a struct member; public is the default.", "const": "Marks a value or referenced value as immutable.", "extern": "Declares a function implemented across an ABI boundary.", "import": "Imports a Clyth module.",
	"string": "Clyth string value type.", "int32": "Signed 32-bit integer.", "bool": "Boolean value (`true` or `false`).",
}

var semanticTokenTypes = []string{"namespace", "type", "typeParameter", "function", "variable", "string"}
var semanticTokenModifiers = []string{"declaration", "readonly"}

var moduleImportRE = regexp.MustCompile(`(?m)^\s*import\s+([A-Za-z_][A-Za-z0-9_-]*(?:/[A-Za-z0-9_.-]+)*)`)
var fileImportRE = regexp.MustCompile(`(?m)^\s*import\s+"([^"\n]+)"`)
var externHeaderRE = regexp.MustCompile(`(?m)\bextern\s+C\s+from\s+("[^"\n]+")`)
var callableTypeRE = regexp.MustCompile(`([A-Za-z_]\w*(?:[ \t]*<[^>\n]+>)?)[ \t]*\(([^()\n]*)\)([ \t]*\[\])?[ \t]+([A-Za-z_]\w*)`)
var explicitLambdaRE = regexp.MustCompile(`([A-Za-z_]\w*(?:[ \t]*<[^>\n]+>)?(?:[ \t]*\*)?)[ \t]*\(([^()\n]*)\)[ \t]*=>`)
var contextualLambdaRE = regexp.MustCompile(`\(([^()\n]*)\)[ \t]*=>`)

func Serve(in io.Reader, out io.Writer) error {
	s := &server{docs: map[string]document{}, out: out, identifierSegmentationEnabled: true, identifierSegmentationSeparator: "-"}
	r := bufio.NewReader(in)
	for {
		body, err := readMessage(r)
		if err == io.EOF {
			return nil
		}
		if err != nil {
			return err
		}
		var req request
		if err = json.Unmarshal(body, &req); err != nil {
			return err
		}
		if err = s.handle(req); err != nil {
			return err
		}
		if s.shutdown && req.Method == "exit" {
			return nil
		}
	}
}
func readMessage(r *bufio.Reader) ([]byte, error) {
	n := -1
	for {
		line, err := r.ReadString('\n')
		if err != nil {
			return nil, err
		}
		line = strings.TrimRight(line, "\r\n")
		if line == "" {
			break
		}
		if strings.HasPrefix(strings.ToLower(line), "content-length:") {
			v := strings.TrimSpace(strings.SplitN(line, ":", 2)[1])
			n, _ = strconv.Atoi(v)
		}
	}
	if n < 0 {
		return nil, fmt.Errorf("missing Content-Length")
	}
	b := make([]byte, n)
	_, err := io.ReadFull(r, b)
	return b, err
}
func (s *server) send(v any) error {
	b, err := json.Marshal(v)
	if err != nil {
		return err
	}
	_, err = fmt.Fprintf(s.out, "Content-Length: %d\r\n\r\n%s", len(b), b)
	return err
}
func (s *server) reply(id json.RawMessage, result any) error {
	return s.send(response{JSONRPC: "2.0", ID: id, Result: result})
}
func (s *server) notify(method string, params any) error {
	return s.send(map[string]any{"jsonrpc": "2.0", "method": method, "params": params})
}

func (s *server) handle(q request) error {
	switch q.Method {
	case "initialize":
		var p struct {
			RootURI          string `json:"rootUri"`
			WorkspaceFolders []struct {
				URI string `json:"uri"`
			} `json:"workspaceFolders"`
			InitializationOptions struct {
				CompilerModules        []string           `json:"compilerModules"`
				Build                  moduleBuildOptions `json:"build"`
				IdentifierSegmentation struct {
					Enabled   *bool  `json:"enabled"`
					Separator string `json:"separator"`
				} `json:"identifierSegmentation"`
			} `json:"initializationOptions"`
		}
		_ = json.Unmarshal(q.Params, &p)
		s.moduleBuild = p.InitializationOptions.Build
		s.configureCompiler(p.InitializationOptions.CompilerModules)
		s.applyIdentifierSegmentationSettings(p.InitializationOptions.IdentifierSegmentation.Enabled, p.InitializationOptions.IdentifierSegmentation.Separator)
		if p.RootURI != "" {
			s.indexWorkspace(fileURIToPath(p.RootURI))
		}
		for _, folder := range p.WorkspaceFolders {
			s.indexWorkspace(fileURIToPath(folder.URI))
		}
		return s.reply(q.ID, map[string]any{"capabilities": map[string]any{"textDocumentSync": 1, "hoverProvider": true, "definitionProvider": true, "codeActionProvider": true, "referencesProvider": true, "documentSymbolProvider": true, "workspaceSymbolProvider": true, "signatureHelpProvider": map[string]any{"triggerCharacters": []string{"(", ","}}, "completionProvider": map[string]any{"triggerCharacters": []string{".", ":", "-"}}, "renameProvider": true, "inlayHintProvider": true, "semanticTokensProvider": map[string]any{"legend": map[string]any{"tokenTypes": semanticTokenTypes, "tokenModifiers": semanticTokenModifiers}, "full": true}}, "serverInfo": map[string]any{"name": "clyth-lsp", "version": "1.1.0"}})
	case "initialized":
		return nil
	case "workspace/didChangeConfiguration":
		var p struct {
			Settings struct {
				IdentifierSegmentation struct {
					Enabled   *bool  `json:"enabled"`
					Separator string `json:"separator"`
				} `json:"identifierSegmentation"`
			} `json:"settings"`
		}
		_ = json.Unmarshal(q.Params, &p)
		s.applyIdentifierSegmentationSettings(p.Settings.IdentifierSegmentation.Enabled, p.Settings.IdentifierSegmentation.Separator)
		return nil
	case "shutdown":
		s.shutdown = true
		return s.reply(q.ID, nil)
	case "exit":
		return nil
	case "textDocument/didOpen":
		var p struct {
			TextDocument struct {
				URI     string `json:"uri"`
				Text    string `json:"text"`
				Version int    `json:"version"`
			} `json:"textDocument"`
		}
		json.Unmarshal(q.Params, &p)
		s.put(document{p.TextDocument.URI, p.TextDocument.Text, p.TextDocument.Version})
		return s.publishDiagnostics(p.TextDocument.URI)
	case "textDocument/didChange":
		var p struct {
			TextDocument struct {
				URI     string `json:"uri"`
				Version int    `json:"version"`
			} `json:"textDocument"`
			ContentChanges []struct {
				Text string `json:"text"`
			} `json:"contentChanges"`
		}
		json.Unmarshal(q.Params, &p)
		if len(p.ContentChanges) > 0 {
			s.put(document{p.TextDocument.URI, p.ContentChanges[len(p.ContentChanges)-1].Text, p.TextDocument.Version})
			return s.publishDiagnostics(p.TextDocument.URI)
		}
		return nil
	case "textDocument/didClose":
		var p struct {
			TextDocument struct {
				URI string `json:"uri"`
			} `json:"textDocument"`
		}
		json.Unmarshal(q.Params, &p)
		s.mu.Lock()
		delete(s.docs, p.TextDocument.URI)
		s.mu.Unlock()
		s.restoreWorkspaceDocument(p.TextDocument.URI)
		if err := s.notify("textDocument/publishDiagnostics", map[string]any{"uri": p.TextDocument.URI, "diagnostics": []map[string]any{}}); err != nil {
			return err
		}
		if s.compiler != "" {
			_, members := projectMembers(fileURIToPath(p.TextDocument.URI))
			for _, path := range members {
				peer, open := s.get(pathToFileURI(path))
				if open && peer.Version != 0 {
					return s.publishDiagnostics(peer.URI)
				}
			}
		}
		return nil
	case "textDocument/codeAction":
		return s.compilerCodeActions(q)
	case "textDocument/documentSymbol":
		return s.documentSymbols(q)
	case "textDocument/hover":
		return s.hover(q)
	case "textDocument/definition":
		return s.definition(q)
	case "textDocument/references":
		return s.references(q)
	case "textDocument/completion":
		return s.completion(q)
	case "textDocument/rename":
		return s.rename(q)
	case "textDocument/semanticTokens/full":
		return s.semanticTokens(q)
	case "textDocument/signatureHelp":
		return s.signatureHelp(q)
	case "textDocument/inlayHint":
		return s.inlayHints(q)
	case "workspace/symbol":
		return s.workspaceSymbols(q)
	default:
		if len(q.ID) > 0 {
			return s.reply(q.ID, nil)
		}
		return nil
	}
}
func (s *server) put(d document) { s.mu.Lock(); s.docs[d.URI] = d; s.mu.Unlock() }
func (s *server) get(uri string) (document, bool) {
	s.mu.RLock()
	de, ok := s.docs[uri]
	s.mu.RUnlock()
	return de, ok
}
func utf16Width(text string) int {
	size := 0
	for _, r := range text {
		size++
		if r > 0xffff {
			size++
		}
	}
	return size
}
func posAt(text string, off int) position {
	if off < 0 {
		off = 0
	}
	if off > len(text) {
		off = len(text)
	}
	prefix := text[:off]
	return position{strings.Count(prefix, "\n"), utf16Width(prefix[strings.LastIndexByte(prefix, '\n')+1:])}
}
func offsetAt(text string, p position) int {
	if p.Line < 0 {
		return 0
	}
	start := 0
	for i := 0; i < p.Line; i++ {
		stride := strings.IndexByte(text[start:], '\n')
		if stride < 0 {
			return len(text)
		}
		start += stride + 1
	}
	line, _, _ := strings.Cut(text[start:], "\n")
	index, _ := utf16Offset(line, p.Character)
	return start + index
}
func wordAt(text string, p position) (string, rng) {
	off := offsetAt(text, p)
	if off > len(text) {
		off = len(text)
	}
	a, b := off, off
	for a > 0 && isWord(rune(text[a-1])) {
		a--
	}
	for b < len(text) && isWord(rune(text[b])) {
		b++
	}
	return text[a:b], rng{posAt(text, a), posAt(text, b)}
}
func isWord(r rune) bool { return r == '_' || unicode.IsLetter(r) || unicode.IsDigit(r) }
func scanSymbols(d document) []symbol {
	out := []symbol{}
	for _, m := range declRE.FindAllStringSubmatchIndex(d.Text, -1) {
		name := ""
		start := -1
		kind := 12
		detail := "function"
		if m[2] >= 0 {
			kw := d.Text[m[2]:m[3]]
			name = d.Text[m[4]:m[5]]
			start = m[4]
			if kw == "clythroutine" {
				detail = "clythroutine"
			} else if kw == "struct" || kw == "intrinsic_struct" {
				kind = 23
				detail = kw
			} else if kw == "module" {
				kind = 2
				detail = "module"
			} else {
				kind = 11
				detail = "protocol"
			}
		} else if m[6] >= 0 {
			name = d.Text[m[6]:m[7]]
			start = m[6]
			prefix := strings.Fields(d.Text[m[0]:start])
			if len(prefix) != 0 && (prefix[0] == "return" || prefix[0] == "raise") {
				continue
			}
		}
		if start >= 0 {
			r := rng{posAt(d.Text, start), posAt(d.Text, start+len(name))}
			out = append(out, symbol{name, kind, detail, r, r, d.URI})
		}
	}
	for _, m := range localRE.FindAllStringSubmatchIndex(d.Text, -1) {
		if m[2] >= 0 {
			name := d.Text[m[2]:m[3]]
			r := rng{posAt(d.Text, m[2]), posAt(d.Text, m[3])}
			out = append(out, symbol{name, 13, "variable", r, r, d.URI})
		}
	}
	return out
}
func (s *server) documentSymbols(q request) error {
	var p struct {
		TextDocument struct {
			URI string `json:"uri"`
		} `json:"textDocument"`
	}
	json.Unmarshal(q.Params, &p)
	d, ok := s.get(p.TextDocument.URI)
	if !ok {
		return s.reply(q.ID, []any{})
	}
	sy := scanSymbols(d)
	res := make([]map[string]any, 0, len(sy))
	for _, x := range sy {
		res = append(res, map[string]any{"name": x.Name, "detail": x.Detail, "kind": x.Kind, "range": x.Range, "selectionRange": x.SelectionRange})
	}
	return s.reply(q.ID, res)
}
func declarationLine(text string, line int) string {
	lines := strings.Split(text, "\n")
	if line < 0 || line >= len(lines) {
		return ""
	}
	return strings.TrimSpace(lines[line])
}

func (s *server) hover(q request) error {
	uri, p := docPos(q.Params)
	d, ok := s.get(uri)
	if !ok {
		return s.reply(q.ID, nil)
	}
	w, r := wordAt(d.Text, p)
	if w == "" {
		return s.reply(q.ID, nil)
	}
	if w == "view" || w == "deepCopy" {
		return s.reply(q.ID, map[string]any{"contents": modeHint(d), "range": r})
	}
	if txt, ok := docs[w]; ok {
		return s.reply(q.ID, map[string]any{"contents": map[string]any{"kind": "markdown", "value": "**`" + w + "`** — " + txt}, "range": r})
	}
	visible, qualified := s.symbolDocuments(d, r)
	if sym, ok := stdSymbolByName(w); !qualified && ok && (sym.Module == "" || moduleImported(d.Text, sym.Module)) {
		value := "**`" + sym.Signature + "`**\n\n" + sym.Doc + "\n\nModule: `" + sym.Module + "`"
		return s.reply(q.ID, map[string]any{"contents": map[string]any{"kind": "markdown", "value": value}, "range": r})
	}
	for _, dd := range visible {
		for _, x := range scanSymbols(dd) {
			if x.Name == w {
				value := "**" + x.Detail + "** `" + w + "`"
				if decl := declarationLine(dd.Text, x.SelectionRange.Start.Line); decl != "" {
					value += "\n\n```clyth\n" + decl + "\n```"
				}
				if dd.URI != d.URI {
					value += "\n\nDefined in imported source."
				}
				return s.reply(q.ID, map[string]any{"contents": map[string]any{"kind": "markdown", "value": value}, "range": r})
			}
		}
	}
	return s.reply(q.ID, nil)
}
func docPos(raw json.RawMessage) (string, position) {
	var p struct {
		TextDocument struct {
			URI string `json:"uri"`
		} `json:"textDocument"`
		Position position `json:"position"`
	}
	json.Unmarshal(raw, &p)
	return p.TextDocument.URI, p.Position
}
func (s *server) definition(q request) error {
	uri, p := docPos(q.Params)
	d, ok := s.get(uri)
	if !ok {
		return s.reply(q.ID, nil)
	}
	w, selection := wordAt(d.Text, p)
	// Search the current file and its explicit imports first. This avoids a
	// workspace-wide same-name declaration winning by map iteration order.
	visible, _ := s.symbolDocuments(d, selection)
	for _, dd := range visible {
		for _, x := range scanSymbols(dd) {
			if x.Name == w {
				return s.reply(q.ID, location{x.URI, x.SelectionRange})
			}
		}
	}
	return s.reply(q.ID, nil)
}
func occurrences(d document, w string) []location {
	if w == "" {
		return nil
	}
	re := regexp.MustCompile(`\b` + regexp.QuoteMeta(w) + `\b`)
	ms := re.FindAllStringIndex(d.Text, -1)
	out := make([]location, 0, len(ms))
	for _, m := range ms {
		out = append(out, location{d.URI, rng{posAt(d.Text, m[0]), posAt(d.Text, m[1])}})
	}
	return out
}
func (s *server) references(q request) error {
	uri, p := docPos(q.Params)
	d, ok := s.get(uri)
	if !ok {
		return s.reply(q.ID, []any{})
	}
	w, selection := wordAt(d.Text, p)
	if w == "" {
		return s.reply(q.ID, []location{})
	}
	visible, _ := s.symbolDocuments(d, selection)
	defDoc, defSym, found := definitionSymbol(d, w, visible)
	var candidates []document
	if found && defSym.Detail == "variable" {
		// Local declarations are file-scoped in this lightweight model.  Do not
		// turn an ordinary local rename into a workspace-wide textual edit.
		candidates = []document{defDoc}
	} else if found {
		candidates = s.documentsSeeing(defDoc)
	} else {
		// Unknown/external names may only be referenced through the current
		// document's explicit dependency graph.
		candidates = visible
	}
	var out []location
	seen := map[string]bool{}
	for _, dd := range candidates {
		if seen[dd.URI] {
			continue
		}
		seen[dd.URI] = true
		out = append(out, occurrences(dd, w)...)
	}
	return s.reply(q.ID, out)
}

var importPrefix = regexp.MustCompile("^[ \t]*import[ \t]+([A-Za-z_0-9-]*)$")
var receiverSuffix = regexp.MustCompile(`([A-Za-z_]\w*)((?:\s*\[[^\[\];\n]*\])*)\.\w*$`)
var ignoredCode = regexp.MustCompile("(?s)/\\*.*?\\*/|//[^\\n]*|\"(?:\\\\.|[^\"\\\\])*\"|'(?:\\\\.|[^'\\\\])*'")
var publicDecl = regexp.MustCompile(`^(?:public\s+)?([A-Za-z_]\w*)(?:\s*<[^;{}()]+?>)?(?:\s*\[\])*\s+([A-Za-z_]\w*)\s*(?:<[^;{}()]+?>)?\s*([(:{=;])`)
var guardedMethods = regexp.MustCompile(`^intrinsic_for_(plain|owned|integer)\s*\(\w+\)\s*\{$`)

// Preserve byte offsets used for cursor positions.
func maskCompletionText(source string) string {
	return ignoredCode.ReplaceAllStringFunc(source, func(t string) string {
		b := []byte(t)
		for i := range b {
			if b[i] != '\n' {
				b[i] = ' '
			}
		}
		return string(b)
	})
}

// Read declaration boundaries, including several declarations on one line.
// Only approved prelude sources use conditional member groups.
func indexMembers(source, receiver string, prelude bool, add func(string, int, string)) {
	clean := maskCompletionText(source)
	owner := ""
	level, guards, start := 0, 0, 0
	for i, c := range clean {
		if c != '{' && c != '}' && c != ';' {
			continue
		}
		head := strings.TrimSpace(clean[start : i+1])
		start = i + 1
		if c == '}' {
			if level == guards+1 && guards > 0 {
				guards--
			}
			if level > 0 {
				level--
			}
			if level == 0 {
				owner = ""
				guards = 0
			}
			continue
		}
		outer := level
		if c == '{' {
			level++
		}
		if outer == 0 {
			// Module and import directives have no trailing semicolon.
			for strings.HasPrefix(head, "import ") || strings.HasPrefix(head, "module-semantics:") || strings.HasPrefix(head, "module ") {
				_, tail, ok := strings.Cut(head, "\n")
				if !ok {
					break
				}
				head = strings.TrimSpace(tail)
			}
		} else if outer != guards+1 || owner == "" {
			continue
		}
		if prelude && outer > 0 && guardedMethods.MatchString(head) {
			guards++
			continue
		}
		m := publicDecl.FindStringSubmatch(head)
		if m == nil {
			continue
		}
		typ, name, punct := m[1], m[2], m[3]
		if typ == "private" || strings.HasPrefix(name, "intrinsic_") {
			continue
		}
		if outer == 0 && (typ == "struct" || typ == "enum" || typ == "protocol" || typ == "exception") {
			owner = name
			if receiver == "" {
				add(name, 7, typ+" "+name)
			}
			continue
		}
		if (receiver == "" && outer != 0) || (receiver != "" && (outer == 0 || owner != receiver)) {
			continue
		}
		k := 6
		if punct == "(" {
			k = 3
			if receiver != "" {
				k = 2
			}
		}
		add(name, k, strings.Join(strings.Fields(strings.TrimRight(head, "{;")), " "))
	}
}

func publicMembers(source, receiver string, add func(string, int, string)) {
	indexMembers(source, receiver, false, add)
}

// Ignore declarations in completed blocks. Keep parameters of the current
// function but never borrow a similarly named local from an imported body.
func completionType(before, name string, indices int) string {
	clean := []byte(maskCompletionText(before))
	depth := 0
	for i := len(clean) - 1; i >= 0; i-- {
		c := clean[i]
		if c == '}' {
			depth++
		}
		if depth > 0 {
			clean[i] = ' '
			if c == '{' {
				depth--
				if depth == 0 {
					for i > 0 && !strings.ContainsRune(";{}", rune(clean[i-1])) {
						i--
						clean[i] = ' '
					}
				}
			}
		}
	}
	decl := regexp.MustCompile(`\b([a-zA-Z_]\w*(?:\s*<[^;{}()=]+?>)?(?:\s*\[\])*)\s+` + regexp.QuoteMeta(name) + `\s*[,;=)]`)
	all := decl.FindAllStringSubmatch(string(clean), -1)
	if len(all) == 0 {
		return ""
	}
	t := strings.ReplaceAll(all[len(all)-1][1], " ", "")
	for {
		if strings.HasPrefix(t, "view<") && strings.HasSuffix(t, ">") {
			t = t[5 : len(t)-1]
			continue
		}
		if indices == 0 {
			break
		}
		if strings.HasSuffix(t, "[]") {
			t = t[:len(t)-2]
		} else if (strings.HasPrefix(t, "Vector<") || strings.HasPrefix(t, "array<")) && strings.HasSuffix(t, ">") {
			t = t[strings.IndexByte(t, '<')+1 : len(t)-1]
		} else {
			return ""
		}
		indices--
	}
	t, _, _ = strings.Cut(t, "<")
	return t
}

func (s *server) completion(q request) error {
	uri, pos := docPos(q.Params)
	d, _ := s.get(uri)
	before := d.Text[:offsetAt(d.Text, pos)]
	prefix := importPrefix.FindStringSubmatch(before[strings.LastIndexByte(before, '\n')+1:])
	seen := map[string]bool{}
	items := []map[string]any{}
	add := func(v string, k int, detail string) {
		if seen[v] {
			return
		}
		item := map[string]any{"label": v, "kind": k, "detail": detail}
		if prefix != nil {
			if !strings.HasPrefix(v, prefix[1]) {
				return
			}
			item["textEdit"] = map[string]any{"range": rng{posAt(d.Text, len(before)-len(prefix[1])), pos}, "newText": v}
		}
		seen[v] = true
		items = append(items, item)
	}
	if prefix != nil {
		for _, name := range standardModules {
			add(name, 9, "Standard library")
		}
		for name, m := range s.catalog(fileURIToPath(uri)) {
			add(name, 9, m.detail)
		}
		for _, name := range s.workspaceModules() {
			add(name, 9, "Workspace module")
		}
	} else {
		visible := s.visibleDocuments(d)
		receiver := ""
		member := receiverSuffix.FindStringSubmatch(before)
		if member != nil {
			receiver = completionType(before, member[1], strings.Count(member[2], "["))
			if receiver == "" {
				for _, doc := range visible {
					publicMembers(doc.Text, "", func(n string, k int, detail string) {
						if n == member[1] && k == 6 {
							receiver = strings.Fields(detail)[0]
						}
					})
					if receiver != "" {
						break
					}
				}
			}
			if receiver == "" {
				return s.reply(q.ID, map[string]any{"isIncomplete": false, "items": items})
			}
		}
		if receiver == "" {
			add("view", 14, modeHint(d))
			for _, k := range keywords {
				add(k, 14, "Clyth keyword")
			}
			for _, t := range types {
				add(t, 7, "Clyth type")
			}
			for _, x := range scanSymbols(d) {
				add(x.Name, x.Kind, x.Detail)
			}
		} else if receiver == "Vector" || receiver == "List" || receiver == "Map" || receiver == "Set" {
			add("deepCopy", 2, "Take an independent snapshot")
		}
		for _, doc := range visible {
			if doc.URI != uri || receiver != "" {
				publicMembers(doc.Text, receiver, add)
			}
		}
		if receiver != "" {
			s.preludeMembers(receiver, add)
		}
		for _, sym := range standardCompletionSymbols(d.Text) {
			if receiver == sym.Receiver {
				add(sym.Name, sym.Kind, sym.Signature)
			}
		}
	}
	sort.Slice(items, func(i, j int) bool { return items[i]["label"].(string) < items[j]["label"].(string) })
	return s.reply(q.ID, map[string]any{"isIncomplete": false, "items": items})
}

func (s *server) rename(q request) error {
	var p struct {
		TextDocument struct {
			URI string `json:"uri"`
		} `json:"textDocument"`
		Position position `json:"position"`
		NewName  string   `json:"newName"`
	}
	json.Unmarshal(q.Params, &p)
	d, ok := s.get(p.TextDocument.URI)
	if !ok {
		return s.reply(q.ID, nil)
	}
	w, selection := wordAt(d.Text, p.Position)
	if w == "" || p.NewName == "" || !regexp.MustCompile(`^[A-Za-z_]\w*$`).MatchString(p.NewName) {
		return s.reply(q.ID, nil)
	}
	visible, _ := s.symbolDocuments(d, selection)
	defDoc, defSym, found := definitionSymbol(d, w, visible)
	if !found {
		// Do not rename standard-library/foreign/unknown symbols textually.
		return s.reply(q.ID, nil)
	}
	if s.managedDocument(fileURIToPath(d.URI), defDoc.URI) {
		return s.reply(q.ID, nil)
	}
	var candidates []document
	if defSym.Detail == "variable" {
		candidates = []document{defDoc}
	} else {
		candidates = s.documentsSeeing(defDoc)
	}
	changes := map[string][]map[string]any{}
	seen := map[string]bool{}
	for _, dd := range candidates {
		if seen[dd.URI] {
			continue
		}
		seen[dd.URI] = true
		for _, loc := range occurrences(dd, w) {
			changes[dd.URI] = append(changes[dd.URI], map[string]any{"range": loc.Range, "newText": p.NewName})
		}
	}
	return s.reply(q.ID, map[string]any{"changes": changes})
}

type semanticTok struct {
	line, start, length, typ, mods int
}

func semanticTypeIndex(name string) int {
	for i, v := range semanticTokenTypes {
		if v == name {
			return i
		}
	}
	return 0
}
func semanticMods(names ...string) int {
	bits := 0
	for _, name := range names {
		for i, v := range semanticTokenModifiers {
			if v == name {
				bits |= 1 << i
			}
		}
	}
	return bits
}
func semanticAdd(out *[]semanticTok, text string, start, end int, typ string, mods int) {
	if start < 0 || end <= start || end > len(text) {
		return
	}
	p := posAt(text, start)
	// LSP semantic tokens cannot span lines. All tokens emitted here are identifiers/paths on one line.
	if strings.Contains(text[start:end], "\n") {
		return
	}
	*out = append(*out, semanticTok{p.Line, p.Character, utf16Width(text[start:end]), semanticTypeIndex(typ), mods})
}
func typeTokenKind(name string) string {
	name = strings.TrimSpace(name)
	if len(name) == 1 && name[0] >= 'A' && name[0] <= 'Z' {
		return "typeParameter"
	}
	return "type"
}
func addTypeIdentifiers(out *[]semanticTok, text string, base int, fragment string) {
	re := regexp.MustCompile(`[A-Za-z_]\w*`)
	for _, m := range re.FindAllStringIndex(fragment, -1) {
		name := fragment[m[0]:m[1]]
		if name == "const" {
			continue
		}
		semanticAdd(out, text, base+m[0], base+m[1], typeTokenKind(name), 0)
	}
}
func scanSemanticTokens(text string) []semanticTok {
	out := []semanticTok{}
	// Imports deliberately distinguish package identity from source-file paths.
	for _, m := range moduleImportRE.FindAllStringSubmatchIndex(text, -1) {
		if m[2] >= 0 {
			semanticAdd(&out, text, m[2], m[3], "namespace", 0)
		}
	}
	for _, m := range fileImportRE.FindAllStringSubmatchIndex(text, -1) {
		if m[2] >= 0 {
			semanticAdd(&out, text, m[2]-1, m[3]+1, "string", 0)
		}
	}
	// V1.0.1-planned header-aware C interop. Highlighting is forward-compatible tooling only.
	for _, m := range externHeaderRE.FindAllStringSubmatchIndex(text, -1) {
		if m[2] >= 0 {
			semanticAdd(&out, text, m[2], m[3], "string", 0)
		}
	}
	// Fully typed lambdas use ReturnType(TypedParameters...) => { ... }.
	// Highlight the signature as type information and the named parameters as declarations.
	for _, match := range explicitLambdaRE.FindAllStringSubmatchIndex(text, -1) {
		if match[2] < 0 || match[4] < 0 {
			continue
		}
		addTypeIdentifiers(&out, text, match[2], text[match[2]:match[3]])
		parameter_fragment := text[match[4]:match[5]]
		parameter_base := match[4]
		parameter_re := regexp.MustCompile(`(?:const\s+)?([A-Za-z_]\w*(?:\s*<[^>]+>)?(?:\s*\*)?)\s+([A-Za-z_]\w*)`)
		for _, parameter_match := range parameter_re.FindAllStringSubmatchIndex(parameter_fragment, -1) {
			addTypeIdentifiers(&out, text, parameter_base+parameter_match[2], parameter_fragment[parameter_match[2]:parameter_match[3]])
			semanticAdd(&out, text, parameter_base+parameter_match[4], parameter_base+parameter_match[5], "variable", semanticMods("declaration"))
		}
	}
	// Contextual lambdas may contain either typed parameters or bare names whose types
	// come from the receiving callable signature. Highlight the final identifier in
	// each parameter slot as a parameter declaration.
	for _, match := range contextualLambdaRE.FindAllStringSubmatchIndex(text, -1) {
		if match[2] < 0 {
			continue
		}
		fragment := text[match[2]:match[3]]
		fragment_base := match[2]
		segment_start := 0
		for _, segment := range strings.Split(fragment, ",") {
			trimmed := strings.TrimSpace(segment)
			if trimmed == "" {
				segment_start += len(segment) + 1
				continue
			}
			identifiers := regexp.MustCompile(`[A-Za-z_]\w*`).FindAllStringIndex(segment, -1)
			if len(identifiers) > 0 {
				last := identifiers[len(identifiers)-1]
				semanticAdd(&out, text, fragment_base+segment_start+last[0], fragment_base+segment_start+last[1], "variable", semanticMods("declaration"))
			}
			segment_start += len(segment) + 1
		}
	}
	// Callable types use ReturnType(ParameterTypes...) name.  The following identifier
	// makes this a declaration/type context rather than an invocation expression.
	for _, m := range callableTypeRE.FindAllStringSubmatchIndex(text, -1) {
		if m[2] < 0 || m[4] < 0 || m[8] < 0 {
			continue
		}
		addTypeIdentifiers(&out, text, m[2], text[m[2]:m[3]])
		params := text[m[4]:m[5]]
		addTypeIdentifiers(&out, text, m[4], params)
		semanticAdd(&out, text, m[8], m[9], "variable", semanticMods("declaration"))
	}
	// Ordinary function declarations/calls are left as function tokens. Type tokens above
	// take precedence when editors merge semantic and lexical highlighting.
	funcRE := regexp.MustCompile(`\b([A-Za-z_]\w*)\s*\(`)
	for _, m := range funcRE.FindAllStringSubmatchIndex(text, -1) {
		name := text[m[2]:m[3]]
		isType := false
		for _, t := range types {
			if name == t {
				isType = true
				break
			}
		}
		if isType {
			continue
		}
		kind := "function"
		if len(name) > 0 && name[0] >= 'A' && name[0] <= 'Z' {
			kind = "type"
		}
		semanticAdd(&out, text, m[2], m[3], kind, 0)
	}
	// Sort and de-duplicate overlapping starts, preferring the earlier-added structural token.
	sort.SliceStable(out, func(i, j int) bool {
		if out[i].line != out[j].line {
			return out[i].line < out[j].line
		}
		return out[i].start < out[j].start
	})
	filtered := out[:0]
	lastLine, lastEnd := -1, -1
	for _, t := range out {
		if t.line == lastLine && t.start < lastEnd {
			continue
		}
		filtered = append(filtered, t)
		lastLine, lastEnd = t.line, t.start+t.length
	}
	return filtered
}
func encodeSemanticTokens(tokens []semanticTok) []int {
	data := make([]int, 0, len(tokens)*5)
	prevLine, prevStart := 0, 0
	for i, t := range tokens {
		dl := t.line - prevLine
		ds := t.start
		if i > 0 && dl == 0 {
			ds = t.start - prevStart
		}
		data = append(data, dl, ds, t.length, t.typ, t.mods)
		prevLine, prevStart = t.line, t.start
	}
	return data
}
func (s *server) semanticTokens(q request) error {
	var p struct {
		TextDocument struct {
			URI string `json:"uri"`
		} `json:"textDocument"`
	}
	json.Unmarshal(q.Params, &p)
	d, ok := s.get(p.TextDocument.URI)
	if !ok {
		return s.reply(q.ID, map[string]any{"data": []int{}})
	}
	return s.reply(q.ID, map[string]any{"data": encodeSemanticTokens(scanSemanticTokens(d.Text))})
}

func (s *server) publishDiagnostics(uri string) error {
	d, ok := s.get(uri)
	if !ok {
		return nil
	}
	path := strings.ToLower(fileURIToPath(uri))
	diags := []map[string]any{}
	if strings.HasSuffix(path, "project.json") || strings.HasSuffix(path, "package.json") {
		diags = append(diags, manifestDiagnostics(uri, d.Text)...)
	} else {
		checked := false
		if s.compiler != "" {
			entries, err := s.checkBuffer(d)
			if err != nil {
				if err := s.notify("window/logMessage", map[string]any{"type": 2, "message": err.Error()}); err != nil {
					return err
				}
			} else {
				checked = true
				byURI := make(map[string][]map[string]any)
				for _, item := range entries {
					if target, ok := item["uri"].(string); ok {
						byURI[target] = append(byURI[target], item)
					}
				}
				_, members := projectMembers(fileURIToPath(uri))
				for _, path := range members {
					peer, ok := s.get(pathToFileURI(path))
					if !ok || peer.Version == 0 || peer.URI == uri {
						continue
					}
					ds := byURI[peer.URI]
					if ds == nil {
						ds = []map[string]any{}
					}
					if err := s.notify("textDocument/publishDiagnostics", map[string]any{"uri": peer.URI, "version": peer.Version, "diagnostics": ds}); err != nil {
						return err
					}
				}
				diags = append(diags, byURI[uri]...)
			}
		}
		if !checked {
			diags = append(diags, diagnose(d.Text)...)
			diags = append(diags, s.importDiagnostics(d)...)
		}
	}
	return s.notify("textDocument/publishDiagnostics", map[string]any{"uri": uri, "version": d.Version, "diagnostics": diags})
}
func diagnose(text string) []map[string]any {
	type st struct {
		r   byte
		off int
	}
	stack := []st{}
	pairs := map[byte]byte{')': '(', ']': '[', '}': '{'}
	open := map[byte]bool{'(': true, '[': true, '{': true}
	out := []map[string]any{}
	inStr := false
	esc := false
	lineComment := false
	blockComment := false
	blockStart := 0
	for i := 0; i < len(text); i++ {
		c := text[i]
		if lineComment {
			if c == '\n' {
				lineComment = false
			}
			continue
		}
		if blockComment {
			if i+1 < len(text) && c == '*' && text[i+1] == '/' {
				blockComment = false
				i++
			}
			continue
		}
		if inStr {
			if esc {
				esc = false
				continue
			}
			if c == '\\' {
				esc = true
				continue
			}
			if c == '"' {
				inStr = false
			}
			continue
		}
		if i+1 < len(text) && c == '/' && text[i+1] == '/' {
			lineComment = true
			i++
			continue
		}
		if i+1 < len(text) && c == '/' && text[i+1] == '*' {
			blockComment = true
			blockStart = i
			i++
			continue
		}
		if c == '"' {
			inStr = true
			continue
		}
		if open[c] {
			stack = append(stack, st{c, i})
			continue
		}
		if want, ok := pairs[c]; ok {
			if len(stack) == 0 || stack[len(stack)-1].r != want {
				out = append(out, diag(text, i, i+1, 1, "unmatched closing delimiter"))
			} else {
				stack = stack[:len(stack)-1]
			}
		}
	}
	for _, x := range stack {
		out = append(out, diag(text, x.off, x.off+1, 1, "unclosed delimiter"))
	}
	if inStr {
		off := len(text) - 1
		if off < 0 {
			off = 0
		}
		out = append(out, diag(text, off, len(text), 1, "unterminated string literal"))
	}
	if blockComment {
		out = append(out, diag(text, blockStart, blockStart+2, 1, "unterminated block comment"))
	}

	return out
}
func diag(text string, a, b, sev int, msg string) map[string]any {
	return map[string]any{"range": rng{posAt(text, a), posAt(text, b)}, "severity": sev, "source": "clyth-lsp", "message": msg}
}
