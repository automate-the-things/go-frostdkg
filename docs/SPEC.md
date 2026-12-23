# go-frostdkg specification

> **Status: NORMATIVE** · Scope: go-frostdkg · Last verified: 2026-12-23
> Conflicts with this document are defects. Fix them here first.

## Purpose

go-frostdkg is a Go library and command-line tool for FROST distributed key generation.
A group of participants creates a threshold key without any one of them holding the whole secret.
Layer: a standalone application on top of the go-frost library, outside any larger stack.
Consumers: Go programs that import the packages, and operators of the `frostdkg` command. No first-party project imports it.

## Boundaries

- Owns the DKG protocol: its rounds, certificate, host keys, share refresh and share repair.
- Owns the message layer that carries DKG messages between a coordinator and participants.
- Owns the `frostdkg` command.
- Never implements ciphersuites or group arithmetic. go-frost owns them.
- Never returns made-up key material from a network transport. `RunDKG` returns `ErrDKGNotImplemented` until the ceremony is wired in.
- The `memory` transport is a test double. Its output is placeholder data, never a key.

## Features

| Feature | Status | Requirements | Detail |
|---|---|---|---|
| dkg-protocol | shipped | Run the SimplPedPop, EncPedPop and full DKG rounds as Go functions. The caller carries the messages. DKG messages must travel over confidential, authenticated channels and the coordinator must be trusted. Reject an invalid proof of possession or an invalid share. | [dkg/](dkg/) |
| ciphersuites | shipped | Run the protocol with Ed25519, Ristretto255, Ed448, P-256 and secp256k1. Provide a signer for each. | [dkg/](dkg/) |
| certeq | shipped | Each participant signs the shared transcript. The certificate holds every participant's signature. Reject a certificate with an invalid signature. | [certeq/](certeq/) |
| host-keys | shipped | Provide a host-key interface for ECDH and signing, and a software implementation. Seal the software key's secret in memory. Hardware-backed keys are supplied by the caller through the interface. | [host-keys/](host-keys/) |
| share-refresh | shipped | Replace the shares of an existing group without changing the group public key. Provided as Go functions. | [dkg/](dkg/) |
| share-repair | shipped | Rebuild one participant's lost share with help from other participants. Provided as Go functions. | [dkg/](dkg/) |
| message-serialization | shipped | Encode transport messages as JSON, MessagePack, CBOR, YAML, BSON or TOML. | [dkg-transports/](dkg-transports/) |
| transport-tls | shipped | Use TLS 1.3 for gRPC, HTTP and QUIC. Verify client certificates when a CA file is set. | [dkg-transports/](dkg-transports/) |
| grpc-messaging | shipped | Join participants to a session, send session information and relay messages over a gRPC stream. Does not run a ceremony. | [dkg-transports/](dkg-transports/) |
| unix-messaging | shipped | Join, send session information and relay messages over a local Unix socket. Restrict the socket file to its owner. Does not run a ceremony. | [dkg-transports/](dkg-transports/) |
| quic-messaging | shipped | Join, send session information and relay messages over QUIC. Refuse to start a server without a certificate and key. Does not run a ceremony. | [dkg-transports/](dkg-transports/) |
| libp2p-messaging | shipped | Join, send session information and relay messages over libp2p streams. Require Noise or libp2p TLS. Does not run a ceremony. | [dkg-transports/](dkg-transports/) |
| peer-discovery | shipped | Advertise and find sessions, coordinators and ciphersuite peers through a libp2p DHT. Off by default. Library only: the coordinator, participant and command do not use it. | [peer-discovery/](peer-discovery/) |
| libp2p-relay | shipped | Offer circuit relay as a libp2p host option. Off by default. | [dkg-transports/](dkg-transports/) |
| libp2p-connection-pool | shipped | Offer connection pooling as a libp2p host option. Off by default. | [dkg-transports/](dkg-transports/) |
| libp2p-qos | shipped | Offer bandwidth and priority control as a libp2p host option. Off by default. The coordinator and participant do not use it. | [dkg-transports/](dkg-transports/) |
| libp2p-pubsub | shipped | Provide a GossipSub manager that the caller creates. The coordinator and participant do not use it. | [dkg-transports/](dkg-transports/) |
| libp2p-metrics | shipped | Provide Prometheus metrics that the caller creates. The coordinator and participant do not record them. | [dkg-transports/](dkg-transports/) |
| fips-build | shipped | Build and test the module with the Go FIPS 140-3 module enabled on every CI run. No FIPS binary is released. | none |
| release-artifacts | shipped | On a version tag, build binaries for Linux, macOS and Windows on amd64 and arm64, each with a SHA-256 file. Build a container image and scan it before it is published. | none |
| participant-identity | in progress | Bind each participant index to an authenticated identity at join. Reject a message whose sender index is not the joined one. libp2p does this; gRPC, Unix and QUIC do not. | [dkg-transports/](dkg-transports/) |
| transport-key-enforcement | in progress | Refuse to run a network transport without transport keys. The QUIC server and the command do this. The gRPC and HTTP packages fall back to plaintext. | [dkg-transports/](dkg-transports/) |
| http-messaging | in progress | Join, send session information and collect round messages over HTTP. Deliver each participant its own round 2 data and return the final certificate. Those last two are not built. | [dkg-transports/](dkg-transports/) |
| mcp-messaging | in progress | Offer the session steps as JSON-RPC tools over stdio or HTTP. Return a real certificate and result. Both are placeholders in the code. The command does not offer this transport. | [dkg-transports/](dkg-transports/) |
| cli | in progress | Start a coordinator, join as a participant, generate certificates, check a key-share file and manage a config file. Finish a ceremony and write the key share. Read settings from the config file. Those last two are not built. | [dkg/cli.md](dkg/cli.md) |
| network-ceremony | planned | Run the full DKG over each network transport. DKG messages must travel over confidential, authenticated channels and the coordinator must be trusted. Return the same result as the protocol engine. Return an error, never key material, when a ceremony does not finish. | [dkg-transports/](dkg-transports/) |
| stream-shutdown | planned | Let a server stop while a participant stream is idle. | [dkg-transports/](dkg-transports/) |
| quic-reconnect | planned | Let a QUIC client connect again after it disconnects. | [dkg-transports/](dkg-transports/) |
| ciphersuite-resolution | planned | Resolve ciphersuites through go-frost's suites package instead of a local table. | [dkg/](dkg/) |
| build-tags | planned | Make the build and test targets honour `GO_BUILD_TAGS`. | none |
| ci-templates | planned | Keep the CI workflows current with their templates. | none |
| docs-match-main | in progress | The SPEC statuses, every docs/<feature>/ folder, the README, the API and SDK reference and the operator guides describe what main does today (#128) | none |
| sbom | planned | Signed CycloneDX SBOM per released artifact; licence check on every PR against an allowlist (#125) | none |

## Interfaces

- SDK: Go packages `pkg/dkg` (protocol) and `pkg/transport` (messaging). See [reference/](reference/README.md) and the [user guide](dkg/user.md).
- CLI: `frostdkg` with `coordinator`, `participant`, `certgen`, `verify`, `config` and `version`. See [dkg/cli.md](dkg/cli.md).
- API transports: gRPC, Unix socket, HTTP, QUIC and libp2p from the command or the SDK; MCP from the SDK only. See [dkg-transports/](dkg-transports/).

## Release criteria

- No release-candidate milestone is open, so no approved criteria exist yet.
