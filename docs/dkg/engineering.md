# DKG engineering

> **Status: NORMATIVE** · Scope: DKG protocol, share refresh and share repair in `pkg/dkg` · Last verified: 2026-12-23
> Conflicts with this document are defects. Fix them here first.

This page is for Go developers who call `pkg/dkg` directly. A DKG gives each of `n` participants a share of a new signing key. Any `t` of them can sign, and no one ever holds the whole key.

**Requirement:** DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted. This holds for every DKG function on this page.

The library works in process: each function takes the messages from the step before and returns the next ones. Your application carries them between machines. No network transport completes a DKG; `RunDKG` returns `transport.ErrDKGNotImplemented`.

## Exported surface

### Protocol variants

| Variant | Functions | Use |
|---------|-----------|-----|
| Full | `FROSTDKGFull...` | The complete protocol, with share encryption and [CertEq](../certeq/engineering.md). Use this one by default. |
| Encrypted | `FROSTDKGEnc...` | Share encryption, without CertEq |
| Base | `FROSTDKGParticipantRound1` and related | Commitments and proofs only. You deliver the shares. |

The full and encrypted variants also have `WithHostKey` versions for keys behind the `HostKey` interface. See [Host keys](../host-keys/engineering.md).

### Full protocol

Before the first step, every participant has a host key pair and the host public keys of all participants, in index order.

| Step | Who | Function | Sends |
|------|-----|----------|-------|
| 1 | Each participant | `FROSTDKGFullParticipantStep1` | `FROSTDKGFullParticipantMsg1` to the coordinator |
| 2 | Coordinator | `FROSTDKGFullCoordinatorStep1` | To each participant: `EncCoordMsg` and only that participant's entry of `EncShares` |
| 3 | Each participant | `FROSTDKGFullParticipantStep2` | `FROSTDKGFullParticipantMsg2` to the coordinator |
| 4 | Coordinator | `FROSTDKGFullCoordinatorFinalize` | `FROSTDKGFullCoordinatorMsg2` to every participant |
| 5 | Each participant | `FROSTDKGFullParticipantFinalize` | Nothing. Returns the output. |

```go
func FROSTDKGFullParticipantStep1(
	cs ciphersuite.Ciphersuite,
	hostSeckey []byte,
	hostPubkeys [][]byte,
	t int,
	index int,
	random []byte,
) (*FROSTDKGFullParticipantState1, *FROSTDKGFullParticipantMsg1, error)

func FROSTDKGFullCoordinatorStep1(
	cs ciphersuite.Ciphersuite,
	msgs []*FROSTDKGFullParticipantMsg1,
	t int,
	hostPubkeys [][]byte,
) (*FROSTDKGFullCoordinatorState, *FROSTDKGFullCoordinatorMsg1, error)

func FROSTDKGFullParticipantStep2(
	cs ciphersuite.Ciphersuite,
	state1 *FROSTDKGFullParticipantState1,
	coordMsg1 *FROSTDKGFullCoordinatorMsg1,
) (*FROSTDKGFullParticipantState2, *FROSTDKGFullParticipantMsg2, error)

func FROSTDKGFullCoordinatorFinalize(
	state *FROSTDKGFullCoordinatorState,
	msgs2 []*FROSTDKGFullParticipantMsg2,
) (*FROSTDKGFullCoordinatorMsg2, *FROSTDKGOutput, error)

func FROSTDKGFullParticipantFinalize(
	state2 *FROSTDKGFullParticipantState2,
	coordMsg2 *FROSTDKGFullCoordinatorMsg2,
	hostPubkeys [][]byte,
) (*FROSTDKGOutput, error)
```

`random` must be 32 fresh, secret bytes from `crypto/rand`. Never reuse it. Put `msgs` and `msgs2` in participant index order.

What each message carries:

| Message | Field | Content |
|---------|-------|---------|
| `FROSTDKGFullParticipantMsg1` | `EncMsg.Commitment` | VSS commitment to the participant's polynomial: `t` group elements |
| | `EncMsg.POP` | Schnorr proof that the participant knows the polynomial's constant term |
| | `EncMsg.Pubnonce` | Public nonce for share encryption |
| | `EncMsg.EncryptedShares` | One share entry per participant, in index order |
| `FROSTDKGFullCoordinatorMsg1` | `EncCoordMsg.AllCommitments`, `AllPOPs`, `AllPubnonces` | The values above from all participants, in index order |
| | `EncShares` | `EncShares[i]` holds the entries for participant `i`, joined in sender order |
| `FROSTDKGFullParticipantMsg2` | `Signature` | CertEq signature over the session |
| `FROSTDKGFullCoordinatorMsg2` | `Certificate` | All CertEq signatures |

The message types have no encoding method. To send one, encode its fields yourself.
Turn each `*VSSCommitment` into bytes with `ToBytes(cs.Group())`, and read it back
with `VSSCommitmentFromBytes(cs.Group(), b, t)`. Every other field is already bytes.
Send participant `i` only `EncShares[i]`. The receiver puts it at index `i` of an
`EncShares` slice with `n` entries, because step 2 reads `EncShares[index]`.

### Encrypted and base variants

```go
func FROSTDKGEncParticipantRound1(
	cs ciphersuite.Ciphersuite,
	seed []byte,
	hostSeckey []byte,
	hostPubkeys [][]byte,
	t, index int,
	random []byte,
) (*FROSTDKGEncParticipantState, *FROSTDKGEncParticipantMsg, error)

func FROSTDKGEncCoordinatorRound1(
	cs ciphersuite.Ciphersuite,
	msgs []*FROSTDKGEncParticipantMsg,
	t int,
	hostPubkeys [][]byte,
) (*FROSTDKGEncCoordinatorMsg, *FROSTDKGOutput, []byte, [][]byte, error)

func FROSTDKGEncParticipantRound2(
	cs ciphersuite.Ciphersuite,
	state *FROSTDKGEncParticipantState,
	coordMsg *FROSTDKGEncCoordinatorMsg,
	encryptedSharesForMe []byte, // All encrypted shares destined for this participant
) (*FROSTDKGOutput, []byte, error)
```

`FROSTDKGEncCoordinatorRound1` returns, in order: the message for all participants, the coordinator's output, the CertEq input, and the encrypted shares. Send entry `i` of the last value to participant `i`.

```go
func FROSTDKGParticipantRound1(cs ciphersuite.Ciphersuite, seed []byte, t, n, index int) (*FROSTDKGParticipantState, *FROSTDKGParticipantMsg, []group.Scalar, error)

func FROSTDKGCoordinatorRound1(cs ciphersuite.Ciphersuite, msgs []*FROSTDKGParticipantMsg, t, n int) (*FROSTDKGCoordinatorMsg, error)

func FROSTDKGParticipantRound2(
	cs ciphersuite.Ciphersuite,
	state *FROSTDKGParticipantState,
	coordMsg *FROSTDKGCoordinatorMsg,
	receivedShares []group.Scalar, // shares[j] is the share from participant j for this participant
) (*FROSTDKGOutput, []byte, error)

func FROSTDKGCoordinatorOutput(cs ciphersuite.Ciphersuite, commitments []*VSSCommitment, t, n int) (*FROSTDKGOutput, []byte, error)
```

In the base variant, the scalars from round 1 are the shares: send entry `j` to participant `j` in secret, and keep your own entry. Participant `j` passes everything it received, plus its own entry, to round 2.

In both variants:

- `seed` determines the participant's polynomial. Use 32 fresh, secret bytes from `crypto/rand`, separate from `random`.
- The `[]byte` returned next to an output is the CertEq input. Run [CertEq](../certeq/engineering.md) over it before you use the output.

### Output

