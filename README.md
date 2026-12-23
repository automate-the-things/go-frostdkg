# go-frostdkg

Distributed key generation (DKG) for FROST threshold signatures, in Go. A group of participants creates a shared public key, and each one ends up with its own secret share. No one ever holds the whole secret key. It is for developers of Go programs that need a threshold key. The design is based on [ChillDKG](https://github.com/BlockstreamResearch/bip-frost-dkg), and the shares are for use with [go-frost](https://github.com/jeremyhahn/go-frost).

[![Go Version](https://img.shields.io/github/go-mod/go-version/jeremyhahn/go-frostdkg)](go.mod)
[![Apache 2.0 License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE.md)

## Status

| Part | State |
|------|-------|
| `pkg/dkg` library | **Works.** Runs the complete DKG for all five ciphersuites. Your code carries the messages between participants. |
| DKG over a network transport | **Does not work.** On gRPC, HTTP, QUIC, Unix sockets, libp2p and MCP, `RunDKG` returns `transport.ErrDKGNotImplemented` and no key share. |
| `frostdkg` CLI | **Connects only.** It uses the network transports, so it cannot generate a key share. |
| `pkg/transport/memory` | **Test double.** It returns fixed, predictable data. Never use its output as a key. |

To generate keys, use [`pkg/dkg`](#library).

## Features

**No network transport can complete a DKG.** The messaging features below join participants to a session, send session information and relay messages.

Key generation, in `pkg/dkg`:

- **DKG protocol**: the core, encrypted and full DKG rounds as Go functions.
- **Ciphersuites**: Ed25519, ristretto255, Ed448, P-256 and secp256k1.
- **CertEq**: a certificate in which every participant signs the same transcript.
- **Host keys**: an interface for ECDH and signing, with a software implementation.
- **Share refresh**: new shares for a group, with the same group public key.
- **Share repair**: one participant's lost share, rebuilt with help from others.

Messaging, in `pkg/transport`:

- **Serialization**: JSON, MessagePack, CBOR, YAML, BSON and TOML.
- **TLS**: TLS 1.3 for gRPC, HTTP and QUIC, with client certificate checks when a CA file is set.
- **gRPC messaging**: over a gRPC stream.
- **Unix socket messaging**: gRPC over a local socket.
- **QUIC messaging**: always with TLS.
- **libp2p messaging**: over streams encrypted with Noise or libp2p TLS.

libp2p options, for Go code only. The CLI does not use them:

- **Peer discovery**: find sessions, coordinators and peers through a DHT. Off by default.
- **Relay**: circuit relay reservations and a relay service for a host. Off by default.
- **Connection pool**: connection pooling for a host. Off by default.
- **QoS**: bandwidth and priority control for a host. Off by default.
- **PubSub**: a GossipSub manager that your code creates.
- **Metrics**: Prometheus metrics that your code creates.

Builds:

- **FIPS build**: CI builds and tests the module with the Go FIPS 140-3 module enabled. No FIPS binary is released.
- **Release artifacts**: binaries for Linux, macOS and Windows on amd64 and arm64, each with a SHA-256 file, and a container image.

## Supported Ciphersuites

| Ciphersuite | Curve | Hash | Public key size |
|-------------|-------|------|-----------------|
| `FROST-ED25519-SHA512-v1` | Ed25519 | SHA-512 | 32 bytes |
| `FROST-RISTRETTO255-SHA512-v1` | ristretto255 | SHA-512 | 32 bytes |
| `FROST-ED448-SHAKE256-v1` | Ed448 | SHAKE256 | 57 bytes |
| `FROST-P256-SHA256-v1` | P-256 | SHA-256 | 33 bytes |
| `FROST-secp256k1-SHA256-v1` | secp256k1 | SHA-256 | 33 bytes |

## Install

You need Go 1.27.5 or later. The CLI build also needs Git and Make.

Library, from inside your Go module:

```bash
go get github.com/jeremyhahn/go-frostdkg/pkg/dkg@main
```

The quick start needs `@main`. The release `v0.3.0-alpha` does not have `CiphersuiteByID`.

CLI:

```bash
git clone https://github.com/jeremyhahn/go-frostdkg.git
cd go-frostdkg
make install      # or: make build-cli, which writes ./bin/frostdkg
```

## Quick start

### Library

This program runs a 2-of-3 DKG in one process. It plays all three participants and the coordinator. Save it as `main.go` in your module and run `go run .`:

```go
package main

import (
	"crypto/rand"
	"fmt"
	"log"

	"github.com/jeremyhahn/go-frostdkg/pkg/dkg"
)

func main() {
	if err := run(2, 3); err != nil {
		log.Fatal(err)
	}
}

func run(threshold, n int) error {
	cs, err := dkg.CiphersuiteByID(dkg.CiphersuiteEd25519)
	if err != nil {
		return err
	}

	// Each participant has a long-term host key. Everyone needs the same
	// ordered list of host public keys.
	hostKeys := make([]dkg.HostKey, n)
	hostPubkeys := make([][]byte, n)
	for i := range n {
		key, err := dkg.GenerateSoftwareHostKey(cs)
		if err != nil {
			return err
		}
		defer key.Zeroize()
		hostKeys[i] = key
		hostPubkeys[i] = key.PublicKey()
	}

	// Participants, step 1. Use fresh randomness for every session.
	states1 := make([]*dkg.FROSTDKGFullParticipantStateHK1, n)
	msgs1 := make([]*dkg.FROSTDKGFullParticipantMsg1, n)
	for i := range n {
		random := make([]byte, 32)
		if _, err := rand.Read(random); err != nil {
			return err
		}
		states1[i], msgs1[i], err = dkg.FROSTDKGFullParticipantStep1WithHostKey(
			cs, hostKeys[i], hostPubkeys, threshold, i, random)
		dkg.ZeroBytes(random)
		if err != nil {
			return err
		}
		defer states1[i].Zeroize()
	}

	// Coordinator, step 1.
	coordState, coordMsg1, err := dkg.FROSTDKGFullCoordinatorStep1WithHostKey(
		cs, msgs1, threshold, hostPubkeys)
	if err != nil {
		return err
	}
	defer coordState.Zeroize()

	// Participants, step 2: check the shares and sign the transcript.
	states2 := make([]*dkg.FROSTDKGFullParticipantStateHK2, n)
	msgs2 := make([]*dkg.FROSTDKGFullParticipantMsg2, n)
	for i := range n {
		states2[i], msgs2[i], err = dkg.FROSTDKGFullParticipantStep2WithHostKey(
			cs, states1[i], coordMsg1)
		if err != nil {
			return err
		}
		defer states2[i].Zeroize()
	}

	// Coordinator: combine the signatures into a certificate.
	coordMsg2, _, err := dkg.FROSTDKGFullCoordinatorFinalizeWithHostKey(coordState, msgs2)
	if err != nil {
		return err
	}

	// Participants: verify the certificate. Only then use the output.
	for i := range n {
		out, err := dkg.FROSTDKGFullParticipantFinalizeWithHostKey(
			states2[i], coordMsg2, hostPubkeys)
		if err != nil {
			return err
		}
		pubkey, err := cs.Group().SerializeElement(out.ThresholdPubkey)
		if err != nil {
			return err
		}
		// out.SecretShare is this participant's secret. Store it safely before
		// run returns: the deferred states2[i].Zeroize() clears out.
		fmt.Printf("participant %d: group key %x\n", i, pubkey)
	}
	return nil
}
```

All three lines print the same group key.

In a real deployment, each participant runs only its own steps, and your code sends the messages:

- Get every participant's host public key over a channel you trust before you start.
- Send every message over a confidential, authenticated channel, such as mutual TLS 1.3.
- Send participant `i` only its own entry of the coordinator's `EncShares`.
- Use a coordinator that you trust.

`HostKey` is an interface, so a host key can live in an HSM or TPM. See [Host keys](docs/host-keys/engineering.md). The package also has functions to refresh shares (`refresh.go`) and to repair a lost share (`repairable.go`).

### Handling the transport error

The network clients share one interface, `transport.Participant`. Check for the error like this:

```go
package example

import (
	"context"
	"errors"
	"fmt"

	"github.com/jeremyhahn/go-frostdkg/pkg/transport"
)

func runOverNetwork(ctx context.Context, p transport.Participant, params *transport.DKGParams) error {
	result, err := p.RunDKG(ctx, params)
	if errors.Is(err, transport.ErrDKGNotImplemented) {
		return fmt.Errorf("use pkg/dkg instead: %w", err)
	}
	if err != nil {
		return err
	}
	defer result.Zeroize()
	return nil
}
```

### CLI

The CLI can show a coordinator and a participant connecting. It cannot complete a DKG.

Start a coordinator. `--insecure` turns off the TLS requirement, so use it only for local testing:

```bash
frostdkg coordinator --insecure --listen 127.0.0.1:9000 \
  --threshold 2 --participants 3 --verbose
```

Join from a second terminal:

```bash
frostdkg participant --insecure --coordinator localhost:9000 --id 0 \
  --threshold 2 --output participant0.json --verbose
```

The participant joins, then exits with this error and does not write `participant0.json`:

```
Error: DKG execution failed: transport: DKG is not implemented for this transport
```

The coordinator keeps waiting until its timeout (300 seconds by default) or until you press Ctrl+C.

## Command Line

### Example with TLS

```bash
# Create self-signed certificates for localhost
frostdkg certgen --type ecdsa --output ./certs --name server
frostdkg certgen --type ecdsa --output ./certs --name participant

# Start the coordinator
frostdkg coordinator --listen 127.0.0.1:9000 \
  --tls-cert ./certs/server.crt --tls-key ./certs/server.key \
  --threshold 2 --participants 3

# Join from another terminal
frostdkg participant --coordinator localhost:9000 --id 0 \
  --tls-cert ./certs/participant.crt --tls-key ./certs/participant.key \
  --tls-ca ./certs/server.crt \
  --threshold 2 --output participant0.json
```

The participant ends with the same error as above. The CLI requires `--tls-cert` on the participant too, but the coordinator checks client certificates only when you give it `--tls-ca`.

### Commands

| Command | Description |
|---------|-------------|
| `coordinator` | Start a coordinator and wait for participants |
| `participant` | Connect to a coordinator |
| `certgen` | Create a self-signed TLS certificate and key |
| `verify` | Check the format and field lengths of a key share file |
| `config` | Create or show the configuration (`config init`, `config show`) |
| `version` | Print the version |

### Transport protocols

None of these completes a DKG.

| Protocol | Flag | Description |
|----------|------|-------------|
| gRPC | `--protocol grpc` | Default |
| HTTP | `--protocol http` | HTTP requests to the coordinator |
| QUIC | `--protocol quic` | Always needs TLS certificates, even with `--insecure` |
| Unix | `--protocol unix` | gRPC over a Unix domain socket |
| libp2p | `--protocol libp2p` | Peer-to-peer, encrypted with Noise or TLS 1.3 |

MCP (`pkg/transport/mcp`) is a Go package only. The CLI rejects `--protocol mcp`.

See the [CLI reference](docs/dkg/cli.md) for every flag.

## Key Share Format

This is the JSON format that `frostdkg verify` reads and `frostdkg participant` is written to produce. The CLI does not produce this file, because no network transport completes a DKG. The values here are placeholders:

```json
{
  "participant_index": 0,
  "ciphersuite": "FROST-ED25519-SHA512-v1",
  "secret_share": "<hex, 32 bytes>",
  "threshold_pubkey": "<hex, public key size>",
  "public_shares": ["<hex, public key size>", "<one per participant>"],
  "session_id": "<string>",
  "recovery_data": "<hex>",
  "timestamp": 0
}
```

The public key size depends on the [ciphersuite](#supported-ciphersuites). `timestamp` is in Unix seconds. `verify` checks format and lengths only. It does not prove that the secret share matches the public key.

## Protocol Layers

Each layer in `pkg/dkg` builds on the one below it:

| Layer | Adds | Functions |
|-------|------|-----------|
| Full DKG | Agreement: every participant signs the transcript (CertEq) | `FROSTDKGFull*` |
| Encrypted DKG | A layer of share encryption, keyed by ECDH between host keys | `FROSTDKGEnc*` |
| Core DKG | Polynomials, commitments and proofs of possession | `FROSTDKGParticipant*`, `FROSTDKGCoordinator*` |

Use the full DKG unless you have a reason not to.

## Configuration

The library reads no config file or environment variable. Your code passes every setting.

Set the CLI with flags. It also loads a config file and `FROSTDKG_` environment variables, but only one of those settings, `participant.listen`, changes what a command does. The rest appear in `frostdkg config show` and have no other effect.

| Input | Purpose | Default | Required | Source |
|-------|---------|---------|----------|--------|
| `--config` | Path of the config file | `config.yaml` in `$HOME/.frostdkg`, then in the current directory | No | Flag |
| `participant.listen` | Local listen address of a `libp2p` participant | An ephemeral port on all interfaces | No | Config file |
| `FROSTDKG_PARTICIPANT_LISTEN` | The same setting. It overrides the config file | As above | No | Environment |

See [Configuration](docs/dkg/cli.md#configuration) in the CLI reference for every key and the order of precedence.

## Repository Layout

```
cmd/frostdkg/       CLI
pkg/dkg/            DKG protocol
pkg/transport/      Transport interfaces and messages
  grpc/             gRPC and Unix sockets
  http/ quic/ libp2p/ mcp/
  memory/           In-memory test double
  tls/              TLS configuration
test/integration/   Integration tests
test/testvectors/   Test vectors
docs/               Documentation
```

## Documentation

- [Documentation index](docs/README.md)
- [User guide](docs/dkg/user.md)
- [CLI reference](docs/dkg/cli.md)
- [DKG API](docs/dkg/api.md)
- [DKG engineering](docs/dkg/engineering.md)
- [Transport user guide](docs/dkg-transports/user.md)
- [Transport API](docs/dkg-transports/api.md)
- [Transport engineering](docs/dkg-transports/engineering.md)
- [Peer discovery](docs/peer-discovery/engineering.md)
- [CertEq](docs/certeq/engineering.md)
- [Host keys](docs/host-keys/engineering.md)
- [Installing a release](docs/release-artifacts/user.md)
- [FIPS build](docs/fips-build/engineering.md)
- [Architecture](docs/architecture.md)
- [Security](docs/security.md)
- [Standards](docs/reference/README.md)

## Development

```bash
make build-cli         # Build the CLI to ./bin/frostdkg
make check             # Compile every package
make test              # Unit tests
make integration-test  # Integration tests (needs Docker)
make coverage          # Coverage report
make bench             # Benchmarks
make lint              # Linters (needs golangci-lint and actionlint)
```

`make help` lists the main targets.

## Acknowledgments

- [ChillDKG](https://github.com/BlockstreamResearch/bip-frost-dkg), the specification and reference implementation this design draws on. Its authors include Tim Ruffing ([@real-or-random](https://github.com/real-or-random)) and Jonas Nick ([@jonasnick](https://github.com/jonasnick)). ChillDKG is written for Bitcoin; go-frostdkg supports more ciphersuites and is a separate protocol.
- [FROST: Flexible Round-Optimized Schnorr Threshold Signatures](https://eprint.iacr.org/2020/852), by Chelsea Komlo and Ian Goldberg.
- [RFC 9591](https://www.rfc-editor.org/rfc/rfc9591.html), which defines FROST signing and the ciphersuites. It does not define a DKG.

## License

Apache 2.0. See [LICENSE.md](LICENSE.md).
