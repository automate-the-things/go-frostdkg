# Host keys and share encryption

> **Status: NORMATIVE** · Scope: host keys and share encryption in `pkg/dkg` · Last verified: 2026-12-27
> Conflicts with this document are defects. Fix them here first.

A host key is a participant's long-lived identity key. The DKG uses it for two things: ECDH, to encrypt shares, and signing, for [CertEq](../certeq/engineering.md). The `HostKey` interface lets you keep that key in software, an HSM or a TPM. go-frostdkg ships only the software version.

**Requirement:** DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted. This holds for every API on this page.

No network transport runs these functions. `RunDKG` returns `transport.ErrDKGNotImplemented`, so your application must carry the messages itself.

## Choose an API

| API | Shares | Agreement check |
|-----|--------|-----------------|
| `FROSTDKGParticipantRound1` and related | Returned to the caller unencrypted | Returns the CertEq input; you run CertEq |
| `FROSTDKGEnc...` | Share encryption layer applied; the requirement above still holds | Returns the CertEq input; you run CertEq |
| `FROSTDKGFull...` | Share encryption layer applied; the requirement above still holds | CertEq included |

The participant functions of `FROSTDKGEnc...` and all `FROSTDKGFull...` functions have a version ending in `WithHostKey`. In those versions, the first participant step takes a `HostKey` instead of raw secret key bytes.

The threshold and the number of participants must each be at least 2. The maximum number of participants is 65535. Participant indexes start at 0.

## HostKey interface

```go
type HostKey interface {
	ECDH(theirPubkey []byte) (sharedSecret []byte, err error)
	Sign(message []byte) (signature []byte, err error)
	PublicKey() []byte
}
```

To work with other participants, an implementation must meet these rules:

- `ECDH` returns the full shared point, serialized as the ciphersuite serializes a group element. Do not hash it or return only the x-coordinate.
- `Sign` uses the same scheme as `SoftwareHostKey` (see the next table).
- `PublicKey` returns the serialized group element.

| Ciphersuite | Secret key | Scalar | Signature |
|-------------|------------|--------|-----------|
| P-256 | 32 bytes | The key itself | ECDSA with SHA-256, 64 bytes `r \|\| s` |
| Ed25519 | 32-byte seed | `H3(seed)` | Schnorr `R \|\| s` |
| ristretto255 | 32-byte seed | `H3(seed)` | Schnorr `R \|\| s` |
| secp256k1 | 32-byte seed | `H3(seed)` | Schnorr `R \|\| s` |
| Ed448 | 57-byte seed | `H3(seed)` | Schnorr `R \|\| s` |

The Schnorr challenge is `H3(R || public_key || message)`. This is not EdDSA or BIP-340, so check that your device can produce it.

Use a host key only for this protocol. Never sign other data with it.

`VerifyHostKeySignature(cs, publicKey, message, signature)` checks a signature from any implementation.

## Software host key

In this fragment, `cs` is the ciphersuite and `secretKey` holds the raw key bytes. Check each `err` before you use the key.

```go
newKey, err := dkg.GenerateSoftwareHostKey(cs)            // new key
existingKey, err := dkg.NewSoftwareHostKey(cs, secretKey) // existing key
```

- Both have a `WithRNG` version that takes an `io.Reader`. A `nil` reader means `crypto/rand`.
- `GetHostKeyGenerator(cs)` returns a `HostKeyGenerator` and an error. The generator has `GenerateHostKey` and `LoadHostKey`.
- `NewSoftwareHostKey` copies the secret key. Zero your own copy afterwards.
- `SecretKey()` returns a copy of the secret key. Zero it after use.
- After `Zeroize()`, `ECDH` and `Sign` return `ErrHostKeyZeroized`, and `SecretKey()` returns `nil`.

## Share encryption

```
pad        = H4("FROST-DKG/ecdh pad" || sender_nonce || sender_nonce || shared_point)
ciphertext = share XOR pad[:len(share)]
```

`shared_point` is the ECDH result of the two host keys. `sender_nonce` is the sender's public nonce, and it fills both nonce positions.

