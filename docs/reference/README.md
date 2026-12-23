# Standards

> **Status: REFERENCE** · Last verified: 2026-12-23
> Index of the standards go-frostdkg refers to.

This folder holds no copies of the documents. Follow the links to read them.

| Document | Title | Revision | Package | File |
|----------|-------|----------|---------|------|
| [RFC 9591](https://www.rfc-editor.org/rfc/rfc9591.html) | The Flexible Round-Optimized Schnorr Threshold (FROST) Protocol for Two-Round Schnorr Signatures | RFC 9591 (Informational; the text is final) | `pkg/dkg` | No copy |
| [ChillDKG](https://github.com/BlockstreamResearch/bip-frost-dkg) | ChillDKG: Distributed Key Generation for FROST | BIP draft with no assigned number. Not pinned: neither the code nor the tests name a revision | `pkg/dkg` | No copy |

## RFC 9591

RFC 9591 specifies signing. It does not define a DKG.

`pkg/dkg/rfc9591_verification_test.go` checks key generation against the RFC's Appendix E vectors, which use a trusted dealer. The ciphersuites come from the [go-frost](https://github.com/jeremyhahn/go-frost) module.

## ChillDKG

The certificate step in `pkg/dkg/certeq.go` refers to ChillDKG. go-frostdkg is a separate protocol and does not claim to interoperate with it. See [CertEq](../certeq/engineering.md).
