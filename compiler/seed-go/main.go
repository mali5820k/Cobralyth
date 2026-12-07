// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// The seed reads a source module from stdin and emits LLVM on stdout.
// It imports only the Go standard library and invokes no external compiler.
package main

import (
	"crypto/sha256"
	"fmt"
	"io"
	"os"
	"strconv"
	"strings"
)

type token struct {
	s   string
	pos int
}

func letter(c byte) bool { return c == '_' || c >= 'A' && c <= 'Z' || c >= 'a' && c <= 'z' }
func digit(c byte) bool  { return c >= '0' && c <= '9' }
func lex(src string) []token {
	var ts []token
	for i := 0; i < len(src); {
		start := i
		c := src[i]
		i++
		switch {
		case c == ' ' || c == '\n' || c == '\t' || c == '\r':
			continue
		case c == '/' && i < len(src) && src[i] == '/':
			for i < len(src) && src[i] != '\n' {
				i++
			}
			continue
		case letter(c):
			for i < len(src) && (letter(src[i]) || digit(src[i])) {
				i++
			}
		case digit(c):
			for i < len(src) && digit(src[i]) {
				i++
			}
		case c == '"':
			for i < len(src) && src[i] != '"' {
				if src[i] == '\n' {
					panic(fmt.Sprintf("newline in string at %d", start))
				}
				if src[i] == '\\' {
					i++
				}
				i++
			}
			if i >= len(src) {
				panic(fmt.Sprintf("unterminated string at %d", start))
			}
			i++
		case strings.ContainsRune("=!<>", rune(c)) && i < len(src) && src[i] == '=':
			i++
		case strings.ContainsRune("(){}[];,=+*/%-<>.!", rune(c)):
		default:
			panic(fmt.Sprintf("unsupported byte at %d", start))
		}
		ts = append(ts, token{src[start:i], start})
	}
	return append(ts, token{"", len(src)})
}

type value struct{ typ, ir string }
type signature struct {
	ret  string
	args []string
}
type local struct{ typ, slot string }
type compiler struct {
	contents             map[string][]string
	resources            map[string]resource
	resourceOrder        []string
	pairs                []releasePair
	foreigns             map[string]bool
	intrinsicEnds        map[int]int
	trustedEnd           int
	ts                   []token
	i, seq               int
	term                 bool
	bindings             []binding
	ret                  string
	funcs                map[string]signature
	globals              map[string]string
	scopes               []map[string]local
	strings, body, entry strings.Builder
}

func (p *compiler) fail(s string) {
	offset := p.ts[p.i].pos
	if offset > p.trustedEnd {
		offset -= p.trustedEnd + 1
	}
	panic(fmt.Sprintf("byte %d: %s, got %q", offset, s, p.peek()))
}
func (p *compiler) peek() string { return p.ts[p.i].s }
func (p *compiler) eat(s string) bool {
	if p.peek() != s {
		return false
	}
	p.i++
	return true
}
func (p *compiler) need(s string) {
	if !p.eat(s) {
		p.fail("expected " + s)
	}
}
func (p *compiler) name() string {
	s := p.peek()
	if strings.HasPrefix(s, "intrinsic_") {
		p.fail("compiler-reserved name")
	}
	if s == "" || !letter(s[0]) {
		p.fail("expected identifier")
	}
	p.i++
	return s
}

var types = map[string]string{"uint64": "i64", "int32": "i32", "bool": "i1", "string": "ptr"}

func (p *compiler) typ() string {
	if p.eat("view") {
		p.need("<")
		t := p.typ()
		p.need(">")
		if t == "vec" {
			return "view"
		}
		if strings.HasPrefix(t, "own.") {
			return "view." + strings.TrimPrefix(t, "own.")
		}
		p.fail("unsupported view referent")
	}
	if _, ok := p.resources[p.peek()]; ok {
		return "own." + p.name()
	}
	if p.eat("vector") {
		p.need("<")
		elem := p.typ()
		p.need(">")
		if elem == "i32" {
			return "vec"
		}
		if elem == "vec" || strings.HasPrefix(elem, "own.") {
			return "dir." + elem
		}
		p.fail("unsupported vector element")
	}

	s := types[p.name()]
	if s == "" {
		p.fail("unsupported type")
	}
	return s
}
func (p *compiler) fresh() string           { p.seq++; return fmt.Sprintf("r%d", p.seq) }
func (p *compiler) line(f string, a ...any) { fmt.Fprintf(&p.body, f+"\n", a...) }
func (p *compiler) result(t, f string, a ...any) value {
	id := "%" + p.fresh()
	p.line("  %s = %s", id, fmt.Sprintf(f, a...))
	return value{t, id}
}
func (p *compiler) same(v value, t string) {
	if v.typ != t {
		p.fail("expected value of type " + t)
	}
}
func (p *compiler) lookup(n string) local {
	if b := p.managed(n); b != nil {
		return local{b.kind, p.live(b)}
	}
	for i := len(p.scopes) - 1; i >= 0; i-- {
		if v, ok := p.scopes[i][n]; ok {
			return v
		}
	}
	if t, ok := p.globals[n]; ok {
		return local{t, "@g." + n}
	}
	p.fail("unknown binding " + n)
	return local{}
}

