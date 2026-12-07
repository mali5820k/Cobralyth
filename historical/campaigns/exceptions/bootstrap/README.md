The compatibility source is copied byte-for-byte from the verified 2026-10-22
Core Production Optimizer source checkpoint. SHA256:
f2bba4a7cde069640b243e146b3046410fb9a2bbad77aea772c5fa22b7321ab6

It is used only to build the first compiler with a pre-exception recovery
compiler. Canonical concurrency retains typed worker failure propagation.
`exceptions/scripts/bootstrap.py` stages the compatibility source in a separate
copy, builds the current compiler implementation, then rebuilds canonical source.
It never edits the canonical tree. This does not backport exception syntax to the
Go seed or change the shipping concurrency module.
