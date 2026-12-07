# Earlier benchmark campaigns

The [source archive](campaign-sources.tar.gz) keeps the original paths, scripts, workloads, links and license notices. Its [checksum](SHA256SUMS) was checked against the archived inputs before the old active directories were retired. The current build uses the language sources and runners in [benchmarks](../../benchmarks/README.md).

| Earlier area | Current use or unique evidence retained |
|---|---|
| Production collection matrix, lookup and managed-record comparisons | One implementation per language under `benchmarks/{c,clyth}/matched/`. Timing, independent access probes, allocator counters, code-generation comparisons and relocation diagnostics live under `benchmarks/harness/matched/`. |
| Release lab and H2O inline control | Maintained release kernels live under the language-specific `kernels/` folders. The native inline server lives under `benchmarks/c/h2o/`. The standalone yyjson controls used by the ecosystem tests live under the C and Clyth `json/` folders. The archive retains lab plans, compiler builds and load tools. |
| Map, collections_cc_vs_clyth, sequences_sets, run.py, report.py | Earlier table strategies, FFI control, generated workloads, reports and raw-CSV readers. The current comparable release operations use the matched runner. |
| codegen_oracle, core_ir, compiler_primitives, container_metadata | Prior LLVM bodies and assembly baselines, type tags, hash observation and metadata experiments. These are forensic inputs tied to earlier compiler versions. |
| native_rapidhash, primitive_baseline, lto_ffi | Historical hash, owner-pointer-array, profiler and cross-language link experiments with distinct algorithms or ABIs. |
| tools, workloads, vendor | Original scalar drivers, managed fixtures and report-asset attribution used by the retired campaigns. |

For inspection, run `tar -tzf historical/benchmarks/campaign-sources.tar.gz`. To replay an old command, extract into a **separate checkout** of the corresponding historical compiler. Extraction overlays the earlier benchmark paths. Published measurement records retain the names used at measurement time. Some older tools also require the corresponding compiler distribution and external toolchains.

[Original HTTP/2 qualification inputs](h2-qualified.json) identifies old servers under their recorded release and source paths. New server builds write their own provenance alongside the binaries.

## Historical comparison boundaries

`operation-boundaries.tar.gz` preserves the three original language applications, the diagnostic patch, the helper and the driver under their original relative paths. The 12-block experiment deliberately changed C optimization boundaries. Its raw samples remain available for forensic reproduction. Public comparisons use ordinary optimized C. Extract this archive under a fresh project-local directory and pass its `benchmarks` directory to the append comparison's `--sources` option to measure the original applications.

The `materialization-controls.tar.gz` archive retains the former C managed-record controls with inline assembly barriers and the diagnostic substring implementation with forced function boundaries. Their historical timings remain attributable to those exact sources. Current runs allow the native compiler to elide copies and inline or specialize calls under its ordinary as-if rule.
