# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Document the exact private adaptations and input-only controls. No public SDK writes."""
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def portion(path, scope, relation):
    return dict(path="experimental/table-study/"+path,relationship=relation,scope=scope,layer="experimental table study")

def component(identifier,upstream,revision,spdx,credits,files,origins,notices):
    material=[]
    for name in files:
        path=HERE/name
        material.append(dict(path=str(path.relative_to(ROOT)),text=path.read_text(),
                             sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    return dict(id=identifier,upstream=upstream,revision=revision,spdx=spdx,credits=credits,
                licenseFiles=material,vendoredFiles=[],derivedComponents=origins,sourceHeaderNotices=notices)

def entries():
    mixer=component("tables-unordered-dense","https://github.com/martinus/unordered_dense",
        "v4.8.1 3234af2c03549bc85656bfd3a86993bf1cd8aef1","MIT",
        ["Copyright (c) 2022 Martin Leitner-Ankerl <martin.ankerl@gmail.com>"],
        ["ANKERL-LICENSE.txt"],
        [portion("scalar.clyth","detail::wyhash::hash(uint64_t), multiply with golden-ratio constant then xor the high and low product halves; existing native Clyth RapidHash supplies the fold","adapted scalar hash"),
         dict(path="stdlib/collections/buckets.clyth",relationship="adapted scalar hash",scope="Private scalarHash for integer key insert, rehash and query. Ordinary hash_value, record hashing and public byte hashing keep their previous definitions.",layer="production standard library"),
         portion("native.rs","same integer hash as scalar.clyth for hashbrown matched control","adapted scalar hash"),
         portion("native.cpp","v4.8.1 map/set unchanged; build-only dependency","benchmark API client")],
        ["include/ankerl/unordered_dense.h contains MIT license and credits and identifies detail::wyhash as a stripped-down implementation of wyhash."])
    wyhash=component("tables-wyhash-lineage","https://github.com/wangyi-fudan/wyhash",
        "Indirect through unordered_dense 3234af2c03549bc85656bfd3a86993bf1cd8aef1; upstream did not specify its original wyhash commit. Unlicense text verified at e4764a0b637d34d3421a7760affada9288b625a8.",
        "Unlicense",["Wang Yi and wyhash contributors"],["WYHASH-LICENSE.txt"],
        [portion("scalar.clyth","Multiply-and-fold intellectual lineage credited by unordered_dense; no additional wyhash source file integrated","indirect attribution"),
         dict(path="stdlib/collections/buckets.clyth",relationship="indirect attribution",scope="Origin of multiply-and-fold named by the upstream unordered_dense header.",layer="production standard library"),
         portion("native.rs","same scalar mixer for the matched SwissTable control","indirect attribution")],
        ["The upstream header credits https://github.com/wangyi-fudan/wyhash."])
    boost=component("tables-boost-unordered","https://github.com/boostorg/unordered",
        "boost-1.90.0 11e05a3c4c449a46819f0030e7d105fbc154d476","BSL-1.0",
        ["Copyright 2022-2025 Joaquin M Lopez Munoz.","Copyright 2023 Christian Mazakas.","Copyright 2024 Braden Ganetsky."],
        ["BOOST-LICENSE.txt"],
        [portion("group15.clyth","detail/foa/core.hpp group15 reduced hash and replicated match_word table, overflow filter, cached pow2_size_policy shift, group matching, candidate-group payload prefetch, quadratic group traversal, growth and anti-drift erase. Clyth uses bounded iteration, independent payload cleanup, a 15-row allocation per group and representationally generic typed LLVM byte compares.","modified native Clyth port"),
         portion("layout-probe.clyth","First occupied-group candidate selection, fingerprint mask, conditional payload prefetch and overflow continuation adapted from Boost.Unordered FOA. Slot and payload projection are original Clyth code.","modified native Clyth port"),
         portion("high.clyth","Upper-bit indexing and disjoint low-bit fingerprint adapted from the pow2_size_policy in Boost.Unordered; original CC displacement chain retained","storage-index adaptation"),
         portion("native.cpp","boost::unordered_flat_map/set native controls","benchmark API client")],
        ["The original copyright and BSL notice in core.hpp is retained at the head of group15.clyth."])
    emilib=component("tables-emilib2","https://github.com/ktprime/emhash",
        "e7c21567a8b28130c9ba290829f4220a50337877","MIT",["Huang Yuanbing and contributors; full upstream header and project notices attached."],
        ["EMHASH-LICENSE.txt","EMILIB2-NOTICE.txt"],[portion("native.cpp","emilib2::HashMap and HashSet (emihmap2.hpp/emihset2.hpp); build-only native controls","benchmark API client")],[])
    hb=component("tables-hashbrown","https://github.com/rust-lang/hashbrown",
        "0.17.2 838464314d0fac9e797c9dc1da99e5a4c07c54ae","MIT OR Apache-2.0",["Copyright (c) 2016 Amanieu d'Antras and hashbrown contributors."],
        ["HASHBROWN-MIT.txt","HASHBROWN-APACHE.txt"],
        [portion("native.rs","hashbrown 0.17.2 HashMap and HashSet, standard global allocator plus matched custom BuildHasher; no structural Clyth port","benchmark API client")],[])
    return [mixer,wyhash,boost,emilib,hb]

def private_notices(prefix,base,grouped):
    doc=json.loads((base/"ExternalLicenses.json").read_text())
    extra=entries()[:3 if grouped else 2]
    doc["components"].extend({k:r[k] for k in ("id","upstream","revision","spdx","credits","licenseFiles","sourceHeaderNotices")} for r in extra if r["id"] not in {known["id"] for known in doc["components"]})
    doc["components"].sort(key=lambda r:json.dumps(r,sort_keys=True,ensure_ascii=False))
    (prefix/"ExternalLicenses.json").write_text(json.dumps(doc,sort_keys=True,ensure_ascii=False,indent=2)+"\n")

if __name__=="__main__":
    out=ROOT/".build/table-study/registry-entries.json"
    out.write_text(json.dumps(entries(),indent=2,ensure_ascii=False)+"\n")
