// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package main

import "strings"

// A slot denotes one construction. Moving a binding changes only this table.
// Native storage remains at the same address until its current owner is dropped.
type binding struct {
	name, kind, storage string
	depth               int
}

func (p *compiler) managed(n string) *binding {
	for i := len(p.bindings) - 1; i >= 0; i-- {
		b := &p.bindings[i]
		if b.name == n {
			// A scalar local may shadow the managed binding.
			for d := len(p.scopes) - 1; d > b.depth; d-- {
				if _, ok := p.scopes[d][n]; ok {
					return nil
				}
			}
			return b
		}
	}
	return nil
}
func (p *compiler) live(b *binding) string {
	if b.storage != "" {
		if ownedType(b.kind) || strings.HasPrefix(b.storage, "@") || strings.HasPrefix(b.storage, "%p") {
			return b.storage
		}
		if p.held(b.storage) {
			return b.storage
		}
		for _, owner := range p.bindings {
			if ownedType(owner.kind) && owner.storage == b.storage {
				return b.storage
			}
		}
	}
	p.fail("use after transfer or destruction: " + b.name)
	return ""
}
func (p *compiler) drops(first int) {
	for i := len(p.bindings) - 1; i >= first; i-- {
		b := p.bindings[i]
		if ownedType(b.kind) && b.storage != "" {
			p.emitDrop(b.kind, b.storage)
		}
	}
}

// A fallible native operation records a language error. Each active frame
// projects its lexical cleanup in reverse order, then propagates that exit.
func (p *compiler) checkFailure() {
	status := p.result("i32", "call i32 @clyth_failed()")
	failed := p.result("i1", "icmp ne i32 %s, 0", status.ir)
	err, ok := p.fresh(), p.fresh()
	p.line("  br i1 %s, label %%%s, label %%%s", failed.ir, err, ok)
	p.label(err)
	p.drops(0)
	zero := "0"
	if p.ret == "ptr" {
		zero = "null"
	}
	p.line("  ret %s %s", p.ret, zero)
	p.label(ok)
}
func (p *compiler) constructStorage() string {
	slot := "%" + p.fresh()
	p.entry.WriteString("  " + slot + " = alloca {ptr,i32,i32}\n")
	p.line("  store {ptr,i32,i32} zeroinitializer, ptr %s", slot)
	return slot
}
func (p *compiler) ownerInit(kind string) string {
	if p.eat("new") {
		if !ownedType(kind) || p.typ() != kind {
			p.fail("expected owned constructor")
		}
		p.need("(")
		p.need(")")
		if directory(kind) {
			s := p.constructStorage()
			p.contents[s] = nil
			return s
		}
		if kind != "vec" {
			slot := "%" + p.fresh()
			name := strings.TrimPrefix(kind, "own.")
			p.entry.WriteString("  " + slot + " = alloca %T." + name + "\n")
			p.line("  call void @construct.%s(ptr %s)", name, slot)
			p.checkFailure()
			return slot
		}
		return p.constructStorage()
	}
	name := p.name()
	src := p.lookup(name)
	if directory(src.typ) && element(src.typ) == referent(kind) {
		if p.eat("[") {
			i := p.dirIndex(src)
			p.need("]")
			if !borrowedType(kind) {
				p.fail("index view requires explicit copying")
			}
			return p.contents[src.slot][i]
		}
		p.need(".")
		method := p.name()
		if method == "push" && borrowedType(kind) {
			return p.dirPush(name)
		}
		if method == "transfer" && ownedType(kind) {
			return p.removeElement(name)
		}
		p.fail("invalid element ownership operation")
	}
	if referent(src.typ) != referent(kind) {
		p.fail("expected vector owner or view")
	}
	if p.eat(".") {
		m := p.name()
		p.need("(")
		p.need(")")
		if !ownedType(kind) {
			p.fail("expected owned destination")
		}
		if m == "transfer" {
			b := p.managed(name)
			if b == nil || !ownedType(b.kind) || b.depth != len(p.scopes)-1 {
				p.fail("transfer requires a live owner in this scope")
			}
			b.storage = ""
			return src.slot
		}
		if m != "deepCopy" && m != "shallowCopy" {
			p.fail("unknown copy operation")
		}
	} else if borrowedType(kind) {
		return src.slot
	}
	if kind != "vec" {
		p.fail("resource does not implement Copyable")
	}
	storage := p.constructStorage()
	p.line("  call void @v_copy(ptr %s, ptr %s)", storage, src.slot)
	p.checkFailure()
	return storage
}
func (p *compiler) ownedDecl() {
	t := p.typ()
	n := p.name()
	p.need("=")
	if _, ok := p.scopes[len(p.scopes)-1][n]; ok {
		p.fail("duplicate binding " + n)
	}
	s := p.ownerInit(t)
	d := len(p.scopes) - 1
	p.scopes[d][n] = local{t, s}
	p.bindings = append(p.bindings, binding{n, t, s, d})
	p.eat(";")
}
func (p *compiler) replace(b *binding) {
	if b.depth != len(p.scopes)-1 {
		p.fail("conditional outer ownership change requires a joined contract")
	}
	next := ""
	if !p.eat("null") {
		next = p.ownerInit(b.kind)
	}
	if ownedType(b.kind) && b.storage != "" {
		p.emitDrop(b.kind, b.storage)
	}
	b.storage = next
}
