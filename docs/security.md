# Security Policy

> **Status: NORMATIVE** · Scope: go-frostdkg · Last verified: 2026-12-27
> Conflicts with this document are defects. Fix them here first.

## Supported Versions

| Version | Supported |
|---------|-----------|
| 0.x.x   | Yes       |

## Reporting a Vulnerability

- **Sensitive issues**: open a private
  [GitHub security advisory](https://github.com/jeremyhahn/go-frostdkg/security/advisories).
- **Non-sensitive issues**: open a public GitHub issue.

We aim to respond to security reports within 48 hours.

## What Is Protected Today

The security properties below belong to the protocol engine, `pkg/dkg`. They do
not apply to a DKG started over a network transport, because no network transport
completes one: `RunDKG` ends in `transport.ErrDKGNotImplemented`. The in-memory
transport is a test double with fixed output. Never use its result as a key.

## Requirements

- DKG messages must travel over confidential, authenticated channels.
- The coordinator must be trusted.

These requirements apply to every DKG function in `pkg/dkg`, including the ones
that encrypt shares. The code does not check that you meet them.

## Protocol Properties

### Enforced by `pkg/dkg`

- **Parameters**: the threshold is at least 2 and at most the participant count.
- **Proof of possession**: each participant proves knowledge of its polynomial's
  constant term. Invalid proofs are rejected.
- **Share verification**: each participant checks its summed share against the
  summed VSS commitments.
- **Own commitment**: each participant checks that its own commitment is unchanged
  in the combined message.
- **Agreement**: in the full protocol, a participant accepts the output only after
  verifying a CertEq signature from every participant over the same transcript.

### Share encryption

The `FROSTDKGEnc*` and `FROSTDKGFull*` functions add a layer of share encryption,
with keys derived by ECDH between host keys. The base functions
`FROSTDKGParticipantRound1` and `FROSTDKGParticipantRound2` do not. This layer
does not replace the [requirements](#requirements) above. See
[Host keys](host-keys/engineering.md).

```
pad             = H4("ecdh pad", sender nonce, shared point)   (simplified)
encrypted_share = share XOR pad
```

### Not provided

- **Forward secrecy**: the encryption relies on long-term host keys. If a host key
  is compromised, treat the shares encrypted with it as exposed, including those
  from past ceremonies.
- **Authenticated encryption**: the cipher does not detect changes. A changed
  share is caught later, by the share check.
- **Session ID in CertEq**: signatures cover the participant index, threshold,
  participant count, host public keys and commitments, but no session ID. Use
  fresh randomness for every ceremony.

The CertEq message is:

```
"FROST-DKG/certeq" (zero-padded to 33 bytes) || index || threshold || n || hostpubkeys || transcript
```

## Transport Security

| Transport | Encryption | Notes |
|---|---|---|
| gRPC, HTTP | TLS 1.3 when configured, otherwise none | A server uses TLS when both a certificate and a key are set. A client uses TLS when a certificate or a CA file is set. |
| QUIC | TLS 1.3, always | Configuration without TLS is rejected |
| libp2p | Noise or libp2p TLS, always | Ties each participant index to its peer ID. Any peer may join until the session is full. |
| Unix socket | None | A server from `NewUnixServer` sets the socket's mode to `0600` when it starts. The CLI does not use that server and does not set the mode, so protect the socket's directory. |

- The TLS helpers set TLS 1.3 as both minimum and maximum version. Go selects the
  cipher suite.
- A server requires client certificates (mTLS) only when a CA file is configured.
- Certificate pinning is not implemented.
- The CLI `--insecure` flag lets the commands run without TLS files. On gRPC
  and HTTP this means plaintext. It does not turn off certificate verification
  when TLS is in use.

When you deploy a coordinator:

1. Configure TLS, and use mTLS with a CA you control.
2. Do not use `--insecure` outside local testing.
3. Restrict network access to the expected participants.
4. Put rate limiting in front of the coordinator. Only libp2p has a bandwidth
   limiter, and it has no limit unless you set one.

## Key Material

### Host keys

`dkg.HostKey` is an interface with `ECDH`, `Sign` and `PublicKey`. The repository
provides one implementation, `SoftwareHostKey`. It includes no TPM, HSM or
PKCS#11 implementation and no key attestation. You can write a hardware-backed
implementation. It must:

- return the raw shared point from `ECDH`, without hashing;
- sign as `SoftwareHostKey` does: ECDSA for P-256, Schnorr for the others;
- serialize the public key in the ciphersuite's format.

### Session randomness

Session randomness is a **secret, not a public nonce**. The participant's
polynomial is derived from it. Generate it with `crypto/rand`, keep it secret and
never reuse it.

### Secrets held in enclaves

These fields are `secmem.SecretBytes` values: encrypted in memory, and decrypted
only while an operation uses them.

| Secret | Where |
|---|---|
| Host secret key bytes | `SoftwareHostKey`, `DKGParams.HostSeckey` |
| Session randomness | `DKGParams.Random` |
| Participant session seed | `FROSTDKGParticipantState.Seed` |
| Host key held by DKG state | `FROSTDKGEncParticipantState.HostSeckey`, `FROSTDKGFullParticipantState1.HostSeckey` |
| Secret share in a transport result | `DKGResult.SecretShare` |

Read a secret inside a callback, and do not keep the bytes after it returns:

```go
err := secmem.WithSecret(result.SecretShare, func(share []byte) error {
    return persist(share) // do not retain share
})
```

`transport.SealSecret` copies its input before sealing it. The caller must still
wipe the original. `secmem.NewSecretBytes` wipes the slice it is given.

### Secrets not held in enclaves

- `FROSTDKGOutput.SecretShare` is a `group.Scalar`. Wipe it with
  `ZeroizeWithGroup`. Plain `Zeroize` only drops the reference.
- `SoftwareHostKey` also keeps a scalar derived from the secret key in ordinary
  memory.
- `SoftwareHostKey.SecretKey()` returns plain bytes so that a key can be saved.
  Wipe them with `dkg.ZeroBytes` after use.
- `SecretPackage` and `SecureScalar` hold plain bytes. They are exported, but
  only tests in this repository use them.
- Share refresh and repair functions use plain scalars and packages. The caller
  must protect them in memory and in transit.
- The CLI handles hex-encoded shares as strings, which cannot be wiped reliably.

Host public keys, the threshold public key and the public shares are public. The
list of secrets above may not be complete. Do not assume that any other value is
public.

### Zeroization

```go
defer state.Zeroize()
defer output.ZeroizeWithGroup(cs.Group())
defer dkg.ZeroBytes(secretKey)
```

`DKGParams.Zeroize`, `DKGResult.Zeroize` and the DKG state `Zeroize` methods
destroy the enclaves they own.

**The caller owns a `HostKey`.** The `*WithHostKey` functions only borrow it, and
the state's `Zeroize` only drops the reference. Zeroize the key yourself when you
no longer need it, not after each ceremony.

```go
hostKey, err := dkg.GenerateSoftwareHostKey(cs)
if err != nil {
    return err
}
defer hostKey.Zeroize()

state1, msg1, err := dkg.FROSTDKGFullParticipantStep1WithHostKey(
    cs, hostKey, hostPubkeys, threshold, index, random)
```

### Files

- `certgen` creates new private key files with mode `0600`, and creates its output directory
  with mode `0750`.
- The CLI creates new key share files with mode `0600`. It does so only after a
  successful DKG, which no network transport reaches.
- Store shares and backups encrypted, and limit who can read them.

## Known Vulnerabilities

This section covers the entries in the `govulncheck` allowlist, which have no fixed
version. `make vulncheck` lists every finding and fails on any other one.

### GO-2024-3218: Content Censorship via Kademlia DHT

- **Package**: `github.com/libp2p/go-libp2p-kad-dht` (version in [go.mod](../go.mod))
- **Affects**: DHT peer discovery in the libp2p transport. `pkg/dkg` does not use
  the DHT.
- **Fix**: no fixed version exists.
- **Mitigation**: connect to peers directly, or use gRPC, HTTP or QUIC. The DHT
  runs only if you configure the discovery service. The CLI does not start it.
- **Details**: <https://pkg.go.dev/vuln/GO-2024-3218>

### GO-2026-4479: pion/dtls

- **Package**: `github.com/pion/dtls/v2` (version in [go.mod](../go.mod)), an
  indirect dependency.
- **Affects**: go-libp2p's WebRTC transport, which the libp2p transport includes.
  `pkg/dkg` does not use it.
- **Fix**: no fixed version of the `v2` module exists.
- **Mitigation**: use gRPC, HTTP or QUIC.
- **Details**: <https://pkg.go.dev/vuln/GO-2026-4479>

## Security Checks

CI runs `golangci-lint`, `gosec`, `govulncheck`, `go mod verify`, `trivy` and the
tests with the race detector. The `gosec` exclusions and the `govulncheck`
allowlist are in the [Makefile](../Makefile).

```bash
make vulncheck   # known vulnerabilities
make security    # gosec, vulncheck, mod-verify and trivy
```