var builtins = map[string]signature{
	"nativeRapidHash": {"i64", []string{"ptr"}}, "emitUnsigned": {"i32", []string{"i64"}},
	"nativeWriteFile": {"i32", []string{"ptr", "ptr"}}, "nativeReadFile": {"i32", []string{"ptr", "view"}},
	"contractCount": {"i32", nil}, "contractByte": {"i32", []string{"i32", "i32", "i32"}},
	"trustedLength": {"i32", nil}, "trustedByte": {"i32", []string{"i32"}},
	"textByte":   {"i32", []string{"ptr", "i32"}},
	"sourceByte": {"i32", []string{"i32"}}, "emitByte": {"i32", []string{"i32"}}, "emitText": {"i32", []string{"ptr"}}, "emitNumber": {"i32", []string{"i32"}}, "failAt": {"i32", []string{"i32", "ptr"}},
}
var operators = map[string]struct {
	prec   int
	op     string
	result string
}{
	"==": {1, "icmp eq", "i1"}, "!=": {1, "icmp ne", "i1"}, "<": {2, "icmp slt", "i1"}, "<=": {2, "icmp sle", "i1"}, ">": {2, "icmp sgt", "i1"}, ">=": {2, "icmp sge", "i1"},
	"+": {3, "add", "i32"}, "-": {3, "sub", "i32"}, "*": {4, "mul", "i32"}, "/": {4, "sdiv", "i32"}, "%": {4, "srem", "i32"},
}

