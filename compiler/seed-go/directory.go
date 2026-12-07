// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
package main

import (
	"strconv"
	"strings"
)

// For statically separated, activation-local elements, the directory can store
// their native addresses directly. The ledger is compiler state only.
func directory(t string) bool { return strings.HasPrefix(t, "dir.") }
func element(t string) string { return strings.TrimPrefix(t, "dir.") }
func (p *compiler) dirOwner(n string) local {
	b := p.managed(n)
	if b == nil || !directory(b.kind) || b.depth != len(p.scopes)-1 {
		p.fail("mutating a directory requires its owner in the same control-flow scope")
	}
	return local{b.kind, p.live(b)}
}
func (p *compiler) emitDrop(t, site string) {
	if directory(t) {
		entries := p.contents[site]
		for i := len(entries) - 1; i >= 0; i-- {
			p.emitDrop(element(t), entries[i])
		}
		p.line("  call void @d_drop(ptr %s)", site)
	} else {
		p.line("  call void %s(ptr %s)", dropFunction(t), site)
	}
}
func (p *compiler) held(site string) bool {
	for _, b := range p.bindings {
		if directory(b.kind) && b.storage != "" {
			for _, child := range p.contents[b.storage] {
				if child == site {
					return true
				}
			}
		}
	}
	return false
}
func (p *compiler) dirIndex(b local) int {
	s := p.peek()
	if s == "" || !digit(s[0]) {
		p.fail("directory index needs a proven membership")
	}
	n := 0
	for i := 0; i < len(s); i++ {
		d := int(s[i] - '0')
		if n > (2147483647-d)/10 {
			p.fail("index overflow")
		}
		n = n*10 + d
	}
	p.i++
	if n >= len(p.contents[b.slot]) {
		p.fail("directory index has no live element")
	}
	return n
}
func (p *compiler) removeElement(n string) string {
	b := p.dirOwner(n)
	p.need("(")
	i := p.dirIndex(b)
	p.need(")")
	entries := p.contents[b.slot]
	site := entries[i]
	p.line("  call void @d_remove(ptr %s, i32 %d)", b.slot, i)
	p.checkFailure()
	p.contents[b.slot] = append(entries[:i], entries[i+1:]...)
	return site
}
func (p *compiler) dirPush(n string) string {
	dest := p.dirOwner(n)
	t := element(dest.typ)
	p.need("(")
	var site string
	var named *binding
	if p.peek() == "new" {
		site = p.ownerInit(t)
	} else {
		source := p.name()
		v := p.lookup(source)
		if directory(v.typ) && p.eat(".") {
			p.need("transfer")
			if element(v.typ) != t {
				p.fail("element type mismatch")
			}
			site = p.removeElement(source)
		} else {
			named = p.managed(source)
			if named == nil || named.kind != t || named.depth != len(p.scopes)-1 {
				p.fail("push consumes a live local owner")
			}
			site = p.live(named)
		}
	}
	p.need(")")
	p.line("  call void @d_push(ptr %s, ptr %s)", dest.slot, site)
	if named == nil {
		p.bindings = append(p.bindings, binding{"", t, site, len(p.scopes) - 1})
	}
	p.checkFailure()
	if named == nil {
		p.bindings = p.bindings[:len(p.bindings)-1]
	} else {
		named.storage = ""
	}
	p.contents[dest.slot] = append(p.contents[dest.slot], site)
	return site
}
func (p *compiler) dirExpr(n string, b local) value {
	p.need(".")
	m := p.name()
	switch m {
	case "push":
		p.dirPush(n)
		return value{"effect", ""}
	case "size":
		p.need("(")
		p.need(")")
		return value{"i32", strconv.Itoa(len(p.contents[b.slot]))}
	case "clear":
		b = p.dirOwner(n)
		p.need("(")
		p.need(")")
		entries := p.contents[b.slot]
		for i := len(entries) - 1; i >= 0; i-- {
			p.emitDrop(element(b.typ), entries[i])
		}
		p.contents[b.slot] = nil
		p.line("  call void @d_clear(ptr %s)", b.slot)
		return value{"effect", ""}
	default:
		p.fail("unknown directory method " + m)
		return value{}
	}
}
