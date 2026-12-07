# OG acceptance contracts

`language/cases.json` identifies executable source fixtures. All 34 compile and
return 0 under the verified pre-OG recovery compiler. These are observable data,
cleanup and lifetime comparison controls, not proof that a new OG build is using
OG. The OG runner additionally requires both compiler selection evidence and the
OG-only runtime marker, and rejects known MECC1.x RC implementation patterns.
A missing or unsupported OG path is FAIL, never a successful compile-only lane.

Cases cover local static ownership, unique results, explicit value copies,
nested owning containers, growth/replacement, minimal promotion/split isolation,
borrow cycles, secondary indexes, exceptional cleanup, old/new callback generations,
queue round trips, alias assignment-order independence, constructor publication,
scalar/managed/pointer thread results and runtime-created strings.

The static_scalar work() body must contain zero direct runtime ownership calls.
This check is a codegen oracle, not a timing benchmark. Dynamic cases must retain
exactly one owner and pass the native runtime invariant suite; source-level exit 0
and a runtime marker alone do not prove that condition.

Run `og/scripts/validate_language.py --compiler ... --zig ... --work ...`.
Add `--baseline ...` for same-source 1.x correctness controls. Runtime logs and
kept build trees remain in the supplied external work directory, not checkpoint
source. Summary JSON is in that work directory.

`og/scripts/validate_h2.py` builds the same minimal H2 plaintext handler as the
prior matched lab. It checks headers, pending HPACK eviction, reentrant socket
completion, pipeline16 correctness, four repeated connect/close stress rounds,
and graceful shutdown. It is a correctness driver, not a throughput benchmark.
Do not benchmark until compiler/Core and OG runtime correctness are green.

Metrics must distinguish compile-time Entity/socket classifications from dynamic
executions. Static Entities/request and static borrows/request require test-only
instrumentation of their executed source/IR sites; dividing static site counts by
requests is invalid. Diagnostic event totals are not owner counters or RC.

`paired_h2.py` defaults to PLAN_ONLY and runs only with explicit `--execute`. It
reuses the inherited five-pair pipelined diagnostic unchanged. Timed binaries
are uninstrumented. Separate accounting builds enable static event emission,
reuse the native allocation interception control, and subtract N from 2N request
totals. A zero static event count without accounting enabled establishes nothing
about static coverage. The comparison is production MECC 1.x versus OG; it is not
an upstream-C parity or saturation result.
