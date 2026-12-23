# TLS configuration

Package `tls` builds `crypto/tls` configurations that allow only TLS 1.3. The gRPC, HTTP and QUIC transports use it. libp2p loads TLS files with it, but its connections do not use them. See [DKG transports](../../../docs/dkg-transports/engineering.md#tls) for which transports need TLS.

## Functions

| Function | Result |
|---|---|
| `ServerConfig(certFile, keyFile, caFile)` | Server configuration. A CA file requires a valid client certificate from every client |
| `ClientConfig(certFile, keyFile, caFile, serverName)` | Client configuration. Certificate and key are optional. Without a CA file, the system roots apply |
| `InsecureClientConfig()` | Client configuration that does not verify the server. Tests only |
| `LoadCertificate(certFile, keyFile)` | A certificate and its key |
| `LoadCAPool(caFile)` | A certificate pool |
| `GenerateSelfSigned(hosts, validFor)` | PEM certificate and key, ECDSA P-256. Zero `validFor` means one year. Tests only |

The minimum and maximum version are both TLS 1.3. Go chooses the cipher suites.

**An empty `serverName` does not turn off verification.** `net/http` and gRPC fill it in from the address. With a plain `tls.Client` you must set it, or the handshake fails.

## Mutual TLS

`frosttls` stands for `github.com/jeremyhahn/go-frostdkg/pkg/transport/tls`, and `tls` for `crypto/tls`.

```go
func mutualTLS() (server, client *tls.Config, err error) {
	server, err = frosttls.ServerConfig("server.crt", "server.key", "ca.crt")
	if err != nil {
		return nil, nil, err
	}
	client, err = frosttls.ClientConfig("client.crt", "client.key", "ca.crt", "coordinator.example.com")
	if err != nil {
		return nil, nil, err
	}
	return server, client, nil
}
```

[example_test.go](example_test.go) has more examples.

## Errors

| Error | When |
|---|---|
| `ErrCertificateNotFound`, `ErrKeyNotFound`, `ErrCANotFound` | The file does not exist. `LoadCAPool("")` also returns `ErrCANotFound` |
| `ErrEmptyCertificate`, `ErrEmptyKey` | A required path is empty |
| `ErrInvalidCertificate` | The pair cannot be loaded, including when the key does not match |
| `ErrInvalidCAPool` | The CA file has no usable certificate |

`ErrInvalidKey` and `ErrCertKeyMismatch` are defined but never returned. Package `transport` has separate errors with some of the same names. `errors.Is` does not match one to the other.

## Tests

```bash
make test-tls
```
