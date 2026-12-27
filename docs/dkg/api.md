# DKG: Go API reference

> **Status: NORMATIVE** · Scope: exported identifiers of `pkg/dkg` · Last verified: 2026-12-23
> Conflicts with this document are defects. Fix them here first.

**Embedded Go is the only way to call this package.** No network transport and no CLI command completes a DKG: on every network transport, `RunDKG` returns `transport.ErrDKGNotImplemented`. Your application carries the messages.

**Requirement:** DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted.

This page lists signatures, inputs and errors. For flows and behavior, see [DKG engineering](engineering.md), [CertEq engineering](../certeq/engineering.md) and [Host keys engineering](../host-keys/engineering.md).

Contents: [Conventions](#conventions) · [Setup and ciphersuites](#setup-and-ciphersuites) · [Full protocol](#full-protocol) · [Encrypted protocol](#encrypted-protocol) · [Base protocol](#base-protocol) · [Output](#output) · [Refresh](#refresh) · [Repair](#repair) · [CertEq](#certeq) · [Host keys](#host-keys) · [Signers](#signers) · [VSS and polynomials](#vss-and-polynomials) · [Zeroization](#zeroization) · [Errors](#errors) · [Unused types](#unused-types)

## Conventions

```go
import "github.com/jeremyhahn/go-frostdkg/pkg/dkg"
```

Package names in signatures:

| Name | Import path |
|------|-------------|
| `frost` | `github.com/jeremyhahn/go-frost/pkg/frost` |
| `ciphersuite` | `github.com/jeremyhahn/go-frost/pkg/frost/ciphersuite` |
| `group` | `github.com/jeremyhahn/go-frost/pkg/frost/group` |
| `secmem` | `github.com/jeremyhahn/go-frost/pkg/secmem` |
| `dkg.Round1Package` and similar, in [Refresh](#refresh) | `github.com/jeremyhahn/go-frost/pkg/frost/keygen/dkg` |

Inputs with the same meaning everywhere:

| Input | Supply |
|-------|--------|
| `cs` | The ciphersuite. All participants use the same one. |
| `t`, `threshold` | Number of participants needed to sign, from 2 to `n` |
| `n` | Number of participants, from 2 to 65535 |
| `index`, `participantIndex` | Participant index, from 0 to `n - 1` |
| `seed` | 32 fresh, secret bytes from `crypto/rand`, separate from `random` |
| `random` | 32 fresh, secret bytes from `crypto/rand`. Never reuse them. |
| `hostSeckey` | This participant's host secret key |
| `hostKey` | This participant's [`HostKey`](#host-keys) |
| `hostPubkeys` | Host public keys of all participants, in index order. Every participant passes the same list. |
| `msgs`, `msgs2` | One message from each participant, in index order |

In the error columns, "go-frost errors" means errors from go-frost's group, ciphersuite or `secmem` code, such as a failed decode. An error name with a `*` is a [type](#error-types): match it with `errors.As`. Match the others with `errors.Is`.

## Setup and ciphersuites

```go
func CiphersuiteByID(id string) (ciphersuite.Ciphersuite, error)
func GetSigner(cs ciphersuite.Ciphersuite) (Signer, error)
func GetSignerByID(id string) (Signer, error)
func GetHostKeyGenerator(cs ciphersuite.Ciphersuite) (HostKeyGenerator, error)
```

| Function | Does | Errors |
|----------|------|--------|
| `CiphersuiteByID` | Returns the ciphersuite for an ID in the table below | `ErrUnknownCiphersuite` |
| `GetSigner` | Returns the CertEq signer for a ciphersuite | `ErrUnknownCiphersuite` |
| `GetSignerByID` | Returns the CertEq signer for a ciphersuite ID | `ErrUnknownCiphersuite` |
| `GetHostKeyGenerator` | Returns a software host key generator for a ciphersuite | `ErrUnknownCiphersuite` |

| Constant | Value |
|----------|-------|
| `CiphersuiteP256` | `"FROST-P256-SHA256-v1"` |
| `CiphersuiteEd25519` | `"FROST-ED25519-SHA512-v1"` |
| `CiphersuiteRistretto255` | `"FROST-RISTRETTO255-SHA512-v1"` |
| `CiphersuiteEd448` | `"FROST-ED448-SHAKE256-v1"` |
| `CiphersuiteSecp256k1` | `"FROST-secp256k1-SHA256-v1"` |
| `MinThreshold` | `2` |
| `MinParticipants` | `2` |
| `MaxParticipants` | `65535` |
| `FROSTDKGPrefix` | `"FROST-DKG/"`, the domain prefix of the protocol hashes |

## Full protocol

Use this variant by default. For the order of the steps, see [Full protocol](engineering.md#full-protocol).

### Full protocol: participant

```go
func FROSTDKGFullParticipantStep1(cs ciphersuite.Ciphersuite, hostSeckey []byte, hostPubkeys [][]byte, t int, index int, random []byte) (*FROSTDKGFullParticipantState1, *FROSTDKGFullParticipantMsg1, error)
func FROSTDKGFullParticipantStep2(cs ciphersuite.Ciphersuite, state1 *FROSTDKGFullParticipantState1, coordMsg1 *FROSTDKGFullCoordinatorMsg1) (*FROSTDKGFullParticipantState2, *FROSTDKGFullParticipantMsg2, error)
func FROSTDKGFullParticipantFinalize(state2 *FROSTDKGFullParticipantState2, coordMsg2 *FROSTDKGFullCoordinatorMsg2, hostPubkeys [][]byte) (*FROSTDKGOutput, error)

func FROSTDKGFullParticipantStep1WithHostKey(cs ciphersuite.Ciphersuite, hostKey HostKey, hostPubkeys [][]byte, t int, index int, random []byte) (*FROSTDKGFullParticipantStateHK1, *FROSTDKGFullParticipantMsg1, error)
func FROSTDKGFullParticipantStep2WithHostKey(cs ciphersuite.Ciphersuite, state1 *FROSTDKGFullParticipantStateHK1, coordMsg1 *FROSTDKGFullCoordinatorMsg1) (*FROSTDKGFullParticipantStateHK2, *FROSTDKGFullParticipantMsg2, error)
func FROSTDKGFullParticipantFinalizeWithHostKey(state2 *FROSTDKGFullParticipantStateHK2, coordMsg2 *FROSTDKGFullCoordinatorMsg2, hostPubkeys [][]byte) (*FROSTDKGOutput, error)
```

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `FROSTDKGFullParticipantStep1` | Creates the commitment, proof and encrypted shares | Host key, host public keys, `random` | `ErrUnknownCiphersuite`, and those of [`FROSTDKGEncParticipantRound1`](#encrypted-protocol-participant) |
| `FROSTDKGFullParticipantStep2` | Decrypts and checks the shares, then signs the session | Own state 1, the coordinator's first message | Those of [`FROSTDKGEncParticipantRound2`](#encrypted-protocol-participant) and [`CertEqParticipantStep`](#certeq), and go-frost errors |
| `FROSTDKGFullParticipantFinalize` | Verifies the certificate and returns the output | Own state 2, the coordinator's second message, host public keys | `*CertificateLengthError`, `*InvalidSignatureError` |
| `FROSTDKGFullParticipantStep1WithHostKey` | Step 1 with a `HostKey` | As step 1, with `hostKey` | Those of [`FROSTDKGEncParticipantRound1WithHostKey`](#encrypted-protocol-participant) |
| `FROSTDKGFullParticipantStep2WithHostKey` | Step 2 with a `HostKey` | As step 2 | Those of [`FROSTDKGEncParticipantRound2WithHostKey`](#encrypted-protocol-participant), and errors from `HostKey.Sign`, unchanged |
| `FROSTDKGFullParticipantFinalizeWithHostKey` | Finalize with a `HostKey` | As finalize | `ErrInvalidCertificateLength`, and those of [`VerifyHostKeySignature`](#host-keys) |

### Full protocol: coordinator

```go
func FROSTDKGFullCoordinatorStep1(cs ciphersuite.Ciphersuite, msgs []*FROSTDKGFullParticipantMsg1, t int, hostPubkeys [][]byte) (*FROSTDKGFullCoordinatorState, *FROSTDKGFullCoordinatorMsg1, error)
func FROSTDKGFullCoordinatorFinalize(state *FROSTDKGFullCoordinatorState, msgs2 []*FROSTDKGFullParticipantMsg2) (*FROSTDKGFullCoordinatorMsg2, *FROSTDKGOutput, error)

func FROSTDKGFullCoordinatorStep1WithHostKey(cs ciphersuite.Ciphersuite, msgs []*FROSTDKGFullParticipantMsg1, t int, hostPubkeys [][]byte) (*FROSTDKGFullCoordinatorStateHK, *FROSTDKGFullCoordinatorMsg1, error)
func FROSTDKGFullCoordinatorFinalizeWithHostKey(state *FROSTDKGFullCoordinatorStateHK, msgs2 []*FROSTDKGFullParticipantMsg2) (*FROSTDKGFullCoordinatorMsg2, *FROSTDKGOutput, error)
```

The coordinator has no host key. Use the `WithHostKey` pair when the participants use theirs.

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `FROSTDKGFullCoordinatorStep1` | Checks the first messages and combines them | All `FROSTDKGFullParticipantMsg1`, host public keys | `ErrUnknownCiphersuite`, and those of [`FROSTDKGEncCoordinatorRound1`](#encrypted-protocol-coordinator) |
| `FROSTDKGFullCoordinatorFinalize` | Builds and verifies the certificate | Own state, all `FROSTDKGFullParticipantMsg2` | `ErrFROSTDKGInvalidParticipantCount`, `*CertificateLengthError`, `*InvalidSignatureError` |
| `FROSTDKGFullCoordinatorStep1WithHostKey` | As step 1 | As step 1 | Those of [`FROSTDKGEncCoordinatorRound1`](#encrypted-protocol-coordinator) |
| `FROSTDKGFullCoordinatorFinalizeWithHostKey` | As finalize | As finalize | `ErrFROSTDKGInvalidParticipantCount`, and those of [`VerifyHostKeySignature`](#host-keys) |

### Full protocol: messages and state

For the content of each message, see the table in [Full protocol](engineering.md#full-protocol).

| Message type | Fields |
|--------------|--------|
| `FROSTDKGFullParticipantMsg1` | `EncMsg *FROSTDKGEncParticipantMsg` |
| `FROSTDKGFullParticipantMsg2` | `Signature []byte` |
| `FROSTDKGFullCoordinatorMsg1` | `EncCoordMsg *FROSTDKGEncCoordinatorMsg`, `EncShares [][]byte` |
| `FROSTDKGFullCoordinatorMsg2` | `Certificate []byte` |

State types stay on the machine that made them. Never send one.

| State type | Fields |
|------------|--------|
| `FROSTDKGFullParticipantState1` | `EncState *FROSTDKGEncParticipantState`, `Signer Signer`, `HostSeckey *secmem.SecretBytes`, `HostPubkeys [][]byte`, `Threshold int` |
| `FROSTDKGFullParticipantState2` | `Output *FROSTDKGOutput`, `EqInput []byte`, `Signer Signer`, `Index int`, `HostPubkeys [][]byte`, `Threshold int` |
| `FROSTDKGFullParticipantStateHK1` | `EncState *FROSTDKGEncParticipantStateHK`, `HostKey HostKey`, `HostPubkeys [][]byte`, `Threshold int` |
| `FROSTDKGFullParticipantStateHK2` | `Output *FROSTDKGOutput`, `EqInput []byte`, `HostKey HostKey`, `Index int`, `CS ciphersuite.Ciphersuite`, `HostPubkeys [][]byte`, `Threshold int` |
| `FROSTDKGFullCoordinatorState` | `EncCoordMsg *FROSTDKGEncCoordinatorMsg`, `Output *FROSTDKGOutput`, `EqInput []byte`, `Signer Signer`, `HostPubkeys [][]byte`, `EncShares [][]byte`, `Threshold int` |
| `FROSTDKGFullCoordinatorStateHK` | As `FROSTDKGFullCoordinatorState`, with `CS ciphersuite.Ciphersuite` in place of `Signer` |

Each state type has a `Zeroize()` method. See [Zeroization](#zeroization).

## Encrypted protocol

Share encryption without CertEq. Run [CertEq](#certeq) over the returned `[]byte` before you use an output. See [Encrypted and base variants](engineering.md#encrypted-and-base-variants).

### Encrypted protocol: participant

```go
func FROSTDKGEncParticipantRound1(cs ciphersuite.Ciphersuite, seed []byte, hostSeckey []byte, hostPubkeys [][]byte, t, index int, random []byte) (*FROSTDKGEncParticipantState, *FROSTDKGEncParticipantMsg, error)
func FROSTDKGEncParticipantRound2(cs ciphersuite.Ciphersuite, state *FROSTDKGEncParticipantState, coordMsg *FROSTDKGEncCoordinatorMsg, encryptedSharesForMe []byte) (*FROSTDKGOutput, []byte, error)

func FROSTDKGEncParticipantRound1WithHostKey(cs ciphersuite.Ciphersuite, seed []byte, hostKey HostKey, hostPubkeys [][]byte, t, index int, random []byte) (*FROSTDKGEncParticipantStateHK, *FROSTDKGEncParticipantMsg, error)
func FROSTDKGEncParticipantRound2WithHostKey(cs ciphersuite.Ciphersuite, state *FROSTDKGEncParticipantStateHK, coordMsg *FROSTDKGEncCoordinatorMsg, encryptedSharesForMe []byte) (*FROSTDKGOutput, []byte, error)
```

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `FROSTDKGEncParticipantRound1` | Creates the commitment, proof and encrypted shares | `seed`, host key, host public keys, `random` | `ErrFROSTDKGInvalidThreshold`, `ErrInvalidMinSigners` (`t` is 1), `ErrFROSTDKGInvalidParticipantCount`, `ErrInvalidParticipantIndex`, `*FaultyParticipantError` (duplicate or identity host public key), `ErrInvalidSecretKey`, `ErrUnsupportedCiphersuite`, `ErrFROSTDKGDecryptionFailed` (share encryption failed), go-frost errors |
| `FROSTDKGEncParticipantRound2` | Decrypts and checks the shares; returns the output and the CertEq input | Own state, the coordinator's message, the encrypted shares addressed to this participant | `*FaultyCoordinatorError` (nonce count), `ErrFROSTDKGInvalidParticipantCount`, `ErrFROSTDKGDecryptionFailed`, `*FaultyParticipantError`, `ErrInvalidSecretKey`, `ErrUnsupportedCiphersuite`, go-frost errors, and those of [`FROSTDKGParticipantRound2`](#base-protocol-participant) |
| `FROSTDKGEncParticipantRound1WithHostKey` | Round 1 with a `HostKey` | As round 1, with `hostKey` | As round 1, but errors from `HostKey.ECDH`, unchanged, in place of `ErrInvalidSecretKey` and `ErrUnsupportedCiphersuite` |
| `FROSTDKGEncParticipantRound2WithHostKey` | Round 2 with a `HostKey` | As round 2 | `*FaultyCoordinatorError`, `ErrFROSTDKGInvalidParticipantCount`, `*FaultyParticipantError` (bad host public key), `ErrFROSTDKGDecryptionFailed` (also for any `HostKey.ECDH` error), and those of [`FROSTDKGParticipantRound2`](#base-protocol-participant) |

### Encrypted protocol: coordinator

```go
func FROSTDKGEncCoordinatorRound1(cs ciphersuite.Ciphersuite, msgs []*FROSTDKGEncParticipantMsg, t int, hostPubkeys [][]byte) (*FROSTDKGEncCoordinatorMsg, *FROSTDKGOutput, []byte, [][]byte, error)
```

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `FROSTDKGEncCoordinatorRound1` | Returns the message for all participants, the output, the CertEq input and the encrypted shares by recipient. Works with both key forms. | All participant messages, host public keys | `ErrFROSTDKGInvalidParticipantCount`, `*FaultyParticipantError` (duplicate host public key), those of [`FROSTDKGCoordinatorRound1`](#base-protocol-coordinator), and go-frost errors |

### Encrypted protocol: messages and state

| Type | Fields |
|------|--------|
| `FROSTDKGEncParticipantMsg` | Embeds `*FROSTDKGParticipantMsg`; `Pubnonce []byte`, `EncryptedShares [][]byte` |
| `FROSTDKGEncCoordinatorMsg` | Embeds `*FROSTDKGCoordinatorMsg`; `AllPubnonces [][]byte` |
| `FROSTDKGEncParticipantState` | Embeds `*FROSTDKGParticipantState`; `HostSeckey *secmem.SecretBytes`, `HostPubkeys [][]byte`, `Pubnonce group.Element` |
| `FROSTDKGEncParticipantStateHK` | Embeds `*FROSTDKGParticipantState`; `HostKey HostKey`, `HostPubkeys [][]byte`, `Pubnonce group.Element` |

## Base protocol

Commitments and proofs only. You deliver the shares in secret, and run [CertEq](#certeq) over the returned `[]byte`. See [Encrypted and base variants](engineering.md#encrypted-and-base-variants).

### Base protocol: participant

```go
func FROSTDKGParticipantRound1(cs ciphersuite.Ciphersuite, seed []byte, t, n, index int) (*FROSTDKGParticipantState, *FROSTDKGParticipantMsg, []group.Scalar, error)
func FROSTDKGParticipantRound2(cs ciphersuite.Ciphersuite, state *FROSTDKGParticipantState, coordMsg *FROSTDKGCoordinatorMsg, receivedShares []group.Scalar) (*FROSTDKGOutput, []byte, error)
```

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `FROSTDKGParticipantRound1` | Returns the state, the message and one secret share per participant | `seed`, `t`, `n`, `index` | `ErrInvalidMinSigners`, `ErrInvalidMaxSigners`, `ErrFROSTDKGInvalidParticipantCount` (`n` over 65535), `ErrFROSTDKGInvalidThreshold` (`t` over `n`), `ErrInvalidParticipantIndex`, go-frost errors |
| `FROSTDKGParticipantRound2` | Checks proofs and shares; returns the output and the CertEq input | Own state, the coordinator's message, `receivedShares[j]` from participant `j` | `ErrInvalidParticipantIndex` (nil state), `ErrFROSTDKGCommitmentMismatch`, `ErrFROSTDKGInvalidParticipantCount`, `*FaultyParticipantError`, `ErrIdentityElementInCommitment`, `ErrFROSTDKGInvalidPOP`, `ErrFROSTDKGShareVerificationFailed`, go-frost errors |

### Base protocol: coordinator

```go
func FROSTDKGCoordinatorRound1(cs ciphersuite.Ciphersuite, msgs []*FROSTDKGParticipantMsg, t, n int) (*FROSTDKGCoordinatorMsg, error)
func FROSTDKGCoordinatorOutput(cs ciphersuite.Ciphersuite, commitments []*VSSCommitment, t, n int) (*FROSTDKGOutput, []byte, error)
```

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `FROSTDKGCoordinatorRound1` | Checks the messages and combines them | All participant messages, `t`, `n` | `ErrInvalidMinSigners`, `ErrInvalidMaxSigners`, `ErrFROSTDKGInvalidParticipantCount`, `ErrFROSTDKGInvalidThreshold`, `ErrFROSTDKGInvalidPOP`, `*FaultyParticipantError` (coefficient count is not `t`), `ErrIdentityElementInCommitment` |
| `FROSTDKGCoordinatorOutput` | Returns the public output and the CertEq input | Exactly `n` commitments that `FROSTDKGCoordinatorRound1` accepted, in index order | `ErrMismatchedThreshold`, go-frost errors |

### Base protocol: messages and state

| Type | Fields |
|------|--------|
| `FROSTDKGParticipantMsg` | `Commitment *VSSCommitment`, `POP []byte` |
| `FROSTDKGCoordinatorMsg` | `AllCommitments []*VSSCommitment`, `AllPOPs [][]byte` |
| `FROSTDKGParticipantState` | `Ciphersuite ciphersuite.Ciphersuite`, `Index int`, `Threshold int`, `NumParticipants int`, `VSS *VSS`, `Commitment *VSSCommitment`, `Seed *secmem.SecretBytes` |

### Proofs of possession

The round functions call these for you.

```go
func FROSTDKGProveKnowledge(cs ciphersuite.Ciphersuite, secret group.Scalar, pubkey group.Element, index int) ([]byte, error)
func FROSTDKGVerifyPOP(cs ciphersuite.Ciphersuite, pop []byte, pubkey group.Element, index int) bool
```

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `FROSTDKGProveKnowledge` | Creates a Schnorr proof of knowledge of `secret` | The secret, its public key, the prover's index | go-frost errors |
| `FROSTDKGVerifyPOP` | Returns true if the proof is valid | The proof, the public key, the prover's index | None; returns false |

## Output

```go
type FROSTDKGOutput struct {
	SecretShare     group.Scalar    // nil for the coordinator
	ThresholdPubkey group.Element   // group public key
	PublicShares    []group.Element // one per participant, in index order
}
```

| Method | Does |
|--------|------|
| `(*FROSTDKGOutput) Zeroize()` | Drops the references to the values |
| `(*FROSTDKGOutput) ZeroizeWithGroup(grp group.Group)` | Also overwrites the secret share. Pass the ciphersuite's group; does nothing if `grp` is nil. |

To use the output for signing, see [Output](engineering.md#output).

## Refresh

go-frost identifiers start at 1: DKG index `i` is identifier `i + 1`. For the steps and an example, see [Share refresh](engineering.md#share-refresh).

```go
func RefreshDKGPart1(identifier frost.Identifier, maxSigners uint32, minSigners uint32, cs ciphersuite.Ciphersuite) (*dkg.Round1SecretPackage, *dkg.Round1Package, error)
func RefreshDKGPart2(secretPackage *dkg.Round1SecretPackage, round1Packages map[frost.Identifier]*dkg.Round1Package, cs ciphersuite.Ciphersuite) (*dkg.Round2SecretPackage, map[frost.Identifier]*dkg.Round2Package, error)
func RefreshDKGShares(round2SecretPackage *dkg.Round2SecretPackage, round1Packages map[frost.Identifier]*dkg.Round1Package, round2Packages map[frost.Identifier]*dkg.Round2Package, oldPubKeyPackage *PublicKeyPackage, oldKeyPackage *frost.KeyPackage, cs ciphersuite.Ciphersuite) (*frost.KeyPackage, *PublicKeyPackage, error)

func ComputeRefreshingShares(pubKeyPackage *PublicKeyPackage, maxSigners uint32, minSigners uint32, identifiers []frost.Identifier, cs ciphersuite.Ciphersuite) ([]RefreshingShare, *PublicKeyPackage, error)
func RefreshShare(refreshingShare RefreshingShare, currentKeyPackage *frost.KeyPackage, cs ciphersuite.Ciphersuite) (*frost.KeyPackage, error)
```

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `RefreshDKGPart1` | Starts a refresh between participants | Own identifier, number of remaining participants, unchanged threshold | `ErrInvalidThreshold`, `*FaultyParticipantError` (identifier 0), random source and go-frost errors |
| `RefreshDKGPart2` | Creates one secret package per other participant | Own round 1 secret, round 1 packages of the others, keyed by sender | `*FaultyParticipantError` (package count or commitment length) |
| `RefreshDKGShares` | Returns the new key package and public key package | Own round 2 secret, both rounds' packages from the others, the old packages | `ErrInvalidThreshold`, `ErrInvalidParticipantIndex`, `*FaultyParticipantError` (wrong count, missing package, invalid share, unknown identifier, or own new share does not match its public share) |
| `ComputeRefreshingShares` | Dealer: creates the refreshing shares and the new public key package | Current public key package, unchanged threshold, identifiers of the remaining participants | `ErrInvalidThreshold`, `ErrInvalidParticipantIndex` (identifier 0), `*FaultyParticipantError` (wrong count, duplicate or unknown identifier), `ErrInvalidSeed`, random source errors |
| `RefreshShare` | Participant: applies the dealer's share. Changes only `SecretShare`. Take the new verifying shares from the dealer's new `PublicKeyPackage`. | Own refreshing share, current key package | `ErrInvalidParticipantIndex` (identifier 0), `ErrInvalidShare`, `ErrInvalidThreshold` |

| Type | Fields |
|------|--------|
| `RefreshingShare` | `Identifier frost.Identifier`, `SigningShare group.Scalar` (secret), `Commitment *VSSCommitment` (without the constant term, which is the identity) |
| `PublicKeyPackage` | `VerifyingShares map[frost.Identifier]group.Element`, `VerifyingKey group.Element`, `MinSigners *uint32` (always set it to the threshold) |

## Repair

Repair uses DKG indexes, which start at 0. For the steps and requirements, see [Share repair](engineering.md#share-repair).

```go
func RepairShareStep1(helpers []int, myHelperIndex int, shareI group.Scalar, grp group.Group, participantIndex int) (map[int]group.Scalar, error)
func RepairShareStep2(deltas []group.Scalar) group.Scalar
func RepairShareStep3(sigmas []group.Scalar, participantIndex int, commitment *VSSCommitment, grp group.Group) (group.Scalar, error)
```

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `RepairShareStep1` | Helper: splits its weighted share into one delta per helper | Indexes of all helpers, own position in `helpers` (`myHelperIndex`, not the DKG index), own share, index of the lost share | `ErrInvalidThreshold` (fewer than 2 helpers), `ErrInvalidParticipantIndex`, `ErrDuplicateHelper`, `ErrZeroScalar`, random source errors |
| `RepairShareStep2` | Helper: adds the deltas into a sigma | All deltas for this helper, including its own | None; returns nil for an empty list |
| `RepairShareStep3` | Recovering participant: rebuilds the share | Sigmas of all helpers, own index, the group commitment. With a nil commitment the share is not checked. | `ErrInvalidShare` (no sigmas, or the share does not match), `ErrInvalidParticipantIndex` |

## CertEq

The full protocol calls these for you. For the message layout, see [Message format](../certeq/engineering.md#message-format).

```go
func CertEqMessage(transcript []byte, participantIndex int, hostPubkeys [][]byte, threshold int) []byte
func CertEqParticipantStep(signer Signer, hostSeckey []byte, participantIndex int, hostPubkeys [][]byte, threshold int, transcript []byte, auxRand []byte) ([]byte, error)
func CertEqCoordinatorStep(signatures [][]byte) []byte
func CertEqVerify(signer Signer, hostPubkeys [][]byte, threshold int, transcript []byte, certificate []byte) error
func CertEqCertificateLength(signer Signer, n int) int
```

`transcript` is the CertEq input that a round function returned.

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `CertEqMessage` | Builds the message that participant `participantIndex` signs | Transcript, index, host public keys, threshold | None |
| `CertEqParticipantStep` | Signs that message | Signer, host secret key, and the inputs above. The signers in this package ignore `auxRand`. | `ErrSignerRequired`, `ErrInvalidSecretKey`, `*CertEqSigningError` |
| `CertEqCoordinatorStep` | Joins the signatures into a certificate. Does not check them. | One signature per participant, in index order | None |
| `CertEqVerify` | Verifies every signature in the certificate | Signer, host public keys, threshold, own transcript, certificate | `ErrSignerRequired`, `*CertificateLengthError`, `*InvalidSignatureError` |
| `CertEqCertificateLength` | Returns the certificate length in bytes for `n` participants | Signer, `n` | None |

| Constant | Value | Meaning |
|----------|-------|---------|
| `FROSTDKGTag` | `"FROST-DKG/"` | Domain tag |
| `CertEqPrefixLen` | `33` | Length of the padded message prefix, in bytes |
| `ParticipantIndexSize` | `4` | Length of the encoded participant index, in bytes |

## Host keys

For how to write your own `HostKey`, and who destroys a key, see [Host keys engineering](../host-keys/engineering.md).

```go
type HostKey interface {
	ECDH(theirPubkey []byte) (sharedSecret []byte, err error)
	Sign(message []byte) (signature []byte, err error)
	PublicKey() []byte
}

type HostKeyGenerator interface {
	GenerateHostKey() (HostKey, error)
	LoadHostKey(secretKey []byte) (HostKey, error)
}

func NewSoftwareHostKey(cs ciphersuite.Ciphersuite, secretKey []byte) (*SoftwareHostKey, error)
func NewSoftwareHostKeyWithRNG(cs ciphersuite.Ciphersuite, secretKey []byte, rng io.Reader) (*SoftwareHostKey, error)
func GenerateSoftwareHostKey(cs ciphersuite.Ciphersuite) (*SoftwareHostKey, error)
func GenerateSoftwareHostKeyWithRNG(cs ciphersuite.Ciphersuite, rng io.Reader) (*SoftwareHostKey, error)
func NewSoftwareHostKeyGenerator(cs ciphersuite.Ciphersuite) *SoftwareHostKeyGenerator
func NewSoftwareHostKeyGeneratorWithRNG(cs ciphersuite.Ciphersuite, rng io.Reader) *SoftwareHostKeyGenerator
func VerifyHostKeySignature(cs ciphersuite.Ciphersuite, publicKey, message, signature []byte) error
```

A nil `rng` means `crypto/rand`. In production, use the functions without `WithRNG`.

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `NewSoftwareHostKey`, `NewSoftwareHostKeyWithRNG` | Creates a host key from a copy of `secretKey` | Secret key: 57 bytes for Ed448, 32 for the others | `ErrInvalidSecretKey`, `ErrUnknownCiphersuite`, go-frost errors |
| `GenerateSoftwareHostKey`, `GenerateSoftwareHostKeyWithRNG` | Creates a new random host key | Ciphersuite | `ErrUnknownCiphersuite`, random source errors, go-frost errors |
| `NewSoftwareHostKeyGenerator`, `NewSoftwareHostKeyGeneratorWithRNG` | Creates a generator | Ciphersuite | None; an unknown ciphersuite fails on first use |
| `VerifyHostKeySignature` | Verifies a signature made by `HostKey.Sign` | Public key, message, signature | `ErrInvalidSignature`, `ErrInvalidPublicKey`, `ErrVerificationFailed`, `ErrUnknownCiphersuite` |

`SoftwareHostKey` implements `HostKey`. `SoftwareHostKeyGenerator` implements `HostKeyGenerator`. Neither has exported fields.

| Method | Does | Errors |
|--------|------|--------|
| `(*SoftwareHostKey) ECDH(theirPubkey []byte) ([]byte, error)` | Returns the shared secret with another host public key | `ErrHostKeyZeroized`, `ErrHostKeyECDHFailed` |
| `(*SoftwareHostKey) Sign(message []byte) ([]byte, error)` | Signs a message | `ErrHostKeyZeroized`, `ErrHostKeySignFailed` |
| `(*SoftwareHostKey) PublicKey() []byte` | Returns the public key. Do not modify the slice. | None |
| `(*SoftwareHostKey) SecretKey() []byte` | Returns a copy of the secret key, or nil after `Zeroize`. Zero the copy after use. | None |
| `(*SoftwareHostKey) Zeroize()` | Destroys the secret key | None |
| `(*SoftwareHostKeyGenerator) GenerateHostKey() (HostKey, error)` | As `GenerateSoftwareHostKey` | As `GenerateSoftwareHostKey` |
| `(*SoftwareHostKeyGenerator) LoadHostKey(secretKey []byte) (HostKey, error)` | As `NewSoftwareHostKey` | As `NewSoftwareHostKey` |

The generator methods use the generator's `rng`. Check `err`, not whether the returned `HostKey` is nil.

## Signers

```go
type Signer interface {
	Sign(secretKey []byte, message []byte, auxRand []byte) ([]byte, error)
	Verify(publicKey []byte, message []byte, signature []byte) error
	SecretKeySize() int
	PublicKeySize() int
	SignatureSize() int
	GenerateKey() (secretKey []byte, publicKey []byte, err error)
}
```

Implementations, all structs without fields: `P256Signer`, `Ed25519Signer`, `Ristretto255Signer`, `Ed448Signer`, `Secp256k1Signer`. The methods have pointer receivers. Get one from [`GetSigner`](#setup-and-ciphersuites). For schemes and sizes, see [Signers](../certeq/engineering.md#signers).

| Method | Does | Errors |
|--------|------|--------|
| `Sign` | Signs a message. All five ignore `auxRand`. | `ErrSigningFailed` |
| `Verify` | Returns nil if the signature is valid | `ErrInvalidSignature`, `ErrInvalidPublicKey`, `ErrVerificationFailed` |
| `SecretKeySize`, `PublicKeySize`, `SignatureSize` | Return sizes in bytes | None |
| `GenerateKey` | Creates a key pair. The caller must zero the secret key after use. | Random source and go-frost errors |

## VSS and polynomials

The round functions call these for you. `Polynomial` and `VSS` have no exported fields and hold secrets. `VSSCommitment` is public.

```go
type VSSCommitment struct {
	Coefficients []group.Element // one per polynomial coefficient, constant term first
}

func NewPolynomial(grp group.Group, coeffs []group.Scalar) (*Polynomial, error)
func NewVSS(grp group.Group, f *Polynomial) (*VSS, error)
func Generate(cs ciphersuite.Ciphersuite, seed []byte, t int) (*VSS, error)
func FROSTDKGGenerateVSS(cs ciphersuite.Ciphersuite, seed []byte, t int) (*VSS, error)
func VSSCommitmentFromBytes(grp group.Group, b []byte, t int) (*VSSCommitment, error)
func VerifySecshare(grp group.Group, secshare group.Scalar, pubshare group.Element) bool
```

| Function | Does | Caller supplies | Errors |
|----------|------|-----------------|--------|
| `NewPolynomial` | Creates a polynomial from copies of the coefficients | Coefficients, constant term first | `ErrInvalidPolynomial` (empty list) |
| `NewVSS` | Wraps a polynomial for secret sharing | A polynomial | `ErrInvalidPolynomial` (nil) |
| `Generate` | Derives a polynomial of `t` coefficients from `seed` | `seed`, `t` | `ErrInvalidThreshold` (`t` below 1) |
| `FROSTDKGGenerateVSS` | As `Generate`: the same inputs give the same polynomial | `seed`, `t` | `ErrFROSTDKGInvalidThreshold` (`t` below 1) |
| `VSSCommitmentFromBytes` | Decodes a commitment. Accepts identity elements. | Encoded commitment, `t` | `ErrInvalidCommitmentLength`, go-frost errors |
| `VerifySecshare` | Returns true if the secret share matches the public share | Both shares | None; returns false |

| Method | Does | Errors |
|--------|------|--------|
| `(*Polynomial) Degree() int` | Degree, which is the threshold minus 1 | None |
| `(*Polynomial) Threshold() int` | Number of coefficients | None |
| `(*Polynomial) Eval(x group.Scalar) (group.Scalar, error)` | Value at `x` | `ErrEvalAtZero` |
| `(*Polynomial) ConstantTerm() group.Scalar` | The secret | None |
| `(*Polynomial) Coefficients() []group.Scalar` | The secret coefficients | None |
| `(*Polynomial) Zeroize()` | Clears the coefficients | None |
| `(*VSS) SecshareFor(i int) (group.Scalar, error)` | Secret share of participant `i` | `ErrInvalidParticipantIndex` (`i` below 0) |
| `(*VSS) Secshares(n int) ([]group.Scalar, error)` | Secret shares of participants 0 to `n - 1` | `ErrInvalidParticipantIndex` (`n` below 1) |
| `(*VSS) Commit() *VSSCommitment` | The public commitment | None |
| `(*VSS) Secret() group.Scalar` | The secret | None |
| `(*VSS) Zeroize()` | Clears the polynomial | None |
| `(*VSSCommitment) Threshold() int` | Number of coefficients | None |
| `(*VSSCommitment) Pubshare(grp group.Group, i int) (group.Element, error)` | Public share of participant `i` | `ErrInvalidParticipantIndex` (`i` below 0) |
| `(*VSSCommitment) ToBytes(grp group.Group) ([]byte, error)` | Encodes the commitment. Identity elements become zero bytes. | go-frost errors |
| `(*VSSCommitment) CommitmentToSecret() group.Element` | First coefficient, or nil if there are none | None |
| `(*VSSCommitment) CommitmentToNonconstTerms() []group.Element` | All coefficients but the first | None |
| `(*VSSCommitment) Add(other *VSSCommitment) (*VSSCommitment, error)` | Sum of two commitments | `ErrMismatchedThreshold` |

## Zeroization

For what must be destroyed and when, see [Key material](../security.md#key-material) and [Zeroization](../security.md#zeroization).

```go
func ZeroBytes(b []byte)
func ZeroSlices(slices ...[]byte)
func NewSecureScalar(data []byte) *SecureScalar

type SecretPackage struct {
	Coefficients [][]byte
	SecretShare  []byte
	Seed         []byte
}
```

`SecureScalar` has no exported fields. None of these return errors.

| Function or method | Does |
|--------------------|------|
| `ZeroBytes` | Overwrites a slice with zeros |
| `ZeroSlices` | Overwrites several slices with zeros |
| `NewSecureScalar` | Copies `data` into ordinary memory, then zeroes the caller's slice |
| `(*SecureScalar) Bytes() []byte` | Returns a copy. Zero the copy after use. |
| `(*SecureScalar) Zeroize()` | Destroys the value |
| `(*SecretPackage) Zeroize()` | Clears all fields |

State types with a `Zeroize()` method:

| Type | Note |
|------|------|
| `FROSTDKGParticipantState`, `FROSTDKGEncParticipantState`, `FROSTDKGFullParticipantState1` | Clear the secrets of the round |
| `FROSTDKGEncParticipantStateHK`, `FROSTDKGFullParticipantStateHK1` | Do not destroy the `HostKey`. You own it. |
| `FROSTDKGFullParticipantState2`, `FROSTDKGFullParticipantStateHK2` | Also drop the references in the output that finalize returned, without overwriting the secret share. When you no longer need the output, call its `ZeroizeWithGroup` first, then this. `FROSTDKGFullParticipantStateHK2` does not destroy the `HostKey`. You own it. |
| `FROSTDKGFullCoordinatorState`, `FROSTDKGFullCoordinatorStateHK` | Also drop the references in the output that finalize returned, and zero `FROSTDKGFullCoordinatorMsg1.EncShares`. Send that message, and finish with the output, first. |

For `FROSTDKGOutput`, `SoftwareHostKey`, `Polynomial` and `VSS`, see their sections.

## Errors

For which errors end a session, see [Error semantics](engineering.md#error-semantics). "Reserved" means that no code in the repository returns the error.

### Error values

| Error | Text | Meaning |
|-------|------|---------|
| `ErrInvalidParticipantIndex` | `dkg: invalid participant index` | Index or identifier out of range |
| `ErrInvalidThreshold` | `dkg: invalid threshold` | Threshold or helper count out of range |
| `ErrInvalidMinSigners` | `dkg: min_signers must be at least 2` | `t` below 2 |
| `ErrInvalidMaxSigners` | `dkg: max_signers must be at least 2` | `n` below 2 |
| `ErrInvalidCommitmentLength` | `dkg: invalid commitment length` | Encoded commitment has the wrong length |
| `ErrInvalidShare` | `dkg: invalid share` | Refreshed or repaired share fails its check |
| `ErrZeroScalar` | `dkg: zero scalar` | Two helpers map to the same coordinate |
| `ErrMismatchedThreshold` | `dkg: mismatched threshold` | Commitments have different lengths |
| `ErrInvalidPolynomial` | `dkg: invalid polynomial` | Polynomial is nil or empty |
| `ErrEvalAtZero` | `dkg: evaluation at zero would reveal secret - use ConstantTerm()` | `Eval` called with zero |
| `ErrInvalidSeed` | `dkg: invalid seed` | Random source returned too few bytes |
| `ErrInvalidMessageLength` | `dkg: invalid message length` | Reserved |
| `ErrSecShareSum` | `dkg: secret share sum error` | Reserved |
| `ErrDuplicateHelper` | `dkg: duplicate helper index` | Repair helper listed twice |
| `ErrIdentityElementInCommitment` | `dkg: identity element in commitment` | Constant term of a commitment is the identity element |
| `ErrFROSTDKGInvalidThreshold` | `frostdkg: invalid threshold` | `t` out of range |
| `ErrFROSTDKGInvalidParticipantCount` | `frostdkg: invalid participant count` | `n` over the maximum, or a list with the wrong length |
| `ErrFROSTDKGShareVerificationFailed` | `frostdkg: share verification failed` | Received shares do not match the commitments |
| `ErrFROSTDKGCommitmentMismatch` | `frostdkg: commitment mismatch` | Coordinator message is missing or changed this participant's commitment |
| `ErrFROSTDKGInvalidPOP` | `frostdkg: invalid proof of possession` | Proof missing or invalid |
| `ErrFROSTDKGDecryptionFailed` | `frostdkg: decryption failed` | Share encryption or decryption failed |
| `ErrUnsupportedCiphersuite` | `frostdkg: unsupported ciphersuite` | No key exchange for the ciphersuite |
| `ErrUnknownCiphersuite` | `signer: unknown ciphersuite` | Ciphersuite not in the [list](#setup-and-ciphersuites) |
| `ErrSigningFailed` | `signer: signing failed` | Signer could not sign |
| `ErrVerificationFailed` | `signer: verification failed` | Signature does not match the message and public key |
| `ErrInvalidPublicKey` | `signer: invalid public key` | Public key does not decode |
| `ErrInvalidSignature` | `signer: invalid signature` | Signature is missing, has the wrong length or does not decode. The Schnorr signers also return it for a public key of the wrong length. |
| `ErrInvalidCertificateLength` | `certeq: invalid certificate length` | Certificate has the wrong length. Also matches `*CertificateLengthError`. |
| `ErrInvalidSignatureInCertificate` | `certeq: invalid signature in certificate` | Reserved. Match `*InvalidSignatureError` instead. |
| `ErrInvalidHostPubkey` | `certeq: invalid host public key` | Reserved |
| `ErrInvalidSecretKey` | `certeq: invalid secret key` | Host secret key has the wrong length |
| `ErrSignerRequired` | `certeq: signer is required` | `signer` is nil |
| `ErrHostKeyECDHFailed` | `hostkey: ECDH failed` | Key exchange failed |
| `ErrHostKeySignFailed` | `hostkey: signing failed` | Host key could not sign |
| `ErrHostKeyZeroized` | `hostkey: key has been zeroized` | Host key used after `Zeroize` |

### Error types

Each type has an `Error() string` method with a pointer receiver.

| Type | Fields | Text | Other methods |
|------|--------|------|---------------|
| `InvalidSignatureError` | `ParticipantIndex int`, `Err error` | `certeq: invalid signature from participant %d: %v` | `Unwrap() error` |
| `CertEqSigningError` | `Err error` | `certeq: failed to sign message: %v` | `Unwrap() error` |
| `CertificateLengthError` | `Expected int`, `Got int`, `Participants int` | `certeq: invalid certificate length: expected %d bytes for %d participants, got %d bytes` | `Is(target error) bool` |
| `FaultyParticipantError` | `ParticipantIndex int`, `Reason string` | `dkg: participant %d is faulty: %s` | None |
| `FaultyCoordinatorError` | `Reason string` | `dkg: coordinator is faulty: %s` | None |
| `UnknownFaultyPartyError` (reserved) | `InvestigationData *ParticipantInvestigationData`, `Reason string` | `dkg: unknown faulty party: %s` | None |

In the refresh functions, `ParticipantIndex` holds the go-frost identifier, which starts at 1. For a wrong count, or when the identifier at fault is 0, it is 0 and does not point to a participant. Read `Reason`.

```go
func NewFaultyParticipantError(index int, reason string) *FaultyParticipantError
func NewFaultyCoordinatorError(reason string) *FaultyCoordinatorError
func NewUnknownFaultyPartyError(invData *ParticipantInvestigationData, reason string) *UnknownFaultyPartyError
```

These constructors fill in the fields.

## Unused types

No function in the package takes or returns these types, except that `NewUnknownFaultyPartyError` takes a `*ParticipantInvestigationData`. Do not build on them.

| Type | Fields |
|------|--------|
| `DKGOutput` | `SecretShare group.Scalar`, `ThresholdPubkey group.Element`, `PublicShares []group.Element`. Use [`FROSTDKGOutput`](#output). |
| `EncPedPopParticipantMsg` | `SimplPMsg *SimplPedPopParticipantMsg`, `PubNonce []byte`, `EncShares []group.Scalar` |
| `EncPedPopCoordinatorMsg` | `SimplCMsg *SimplPedPopCoordinatorMsg`, `PubNonces [][]byte` |
| `EncPedPopParticipantState` | `SimplState *SimplPedPopParticipantState`, `PubNonce []byte`, `EncKeys [][]byte`, `Idx int` |
| `EncPedPopInvestigationMsg` | `EncPartialSecshares []group.Scalar`, `PartialPubshares []group.Element` |
| `ParticipantInvestigationData` | `SimplInvData *SimplPedPopInvestigationData`, `EncSecshare group.Scalar`, `Pads []group.Scalar`. Used only by the reserved `UnknownFaultyPartyError`. |
| `SimplPedPopParticipantMsg` | `Com *VSSCommitment`, `Pop []byte` |
| `SimplPedPopCoordinatorMsg` | `ComsToSecrets []group.Element`, `SumComsToNonconstTerms []group.Element`, `Pops [][]byte` |
| `SimplPedPopParticipantState` | `Threshold int`, `NumParticipants int`, `Idx int`, `ComToSecret group.Element` |
| `SimplPedPopInvestigationData` | `NumParticipants int`, `Idx int`, `Secshare group.Scalar`, `Pubshare group.Element` |