| `FROSTDKGOutput` field | Type | Content |
|-------|------|---------|
| `SecretShare` | `group.Scalar` | This participant's secret share. `nil` in the coordinator's output. |
| `ThresholdPubkey` | `group.Element` | The group's public key |
| `PublicShares` | `[]group.Element` | The public share of every participant, by index |

### Example: a DKG run

This program runs a 2-of-3 DKG with all parties in one process. In a real deployment, each participant holds only its own host secret key and state.

```go
package main

import (
	"crypto/rand"
	"errors"
	"fmt"
	"log"

	"github.com/jeremyhahn/go-frostdkg/pkg/dkg"
)

func main() {
	if err := run(2, 3); err != nil {
		log.Fatal(err)
	}
}

func run(t, n int) error {
	cs, err := dkg.CiphersuiteByID(dkg.CiphersuiteEd25519)
	if err != nil {
		return err
	}
	signer, err := dkg.GetSigner(cs)
	if err != nil {
		return err
	}

	// Host keys
	hostSeckeys := make([][]byte, n)
	hostPubkeys := make([][]byte, n)
	for i := range n {
		hostSeckeys[i], hostPubkeys[i], err = signer.GenerateKey()
		if err != nil {
			return err
		}
		defer dkg.ZeroBytes(hostSeckeys[i])
	}

	// Step 1: participants
	states1 := make([]*dkg.FROSTDKGFullParticipantState1, n)
	msgs1 := make([]*dkg.FROSTDKGFullParticipantMsg1, n)
	for i := range n {
		random := make([]byte, 32)
		if _, err = rand.Read(random); err != nil {
			return err
		}
		states1[i], msgs1[i], err = dkg.FROSTDKGFullParticipantStep1(cs, hostSeckeys[i], hostPubkeys, t, i, random)
		dkg.ZeroBytes(random)
		if err != nil {
			return err
		}
		defer states1[i].Zeroize()
	}

	// Step 2: coordinator
	coordState, coordMsg1, err := dkg.FROSTDKGFullCoordinatorStep1(cs, msgs1, t, hostPubkeys)
	if err != nil {
		return err
	}

	// Step 3: participants
	states2 := make([]*dkg.FROSTDKGFullParticipantState2, n)
	msgs2 := make([]*dkg.FROSTDKGFullParticipantMsg2, n)
	for i := range n {
		states2[i], msgs2[i], err = dkg.FROSTDKGFullParticipantStep2(cs, states1[i], coordMsg1)
		if err != nil {
			return err
		}
	}

	// Step 4: coordinator
	coordMsg2, coordOutput, err := dkg.FROSTDKGFullCoordinatorFinalize(coordState, msgs2)
	if err != nil {
		return err
	}

	// Step 5: participants
	for i := range n {
		output, err := dkg.FROSTDKGFullParticipantFinalize(states2[i], coordMsg2, hostPubkeys)
		if err != nil {
			return err
		}
		defer output.ZeroizeWithGroup(cs.Group())

		if !output.ThresholdPubkey.Equal(coordOutput.ThresholdPubkey) {
			return errors.New("group public keys differ")
		}
	}

	pubkey, err := cs.Group().SerializeElement(coordOutput.ThresholdPubkey)
	if err != nil {
		return err
	}
	fmt.Printf("group public key: %x\n", pubkey)
	return nil
}
```

### Share refresh

A refresh gives participants new shares of the same key. The group public key and the threshold stay the same. To remove participants, run the refresh without them. At least `minSigners` participants must remain.

Refresh uses go-frost types: `frost.KeyPackage`, and `frost.Identifier`, which starts at 1. DKG index `i` is identifier `i + 1`. In the signatures below, `dkg.` is go-frost's `pkg/frost/keygen/dkg`.

**Between participants.** Use this after a DKG. There is no dealer.

