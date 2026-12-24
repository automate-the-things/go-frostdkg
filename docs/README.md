# go-frostdkg Documentation

> **Status: REFERENCE** · Last verified: 2026-12-23
> Index of the go-frostdkg documentation.

The `pkg/dkg` library runs a complete DKG. No network transport does, and neither does the CLI: `RunDKG` returns `transport.ErrDKGNotImplemented`. Start with the [project README](../README.md).

## Project

| Page | Covers |
|------|--------|
| [Architecture](architecture.md) | Packages and how they fit together |
| [Security](security.md) | Security policy and known vulnerabilities |
| [Standards](reference/README.md) | Index of the standards the project refers to |
| Plans: [CI templates](plans/122.md), [documentation](plans/128.md), [cleanup](plans/134.md) | Work slices for open issues, for contributors |

## Features

| Page | Covers |
|------|--------|
| [DKG user guide](dkg/user.md) | Getting started |
| [CLI reference](dkg/cli.md) | `frostdkg` commands and flags |
| [DKG engineering](dkg/engineering.md) | Calling `pkg/dkg` from Go: protocol, share refresh, share repair and errors |
| [DKG API](dkg/api.md) | Every exported identifier of `pkg/dkg` |
| [DKG transports](dkg-transports/engineering.md) | Network transports and what they do today |
| [DKG transports user guide](dkg-transports/user.md) | Choosing a transport, certificates, and starting or joining a session |
| [DKG transports API](dkg-transports/api.md) | Go interfaces, wire formats, endpoints and error values |
| [Peer discovery](peer-discovery/engineering.md) | Finding peers through the libp2p DHT |
| [Peer discovery API](peer-discovery/api.md) | Go types, configuration, defaults and errors of the DHT discovery service |
| [CertEq](certeq/engineering.md) | How participants confirm they agree on the result |
| [Host keys](host-keys/engineering.md) | Share encryption, and host keys held in an HSM or TPM |
| [Installing a release](release-artifacts/user.md) | Release binaries, the container image and source builds |
| [Release engineering](release-artifacts/engineering.md) | How a version tag becomes release files and an image, for maintainers |
| [FIPS build](fips-build/engineering.md) | Building with the Go FIPS 140-3 module |

## Package READMEs

| Page | Covers |
|------|--------|
| [cmd/frostdkg](../cmd/frostdkg/README.md) | CLI |
| [pkg/transport/grpc](../pkg/transport/grpc/README.md) | gRPC transport |
| [pkg/transport/libp2p](../pkg/transport/libp2p/README.md) | libp2p transport |
| [pkg/transport/mcp](../pkg/transport/mcp/README.md) | MCP transport |
| [pkg/transport/tls](../pkg/transport/tls/README.md) | TLS configuration |

## Test READMEs

| Page | Covers |
|------|--------|
| [test/integration](../test/integration/README.md) | Integration tests |
| [test/integration/api](../test/integration/api/README.md) | API integration tests |
| [test/integration/pkcs11](../test/integration/pkcs11/README.md) | PKCS#11 integration tests |
| [test/testvectors](../test/testvectors/README.md) | Test vectors |

## Upgrading

### To 0.3.0-alpha

`Participant.RunDKG` on gRPC, Unix sockets, HTTP, QUIC, libp2p and MCP returns a nil result and `transport.ErrDKGNotImplemented`. Earlier releases returned a fixed pattern with a nil error.

- **Discard every key that a network transport returned in an earlier release.** Anyone who knows the participant index can compute the secret share. Never sign with it.
- Test for the error with `errors.Is(err, transport.ErrDKGNotImplemented)`.
- To generate keys, call `pkg/dkg` directly. See [DKG engineering](dkg/engineering.md).

### To 0.1.1-alpha

`Polynomial.Eval` returns `(group.Scalar, error)`. It returned only the scalar before, and panicked at zero. Handle the error at each call. Since 0.2.0-alpha the error at zero is `dkg.ErrEvalAtZero`.
