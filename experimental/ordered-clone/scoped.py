# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT AND BSL-1.0
# SPDX-FileCopyrightText: Jackson L. Allan, copyright (c) 2022–2025 (LICENSE); 2022–2024 (cc.h)
# Provenance (cc): Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
# SPDX-FileCopyrightText: Copyright 2022-2025 Joaquin M Lopez Munoz.
# SPDX-FileCopyrightText: Copyright 2023 Christian Mazakas.
# SPDX-FileCopyrightText: Copyright 2024 Braden Ganetsky.
# Provenance (tables-boost-unordered): Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
# See ExternalLicenses.json for revisions, original notices and license texts.
"""Opt into alternate native copy recipes only for closed local use sets."""
from pathlib import Path
from table import replace
HERE=Path(__file__).resolve().parent

def frontend(folder):
    def edit(name,old,new):
        p=folder/name;p.write_text(replace(p.read_text(),old,new))
    (folder/'copy_layout.clyth').write_bytes((HERE/'copy-layout.clyth').read_bytes())
    with (folder/'sources.txt').open('a') as f:f.write('copy_layout.clyth\n')
    edit('native_spans.clyth','int32 spanOp(int32 n) {','int32 spanOp(int32 n) {\n    if (named(n,"intrinsic_AcceptsLocalLayout")) { return 35; }')
    edit('records.clyth','            bool copyMethod = named(member, "deepCopy");','''            if (visibility!=0 && starts[member]<trustedLength() && named(member,"intrinsic_LocalLayoutCopy")) {
                if (ft!=t) { return error("alternate copy must return the owning receiver type"); }
                while (localLayoutCopy.size()<=index) { localLayoutCopy.push(-1); }
                localLayoutCopy[index]=fn;
            }
            bool copyMethod = named(member, "deepCopy");''')
    edit('ownership.clyth','site=ownedInit(kind); loanLaunchToken=outer;','''int32 savedName=copyBinding; int32 savedExpr=copyExpression;
        copyBinding=name; copyExpression=cursor; site=ownedInit(kind);
        copyBinding=savedName; copyExpression=savedExpr; loanLaunchToken=outer;''')
    edit('ownership.clyth','        checkCaptures(src, kind, false);','''        if (!explicit) { fn=selectLocalLayout(fn,kind,site); }
        checkCaptures(src, kind, false);''')

def facade(s):
    import re
    # Contracts on the concrete, trusted receiver type. Each result is scalar or
    # an independent owner. transfer(key) removes an element without admitting one.
    s=re.sub(r'(\b(?:size|empty|clear|contains_key|remove|get|transfer|snapshotKeys|snapshotValues)\([^\n{}]*?\) \{)',r'\1 intrinsic_AcceptsLocalLayout();',s)
    mark='    Map<K,V> shallowCopy()'
    return replace(s,mark,'''    intrinsic_for_integer(K) { intrinsic_for_owned(V) {
        private Map<K,V> intrinsic_LocalLayoutCopy() {
            Map<K,V> out=new Map<K,V>(); this.buckets.cloneLocal(out.buckets); return out;
        }
    } }
'''+mark)

def library(s):
    s=replace(s,'            if (this.stageDenseCopy(out)) { return; }','')
    s=replace(s,'        private uint64 footer()', '''        void cloneLocal(view<intrinsic_Buckets<K,Q,V,S>> out) {
            if (out.data!=0) { failAt(0,"clone requires empty destination"); return; }
            if (this.cap==0) { return; }
            if (this.groupShift>=0 && intrinsic_FieldwiseCopy(V)) {
                if (this.stageDenseCopy(out)) { return; }
            }
            this.cloneIntoEmpty(out);
        }
        private uint64 footer()''')
    # Reuse both uncommitted blocks if full certification finds an outlier after
    # sampling. The staging marks describe borrowed sources up to this point.
    s=replace(s,'out.dropCompact(); return false;', 'out.tags=controls; out.cap=0; out.limit=0; out.groupShift=63; return false;')
    s=replace(s,'        if (out.data!=0) { failAt(0,"clone requires empty destination"); return; }\n        if (this.cap==0)',
        '        if (out.data!=0 && out.cap!=0) { failAt(0,"clone requires empty destination"); return; }\n        if (this.cap==0)')
    return replace(s,'        out.allocateBlocks(this.cap,false);\n        intrinsic_SpanClone(out.tags,this.tags,cast<uint64>(this.cap));',
                   '        if (out.data==0) { out.allocateBlocks(this.cap,false); }\n        intrinsic_SpanClone(out.tags,this.tags,cast<uint64>(this.cap));')


def regular_erase(s, project):
    compact='uint64 row=this.exactRow(key); if (row==0) { return false; } intrinsic_ValueDrop(row,V); this.eraseOrdinal(row); return true;'
    s=replace(s,compact,'return this.removeCompact(key);')
    s=replace(s,'        private uint64 footer()', '        private bool removeCompact(Q key) { intrinsic_OutlineBody(); '+compact+' }\n        private uint64 footer()')
    if project:
        old='            intrinsic_for_owned(V) { return this.removeWithHooks(key); }'
        s=replace(s,old,'''            intrinsic_for_owned(V) {
                intrinsic_for_integer(K) {
                    if (intrinsic_HasCopyLocality(V) && intrinsic_FieldwiseCopy(V)) { return this.eraseDirect(key); }
                }
                return this.removeWithHooks(key);
            }''')
    # Confine partially allocated state to a private continuation, so the ordinary
    # clone entrypoint always enforces its original empty-destination contract.
    guard='        if (out.data!=0 && out.cap!=0) { failAt(0,"clone requires empty destination"); return; }'
    s=replace(s,guard,'''        if (out.data!=0) { failAt(0,"clone requires empty destination"); return; }
        this.finishNativeClone(out);
    }
    private void finishNativeClone(view<intrinsic_Buckets<K,Q,V,S>> out) {''')
    return replace(s,'            this.cloneIntoEmpty(out);\n        }\n        private bool removeCompact',
                   '            this.finishNativeClone(out);\n        }\n        private bool removeCompact')