```go
func RefreshDKGPart1(
	identifier frost.Identifier,
	maxSigners uint32,
	minSigners uint32,
	cs ciphersuite.Ciphersuite,
) (*dkg.Round1SecretPackage, *dkg.Round1Package, error)

func RefreshDKGPart2(
	secretPackage *dkg.Round1SecretPackage,
	round1Packages map[frost.Identifier]*dkg.Round1Package,
	cs ciphersuite.Ciphersuite,
) (*dkg.Round2SecretPackage, map[frost.Identifier]*dkg.Round2Package, error)

func RefreshDKGShares(
	round2SecretPackage *dkg.Round2SecretPackage,
	round1Packages map[frost.Identifier]*dkg.Round1Package,
	round2Packages map[frost.Identifier]*dkg.Round2Package,
	oldPubKeyPackage *PublicKeyPackage,
	oldKeyPackage *frost.KeyPackage,
	cs ciphersuite.Ciphersuite,
) (*frost.KeyPackage, *PublicKeyPackage, error)
```

1. Each participant calls `RefreshDKGPart1`, keeps the secret package, and broadcasts the `Round1Package`: a commitment and a proof of knowledge.
2. Each participant calls `RefreshDKGPart2`. The returned map is keyed by recipient. Send each `Round2Package`, which holds a secret share, only to its recipient, over a confidential, authenticated channel.
3. Each participant calls `RefreshDKGShares` and gets its new key package and the new public key package.

Key the maps you pass in by sender. They hold the packages of the other `maxSigners - 1` participants, not your own.

**With a trusted dealer.** Use this when a trusted dealer created the original shares.

```go
func ComputeRefreshingShares(
	pubKeyPackage *PublicKeyPackage,
	maxSigners uint32,
	minSigners uint32,
	identifiers []frost.Identifier,
	cs ciphersuite.Ciphersuite,
) ([]RefreshingShare, *PublicKeyPackage, error)

func RefreshShare(
	refreshingShare RefreshingShare,
	currentKeyPackage *frost.KeyPackage,
	cs ciphersuite.Ciphersuite,
) (*frost.KeyPackage, error)
```

1. The dealer calls `ComputeRefreshingShares`. It sends each `RefreshingShare` in secret to the participant named in `Identifier`, and the new `PublicKeyPackage` to everyone.
2. Each participant calls `RefreshShare`. This changes only `SecretShare`. Take the new verifying shares from the new `PublicKeyPackage`.

After either kind of refresh, use only new shares together. An old share does not work with new ones. Destroy the old shares only after all participants confirm that they hold the same new `PublicKeyPackage`.

This example refreshes the outputs of a DKG run:

