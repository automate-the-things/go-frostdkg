# go-frostdkg

[![Go Version](https://img.shields.io/github/go-mod/go-version/jeremyhahn/go-frostdkg)](go.mod)
[![Apache 2.0 License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE.md)

Distributed key generation (DKG) for FROST threshold signatures, in Go. A group of participants creates a shared public key, and each one ends up with its own secret share. No one ever holds the whole secret key. The design is based on [ChillDKG](https://github.com/BlockstreamResearch/bip-frost-dkg), and the shares are for use with [go-frost](https://github.com/jeremyhahn/go-frost).

## Status

| Part | State |
|------|-------|
| `pkg/dkg` library | **Works.** Runs the complete DKG for all five ciphersuites. Your code carries the messages between participants. |
| DKG over a network transport | **Does not work.** On gRPC, HTTP, QUIC, Unix sockets, libp2p and MCP, `RunDKG` returns `transport.ErrDKGNotImplemented` and no key share. |
| `frostdkg` CLI | **Connects only.** It uses the network transports, so it cannot generate a key share. |
| `pkg/transport/memory` | **Test double.** It returns fixed, predictable data. Never use its output as a key. |

To generate keys, use [`pkg/dkg`](#library-usage).

## Supported Ciphersuites

| Ciphersuite | Curve | Hash | Public key size |
|-------------|-------|------|-----------------|
| `FROST-ED25519-SHA512-v1` | Ed25519 | SHA-512 | 32 bytes |
| `FROST-RISTRETTO255-SHA512-v1` | ristretto255 | SHA-512 | 32 bytes |
| `FROST-ED448-SHAKE256-v1` | Ed448 | SHAKE256 | 57 bytes |
| `FROST-P256-SHA256-v1` | P-256 | SHA-256 | 33 bytes |
| `FROST-secp256k1-SHA256-v1` | secp256k1 | SHA-256 | 33 bytes |

## Installation

Library:

```bash
go get github.com/jeremyhahn/go-frostdkg
```

CLI:

```bash
git clone https://github.com/jeremyhahn/go-frostdkg.git
cd go-frostdkg
make install      # or: make build-cli, which writes ./bin/frostdkg
```

## Library Usage

This program runs a 2-of-3 DKG in one process. It plays all three participants and the coordinator.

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
		// out.SecretShare is this participant's secret. Store it safely.
		fmt.Printf("participant %d: group key %x\n", i, pubkey)
	}
	return nil
}
```

All three lines print the same group key.

In a real deployment, each participant runs only its own steps, and your code sends the messages:

- Get every participant's host public key over a channel you trust before you start.
- Send every message over a confidential, authenticated channel, such as mutual TLS 1.3.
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

## Quick Start (CLI)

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
DKG execution failed: transport: DKG is not implemented for this transport
```

The coordinator keeps waiting until its timeout (300 seconds by default) or until you press Ctrl+C.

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

## Testing

```bash
make test              # Unit tests
make integration-test  # Integration tests (needs Docker)
make coverage          # Coverage report
make bench             # Benchmarks
make lint              # Linters
```

## Documentation

- [Documentation index](docs/README.md)
- [User guide](docs/dkg/user.md)
- [CLI reference](docs/dkg/cli.md)
- [Architecture](docs/architecture.md)
- [Security](docs/security.md)

## Acknowledgments

- [ChillDKG](https://github.com/BlockstreamResearch/bip-frost-dkg), the specification and reference implementation this design draws on. Its authors include Tim Ruffing ([@real-or-random](https://github.com/real-or-random)) and Jonas Nick ([@jonasnick](https://github.com/jonasnick)). ChillDKG is written for Bitcoin; go-frostdkg supports more ciphersuites and is a separate protocol.
- [FROST: Flexible Round-Optimized Schnorr Threshold Signatures](https://eprint.iacr.org/2020/852), by Chelsea Komlo and Ian Goldberg.
- [RFC 9591](https://www.rfc-editor.org/rfc/rfc9591.html), which defines FROST signing and the ciphersuites. It does not define a DKG.

## License

Apache 2.0. See [LICENSE.md](LICENSE.md).
