# Test vectors

Package `testvectors` embeds DKG test vectors for five ciphersuites and loads them into Go structs. Every set is a 2-of-3 DKG. Byte values are hex strings.

## Loaders

Each loader returns `(*DKGVectors, error)`.

| Loader | File | `Config.Name` |
|--------|------|---------------|
| `GetEd25519Vectors` | `vectors_ed25519.json` | `FROST(Ed25519, SHA-512)` |
| `GetEd448Vectors` | `vectors_ed448.json` | `FROST(Ed448, SHAKE256)` |
| `GetP256Vectors` | `vectors_p256.json` | `FROST(P-256, SHA-256)` |
| `GetRistretto255Vectors` | `vectors_ristretto255.json` | `FROST(Ed25519, SHA-512)` |
| `GetSecp256k1Vectors` | `vectors_secp256k1.json` | `FROST(secp256k1, SHA-256)` |

The ristretto255 file carries the Ed25519 name and group in its `config` block. Do not pick a ciphersuite by `Config.Name` or `Config.Group`; pick it by loader.

## Usage

This fragment goes inside a function. Import `fmt`, `log` and `github.com/jeremyhahn/go-frostdkg/test/testvectors`.

```go
vectors, err := testvectors.GetEd25519Vectors()
if err != nil {
	log.Fatal(err)
}

fmt.Println(vectors.Config.Name) // FROST(Ed25519, SHA-512)

participant := vectors.Inputs.Participants["1"] // keys are 1-based IDs
fmt.Println(participant.Identifier) // 1
```

See `example_test.go` for more.

## What the tests cover

- The tests in this package check that the files parse and hold the expected fields and counts. They do no cryptography.
- `pkg/dkg/dkg_testvector_test.go` checks the DKG code against the Ed25519, P-256, ristretto255 and secp256k1 vectors. It does not use the Ed448 vectors.

```bash
go test ./test/testvectors/...
go test -run TestVector ./pkg/dkg
```
