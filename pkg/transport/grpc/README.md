# gRPC transport

Package `grpc` connects a DKG coordinator and its participants over gRPC, on TCP or a Unix socket.

**It does not complete a DKG.** `RunDKG` joins the session, waits for the session info, then returns `transport.ErrDKGNotImplemented` and no key material. The coordinator only relays messages between participants.

DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted. TLS is off unless you set the TLS files, and the Unix types never use it.

- [gRPC](../../../docs/dkg-transports/engineering.md#grpc) and [Unix socket](../../../docs/dkg-transports/engineering.md#unix-socket): behaviour and examples
- [TLS](../../../docs/dkg-transports/engineering.md#tls)
- [Constructors](../../../docs/dkg-transports/api.md#constructors), [gRPC service](../../../docs/dkg-transports/api.md#grpc-service) and [errors](../../../docs/dkg-transports/api.md#exported-errors)

## Tests

```bash
go test -race ./pkg/transport/grpc
```
