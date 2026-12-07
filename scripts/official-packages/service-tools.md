# Clyth native service tools 0.1.0

This optional Linux x86-64 distribution carries four tools qualified with Clyth V1.0.0 packaging revision 3. Unpack it into a user-owned directory. Executables in `bin/` run independently of a system SDK. OpenSSL 3.5.9 runs inside the RSA signing helper. The Clyth HTTPS service and its TLS protocol implementation retain their experimental status. The serial helper uses Linux device interfaces. Device permissions and physical hardware affect deployment.

- `bin/http-workers` supervises native HTTP workers.
- `bin/https-service` and `bin/tls-signer` serve the package's qualified experimental HTTPS example.
- `bin/run-signed.sh SIGNER KEY.pem SERVICE LEAF.der PORT DNS ALPN [INTERMEDIATES.der]` starts that service. Supply your own key and DER certificate chain.
- `bin/run-workers.sh HTTP_WORKERS COUNT SIGNER KEY.pem SERVICE LEAF.der PORT DNS ALPN [ISSUERS.der]` starts a supervised multi-worker service.
- `bin/serial-session` is the POSIX helper used by the serial module.

`manifest.json` identifies the exact installed bytes, licensing records and source inputs. Original notices accompany the tools in `notices/` and the upstream OpenSSL source and independent Clyth package locks accompany the reproduction scripts in `source/`. The transport embedded in the installed clythp works independently of these helpers.

From the extracted archive root, rebuild on Linux x86-64 with the qualified musl SDK, Python 3.11+, GNU make, Perl, Bash, GNU objcopy, readelf and the SDK's Zig installation:

```bash
bash source/rebuild.sh "$(command -v clythc)" "$(command -v clythp)" "$PWD/build" "$PWD/tls-cache"
```

The four reconstructed programs are under `build/tools/` and `build/service/prefix/lib/clyth/tlsserver/`. The recipe verifies all four resulting ELF hashes. The independently rebuilt worker notice includes the additional web package identity supplied by clythp. Preserve the accompanying notices when distributing either form.
