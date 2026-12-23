# gRPC transport

Package `grpc` connects a DKG coordinator and its participants over gRPC, on TCP or a Unix socket.

**It does not complete a DKG.** `RunDKG` joins the session, waits for the session info, then returns `transport.ErrDKGNotImplemented` and no key material. The coordinator only relays messages between participants.

See [DKG transports](../../../docs/dkg-transports/engineering.md) for behaviour, configuration, TLS, errors and a full example.

## Types

| Type | Constructor | Role |
|---|---|---|
| `GRPCServer` | `NewGRPCServer(cfg, sessionCfg)` | Coordinator |
| `GRPCClient` | `NewGRPCClient(cfg)` | Participant |
| `UnixServer` | `NewUnixServer(cfg, sessionCfg)` | Coordinator on a Unix socket with mode `0600` |
| `UnixClient` | `NewUnixClient(cfg)` | Participant on a Unix socket |

`cfg` is a `*transport.Config` and `sessionCfg` is a `*transport.SessionConfig`. Each server holds one session.

TLS is optional for `GRPCServer` and `GRPCClient`, and off unless you set the TLS files. The Unix types never use TLS.

DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted.

## Unix socket example

```go
func startUnix(ctx context.Context) (*grpc.UnixServer, error) {
	cfg := transport.NewUnixConfig("/tmp/frostdkg.sock")
	session := transport.NewSessionConfig(2, 3, "FROST-ED25519-SHA512-v1")

	server, err := grpc.NewUnixServer(cfg, session)
	if err != nil {
		return nil, err
	}
	if err := server.Start(ctx); err != nil {
		return nil, err
	}
	return server, nil
}
```

## Wire format

The service is `DKGCoordinator`, with one bidirectional stream, `ParticipantStream`. It is defined in [proto/dkg.proto](proto/dkg.proto). `dkg.pb.go` and `dkg_grpc.pb.go` are generated from it. Do not edit them by hand.

## Tests

```bash
go test -race ./pkg/transport/grpc
```
