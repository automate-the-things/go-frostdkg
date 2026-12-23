# CertEq

> **Status: NORMATIVE** · Scope: CertEq in `pkg/dkg` · Last verified: 2026-12-23
> Conflicts with this document are defects. Fix them here first.

CertEq (certificate of equality) lets the participants of a DKG confirm that they saw the same session. Each participant signs the transcript with its host key. The coordinator joins the signatures into one certificate, and anyone with the host public keys can verify it.

**Requirement:** DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted.

The code is in `pkg/dkg/certeq.go` and `pkg/dkg/signer.go`. No network transport runs this step, because no network transport completes a DKG: `RunDKG` returns `transport.ErrDKGNotImplemented`.

## Flow

```
Participant i                 Coordinator
     |--- signature_i ------------>|
     |                             |  certificate = signature_0 || ... || signature_{n-1}
     |<-- certificate -------------|
     |  verify all n signatures    |
```

## Functions

```go
func CertEqMessage(transcript []byte, participantIndex int, hostPubkeys [][]byte, threshold int) []byte

func CertEqParticipantStep(
    signer Signer,
    hostSeckey []byte,
    participantIndex int, // 0-based
    hostPubkeys [][]byte, // in participant order
    threshold int,
    transcript []byte,
    auxRand []byte, // ignored by every built-in signer
) ([]byte, error)

func CertEqCoordinatorStep(signatures [][]byte) []byte

func CertEqVerify(signer Signer, hostPubkeys [][]byte, threshold int, transcript, certificate []byte) error

func CertEqCertificateLength(signer Signer, n int) int
```

- `CertEqCoordinatorStep` only concatenates. It does not check the count, order, length or validity of the signatures.
- `CertEqVerify` checks every signature, then returns the first failure.

## Message format

```
message = prefix || participant_index || threshold || n || host_pubkeys || transcript
```

| Field | Encoding |
|-------|----------|
| `prefix` | `FROST-DKG/certeq`, zero-padded to 33 bytes (`CertEqPrefixLen`) |
| `participant_index` | 4 bytes, big-endian |
| `threshold` | 4 bytes, big-endian |
| `n` | 4 bytes, big-endian; the number of host public keys |
| `host_pubkeys` | All host public keys, concatenated in participant order |
| `transcript` | The rest of the message |

In the full protocol the transcript is a hash over all commitments, the threshold and the number of participants.

## Certificate format

The certificate is the `n` signatures in participant order, with no header or separators. Its length is `n × signer.SignatureSize()`.

## Signers

Get a signer with `GetSigner(cs)` or `GetSignerByID(id)`. Both return `ErrUnknownCiphersuite` for any other ciphersuite.

| Signer | Ciphersuite ID | Secret key | Public key | Signature | Scheme |
|--------|----------------|-----------|------------|-----------|--------|
| `Ed25519Signer` | `FROST-ED25519-SHA512-v1` | 32 | 32 | 64 | Schnorr |
| `Ristretto255Signer` | `FROST-RISTRETTO255-SHA512-v1` | 32 | 32 | 64 | Schnorr |
| `Ed448Signer` | `FROST-ED448-SHAKE256-v1` | 57 | 57 | 114 | Schnorr |
| `Secp256k1Signer` | `FROST-secp256k1-SHA256-v1` | 32 | 33 | 65 | Schnorr |
| `P256Signer` | `FROST-P256-SHA256-v1` | 32 | 33 | 64 | ECDSA with SHA-256 |

Sizes are in bytes. `Ed25519Signer` is not standard EdDSA, so other Ed25519 libraries do not verify its signatures.

The Schnorr signers derive the nonce from the secret key and the message. `P256Signer` uses `crypto/rand`.

## Example

```go
package main

import (
	"log"

	"github.com/jeremyhahn/go-frostdkg/pkg/dkg"
)

func main() {
	const n, threshold = 3, 2
	signer := &dkg.Ed25519Signer{}
	transcript := []byte("session transcript")

	secrets := make([][]byte, n)
	pubkeys := make([][]byte, n)
	for i := range n {
		var err error
		if secrets[i], pubkeys[i], err = signer.GenerateKey(); err != nil {
			log.Fatal(err)
		}
	}

	signatures := make([][]byte, n)
	for i := range n {
		sig, err := dkg.CertEqParticipantStep(signer, secrets[i], i, pubkeys, threshold, transcript, nil)
		if err != nil {
			log.Fatal(err)
		}
		signatures[i] = sig
	}

	cert := dkg.CertEqCoordinatorStep(signatures)
	if err := dkg.CertEqVerify(signer, pubkeys, threshold, transcript, cert); err != nil {
		log.Fatal(err)
	}
}
```

## Errors

| Error | Meaning |
|-------|---------|
| `ErrSignerRequired` | The signer is nil |
| `ErrInvalidSecretKey` | The secret key has the wrong length |
| `*CertEqSigningError` | Signing failed; unwraps to the cause |
| `*CertificateLengthError` | The certificate has the wrong length; matches `ErrInvalidCertificateLength` with `errors.Is` |
| `*InvalidSignatureError` | A signature is invalid; `ParticipantIndex` names the signer, and it unwraps to the cause |

## Use in the full protocol

`FROSTDKGFullCoordinatorFinalize` and `FROSTDKGFullParticipantFinalize` call `CertEqVerify`.

The `WithHostKey` versions check the same message with `VerifyHostKeySignature`. They stop at the first failure and return an error without the participant index. The participant version returns `ErrInvalidCertificateLength` when the certificate is empty or cannot be divided evenly among the participants.

See [Full protocol](../dkg/engineering.md#full-protocol) for the steps and [Host keys](../host-keys/engineering.md) for the key interface.

## Invariants

- The prefix separates CertEq signatures from other uses of the host key.
- Each signature is bound to the participant index, the threshold, all host public keys and the transcript. Changing any of them makes it invalid.
- A valid certificate proves agreement only among the holders of the host public keys you pass in. Check those keys through a trusted channel first.
