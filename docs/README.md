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
