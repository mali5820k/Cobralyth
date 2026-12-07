# Reading Clyth diagnostics

Run `clythc check FILE --diagnostic-format text` for an annotated excerpt. Each entry starts at the left margin. Its indented location and underline mark the primary source range. Indented notes explain related declarations or events. Hints describe alternatives. A suggestion shows a specific edit and previews the resulting source line. The final line counts errors.

`clythc check FILE` emits schema-version-1 JSON. A file URI and a half-open range identify the source, using zero-based lines and UTF-16 columns. Text output displays one-based source coordinates. Tabs use four-column stops in excerpts. TTY output colors the severity labels and underlines. Set `NO_COLOR` for plain text. Color carries no information required to read a diagnostic.

## Errors

| Code | Contract |
|---|---|
| CLY1000 | Other frontend rejection. The message gives the reason. |
| CLY1001–CLY1003 | Invalid literal, syntax or delimiter pairing. The token pass can report independent unmatched closers together. |
| CLY1101–CLY1104 | Incompatible types, unresolved name or member, access visibility, or literal outside the destination range. |
| CLY1201 | The compilation needs a local module archive binding. A bound module must also be imported to use its declarations. |
| CLY1301 | Generic arguments do not match the declaration. |
| CLY1401–CLY1403 | Copyable, key hash/equality, or indexing requirements. |
| CLY1501–CLY1502 | Unreachable statement or duplicate declaration. |
| CLY2101–CLY2104 | Invalidated view, invalid transfer, missing live backing, or invalid construction. |
| CLY2201–CLY2205 | Concurrent loan conflict, unverified worker effects, join ownership, routine argument/result contract, or invalid launch context. |
| CLY2301 | Nominal exception category or leaf resolution. |
| CLY2401–CLY2403 | Iteration, membership, or fixed-extent operation. |
| CLY2501–CLY2502 | Trusted native boundary or compiler-reserved operation. |

CLY2101 names the view used after destruction. The related locations mark its declaration, invalidation and, for direct element borrows from a named owner, the owner's declaration. Keeping the owner alive preserves future mutations through the view. Changing the declaration to an independent copy changes which object receives those mutations and may allocate.

Name suggestions use visible declarations and a single unambiguous spelling edit, including adjacent transposition. A suggested identifier changes which declaration the program refers to. Review that choice. The language server rechecks the edit against current open project buffers before offering it. Fixes carry document versions; they are never applied automatically.

## Warnings and remarks

CLY3101 warns about a shadowed binding. CLY3102 identifies an unused local when the checker can establish absence of a later reference within its inspection window. Its initializer still executes. CLY3103 identifies an explicit narrowing cast of a known integer literal outside the destination range. CLY3301 identifies a catch shadowed by an earlier category. Use `--warnings-as-errors` to make warnings fail a build, or `--disable-warning CODE` for an individual warning. Warning suppression cannot suppress a language error.

Use `--optimization-remarks` to request compiler decisions with source witnesses. KITE4001 reports reuse of a validated lookup, KITE4002 locality-aware clone construction, KITE4003 frame placement of a descriptor, KITE4004 elimination of a covered index check, KITE4005 argument snapshot elision, and KITE4006 concrete generic specialization. Frame placement of a descriptor says nothing about separate backing allocations.

Semantic checking generally stops at the first rejected contract. Correct the primary error and check again. Compiler metadata is available through `clythc --metadata`.
