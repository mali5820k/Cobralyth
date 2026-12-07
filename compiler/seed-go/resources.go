// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package main

import (
	_ "embed"
	"fmt"
	"strings"
)

//go:embed foreign.tsv
var foreignContracts string

type releasePair struct{ acquire, release string }
type resource struct {
	name   string
	fields []fieldInit
	layout []string
}

type fieldInit struct {
	index int
	pair  releasePair
}

func contracts() []releasePair {
	var result []releasePair
	for _, line := range strings.Split(foreignContracts, "\n") {
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		f := strings.Fields(line)
		if len(f) != 2 {
			panic("invalid native contract")
		}
		result = append(result, releasePair{f[0], f[1]})
	}
	return result
}
func (p *compiler) trusted() {
	if p.ts[p.i].pos >= p.trustedEnd {
		p.fail("trusted declarations are confined to the pinned library")
	}
}
func (p *compiler) foreign() {
	p.trusted()
	p.need("extern")
	p.need("C")
	acq := p.eat("int32")
	if acq {
		p.need("*")
	} else {
		p.need("void")
	}
	n := p.name()
	p.need("(")
	if !acq {
		p.need("int32")
		p.need("*")
		p.name()
	}
	p.need(")")
	p.need(";")
	for _, pair := range p.pairs {
		if acq && n == pair.acquire || !acq && n == pair.release {
			if p.foreigns[n] {
				p.fail("duplicate foreign declaration")
			}
			p.foreigns[n] = true
			return
		}
	}
	p.fail("missing trusted foreign effects for " + n)
}
func (p *compiler) resourceDecl() {
	p.trusted()
	p.need("intrinsic_struct")
	n := p.name()
	if _, ok := p.resources[n]; ok {
		p.fail("duplicate intrinsic")
	}
	p.need("{")
	declared := map[string]int{}
	initialized := map[string]bool{}
	views := map[string]bool{}
	var fields []fieldInit
	var layout []string
	for !p.eat("constructor") {
		t := p.typ()
		switch t {
		case "i32":
			p.need("*")
			t = "ptr"
		case "vec":
			t = "{ptr,i32,i32}"
		default:
			p.fail("unsupported field layout")
		}
		f := p.name()
		if _, ok := declared[f]; ok {
			p.fail("duplicate field")
		}
		declared[f] = len(layout)
		layout = append(layout, t)
		p.need(";")
	}
	p.need("(")
	p.need(")")
	p.need("{")
	for !p.eat("}") {
		if p.eat("view") {
			p.need("<")
			p.need("int32")
			p.need("*")
			p.need(">")
			alias := p.name()
			p.need("=")
			source := p.name()
			p.need(";")
			if _, ok := declared[alias]; ok || views[alias] {
				p.fail("duplicate native view")
			}
			idx, ok := declared[source]
			if !ok || !initialized[source] || layout[idx] != "ptr" {
				p.fail("native view lacks live backing")
			}
			views[alias] = true
			continue
		}
		field := p.name()
		idx, ok := declared[field]
		if !ok || initialized[field] {
			p.fail("field already initialized or undeclared")
		}
		initialized[field] = true
		p.need("=")
		if layout[idx] != "ptr" {
			p.need("new")
			if p.typ() != "vec" {
				p.fail("wrong managed field initializer")
			}
			p.need("(")
			p.need(")")
			p.need(";")
			fields = append(fields, fieldInit{index: idx})
			continue
		}
		a := p.name()
		p.need("(")
		p.need(")")
		p.need(";")
		p.need("intrinsic_OnFree")
		p.need("(")
		p.need(field)
		p.need(",")
		r := p.name()
		p.need(")")
		p.need(";")
		pair := releasePair{a, r}
		valid := false
		for _, q := range p.pairs {
			if q == pair {
				valid = true
			}
		}
		if !valid || !p.foreigns[a] || !p.foreigns[r] {
			p.fail("acquisition and release lack matching ABI contract")
		}
		fields = append(fields, fieldInit{idx, pair})
	}
	p.need("}")
	if len(declared) != len(initialized) || len(fields) == 0 {
		p.fail("incomplete native cleanup contract")
	}
	p.resources[n] = resource{n, fields, layout}
	p.resourceOrder = append(p.resourceOrder, n)
}
func (p *compiler) emitResources(out *strings.Builder) {
	for _, q := range p.pairs {
		fmt.Fprintf(out, "declare ptr @%s()\ndeclare void @%s(ptr)\n", q.acquire, q.release)
	}
	out.WriteString("declare void @clyth_acquire_failed()\n")
	for _, n := range p.resourceOrder {
		r := p.resources[n]
		fmt.Fprintf(out, "%%T.%s = type {%s}\ndefine internal void @construct.%s(ptr %%base) {\n", n, strings.Join(r.layout, ", "), n)
		slot := func(i int) {
			fmt.Fprintf(out, "  %%slot%d = getelementptr %%T.%s, ptr %%base, i32 0, i32 %d\n", i, n, r.fields[i].index)
		}
		for i, f := range r.fields {
			slot(i)
			if f.pair.acquire == "" {
				fmt.Fprintf(out, "  store {ptr,i32,i32} zeroinitializer, ptr %%slot%d\n", i)
				continue
			}
			fmt.Fprintf(out, "  %%v%d = call ptr @%s()\n  %%bad%d = icmp eq ptr %%v%d, null\n  br i1 %%bad%d, label %%fail%d, label %%commit%d\nfail%d:\n", i, f.pair.acquire, i, i, i, i, i, i)
			for j := i - 1; j >= 0; j-- {
				q := r.fields[j].pair
				if q.release == "" {
					fmt.Fprintf(out, "  call void @v_drop(ptr %%slot%d)\n", j)
				} else {
					fmt.Fprintf(out, "  call void @%s(ptr %%v%d)\n", q.release, j)
				}
			}
			fmt.Fprintf(out, "  call void @clyth_acquire_failed()\n  ret void\ncommit%d:\n  store ptr %%v%d, ptr %%slot%d\n", i, i, i)
		}
		fmt.Fprintf(out, "  ret void\n}\ndefine internal void @drop.%s(ptr %%base) {\n", n)
		for i := len(r.fields) - 1; i >= 0; i-- {
			slot(i)
			q := r.fields[i].pair
			if q.release == "" {
				fmt.Fprintf(out, "  call void @v_drop(ptr %%slot%d)\n", i)
			} else {
				fmt.Fprintf(out, "  %%v%d = load ptr, ptr %%slot%d\n  call void @%s(ptr %%v%d)\n", i, i, q.release, i)
			}
		}
		out.WriteString("  ret void\n}\n")
	}
}
func ownedType(t string) bool    { return directory(t) || t == "vec" || strings.HasPrefix(t, "own.") }
func borrowedType(t string) bool { return t == "view" || strings.HasPrefix(t, "view.") }
func referent(t string) string {
	if t == "view" {
		return "vec"
	}
	if strings.HasPrefix(t, "view.") {
		return "own." + strings.TrimPrefix(t, "view.")
	}
	return t
}
func dropFunction(t string) string {
	if t == "vec" {
		return "@v_drop"
	}
	return "@drop." + strings.TrimPrefix(t, "own.")
}
