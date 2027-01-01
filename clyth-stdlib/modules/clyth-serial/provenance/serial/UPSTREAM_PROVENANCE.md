# Implementation provenance

serial@0.2.0.

Original Clyth implementation. NativeSerialPort owns an ordinary PosixTerminal lease in the rev2 target standard library. Its termios configuration and rollback derive from the MIT Clyth serial 0.1.2 Linux adapter (linux/session.c, SHA-256 a60189fc04ff445714b23456e04d2b5376184f9e262bf8fffd54f6a092941f8a). The original Clyth SerialPort source is retained for previously provisioned worker connections. No third-party serial algorithm or library is included. The C code in tests/arm-init.c is an original test-only Linux guest harness.

## Package dependencies

This source package declares no Clyth package dependencies.

## Compiler and runtime

The compiler adds its own linked standard-library and runtime notices to compiled outputs. A source package imports these separately from the SDK.

See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.