func (p *compiler) expr(min int) value {
	var v value
	s := p.peek()
	switch {
	case p.eat("("):
		v = p.expr(1)
		p.need(")")
	case p.eat("-"):
		x := p.expr(5)
		p.same(x, "i32")
		v = p.result("i32", "sub i32 0, %s", x.ir)
	case p.eat("!"):
		x := p.expr(5)
		p.same(x, "i1")
		v = p.result("i1", "xor i1 %s, true", x.ir)
	case p.eat("true"):
		v = value{"i1", "true"}
	case p.eat("false"):
		v = value{"i1", "false"}
	case s != "" && digit(s[0]):
		p.i++
		if _, err := strconv.ParseInt(s, 10, 32); err != nil {
			p.fail("integer overflow")
		}
		v = value{"i32", s}
	case strings.HasPrefix(s, "\""):
		p.i++
		lit, err := stringLiteral(s)
		if err != nil {
			p.fail("invalid string literal")
		}
		id := "@text." + p.fresh()
		fmt.Fprintf(&p.strings, "%s = private constant {i32, [%d x i8]} {i32 %d, [%d x i8] c\"", id, len(lit), len(lit), len(lit))
		for j := 0; j < len(lit); j++ {
			fmt.Fprintf(&p.strings, "\\%02X", lit[j])
		}
		p.strings.WriteString("\"}\n")
		v = value{"ptr", id}
	default:
		n := p.name()
		if p.eat("(") {
			sig, ok := p.funcs[n]
			prefix := "@f."
			if !ok {
				sig, ok = builtins[n]
				prefix = "@clyth_"
			}
			if !ok {
				p.fail("unknown function " + n)
			}
			var args []string
			for j, t := range sig.args {
				if j > 0 {
					p.need(",")
				}
				if borrowedType(t) {
					b := p.lookup(p.name())
					if referent(b.typ) != referent(t) {
						p.fail("borrow parameter type mismatch")
					}
					args = append(args, "ptr "+b.slot)
				} else {
					x := p.expr(1)
					p.same(x, t)
					args = append(args, t+" "+x.ir)
				}
			}
			p.need(")")
			v = p.result(sig.ret, "call %s %s%s(%s)", sig.ret, prefix, n, strings.Join(args, ", "))
			if n != "textByte" {
				p.checkFailure()
			}
		} else {
			b := p.lookup(n)
			if directory(b.typ) {
				v = p.dirExpr(n, b)
			} else if b.typ == "vec" || b.typ == "view" {
				switch {
				case p.eat("["):
					x := p.expr(1)
					p.same(x, "i32")
					p.need("]")
					v = p.result("i32", "call i32 @v_get(ptr %s, i32 %s)", b.slot, x.ir)
					p.checkFailure()
				case p.eat("."):
					m := p.name()
					p.need("(")
					switch m {
					case "size":
						p.need(")")
						v = p.result("i32", "call i32 @v_size(ptr %s)", b.slot)
					case "push":
						x := p.expr(1)
						p.same(x, "i32")
						p.need(")")
						v = p.result("effect", "call i32 @v_push(ptr %s, i32 %s)", b.slot, x.ir)
						p.checkFailure()
					default:
						p.fail("unknown vector method " + m)
					}
				default:
					p.fail("expected vector operation")
				}
			} else {
				if ownedType(b.typ) || borrowedType(b.typ) {
					p.fail("private native storage has no scalar access")
				}
				v = p.result(b.typ, "load %s, ptr %s", b.typ, b.slot)
			}
		}
	}
	for {
		op, ok := operators[p.peek()]
		if !ok || op.prec < min {
			break
		}
		p.i++
		r := p.expr(op.prec + 1)
		if v.typ == "i64" && (op.op == "icmp eq" || op.op == "icmp ne") {
			p.same(r, "i64")
			v = p.result("i1", "%s i64 %s, %s", op.op, v.ir, r.ir)
			continue
		}
		p.same(v, "i32")
		p.same(r, "i32")
		if op.op == "sdiv" || op.op == "srem" {
			rem := 0
			if op.op == "srem" {
				rem = 1
			}
			v = p.result("i32", "call i32 @clyth_divide(i32 %s, i32 %s, i32 %d)", v.ir, r.ir, rem)
			p.checkFailure()
		} else {
			v = p.result(op.result, "%s i32 %s, %s", op.op, v.ir, r.ir)
		}
	}
	return v
}
func (p *compiler) bind(n, t string) local {
	scope := p.scopes[len(p.scopes)-1]
	if _, ok := scope[n]; ok {
		p.fail("duplicate binding " + n)
	}
	l := local{t, "%" + p.fresh()}
	fmt.Fprintf(&p.entry, "  %s = alloca %s\n", l.slot, t)
	scope[n] = l
	return l
}
func (p *compiler) block() {
	p.need("{")
	base := len(p.bindings)
	p.scopes = append(p.scopes, map[string]local{})
	for !p.eat("}") {
		if p.term {
			p.fail("unreachable statement")
		}
		p.stmt()
	}
	if !p.term {
		p.drops(base)
	}
	p.bindings = p.bindings[:base]
	p.scopes = p.scopes[:len(p.scopes)-1]
}
func (p *compiler) label(n string) { p.line("%s:", n); p.term = false }
func (p *compiler) branch(n string) {
	if !p.term {
		p.line("  br label %%%s", n)
		p.term = true
	}
}
func (p *compiler) stmt() {
	switch {
	case p.eat("return"):
		v := p.expr(1)
		p.same(v, p.ret)
		p.drops(0)
		p.line("  ret %s %s", v.typ, v.ir)
		p.term = true
		p.eat(";")
	case p.eat("if"):
		p.need("(")
		v := p.expr(1)
		p.same(v, "i1")
		p.need(")")
		yes, no, join := p.fresh(), p.fresh(), p.fresh()
		p.line("  br i1 %s, label %%%s, label %%%s", v.ir, yes, no)
		p.label(yes)
		p.block()
		a := p.term
		p.branch(join)
		p.label(no)
		if p.eat("else") {
			p.block()
		}
		b := p.term
		p.branch(join)
		if !a || !b {
			p.label(join)
		}
	case p.eat("while"):
		test, loop, end := p.fresh(), p.fresh(), p.fresh()
		p.branch(test)
		p.label(test)
		p.need("(")
		v := p.expr(1)
		p.same(v, "i1")
		p.need(")")
		p.line("  br i1 %s, label %%%s, label %%%s", v.ir, loop, end)
		p.label(loop)
		p.block()
		p.branch(test)
		p.label(end)
	case p.peek() == "vector" || p.peek() == "view" || p.resources[p.peek()].name != "":
		p.ownedDecl()
	case types[p.peek()] != "":
		t := p.typ()
		n := p.name()
		p.need("=")
		v := p.expr(1)
		p.same(v, t)
		b := p.bind(n, t)
		p.line("  store %s %s, ptr %s", t, v.ir, b.slot)
		p.eat(";")
	default:
		if p.i+1 < len(p.ts) && p.ts[p.i+1].s == "=" {
			n := p.name()
			p.need("=")
			if owned := p.managed(n); owned != nil {
				p.replace(owned)
				p.eat(";")
				return
			}
			b := p.lookup(n)
			v := p.expr(1)
			p.same(v, b.typ)
			p.line("  store %s %s, ptr %s", b.typ, v.ir, b.slot)
		} else if p.i+1 < len(p.ts) && p.ts[p.i+1].s == "[" {
			b := p.lookup(p.name())
			if b.typ != "vec" && b.typ != "view" {
				p.fail("expected vector")
			}
			p.need("[")
			k := p.expr(1)
			p.same(k, "i32")
			p.need("]")
			p.need("=")
			v := p.expr(1)
			p.same(v, "i32")
			p.line("  call void @v_set(ptr %s, i32 %s, i32 %s)", b.slot, k.ir, v.ir)
			p.checkFailure()
		} else {
			p.expr(1)
		}
		p.eat(";")
	}
}
func (p *compiler) module() string {
	p.resources = map[string]resource{}
	p.foreigns = map[string]bool{}
	p.intrinsicEnds = map[int]int{}
	p.pairs = contracts()
	p.funcs = map[string]signature{}
	p.globals = map[string]string{}
	var mod strings.Builder
	mod.WriteString("source_filename = \"clyth\"\n")
	mod.WriteString("declare i64 @clyth_nativeRapidHash(ptr)\ndeclare i32 @clyth_emitUnsigned(i64)\ndeclare i32 @clyth_nativeWriteFile(ptr,ptr)\ndeclare i32 @clyth_nativeReadFile(ptr,ptr)\ndeclare i32 @clyth_contractCount()\ndeclare i32 @clyth_contractByte(i32,i32,i32)\ndeclare i32 @clyth_trustedLength()\ndeclare i32 @clyth_trustedByte(i32)\ndeclare i32 @clyth_textByte(ptr,i32)\ndeclare i32 @clyth_sourceByte(i32)\ndeclare i32 @clyth_emitByte(i32)\ndeclare i32 @clyth_emitText(ptr)\ndeclare i32 @clyth_emitNumber(i32)\ndeclare i32 @clyth_failAt(i32, ptr)\ndeclare i32 @v_push(ptr,i32)\ndeclare i32 @v_get(ptr,i32)\ndeclare void @v_set(ptr,i32,i32)\ndeclare i32 @v_size(ptr)\ndeclare void @v_drop(ptr)\n")
	mod.WriteString("declare i32 @clyth_divide(i32,i32,i32)\ndeclare i32 @clyth_failed()\ndeclare void @v_copy(ptr,ptr)\ndeclare void @d_push(ptr,ptr)\ndeclare void @d_remove(ptr,i32)\ndeclare void @d_clear(ptr)\ndeclare void @d_drop(ptr)\n")
	var vectors []string
	for pass := 0; pass < 2; pass++ {
		if pass == 1 {
			p.emitResources(&mod)
		}
		p.i = 0
		for p.peek() != "" {
			if p.peek() == "extern" || p.peek() == "intrinsic_struct" {
				start := p.i
				if pass == 0 {
					if p.peek() == "extern" {
						p.foreign()
					} else {
						p.resourceDecl()
					}
					p.intrinsicEnds[start] = p.i
				} else {
					p.i = p.intrinsicEnds[start]
				}
				continue
			}
			t := p.typ()
			n := p.name()
			if pass == 0 {
				_, f := p.funcs[n]
				_, g := p.globals[n]
				_, b := builtins[n]
				if f || g || b || strings.HasPrefix(n, "intrinsic_") {
					p.fail("reserved or duplicate declaration " + n)
				}
			}
			if !p.eat("(") {
				p.need("=")
				initial := ""
				if t == "vec" {
					p.need("new")
					if p.typ() != "vec" {
						p.fail("expected vector constructor")
					}
					p.need("(")
					p.need(")")
					initial = "{ptr,i32,i32} zeroinitializer"
				} else if t == "i1" {
					lit := p.peek()
					if !p.eat("true") && !p.eat("false") {
						p.fail("expected boolean initializer")
					}
					initial = "i1 " + lit
				} else {
					lit := p.peek()
					if t != "i32" {
						p.fail("expected int32 global")
					}
					if _, err := strconv.ParseInt(lit, 10, 32); err != nil {
						p.fail("invalid initializer")
					}
					p.i++
					initial = "i32 " + lit
				}
				p.eat(";")
				if pass == 0 {
					p.globals[n] = t
					fmt.Fprintf(&mod, "@g.%s = internal global %s\n", n, initial)
					if t == "vec" {
						vectors = append(vectors, n)
					}
				}
				continue
			}
			if ownedType(t) || borrowedType(t) {
				p.fail("unsupported vector result")
			}
			var names, ts, args []string
			if !p.eat(")") {
				for {
					a := p.typ()
					if ownedType(a) {
						p.fail("unsupported vector parameter")
					}
					names = append(names, p.name())
					ts = append(ts, a)
					abi := a
					if borrowedType(a) {
						abi = "ptr"
					}
					args = append(args, fmt.Sprintf("%s %%p%d", abi, len(args)))
					if p.eat(")") {
						break
					}
					p.need(",")
				}
			}
			if pass == 0 {
				p.funcs[n] = signature{t, ts}
				p.need("{")
				depth := 1
				for depth > 0 {
					if p.eat("{") {
						depth++
					} else if p.eat("}") {
						depth--
					} else if p.peek() == "" {
						p.fail("unterminated body")
					} else {
						p.i++
					}
				}
				continue
			}
			p.body.Reset()
			p.entry.Reset()
			p.ret = t
			p.bindings = nil
			p.contents = map[string][]string{}
			p.term = false
			p.scopes = []map[string]local{{}}
			for j, n := range names {
				if borrowedType(ts[j]) {
					if _, ok := p.scopes[0][n]; ok {
						p.fail("duplicate parameter")
					}
					param := fmt.Sprintf("%%p%d", j)
					p.bindings = append(p.bindings, binding{n, ts[j], param, 0})
					p.scopes[0][n] = local{ts[j], param}
					continue
				}
				l := p.bind(n, ts[j])
				p.line("  store %s %%p%d, ptr %s", ts[j], j, l.slot)
			}
			p.block()
			if !p.term {
				p.fail("missing return in " + n)
			}
			fmt.Fprintf(&mod, "define %s @f.%s(%s) {\nentry:\n%s%s}\n", t, n, strings.Join(args, ", "), p.entry.String(), p.body.String())
		}
	}
	sig, ok := p.funcs["main"]
	if !ok || sig.ret != "i32" || len(sig.args) != 0 {
		p.fail("expected int32 main()")
	}
	mod.WriteString("define i32 @clyth_program() {\n  %status = call i32 @f.main()\n  ret i32 %status\n}\ndefine void @clyth_globals_drop() {\n")
	for i := len(vectors) - 1; i >= 0; i-- {
		fmt.Fprintf(&mod, "  call void @v_drop(ptr @g.%s)\n", vectors[i])
	}
	mod.WriteString("  ret void\n}\n")
	return mod.String() + p.strings.String()
}
func main() {
	defer func() {
		if err := recover(); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
	}()
	src, err := io.ReadAll(os.Stdin)
	if err != nil {
		panic(err)
	}
	if len(os.Args) != 2 {
		panic("expected pinned bootstrap prelude path")
	}
	prelude, err := os.ReadFile(os.Args[1])
	if err != nil {
		panic(err)
	}
	if fmt.Sprintf("%x", sha256.Sum256(prelude)) != bootstrapLibrarySHA256 {
		panic("bootstrap library digest mismatch")
	}
	combined := append(prelude, '\n')
	combined = append(combined, src...)
	c := compiler{ts: lex(string(combined)), trustedEnd: len(prelude)}
	if _, err = fmt.Print(c.module()); err != nil {
		panic(err)
	}
}

// Clyth strings carry bytes and an explicit length, including embedded NUL.
func stringLiteral(token string) (string, error) {
	var s strings.Builder
	for i := 1; i < len(token)-1; i++ {
		c := token[i]
		if c == '\\' {
			i++
			switch token[i] {
			case 'n':
				c = '\n'
			case 'r':
				c = '\r'
			case 't':
				c = '\t'
			case '0':
				c = 0
			case '\\', '"':
				c = token[i]
			default:
				return "", fmt.Errorf("invalid escape")
			}
		}
		s.WriteByte(c)
	}
	return s.String(), nil
}
