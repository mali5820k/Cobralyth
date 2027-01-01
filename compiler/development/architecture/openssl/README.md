# OpenSSL in Clyth v1.1.0

The Linux SDK links the original OpenSSL 4.1.1 libssl and libcrypto archives. The [upstream release](https://github.com/openssl/openssl/releases/tag/openssl-4.1.1) is Apache-2.0 licensed. The unmodified release archive has SHA-256 `cb6a1080edd2f71fd0cf785d57df479fe67998aa166151f407cb50e50db8fc62`. [notice.json](notice.json) records the license, origin and exact source. The installed SDK stores the source notices under `lib/clyth/clythp/share/licenses/clythp`. The driver includes a conservative license companion even when a particular application links no OpenSSL objects.

## Build and update

The architecture build calls [provider.py](provider.py) with the SDK target compiler, a Linux musl target triple and an output directory. It builds the pinned source with Perl, Make and the bundled Zig toolchain. GNU ar creates the small adapter archive. A cache under `.build/openssl-4.1.1` stores separate targets. Use a new `CLYTH_OPENSSL_BUILD` directory for a clean build. The package manager checks the resulting libraries against the staged SDK. No runtime system libssl or helper process is needed.

For an upstream update, replace the archive, header version guard, notice, hash and target feature together. Build from a clean directory. Check the peer tests, deadlines, client certificates, upstream recipes, license companions and package manager on each platform. Rebuild all statically linked applications to pick up a fix.

## Responsibility for a connection

OpenSSL handles the TLS state machine, cryptography, certificate path building, peer identity and alerts. Clyth application connections require TLS 1.3. The package manager retains its HTTPS negotiation policy and system roots. The application must supply trusted roots, the expected name and an accurate verification time. The adapter does not fetch revocation data. The separate Clyth signature, record and X.509 routines have independent tests. They do not run the c-openssl handshake.

The trusted prelude owns `SSL_CTX` and `SSL` through private handles. Ordinary source cannot invoke the raw operations. An active session holds its own descriptor reference so a closed handle cannot be reassigned underneath it. Setup allocates OpenSSL state, prepares credentials and duplicates the descriptor once. `SSL_free` closes the private descriptor. The transport releases the original. The server reuses its configured context. Configure the identity before the first connection.

The read and write adapter passes the caller's byte address, offset and count directly to libssl. The stream checks extents and accounts for timeout and partial progress. OpenSSL buffers and encrypts records internally. `readInto` uses an existing buffer. The convenience method returning a new `SecretBytes` allocates that result. These operations have different costs. A clean close requires close_notify. An interrupted record is an error.

## Repeat the focused comparison

From the repository root, set `SDK` to the extracted x86-64 SDK and `OSSL` to the matching target build's `prefix` directory. Use Python 3 with TLS 1.3, the OpenSSL command line for disposable certificates and a fresh working directory.

```sh
set -eu
src="$PWD/compiler/development/architecture/openssl"
driver=$(realpath "$SDK"/lib/clyth/releases/*)
mkdir -p .build
cd "$(mktemp -d "$PWD/.build/openssl-comparison.XXXXXXXX")"
"$SDK/bin/clyth" build "$src/write.clyth" --emit-llvm sender.ll -o sender
"$driver/libexec/zig-c.sh" -O2 -s -g0 -I"$OSSL/include" "$src/direct.c" \
    "$driver/lib/openssl/libssl.a" "$driver/lib/openssl/libcrypto.a" \
    "$driver/lib/allocator.o" -o direct
python3 -B "$src/compare.py"
```

The two senders use the same handshake setup, TLS library, record size and retry rules. The control calls SSL_write directly. Each timed loop runs after 512 warm-up writes. Each of 16 trials per sender writes 16,384 records of 1,024 bytes. A loopback receiver checks the hash of all plaintext and orderly closure. The measurement excludes connection setup and measures the write loop including kernel scheduling and receiver backpressure. It cannot establish a universal cost per function call.

To run the selected upstream recipes on a host with a C toolchain and Perl, extract the original archive into a fresh directory, enter it and run

```sh
./Configure linux-x86_64 no-shared no-docs --prefix="$PWD/local" --openssldir=/etc/ssl
make -j4
make test TESTS='test_ssl_new test_sslapi test_tls13* test_x509 test_verify'
```

This tests the host reference build. The SDK uses the target build options in [build.sh](build.sh). The installed peer tests are separate.

## Select a binding

Strings and collections are available directly. Import each module whose API you call.

* `c-openssl` supplies the TLS 1.3 transport for HTTPS and a one-shot EVP interface. It includes key agreement, authenticated encryption, SHA-2, HMAC, PBKDF2, HKDF and RSA-PSS.
* `c-crypto` uses Mbed TLS 3.6.7 SHA-256 and Monocypher 4.0.2 BLAKE2b-256, X25519 and IETF ChaCha20-Poly1305. The SDK builds the original files from `primitive-sources.tar.gz`. The pinned source list, licenses and author information are in the c-crypto module and in the compiler license inventory. Both bindings share a C dispatcher. An EVP-only application therefore carries the primitive notices too.
* `clyth-tls` offers the separate native Clyth protocol and primitive implementations. Its client has a more restricted certificate profile. It never serves as a fallback on OpenSSL failure. This code has no independent professional security audit. For sensitive applications the project recommends the upstream bindings.

## ThinLTO for a binding group

On Linux x86-64 use the SDK's Zig compiler to emit ThinLTO bitcode for a group of C files. LLD optimizes those units together and emits one relocatable ELF object. The normal driver still checks its ABI. Clyth code, separately compiled modules, upstream OpenSSL, musl and the allocator keep their usual compilation settings. This scope allows cross-file optimization within the group. It cannot inline through a precompiled library boundary.

Start in the compiler checkout. Set `SDK` to an absolute path. Use two or more related C source files for your own group. Include any required license companions with `--notice FILE`. The tool also accepts repeated `--include DIR` options. The output path must be unused.

```sh
src="$PWD/compiler/development/architecture/openssl"
mkdir -p .build
work=$(mktemp -d "$PWD/.build/binding.XXXXXXXX")
python3 -B "$src/binding-lto.py" --sdk "$SDK" -o "$work/native.o" helper.c binding.c
"$SDK/bin/clyth" build main.clyth --link-object "$work/native.o" -o "$work/app"
```

For a repeatable SDK comparison, use the following instead of the two build commands above. The setup can take several minutes on the first run. It needs the provider prerequisites and a working loopback interface. The tool checks the ordinary OpenSSL archives against the SDK before emitting a replacement binding group.

```sh
python3 -B "$src/binding-lto.py" --sdk "$SDK" --providers -o "$work/providers.o"
python3 -B "$src/compare-lto.py" "$SDK" "$work/providers.o" "$work/comparison"
```

Inspect `comparison/results.json`. Each variant gets one warm-up build followed by six timed application builds with a warm toolchain cache. These exclude the one-time group build. The digest test compares a checksum for 50,000 batches of three 256-byte hashes against Python hashlib. The loopback TLS test compares the two Clyth senders using the same verified write workload as above. Both tests alternate order over 16 measured trials. ThinLTO is an explicit build choice. Validate the result on your own code and hardware before using it.

## Check the Linux providers

On Linux x86-64, install `qemu-aarch64-static` and `qemu-arm-static` and build the host SDK. From the compiler checkout run

```bash
bash compiler/development/architecture/openssl/verify-providers.sh \
    dist/clyth-1.1.0 .build/provider-checks
```

Each executable creates an OpenSSL client context, selects TLS 1.3 as the minimum, then passes the bytes `abc` through the SDK adapter and compares all 32 digest bytes. The ARM32 target is `arm-linux-musleabihf`. This checks the archive, calling convention and pointer conversion on that ABI. It does not qualify a full 32-bit SDK or exercise a network handshake.
