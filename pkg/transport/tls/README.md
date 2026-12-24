# TLS configuration

Package `tls` builds `crypto/tls` configurations that allow only TLS 1.3. The gRPC, HTTP and QUIC transports use it. libp2p loads TLS files with it, but its connections do not use them.

`InsecureClientConfig` and `GenerateSelfSigned` are for tests only.

- [TLS](../../../docs/dkg-transports/engineering.md#tls): which transports need TLS
- [TLS helpers](../../../docs/dkg-transports/api.md#tls-helpers): functions and a mutual TLS example
- [Errors](../../../docs/dkg-transports/api.md#pkgtransporttls)

## Tests

```bash
make test-tls
```
