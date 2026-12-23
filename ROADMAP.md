# go-frostdkg roadmap

> **Status: REFERENCE** · Scope: go-frostdkg · Last verified: 2026-12-23
> Features and their requirements are in [docs/SPEC.md](docs/SPEC.md).

## Mission

FROST distributed key generation for Go, built on the go-frost library.
The protocol engine works as a library today. The network transports carry messages but do not run a ceremony.
It is a standalone project outside any larger stack.

## Milestones

- No milestone is open. No target or date is set.

## Complete

- **dkg-protocol** — all DKG rounds available as Go functions — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **ciphersuites** — five ciphersuites with signers — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **certeq** — transcript certificate signed by every participant — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **host-keys** — host-key interface with a software implementation — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **share-refresh** — new shares for the same group key — [v0.2.0-alpha](../../releases/tag/v0.2.0-alpha) — done
- **share-repair** — a lost share rebuilt with help from others — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **message-serialization** — six message encodings — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **transport-tls** — TLS 1.3 for gRPC, HTTP and QUIC — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **grpc-messaging** — session join and message relay over gRPC — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **unix-messaging** — session join and message relay over a local socket — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **quic-messaging** — session join and message relay over QUIC — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **libp2p-messaging** — session join and message relay over libp2p — [v0.2.0-alpha](../../releases/tag/v0.2.0-alpha) — done
- **peer-discovery** — DHT discovery as a library option — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **libp2p-relay** — circuit relay as a host option — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **libp2p-connection-pool** — connection pooling as a host option — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **libp2p-qos** — bandwidth and priority control as a host option — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **libp2p-pubsub** — GossipSub manager for callers — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **libp2p-metrics** — Prometheus metrics for callers — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done
- **fips-build** — CI builds and tests in FIPS mode — on main, not in a release — done
- **release-artifacts** — binaries with checksums and a container image — [v0.1.0-alpha](../../releases/tag/v0.1.0-alpha) — done

## Now

- **participant-identity** — participant identity set at join — [#46](../../issues/46) — open
- **participant-identity** — sender index bound to that identity on every transport — [#40](../../issues/40) — open
- **transport-key-enforcement** — transport keys fail closed — [#40](../../issues/40) — open
- **docs-match-main** — documentation describes what main does — [#128](../../issues/128) — open

## Next

- **http-messaging** — per-participant round 2 data and a real certificate — release-readiness checklist, no issue — open
- **mcp-messaging** — real certificate and result in place of placeholders — release-readiness checklist, no issue — open
- **cli** — a finished ceremony writes a key share, and config settings are read — release-readiness checklist, no issue — open

## Later

- **network-ceremony** — the DKG runs over each network transport — release-readiness checklist, no issue — open
- **stream-shutdown** — an idle participant stream observes shutdown — [#63](../../issues/63) — open
- **quic-reconnect** — a QUIC client reconnects after Disconnect — [#54](../../issues/54) — open
- **ciphersuite-resolution** — go-frost's suites package resolves ciphersuites — [#55](../../issues/55) — open
- **build-tags** — make targets read `GO_BUILD_TAGS` — [#92](../../issues/92) — open
- **ci-templates** — CI templates current — [#122](../../issues/122) — open
- **sbom** — signed SBOM per artifact and a licence check — [#125](../../issues/125) — open

## Future

None.

## Dependencies

- Upstream: go-frost, pinned v0.3.1-alpha.
- Upstream: go-libp2p v0.47.0, go-libp2p-kad-dht v0.38.0, go-libp2p-pubsub v0.15.0, quic-go v0.60.0, grpc v1.83.2.
- Downstream: none.
- Standards watch: no draft standard is pinned. The code follows RFC 9591, which is final. The BIP FROST DKG design is a reference with no pinned revision.