Ciphertexts have no authentication tag. The recipient checks the sum of its shares against the commitments.

## Full protocol

The caller must pass 32 fresh, secret bytes from `crypto/rand` as `random` to each participant's step 1. Never reuse the value.

When you send the coordinator's first message, send participant `i` only `EncShares[i]`, not the whole slice.

This example runs all parties in one process. In a real deployment each participant holds only its own host key.

```go
package example

import (
	"crypto/rand"

	"github.com/jeremyhahn/go-frost/pkg/frost/ciphersuite"
	"github.com/jeremyhahn/go-frostdkg/pkg/dkg"
)

func runDKG(cs ciphersuite.Ciphersuite, t, n int) ([]*dkg.FROSTDKGOutput, error) {
	keys := make([]*dkg.SoftwareHostKey, n)
	pubkeys := make([][]byte, n)
	for i := range n {
		key, err := dkg.GenerateSoftwareHostKey(cs)
		if err != nil {
			return nil, err
		}
		defer key.Zeroize()
		keys[i], pubkeys[i] = key, key.PublicKey()
	}

	// Participants: step 1
	states1 := make([]*dkg.FROSTDKGFullParticipantStateHK1, n)
	msgs1 := make([]*dkg.FROSTDKGFullParticipantMsg1, n)
	for i := range n {
		random := make([]byte, 32)
		if _, err := rand.Read(random); err != nil {
			return nil, err
		}
		var err error
		states1[i], msgs1[i], err = dkg.FROSTDKGFullParticipantStep1WithHostKey(cs, keys[i], pubkeys, t, i, random)
		if err != nil {
			return nil, err
		}
	}

	// Coordinator: step 1
	coordState, coordMsg1, err := dkg.FROSTDKGFullCoordinatorStep1WithHostKey(cs, msgs1, t, pubkeys)
	if err != nil {
		return nil, err
	}

	// Participants: step 2
	states2 := make([]*dkg.FROSTDKGFullParticipantStateHK2, n)
	msgs2 := make([]*dkg.FROSTDKGFullParticipantMsg2, n)
	for i := range n {
		states2[i], msgs2[i], err = dkg.FROSTDKGFullParticipantStep2WithHostKey(cs, states1[i], coordMsg1)
		if err != nil {
			return nil, err
		}
	}

	// Coordinator: build the certificate
	coordMsg2, _, err := dkg.FROSTDKGFullCoordinatorFinalizeWithHostKey(coordState, msgs2)
	if err != nil {
		return nil, err
	}

	// Participants: verify the certificate
	outputs := make([]*dkg.FROSTDKGOutput, n)
	for i := range n {
		outputs[i], err = dkg.FROSTDKGFullParticipantFinalizeWithHostKey(states2[i], coordMsg2, pubkeys)
		if err != nil {
			return nil, err
		}
	}
	return outputs, nil
}
```

Use an output only after the finalize step succeeds. It holds `SecretShare`, `ThresholdPubkey` and `PublicShares`.

## Ownership and cleanup

- The protocol borrows a `HostKey`. Calling `Zeroize()` on a protocol state drops the reference but does not destroy the key. You must zeroize the key.
- `output.ZeroizeWithGroup(cs.Group())` overwrites the secret share. `output.Zeroize()` only drops the references.
- The step 2 state and the output from finalize share memory. Zeroizing the state also clears the output, so finish with the output first.

## Errors

| Error | Meaning |
|-------|---------|
| `ErrInvalidSecretKey` | The secret key has the wrong length |
| `ErrUnknownCiphersuite`, `ErrUnsupportedCiphersuite` | The ciphersuite is not supported. ECDH with a raw secret key returns the second one |
| `ErrHostKeyZeroized` | The software key was already zeroized |
| `ErrHostKeyECDHFailed` | ECDH failed, for example on an invalid public key |
| `ErrHostKeySignFailed` | Signing failed |
| `ErrFROSTDKGDecryptionFailed` | Share decryption failed: wrong data length, an invalid share scalar or, in the `WithHostKey` step 2, an invalid nonce or any `ECDH` error. With a raw key, only data that is too short has the wrong length: extra bytes are ignored. With a raw key, an invalid nonce or an invalid scalar in your own share returns the go-frost error instead. Step 1 returns `ECDH` errors unchanged |
| `ErrFROSTDKGShareVerificationFailed` | The summed share does not match the commitments; the sender is not named |

