# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- `make lint` and the CI Lint job run actionlint over `.github/workflows/`
  (pinned v1.7.13), and the shellcheck findings it reported in `ci.yml` and
  `release.yml` are fixed by quoting, not silenced (#47).

## [0.3.0-alpha] - 2026-08-15

### Added

- **network-ceremony**: `transport.ErrDKGNotImplemented`, the error that a network transport returns instead of a result.

### Changed

- **BREAKING** network-ceremony: `Participant.RunDKG` on QUIC, gRPC, Unix sockets, HTTP, libp2p and MCP returns `transport.ErrDKGNotImplemented` and a nil result. Earlier releases returned a fixed, predictable pattern with a nil error: discard any key that came from it, and see [Upgrading](docs/README.md#upgrading).
- **network-ceremony**: Connecting, joining, session info and message relay are unchanged, and `pkg/dkg` still runs the full DKG. The in-memory transport still returns a fixed test result.

## [0.2.0-alpha] - 2026-08-15

### Added

- **dkg-protocol**: `dkg.ErrEvalAtZero`, returned by `Polynomial.Eval` at zero.

### Changed

- **dkg-protocol**: The host public key checks on the encrypted DKG path return `FaultyParticipantError`, which names the participant.
- **share-refresh**: `RefreshDKGPart2` no longer runs a constant-term check that could never fail. `RefreshDKGShares` verifies each share with `VerifySecshare`, as before.

### Fixed

- **dkg-protocol**: Proofs of knowledge are no longer all zero. This also affected the `Round1Package` that `RefreshDKGPart1` publishes.
- **dkg-protocol**: A coordinator message with too few public nonces returns `FaultyCoordinatorError`. It made the participant panic before.
- **libp2p-messaging**: Messages sent back to back on one stream are no longer lost. The loss could hang a session.
- **libp2p-messaging**: `Stop` releases the libp2p host when it is called before `Start`.
- **mcp-messaging**: Submitting with an unregistered `participant_idx` is rejected. An unauthenticated remote client could make the coordinator panic with it before.
- **mcp-messaging**: The stdio transport uses stdin and stdout by default. It panicked on the first read before.
- **mcp-messaging**: A stopped server can be started and stopped again without a panic.
- **transport servers**: Concurrent `Stop` calls no longer panic on QUIC, gRPC, Unix sockets and MCP.
- **unix-messaging**: The socket has mode `0600`, which is its only access control because there is no peer authentication. Session IDs are random, and participant indexes outside the session are rejected.

### Security

- **toolchain**: The minimum Go version is 1.26.6, which fixes GO-2026-6218 and GO-2026-6090.
- **dependencies**: `golang.org/x/net` is v0.57.0, which fixes CVE-2026-46600.
- **dependencies**: CI verifies third-party modules against the Go checksum database again.
- **build**: `make trivy`, `make trivy-image` and `make vulncheck` fail when the scanner is missing or fails. They reported success before.
- **build**: Git and Docker ignore `.env`, key and certificate files.

## [0.1.1-alpha] - 2026-08-13

### Changed

- **BREAKING** dkg-protocol: `Polynomial.Eval` has an additional `error` result, and returns an error at zero instead of a panic. See [Upgrading](docs/README.md#upgrading).
- **dependencies**: Modules resolve as tagged versions, without a shared `go.work`. `go-frost` is v0.1.7-alpha.

## [0.1.0-alpha] - 2025-12-27

Initial release of go-frostdkg, a FROST-compliant distributed key generation library for threshold signatures.

### Features

- **FROST DKG**: Threshold key generation supporting Ed25519, ristretto255, Ed448, P-256, and secp256k1
- **Transports**: gRPC, REST, QUIC, libp2p, and Unix socket protocols with TLS/mTLS
- **libp2p**: DHT discovery, pubsub messaging, circuit relay, connection pooling, and Prometheus metrics
- **CLI**: Coordinator and participant commands for running DKG sessions
- **Cross-platform**: Support for Linux, macOS (Darwin), and Windows
- **Security**: gosec scanning, govulncheck, TLS 1.3 enforcement, secure file permissions
