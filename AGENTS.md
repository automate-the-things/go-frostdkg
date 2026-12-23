<!-- MIRROR: CLAUDE.md has the same body as this file. Edit both together. -->

# go-frostdkg: guide for coding agents

> **Status: NORMATIVE** · Scope: go-frostdkg · Last verified: 2026-12-23
> Conflicts with this document are defects. Fix them here first.

go-frostdkg is a Go library and CLI for FROST distributed key generation (DKG).
A group of participants creates a threshold key, and no one ever holds the whole
secret. The ciphersuites (Ed25519, ristretto255, Ed448, P-256, secp256k1) come
from [go-frost](https://github.com/jeremyhahn/go-frost). Versions are in
[go.mod](go.mod).

## What works and what does not

- `pkg/dkg` runs a full DKG when the caller carries the messages.
- **No network transport completes a DKG**, and so neither does the CLI. On gRPC,
  Unix sockets, HTTP, QUIC, libp2p and MCP, `RunDKG` ends in
  `transport.ErrDKGNotImplemented`.
- `pkg/transport/memory` is a test double with fixed output. Never use its result
  as a key.

Do not write code, tests or docs that suggest otherwise.

## Layout

| Path | Contents |
|---|---|
| `cmd/frostdkg` | The CLI |
| `pkg/dkg` | The protocol: VSS, proofs of possession, share encryption, CertEq, host keys, refresh, repair |
| `pkg/transport` | Transport interfaces, messages, serializers, errors |
| `pkg/transport/{grpc,http,quic,libp2p,mcp}` | Network transports. `grpc` also serves Unix sockets |
| `pkg/transport/memory`, `pkg/transport/tls` | Test double; TLS helpers |
| `pkg/transport/grpc/proto` | `dkg.proto` and its generated `*.pb.go`. Do not edit generated files by hand |
| `test/integration`, `test/testvectors` | Integration tests; test vectors |

## Commands

| Task | Command | Notes |
|---|---|---|
| Format | `make fmt` | `make fmt-check` only checks |
| Lint | `make lint` | `go vet`, `golangci-lint`, `actionlint`. Needs the `actionlint` version pinned in the Makefile |
| Build | `make build-cli` | Writes `bin/frostdkg`. `make check` compiles all packages |
| Unit tests | `make test` | Race detector on, no build tags |
| One package | `make test-dkg` | Also `test-cli`, `test-tls`, `test-libp2p` |
| Integration tests | `make integration-test` | `./test/integration/...` in Docker |
| All tagged tests | `make integration-test-local` | Every package with the `integration` tag, no Docker |
| Coverage | `make coverage` | Writes `coverage/coverage.html`. CI requires at least 60% in total |
| Security | `make security` | `gosec`, `govulncheck`, `go mod verify`, `trivy` |
| Before a pull request | `make ci-fast` | Format check, lint, security, unit tests, build. No Docker |

Install `golangci-lint`, `actionlint`, `gosec`, `govulncheck` and `trivy` yourself.
A missing tool fails its target.

`gosec` rule G115 (integer overflow) is excluded, so review every new narrowing
conversion by hand. The Makefile gives the reason for each exclusion.

## Build tags

| Tags | Effect |
|---|---|
| none | Unit tests, and `test/integration/integration_test.go`, which has no tag. `make test` leaves that file out |
| `integration` | Adds all tests in `pkg/transport/http`, most in `pkg/transport/quic` and `pkg/transport/libp2p`, `cmd/frostdkg/cli_test.go`, and the tests in `test/integration/api` and `test/integration/libp2p` |
| `integration pkcs11` | Also adds `test/integration/pkcs11`, a scaffold in which most tests skip. Run it with `make integration-test-pkcs11` |

Each make target sets its own tags; no variable changes them. `make test`,
`make lint` and `make coverage` set none, so they skip the tagged files. After a
change to a transport or the CLI, also run `make integration-test-local`. To lint
tagged files, run `golangci-lint run --build-tags integration ./...`.

## Standards first

Where a published standard covers a feature, implement the standard. Do not design
a replacement. [docs/reference/](docs/reference/README.md) lists the standards this
project uses. Before you implement from a standard, add it there with its exact
revision. If you use a draft, pin one revision. Name the standard and section in
the code and the tests.

RFC 9591 covers FROST signing and defines no DKG. The DKG here is a separate
protocol and does not claim to interoperate with ChillDKG.

## Secrets

Shares, host secret keys, session randomness, polynomial coefficients and seeds are
secret. Follow the existing code, and see [docs/security.md](docs/security.md):

- Keep long-lived secret bytes in a `secmem.SecretBytes`, not a `[]byte` field.
  Read them only inside `secmem.WithSecret`, and do not keep the slice.
- `SoftwareHostKey` seals a copy of the key it is given. The caller must wipe its
  own slice, and any copy that `SecretKey()` returns, with `dkg.ZeroBytes`.
- Wipe temporary buffers and scalars with `defer`, so that error paths wipe them too.
- The caller owns a `HostKey`. DKG state only borrows it, so a state's `Zeroize`
  must not destroy the key.
- Wipe a DKG output with `output.ZeroizeWithGroup(cs.Group())`. Plain `Zeroize`
  only drops the reference to the share.
- Never log or print a secret, or put one in an error message. Generate randomness
  with `crypto/rand` and never reuse it.

Report a vulnerability privately, as [docs/security.md](docs/security.md) describes.
Do not open a public issue for one.

## Documentation

Start at [docs/README.md](docs/README.md). [Architecture](docs/architecture.md)
explains the design, [DKG engineering](docs/dkg/engineering.md) the protocol code,
and [Integration tests](test/integration/README.md) the test suites. When behaviour
changes, update the matching page and [CHANGELOG.md](CHANGELOG.md) in the same pull
request.
