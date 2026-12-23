# Standards

> **Status: REFERENCE** · Last verified: 2026-12-23
> Index of the standards go-frostdkg refers to.

This folder holds the full text of each standard the project implements. A document the project only refers to is linked, not copied.

| Document | Title | Revision | Package | File |
|----------|-------|----------|---------|------|
| [RFC 9591](https://www.rfc-editor.org/rfc/rfc9591.html) | The Flexible Round-Optimized Schnorr Threshold (FROST) Protocol for Two-Round Schnorr Signatures | RFC 9591 (Informational; the text is final) | `pkg/dkg` | [rfc9591.txt](rfc9591.txt) |
| [ChillDKG](https://github.com/BlockstreamResearch/bip-frost-dkg) | ChillDKG: Distributed Key Generation for FROST | BIP draft with no assigned number. Not adopted, so no revision is pinned | None. Comments in `pkg/dkg/certeq.go` cite it | No copy |

## RFC 9591

[rfc9591.txt](rfc9591.txt) is the RFC Editor's text, unmodified, with its copyright notice. The IETF Trust's [Legal Provisions](https://trustee.ietf.org/license-info) allow copies in full and without modification, so do not edit the file.

RFC 9591 specifies signing. It does not define a DKG.

`pkg/dkg/rfc9591_verification_test.go` checks the secret sharing in `pkg/dkg` (shares, group public key and share verification) against the key generation values in the RFC's Appendix E vectors, which use a trusted dealer. It does not run a DKG or sign. The ciphersuites come from the [go-frost](https://github.com/jeremyhahn/go-frost) module.

## ChillDKG

The certificate step in `pkg/dkg/certeq.go` refers to ChillDKG. go-frostdkg is a separate protocol and does not claim to interoperate with it. If the project ever adopts the draft, pin one revision here first and add a standards-watch line to the roadmap. See [CertEq](../certeq/engineering.md).
