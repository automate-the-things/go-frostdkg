# FIPS build

> **Status: NORMATIVE** · Scope: building and testing with the Go FIPS 140-3 module · Last verified: 2026-12-27
> Conflicts with this document are defects. Fix them here first.

CI builds and tests this module with the
[Go Cryptographic Module](https://go.dev/doc/security/fips140) in FIPS 140-3
mode. The job shows that the code compiles and its unit tests pass in that mode.
**It is not a certification or a compliance claim, and no FIPS binary is
released.**

## What CI runs

The `fips` job in [ci.yml](../../.github/workflows/ci.yml) sets two variables for
every step:

| Variable | Value | Effect |
|----------|-------|--------|
| `GOFIPS140` | `latest` | Build time. Uses the module source in the Go toolchain itself, and makes binaries start in FIPS mode |
| `GODEBUG` | `fips140=on` | Run time. Turns FIPS mode on, including for the test binaries |

It then runs:

```bash
go build ./...
go test -count=1 -timeout=900s ./...
```

`CI Gate` depends on this job. The job does not use the race detector, and it
leaves out tests behind a build tag, such as `integration`. The other CI jobs and
the release workflow do not set either variable.

## Run it locally

Use the Go version in [go.mod](../../go.mod) or later. No Make target covers
this.

```bash
export GOWORK=off GOFIPS140=latest GODEBUG=fips140=on
go build ./...
go test -count=1 -timeout=900s ./...
```

`GOWORK=off` matches the Makefile and ignores any `go.work` file around your
checkout. Unset the variables, or use a new shell, before you do a normal build.

To build the CLI in FIPS mode for your own testing:

```bash
GOFIPS140=latest make build-cli
go version -m ./bin/frostdkg | grep -i fips140
```

The second command shows the FIPS settings recorded in the binary. A binary built
this way starts in FIPS mode without `GODEBUG`. A normal binary enters it when
started with `GODEBUG=fips140=on`. The mode cannot change while the program runs.

## What it does not mean

- **No validated module version is selected.** `latest` is the current toolchain
  source. Go selects a frozen version only with other `GOFIPS140` values, which
  this project does not build or test.
- **Non-approved algorithms still work.** `fips140=on` does not block them.
  `fips140=only` does, but Go does not intend it for production, and this project
  does not test it.
- **Not all cryptography here runs inside the Go module.** The DKG group
  arithmetic comes from the `go-frost` ciphersuites, and libp2p can secure its
  connections with Noise. Both come from modules outside the Go standard library,
  listed in [go.mod](../../go.mod). FIPS mode does not validate them.
- **No ciphersuite is refused.** All five stay available in FIPS mode. Choosing
  `FROST-P256-SHA256-v1` does not make a deployment compliant.

## What changes in FIPS mode

No code in this repository checks for FIPS mode, so it adds no flag, error or log
line. The differences come from the Go standard library.

### TLS

The gRPC, HTTP and QUIC transports share one
[TLS configuration](../../pkg/transport/tls/config.go). It requires TLS 1.3 and
sets no cipher suites, key exchanges or signature algorithms, so Go's own limits
apply. In FIPS mode Go limits TLS 1.3 as follows:

| Setting | Allowed | Not allowed |
|---------|---------|-------------|
| Cipher suites | AES-128-GCM, AES-256-GCM | ChaCha20-Poly1305 |
| Key exchange | P-256, P-384, P-521, and hybrids with ML-KEM such as X25519MLKEM768 | X25519 on its own |
| Certificate keys | ECDSA on P-256, P-384 or P-521; Ed25519; ML-DSA; RSA of 2048 bits or more | RSA below 2048 bits |

A peer that offers only options from the last column cannot connect. Both
`frostdkg certgen` key types, `ecdsa` (P-256) and `ed25519`, are allowed.

### Self-tests and key generation

The Go module checks its own integrity at startup and tests algorithms at startup
or first use. It also tests each new key pair, which can make key generation
slower.

## Rules for changes

- Leave cipher suites, curves and signature algorithms unset in
  `pkg/transport/tls`, so that Go's FIPS limits keep working.
- Unit tests must pass with and without FIPS mode. Do not write a test that needs
  X25519 on its own or ChaCha20-Poly1305 in TLS.

## Related pages

- [Security policy](../security.md)
- [DKG engineering reference](../dkg/engineering.md)
- [Release files and builds](../release-artifacts/user.md)