```go
package example

import (
	"github.com/jeremyhahn/go-frost/pkg/frost"
	"github.com/jeremyhahn/go-frost/pkg/frost/ciphersuite"
	"github.com/jeremyhahn/go-frost/pkg/frost/group"
	frostdkg "github.com/jeremyhahn/go-frost/pkg/frost/keygen/dkg"

	"github.com/jeremyhahn/go-frostdkg/pkg/dkg"
)

func refresh(cs ciphersuite.Ciphersuite, outputs []*dkg.FROSTDKGOutput, threshold int) (map[frost.Identifier]*frost.KeyPackage, *dkg.PublicKeyPackage, error) {
	minSigners, maxSigners := uint32(threshold), uint32(len(outputs))

	// Convert the DKG outputs to key packages.
	oldPub := &dkg.PublicKeyPackage{
		VerifyingShares: make(map[frost.Identifier]group.Element),
		VerifyingKey:    outputs[0].ThresholdPubkey,
		MinSigners:      &minSigners,
	}
	oldKeys := make(map[frost.Identifier]*frost.KeyPackage)
	for i, output := range outputs {
		id := frost.Identifier(i + 1)
		oldPub.VerifyingShares[id] = output.PublicShares[i]
		oldKeys[id] = &frost.KeyPackage{
			Identifier:     id,
			SecretShare:    output.SecretShare,
			GroupPublicKey: output.ThresholdPubkey,
			MinSigners:     minSigners,
			MaxSigners:     maxSigners,
		}
	}

	// round1[a][b] and round2[a][b] are the packages that a received from b.
	round1 := make(map[frost.Identifier]map[frost.Identifier]*frostdkg.Round1Package)
	round2 := make(map[frost.Identifier]map[frost.Identifier]*frostdkg.Round2Package)
	for id := range oldKeys {
		round1[id] = make(map[frost.Identifier]*frostdkg.Round1Package)
		round2[id] = make(map[frost.Identifier]*frostdkg.Round2Package)
	}

	// Part 1: broadcast a commitment.
	secrets1 := make(map[frost.Identifier]*frostdkg.Round1SecretPackage)
	for id := range oldKeys {
		secret, pkg, err := dkg.RefreshDKGPart1(id, maxSigners, minSigners, cs)
		if err != nil {
			return nil, nil, err
		}
		secrets1[id] = secret
		for other := range oldKeys {
			if other != id {
				round1[other][id] = pkg
			}
		}
	}

	// Part 2: send one share to each other participant.
	secrets2 := make(map[frost.Identifier]*frostdkg.Round2SecretPackage)
	for id := range oldKeys {
		secret, pkgs, err := dkg.RefreshDKGPart2(secrets1[id], round1[id], cs)
		if err != nil {
			return nil, nil, err
		}
		secrets2[id] = secret
		for recipient, pkg := range pkgs {
			round2[recipient][id] = pkg
		}
	}

	// Part 3: compute the new shares.
	newKeys := make(map[frost.Identifier]*frost.KeyPackage)
	var newPub *dkg.PublicKeyPackage
	for id := range oldKeys {
		key, pub, err := dkg.RefreshDKGShares(secrets2[id], round1[id], round2[id], oldPub, oldKeys[id], cs)
		if err != nil {
			return nil, nil, err
		}
		newKeys[id], newPub = key, pub // all participants must hold the same pub
	}
	return newKeys, newPub, nil
}
```

### Share repair

Repair rebuilds a lost share with the help of other participants. The helpers do not reveal their shares, and no one rebuilds the group's secret key. The rebuilt share is the same as the lost one.

```go
func RepairShareStep1(
	helpers []int,
	myHelperIndex int,
	shareI group.Scalar,
	grp group.Group,
	participantIndex int,
) (map[int]group.Scalar, error)

func RepairShareStep2(deltas []group.Scalar) group.Scalar

func RepairShareStep3(
	sigmas []group.Scalar,
	participantIndex int,
	commitment *VSSCommitment,
	grp group.Group,
) (group.Scalar, error)
```

1. Each helper calls `RepairShareStep1`. The returned map is keyed by the helper's participant index. The helper keeps its own delta and sends each other delta to its helper over a confidential, authenticated channel.
2. Each helper calls `RepairShareStep2` with all deltas meant for it, including its own. It sends the result, sigma, to the recovering participant over a confidential, authenticated channel.
3. The recovering participant calls `RepairShareStep3` with the sigmas of all helpers.

Requirements:

- Use at least as many helpers as the threshold. The recovering participant is not a helper.
- All helpers pass the same `helpers` slice, in the same order.
- `helpers` and `participantIndex` use DKG indexes, which start at 0. `myHelperIndex` is the helper's position in `helpers`.
- Verify the rebuilt share. Pass the sum of all participants' DKG commitments as `commitment`. `FROSTDKGOutput` does not contain it, so save it during the DKG, as shown below.
- After a refresh, the DKG commitments no longer match the shares. Pass `nil` as `commitment`, then check the share with `VerifySecshare` against the participant's entry in the new `PublicKeyPackage.VerifyingShares`.

