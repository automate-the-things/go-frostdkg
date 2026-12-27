# Architecture Overview

> **Status: REFERENCE** · Last verified: 2026-12-27
> As-built structure of go-frostdkg: the CLI, `pkg/dkg` and `pkg/transport`.

go-frostdkg is a Go implementation of FROST distributed key generation (DKG),
inspired by [ChillDKG](https://github.com/BlockstreamResearch/bip-frost-dkg).
It has two parts:

- **The protocol engine**, `pkg/dkg`. It runs the full DKG as function calls.
  The caller moves the messages between parties.
- **The transport layer**, `pkg/transport`. It connects a coordinator and
  participants and relays messages.

**The two parts are not connected.** No network transport completes a DKG.
`RunDKG` on gRPC, HTTP, QUIC, Unix sockets, libp2p and MCP ends in
`transport.ErrDKGNotImplemented`. Only the in-memory transport returns a result.
It is a test double, and its output is fixed, not a real key. To generate keys,
call `pkg/dkg` directly.

## System Architecture

```
┌──────────────────────────────┐   ┌──────────────────────────────┐
│      CLI (cmd/frostdkg)      │   │       Your application       │
│   coordinator, participant   │   │      carries messages        │
└──────────────┬───────────────┘   └──────────────┬───────────────┘
               │                                  │
               ▼                                  ▼
┌──────────────────────────────┐   ┌──────────────────────────────┐
│       Transport layer        │   │       Protocol engine        │
│       (pkg/transport)        │   │          (pkg/dkg)           │
│                              │   │                              │
│  gRPC (TCP, Unix socket)     │   │  Full DKG with CertEq        │
│  HTTP, QUIC, libp2p, MCP     │   │  Encrypted DKG               │
│  Memory (test double)        │   │  Base DKG                    │
│                              │   │  Share refresh and repair    │
│  RunDKG over a network ends  │   │                              │
│  in ErrDKGNotImplemented     │   │  Returns FROSTDKGOutput      │
└──────────────────────────────┘   └──────────────────────────────┘
```

## Packages

| Package | Purpose |
|---|---|
| `cmd/frostdkg` | Command-line tool |
| `pkg/dkg` | DKG protocol, CertEq, host keys, share refresh and repair |
| `pkg/transport` | Transport interfaces, message types, serializers |
| `pkg/transport/grpc` | gRPC over TCP and Unix sockets |
| `pkg/transport/http` | HTTP |
| `pkg/transport/quic` | QUIC |
| `pkg/transport/libp2p` | libp2p, with optional DHT peer discovery |
| `pkg/transport/mcp` | Model Context Protocol (JSON-RPC) |
| `pkg/transport/memory` | In-memory test double |
| `pkg/transport/tls` | TLS 1.3 configuration helpers |

## Protocol Flow

This is the full protocol in `pkg/dkg`. Every participant already has a host key
pair and knows the host public keys of all participants.

| Step | Function | What happens |
|---|---|---|
| 1 | `FROSTDKGFullParticipantStep1` | Creates a random polynomial, its VSS commitment and a Schnorr proof of possession. Applies share encryption. |
| 2 | `FROSTDKGFullCoordinatorStep1` | Checks commitments and proofs, then combines the messages. |
| 3 | `FROSTDKGFullParticipantStep2` | Decrypts the shares, checks commitments and proofs, sums the shares, checks the sum against the commitments, and signs the transcript. |
| 4 | `FROSTDKGFullCoordinatorFinalize` | Collects the signatures into a certificate and verifies it. |
| 5 | `FROSTDKGFullParticipantFinalize` | Verifies every participant's signature and releases the output. |

Steps 3 to 5 include CertEq. Each participant signs the same transcript with its
host key: the commitments, the threshold, the participant count and the host
public keys. Each signature also covers the signer's own index. CertEq uses
signatures. It is not a zero-knowledge proof. See [CertEq](certeq/engineering.md).

The `*WithHostKey` variants take a `dkg.HostKey` in place of raw key bytes. See
[Host keys](host-keys/engineering.md).

## Ciphersuites

`pkg/dkg` supports the RFC 9591 ciphersuites:

| Ciphersuite | Curve | Hash | Security |
|---|---|---|---|
| `FROST-ED25519-SHA512-v1` (CLI default) | Ed25519 | SHA-512 | 128-bit |
| `FROST-RISTRETTO255-SHA512-v1` | ristretto255 | SHA-512 | 128-bit |
| `FROST-P256-SHA256-v1` | P-256 | SHA-256 | 128-bit |
| `FROST-ED448-SHAKE256-v1` | Ed448 | SHAKE256 | 224-bit |
| `FROST-secp256k1-SHA256-v1` | secp256k1 | SHA-256 | 128-bit |

Every transport except libp2p accepts only 32-byte host public keys in `RunDKG`.
That rules out P-256, secp256k1 and Ed448, whose keys are longer. libp2p does not
check the public key length.

## Transport Interfaces

The interfaces are in
[`pkg/transport/interfaces.go`](../pkg/transport/interfaces.go). They have no
methods for sending or receiving single messages; each transport does that
internally.

```go
type Coordinator interface {
    Start(ctx context.Context) error
    Stop(ctx context.Context) error
    Address() string
    SessionID() string
    WaitForParticipants(ctx context.Context, n int) error
}

type Participant interface {
    Connect(ctx context.Context, addr string) error
    Disconnect() error
    RunDKG(ctx context.Context, params *DKGParams) (*DKGResult, error)
}
```

### Serialization

`transport.NewSerializer` supports `json`, `msgpack`, `cbor`, `yaml`, `bson` and
`toml`. The CLI flag `--codec` defaults to `json`. libp2p always uses JSON, and
MCP uses JSON-RPC.

## Security

DKG messages must travel over confidential, authenticated channels, and the
coordinator must be trusted.

| Transport | Protection |
|---|---|
| gRPC | TLS 1.3 when both a certificate and a key are configured, otherwise plaintext |
| HTTP | TLS 1.3 when both a certificate and a key are configured, otherwise plaintext |
| QUIC | TLS 1.3, always required |
| Unix socket | `NewUnixServer`: no TLS, file mode `0600`. The CLI: as gRPC, and it does not set the file mode |
| libp2p | Noise or libp2p TLS, always encrypted |

The other transports are not covered by this table. Mutual TLS is optional. See
[Security](security.md) for what the code does and does not enforce.

## Errors

Error values are defined in
[`pkg/transport/errors.go`](../pkg/transport/errors.go),
[`pkg/dkg/errors.go`](../pkg/dkg/errors.go) and
[`pkg/transport/tls/errors.go`](../pkg/transport/tls/errors.go).

## Using the Output with go-frost

The engine returns `dkg.FROSTDKGOutput`, which uses go-frost group types:

| Field | Type | FROST role |
|---|---|---|
| `SecretShare` | `group.Scalar` | This participant's signing share |
| `ThresholdPubkey` | `group.Element` | Group public key |
| `PublicShares` | `[]group.Element` | Verification shares |

## CLI

```bash
# Start a coordinator
frostdkg coordinator --protocol grpc --listen localhost:9000 \
  --threshold 2 --participants 3 \
  --tls-cert server.crt --tls-key server.key

# Connect a participant
frostdkg participant --protocol grpc --coordinator localhost:9000 \
  --id 0 --threshold 2 --output participant0.json \
  --tls-cert client.crt --tls-key client.key --tls-ca ca.crt
```

These commands do not generate a key. The coordinator waits up to `--timeout`
(default 300 seconds) for all participants, and exits with an error if they do
not connect. On gRPC they must all be connected at the same time. Once they have
connected, the coordinator runs until you stop it. The participant exits with a `DKG execution failed` error
and writes no share file. See the [CLI reference](dkg/cli.md).