## CLI

`frostdkg participant` takes a software host key only. It has no HSM, TPM or key file option. On a network transport the command ends with an error and writes no output file.

```bash
frostdkg participant --id 0 --threshold 2 --output share.json \
    --tls-cert client.crt --tls-key client.key --tls-ca ca.crt \
    --hostkey "$HOST_KEY_HEX"
```

- `--hostkey` must be 32 bytes in hex, for every ciphersuite. Other users of the machine may see it in the process list, and it can end up in your shell history.
- Without `--hostkey`, the command generates a random key and does not save it. With `--verbose` it prints the SHA-256 fingerprint.
- `--hostpubkeys` is not implemented. Any value makes the command fail. Without it, the command uses random placeholder public keys.

See the [CLI reference](../dkg/cli.md) for all flags.

## Key management

- Protect stored host keys with file permissions (0600) or hardware.
- Check every participant's host public key through a trusted channel before the DKG.
- Do not reuse a host key in sessions with a different set of participants.

## Test strategy

```bash
make test-dkg                  # pkg/dkg, no build tag
make test-cli                  # cmd/frostdkg, no build tag
make integration-test-local    # all packages, tag: integration
make integration-test-pkcs11   # PKCS#11 scaffold, needs SoftHSM2, tags: integration pkcs11
```

Unit tests in `pkg/dkg`:

| Test file | What it checks |
|-----------|----------------|
| `hostkey_test.go` | Key generation, ECDH and signatures with all five ciphersuites; length, nil and verification errors |
| `hostkey_zeroized_test.go` | `Sign` and `ECDH` return `ErrHostKeyZeroized` after `Zeroize` |
| `hostkey_borrow_test.go` | Zeroizing a protocol state leaves the caller's `HostKey` usable |
| `secret_enclave_test.go` | How the software key stores and destroys its secret |
| `zeroize_test.go` | `Zeroize` on the output and on every protocol state |
| `frostdkg_encrypted_test.go` | Encrypted protocol with raw secret keys, all five ciphersuites |
| `frostdkg_hostkey_test.go` | Encrypted and full protocol with a `HostKey`, all five ciphersuites |
| `frostdkg_coverage_test.go` | Share encryption with a `HostKey`; failing `ECDH` and `Sign` calls |
| `frostdkg_coordmsg_bounds_test.go` | A coordinator message with too few public nonces is rejected |
| `frostdkg_ecdh_serialization_test.go` | Serialization errors during ECDH |

CLI tests in `cmd/frostdkg`:

| Test file | Build tag | What it checks |
|-----------|-----------|----------------|
| `hostkey_test.go` | None | `--hostkey` parsing and key generation |
| `ciphersuite_test.go` | None | Every CLI ciphersuite exists in the library and has a host key generator |
| `factory_test.go` | None | `--hostpubkeys` is rejected as not implemented; `participant` with mock transports |
| `cli_test.go` | `integration` | The `participant` command and its flags |

To test failures, the tests pass a mock `HostKey` with failing calls, a random source that fails, or a group that fails to serialize.

**CI.** The `test`, `fips` and `integration-test` jobs run the tests that have no build tag. Only `integration-test` runs `cli_test.go`. No CI job sets the `pkcs11` tag, so the tests in `test/integration/pkcs11` do not run in CI.

**Gaps**

- No test uses a hardware-backed `HostKey`. The PKCS#11 tests are a scaffold: every test that needs a key or a DKG is skipped, also when you run it locally.
- There are no fixed test vectors for host key signatures or share encryption.
- No test makes `SoftwareHostKey` return `ErrHostKeySignFailed`. Only a mock returns it.
- No test calls `output.ZeroizeWithGroup`.

See [DKG test strategy](../dkg/engineering.md#test-strategy) for the other tests in the package.