```go
package example

import (
	"github.com/jeremyhahn/go-frost/pkg/frost/ciphersuite"
	"github.com/jeremyhahn/go-frost/pkg/frost/group"

	"github.com/jeremyhahn/go-frostdkg/pkg/dkg"
)

// groupCommitment sums the commitments from step 2 of the DKG.
func groupCommitment(msg *dkg.FROSTDKGFullCoordinatorMsg1) (*dkg.VSSCommitment, error) {
	all := msg.EncCoordMsg.AllCommitments
	sum := all[0]
	for _, commitment := range all[1:] {
		var err error
		if sum, err = sum.Add(commitment); err != nil {
			return nil, err
		}
	}
	return sum, nil
}

// repair rebuilds the share of participant lost. shares holds each helper's
// share, by participant index.
func repair(cs ciphersuite.Ciphersuite, shares map[int]group.Scalar, helpers []int, lost int, commitment *dkg.VSSCommitment) (group.Scalar, error) {
	grp := cs.Group()

	// Step 1: each helper creates one delta per helper.
	received := make(map[int][]group.Scalar)
	for position, helper := range helpers {
		deltas, err := dkg.RepairShareStep1(helpers, position, shares[helper], grp, lost)
		if err != nil {
			return nil, err
		}
		for recipient, delta := range deltas {
			received[recipient] = append(received[recipient], delta)
		}
	}

	// Step 2: each helper adds up the deltas it received.
	sigmas := make([]group.Scalar, len(helpers))
	for position, helper := range helpers {
		sigmas[position] = dkg.RepairShareStep2(received[helper])
	}

	// Step 3: the recovering participant rebuilds and verifies its share.
	return dkg.RepairShareStep3(sigmas, lost, commitment, grp)
}
```

## Invariants

- The threshold is at least 2 (`MinThreshold`) and at most `n`. A DKG has from 2 (`MinParticipants`) to 65535 (`MaxParticipants`) participants.
- DKG and repair indexes start at 0. A participant with index `i` holds the polynomial value at `i + 1`.
- Every commitment has exactly `t` elements, and its first element is not the identity.
- `SecretShare` times the group generator equals the participant's entry in `PublicShares`.
- All parties use the same ciphersuite, threshold and order of host public keys.
- An output is valid only after CertEq succeeds. In the full protocol, that is when finalize returns without an error.

[Security](../security.md) lists what the code enforces and what it leaves to you.

## Error semantics

If any step returns an error, stop the session. Start a new one with fresh randomness. Compare sentinel errors with `errors.Is` and read typed errors with `errors.As`.

DKG:

| Error | Meaning |
|-------|---------|
| `ErrInvalidMinSigners` | The threshold is below 2 |
| `ErrInvalidMaxSigners` | There are fewer than 2 participants |
| `ErrFROSTDKGInvalidThreshold` | The threshold is above the number of participants. The encrypted and full step 1 for participants also return it for a threshold below 1. |
| `ErrFROSTDKGInvalidParticipantCount` | There are too many participants, or a list does not have one entry per participant |
| `ErrInvalidParticipantIndex` | The index is outside `0` to `n - 1`, or the state passed to `FROSTDKGParticipantRound2` is `nil` |
| `ErrFROSTDKGInvalidPOP` | A proof of possession is invalid, or `FROSTDKGCoordinatorRound1` got a `nil` message or commitment. The participant is not named. |
| `ErrIdentityElementInCommitment` | The first element of a commitment is the identity |
| `ErrFROSTDKGCommitmentMismatch` | The coordinator's message has a different commitment for this participant, or `FROSTDKGParticipantRound2` got a `nil` coordinator message |
| `ErrFROSTDKGShareVerificationFailed` | The summed share does not match the commitments. The sender is not named. |
| `*FaultyParticipantError` | The input of one participant is wrong, for example a commitment of the wrong length or a duplicate host public key. `ParticipantIndex` starts at 0. |
| `*FaultyCoordinatorError` | The coordinator sent the wrong number of public nonces |

