# Integration tests

| Path | Covers | Build tags |
|------|--------|------------|
| `integration_test.go` | DKG building blocks in `pkg/dkg` | None |
| [`api/`](api/README.md) | Setup, connect and join on the in-memory, gRPC, HTTP, QUIC and Unix transports | `integration` |
| [`libp2p/`](libp2p) | The same steps on libp2p | `integration` |
| [`pkcs11/`](pkcs11/README.md) | Scaffold for PKCS#11 tests; most tests skip | `integration` and `pkcs11` |

No network transport completes a DKG. The network transport tests require `RunDKG` to fail with `transport.ErrDKGNotImplemented`. The full DKG, with encryption and CertEq, is tested in `pkg/dkg`, not here.

## Tests in `integration_test.go`

| Test | Ciphersuites | Threshold and participants |
|------|--------------|----------------------------|
| `TestFROSTDKGIntegration` | All four | 2-of-3, 3-of-5, 4-of-7 |
| `TestSimplPedPoP` | All four | 3-of-5 |
| `TestVSSBasicOperations` | All four | 3-of-5 |
| `TestMultiParticipantScaling` | Ed25519 | 2-of-3, 4-of-5, 5-of-7, 7-of-10 |
| `TestProtocolRobustness` | Ed25519 | 2-of-2, 5-of-5, 2-of-10 |

"All four" means Ed25519, P-256, ristretto255 and Ed448. secp256k1 is not covered here.

The tests call the building blocks directly: polynomial generation, proofs of possession and share sums. Limits to know about:

- They do not call the round functions, share encryption or CertEq.
- They do not check shares against the sender's commitments. The share check compares a value with itself.
- `TestMultiParticipantScaling` measures no time.

## Run

| Command | Runs |
|---------|------|
| `make integration-test` | `./test/integration/...` in Docker |
| `make integration-test-internal` | The same tests without Docker; the image runs this target |
| `make integration-test-local` | All packages with the `integration` tag, without Docker |
| `make test-libp2p-integration` | `./pkg/transport/libp2p` with the `integration` tag |
| `make integration-test-libp2p` | One coordinator and three participants in Docker; see below |
| `make integration-test-pkcs11` | The [PKCS#11 tests](pkcs11/README.md) |
| `make coverage-integration` | The integration tests in Docker; writes `coverage/integration.out` and prints coverage per function |
| `make ci-full` | `make ci`, then `make integration-test` |

`make integration-test-libp2p` cannot pass. It stops at the image build, because `libp2p/docker-compose.yml` names a `Dockerfile.test` that does not exist. The CLI also cannot finish a DKG on a network transport, which the test script waits for.

You can also use Docker Compose:

```bash
docker compose -f test/integration/docker-compose.yml up --build --abort-on-container-exit
```

## Docker image

`Dockerfile` starts from a pinned `golang` Alpine image and adds `git`, `make`, `gcc`, `musl-dev` and `bash`. It sets `CGO_ENABLED=1`, `GOOS=linux` and `GOARCH=amd64`.

The Compose file mounts the source at `/app` and keeps the Go module and build caches in volumes.

## Troubleshooting

**Tests time out.** The limit is the `-timeout 300s` flag in the Makefile. `GO_TEST_TIMEOUT` in `docker-compose.yml` has no effect. To use a longer limit, run Go directly:

```bash
go test -v -race -timeout 600s -tags=integration ./test/integration/...
```