def ordinary_frontend(folder):
    def edit(name,old,new):
        p=folder/name;p.write_text(replace(p.read_text(),old,new))
    (folder/'ordinary_layout.clyth').write_bytes((HERE/'ordinary-layout.clyth').read_bytes())
    with (folder/'sources.txt').open('a') as f:f.write('ordinary_layout.clyth\n')
    edit('native_spans.clyth','int32 spanOp(int32 n) {','''int32 spanOp(int32 n) {
    if (named(n,"intrinsic_PreservesOrdinaryLayout")) { return 35; }
    if (named(n,"intrinsic_AlternateFor")) { return 45; }''')
    edit('native_spans.clyth','bool observesSpan(int32 op) {','bool observesSpan(int32 op) { if (op==45) { return true; }')
    edit('native_spans.clyth','int32 emitSpanOp(int32 op) {','''int32 emitSpanOp(int32 op) {
    if (op==45) {
        need(1); need(41);
        if (cursor!=bodyBegin[activeFunction]+5 || privateMethod[activeFunction]==0) { return error("invalid private layout contract"); }
        currentType=voidType; return 0;
    }''')
    edit('ownership.clyth','if (!explicit) { fn=selectLocalLayout(fn,kind,site); }','''if (!explicit) {
            int32 ordinaryCopy=fn; fn=selectLocalLayout(fn,kind,site);
            if (fn==ordinaryCopy) { proveOrdinaryLayout(kind,site); }
        }''')
    edit('parser.clyth','        t = declType[fn];\n    }\n    recordCall(fn, io);','''        if (method && indexMode==0) { fn=knownLayoutMethod(name,fn); }
        t = declType[fn];
    }
    recordCall(fn, io);''')

def dispatch_facade(s):
    s=s.replace('void putCopy(K key,view<V> value) {','void putCopy(K key,view<V> value) { intrinsic_PreservesOrdinaryLayout();')
    new='''        private bool intrinsic_RegularRemove(K key) {
            intrinsic_AlternateFor(remove); return this.buckets.removeOrdinary(key);
        }
'''
    return replace(s,'        private Map<K,V> intrinsic_LocalLayoutCopy()',new+'        private Map<K,V> intrinsic_LocalLayoutCopy()')

def dispatch_storage(s):
    s=replace(s,'        private bool removeCompact(Q key)', '''        bool removeOrdinary(Q key) { intrinsic_InlineBody(); return this.removeWithHooks(key); }
        private bool removeCompact(Q key)''')
    # Keep the normal copy recipe's output invariant even for an internal copy
    # of compact storage. The confined local recipe handles its own layout.
    return replace(s,'if (this.groupShift<0) { this.copyCompact(out); return; }',
                   'if (this.groupShift<0) { this.copyCompact(out); out.restoreRows(); return; }')

def allow_placement_after_contract(folder):
    # A semantic method contract and a code-placement hint are independent.
    # Both directives must be in the trusted method's opening prefix.
    def edit(name,old,new):
        p=folder/name;p.write_text(replace(p.read_text(),old,new))
    edit('llvm.clyth','    bool inlineBody=false; bool outlineBody=false;','''    if (starts[hint]<trustedLength() && named(hint,"intrinsic_AlternateFor") && kinds[hint+4]==59) { hint=hint+5; }
    bool inlineBody=false; bool outlineBody=false;''')
    edit('native_spans.clyth','if (cursor!=bodyBegin[activeFunction]+4) { return error("code placement hint must open an intrinsic method"); }','''int32 hint=bodyBegin[activeFunction]+1;
        if (named(hint,"intrinsic_AlternateFor") && kinds[hint+4]==59) { hint=hint+5; }
        if (cursor!=hint+3) { return error("code placement hint must open an intrinsic method"); }''')

def transparent_contracts(folder, scalar_only=False):
    # Let the existing delegate proof see the semantic body after trusted,
    # zero-code layout contracts. All its parameter/effect checks still run.
    p=folder/'delegates.clyth'
    old='    int32 p=bodyBegin[fn]+1; int32 end=bodyEnd[fn]-1;'
    guard='starts[p]<trustedLength()'
    if scalar_only:guard+=' && (kind==voidType || scalarOutcome(kind))'
    p.write_text(replace(p.read_text(),old,old+'\n    if ('+guard+''') {
        if (named(p,"intrinsic_AcceptsLocalLayout") || named(p,"intrinsic_PreservesOrdinaryLayout")) {
            if (kinds[p+1]==40 && kinds[p+2]==41 && kinds[p+3]==59) { p=p+4; }
        }
    }'''))

def eligible_contracts(s):
    for mark in ('intrinsic_AcceptsLocalLayout();','intrinsic_PreservesOrdinaryLayout();'):
        s=s.replace(mark,'intrinsic_for_integer(K) { intrinsic_for_owned(V) { '+mark+' } }')
    return s