The [host key](../host-keys/engineering.md#errors) and [CertEq](../certeq/engineering.md#errors) pages list the errors for keys, decryption, signatures and certificates. Errors from go-frost, for example for bytes that are not a valid group element, can be returned unchanged.

Refresh:

| Error | Meaning |
|-------|---------|
| `ErrInvalidThreshold` | `minSigners` is below 2, above `maxSigners`, or different from the original threshold |
| `ErrInvalidShare` | `RefreshShare` got a share that does not match its commitment |
| `*FaultyParticipantError` | A package or identifier is wrong or missing, or a share is invalid. `ParticipantIndex` holds the identifier, which starts at 1. It is 0 when the number of packages or identifiers is wrong, or when the identifier at fault is 0. It then does not point to a participant. |
| `ErrInvalidParticipantIndex` | `ComputeRefreshingShares`, `RefreshShare` or `RefreshDKGShares` got identifier 0 |

Repair:

| Error | Meaning |
|-------|---------|
| `ErrInvalidThreshold` | There are fewer than 2 helpers |
| `ErrDuplicateHelper` | A helper is listed twice |
| `ErrInvalidParticipantIndex` | An index is negative, or `myHelperIndex` is outside `helpers` |
| `ErrInvalidShare` | There are no sigmas, or the rebuilt share does not match `commitment` |

`RepairShareStep2` returns `nil` for an empty slice.

## Configuration

The ciphersuite is the only setting besides the function arguments. The package reads no files or environment variables. All parties must use the same ciphersuite.

```go
func CiphersuiteByID(id string) (ciphersuite.Ciphersuite, error)
```

| Constant | ID |
|----------|----|
| `CiphersuiteEd25519` | `FROST-ED25519-SHA512-v1` |
| `CiphersuiteRistretto255` | `FROST-RISTRETTO255-SHA512-v1` |
| `CiphersuiteP256` | `FROST-P256-SHA256-v1` |
| `CiphersuiteEd448` | `FROST-ED448-SHAKE256-v1` |
| `CiphersuiteSecp256k1` | `FROST-secp256k1-SHA256-v1` |

IDs are case-sensitive. Any other value returns `ErrUnknownCiphersuite`. You can also call a go-frost constructor, for example `ed25519_sha512.New()`. There is no default in `pkg/dkg`.

## Persistence

The package stores nothing. Your application saves what it needs:

- **After a DKG:** the secret share, the group public key, the public shares, the threshold, the ciphersuite ID and the participant's index. For repair, also save the summed commitment.
- **Encoding:** use `SerializeScalar` and `SerializeElement` of `cs.Group()`. For commitments, use `ToBytes` and `VSSCommitmentFromBytes`.
- **During a session:** the state values stay in memory and have no encoding. If a process stops during a session, start a new one.

Protect saved shares as secrets. Clear states with `Zeroize` and outputs with `ZeroizeWithGroup`. A step 2 state shares memory with its output, so finish with the output first. See [Key material](../security.md#key-material).

## Test strategy

```bash
make test-dkg   # pkg/dkg with the race detector
```

| Area | What the tests check |
|------|----------------------|
| Protocol | Complete runs of the full protocol with all five ciphersuites, and with several thresholds. All participants must get the same group key, and each secret share must match its public share. |
| Test vectors | RFC 9591 vectors for all five ciphersuites. DKG vectors from `test/testvectors` for all but Ed448. |
| Refresh | Complete runs between participants with Ed25519 and P-256. The group key must stay the same and the shares must change. |
| Repair | Complete runs with Ed25519 and ristretto255. The rebuilt share must equal the lost one. |
| Errors | Invalid parameters, messages, proofs and shares |
| Memory | `Zeroize` clears the secrets a state owns and leaves a borrowed `HostKey` usable |

A change to a protocol step needs a complete run and a test for each new error.

## Observability

The package writes no logs and exports no metrics. Everything it reports is in the returned errors. Do not log states, outputs, shares, deltas, sigmas or random inputs.
