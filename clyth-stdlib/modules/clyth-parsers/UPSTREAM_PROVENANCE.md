# Implementation provenance

Copyright (c) 2026 Muhammad H. Ali. Original Clyth work is MIT licensed. Adapted files remain subject to their upstream terms.

## [yaml/pyyaml 6.0.3](https://github.com/yaml/pyyaml/tree/49790e73684bebad1df05ef8d828fa12f685bffb)

Copyright (c) 2017-2021 Ingy döt Net and Copyright (c) 2006-2016 Kirill Simonov

Revision `49790e73684bebad1df05ef8d828fa12f685bffb` under [MIT](licenses/pyyaml/LICENSE). The [adapted source](https://github.com/yaml/pyyaml/blob/49790e73684bebad1df05ef8d828fa12f685bffb/lib/yaml/scanner.py) has SHA-256 `60433788b652690c17710460da5d91e0c753d3318fd85f5e1e42862a71f25906`.

The block scanner adapts unwind_indent, add_indent and the separation rules in scan_plain. Clyth stores node indices, rejects duplicates and retains scalar text without automatic type resolution. The single-line flow parser and UTF-8 escape decoder are Clyth additions.

## Dependencies and references

The comparison uses PyYAML 6.0.3 BaseLoader to retain scalar spelling. The Python module is test-only.

## [golang/go go1.24.0](https://github.com/golang/go/tree/3901409b5d0fb7c85a3e6730a59943cc93b2835c)

Copyright 2009 The Go Authors. All rights reserved.

Revision `3901409b5d0fb7c85a3e6730a59943cc93b2835c` under [BSD-3-Clause](licenses/go/LICENSE). The [adapted source](https://github.com/golang/go/blob/3901409b5d0fb7c85a3e6730a59943cc93b2835c/src/encoding/xml/xml.go) has SHA-256 `bb5e6efabef42dbdef1e0b1e7c47cf0b885ad72d45d709de35291732c5159f26`.

The reader adapts rawToken, attrval and text in encoding/xml. Clyth uses a stack of names and explicit event accessors. Clyth adds optional namespace expansion using scoped prefix bindings and checks for duplicate expanded names. The reader omits encodings other than UTF-8 and DTD processing.

## Dependencies and references

Python ElementTree is a test reference. No Python implementation code is shipped.

## [hukkin/tomli 2.2.1](https://github.com/hukkin/tomli/tree/73c3d102eb81fe0d2b87f905df4f740f8878d8da)

Copyright (c) 2021 Taneli Hukkinen

Revision `73c3d102eb81fe0d2b87f905df4f740f8878d8da` under [MIT](licenses/tomli/LICENSE). The [adapted source](https://github.com/hukkin/tomli/blob/73c3d102eb81fe0d2b87f905df4f740f8878d8da/src/tomli/_parser.py) has SHA-256 `f70f0b1b48c1edfc26659581d2f5576de7a30c7725e00348271076b1c1270e50`.

The parser adapts parse_key_part, parse_array, parse_value and key_value_rule for a restricted configuration syntax. Clyth uses bounded indexed storage, explicit table states and checked decimal conversion. Clyth also handles prefixed integer bases, Unicode scalars, multiline text, inline tables and arrays of tables.

## Dependencies and references

The comparison uses the Python standard library tomllib test reference. No Python implementation code is shipped.
