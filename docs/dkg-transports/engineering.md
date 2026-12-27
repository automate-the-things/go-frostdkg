# DKG transports

> **Status: NORMATIVE** · Scope: `pkg/transport` and its subpackages · Last verified: 2026-12-27
> Conflicts with this document are defects. Fix them here first.

A transport connects one coordinator to the participants of a DKG session and carries messages between them. For signatures, wire formats and error values, see the [API and wire reference](api.md).

**No network transport completes a DKG.** On gRPC, Unix sockets, HTTP, QUIC, libp2p and MCP, `RunDKG` ends in `transport.ErrDKGNotImplemented` and returns no key material. The transports do not call `pkg/dkg`, which holds the real protocol engine. The in-memory transport returns a result, but it is a test double: the "keys" are fixed byte patterns.

## What each transport does

| Transport | Coordinator | What `RunDKG` does before it stops |
|---|---|---|
| gRPC | Registers joins, then relays every message to the other participants | Opens a stream, joins, waits for session info |
| Unix socket | Same as gRPC | Same as gRPC |
| QUIC | Same as gRPC, over one QUIC stream per participant | Joins, waits for session info |
| HTTP | Stores submitted messages and serves them to pollers | Reads the session, joins |
| libp2p | Binds each peer to an index, then relays messages | Nothing on the network: joining happens in `Connect` |
| MCP | Exposes the session as JSON-RPC tools, with placeholder results | Calls `dkg_join_session` |
| Memory | Registers participants in the same process | Joins, then returns a fixed test result |

No coordinator verifies DKG messages, combines them cryptographically or produces a certificate. On every network transport the last step is `return nil, transport.ErrDKGNotImplemented`. MCP wraps the error and libp2p returns it inside a `SessionError`, so test it with `errors.Is`.

They differ in where they fit:

| Transport | Suits |
|---|---|
| gRPC | Services that connect directly over TCP |
| HTTP | Networks with proxies, and clients that poll |
| QUIC | Networks where UDP is open and connections are unreliable |
| Unix socket | Processes on one machine |
| libp2p | Peers identified by a peer ID, without certificate files |
| MCP | Trying the tool interface from an AI assistant |
| Memory | Tests |

The CLI offers `grpc`, `http`, `quic`, `unix` and `libp2p`. MCP and memory are library-only. See the [CLI reference](../dkg/cli.md).

## Interfaces

Defined in `pkg/transport/interfaces.go`:

```go
type Coordinator interface {
	Start(ctx context.Context) error
	Stop(ctx context.Context) error
	Address() string
	SessionID() string
	WaitForParticipants(ctx context.Context, n int) error
}

type Participant interface {
	Connect(ctx context.Context, addr string) error
	Disconnect() error
	RunDKG(ctx context.Context, params *DKGParams) (*DKGResult, error)
}
```

| `DKGParams` field | Type | Meaning |
|---|---|---|
| `HostSeckey` | `*secmem.SecretBytes` | Host secret key, 32 bytes |
| `HostPubkeys` | `[][]byte` | Host public keys of all participants, in index order |
| `Threshold` | `int` | Signing threshold |
| `ParticipantIdx` | `int` | Zero-based index of this participant |
| `Random` | `*secmem.SecretBytes` | Fresh randomness, 32 bytes |

`DKGResult` has `SecretShare` (`*secmem.SecretBytes`), `ThresholdPubkey`, `PublicShares`, `SessionID` and `RecoveryData`.

`secmem` is `github.com/jeremyhahn/go-frost/pkg/secmem`. `transport.SealSecret` copies a `[]byte` into a sealed buffer, so the caller must still wipe the original. Call `Zeroize()` on params and results when done.

`RunDKG` checks its input before it uses the network:

1. The participant is connected, else `ErrNotConnected`.
2. `HostSeckey` is 32 bytes, else `ErrInvalidHostKey`. `Random` is 32 bytes, else `ErrInvalidRandomness`.
3. The index and threshold fit the number of host public keys.
4. Each host public key is `transport.PublicKeySize` (32) bytes, whatever the ciphersuite. libp2p skips this check.

## Example

A coordinator that waits for three participants over gRPC with mutual TLS:

```go
func runCoordinator(ctx context.Context) error {
	cfg := transport.NewTLSConfig(transport.ProtocolGRPC, "0.0.0.0:9000",
		"server.crt", "server.key", "ca.crt")
	session := transport.NewSessionConfig(2, 3, "FROST-ED25519-SHA512-v1")

	server, err := grpc.NewGRPCServer(cfg, session)
	if err != nil {
		return err
	}
	if err := server.Start(ctx); err != nil {
		return err
	}
	defer func() {
		stopCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_ = server.Stop(stopCtx)
	}()

	return server.WaitForParticipants(ctx, 3)
}
```

Give `Stop` a context with a timeout. The gRPC server waits for open streams to end, and closes them only when the context ends.

A participant. gRPC joins inside `RunDKG`, so the coordinator counts this participant until it disconnects. `RunDKG` then fails:

```go
func runParticipant(ctx context.Context, params *transport.DKGParams) error {
	cfg := transport.NewTLSConfig(transport.ProtocolGRPC, "coordinator.example.com:9000",
		"client.crt", "client.key", "ca.crt")

	client, err := grpc.NewGRPCClient(cfg)
	if err != nil {
		return err
	}
	if err := client.Connect(ctx, cfg.Address); err != nil {
		return err
	}
	defer func() { _ = client.Disconnect() }()

	_, err = client.RunDKG(ctx, params)
	if errors.Is(err, transport.ErrDKGNotImplemented) {
		return fmt.Errorf("this transport cannot run a DKG: %w", err)
	}
	return err
}
```

The Go examples on this page leave out their imports. `transport` is `github.com/jeremyhahn/go-frostdkg/pkg/transport`, and `grpc`, `libp2p` and `mcp` are the packages of that name below it.

## Configuration

### `transport.Config`

| Field | `NewConfig()` default | Notes |
|---|---|---|
| `Protocol` | `grpc` | |
| `Address` | empty | `host:port`, a socket path, or a libp2p address |
| `TLSCertFile`, `TLSKeyFile`, `TLSCAFile` | empty | See [TLS](#tls) |
| `CodecType` | `json` | |
| `Ciphersuite` | empty | |
| `Timeout` | 30 s | |
| `MaxMessageSize` | 1 MiB | |
| `KeepAlive`, `KeepAliveInterval` | `true`, 30 s | |
| `Logger` | nil | Used by the gRPC and HTTP servers. nil logs nothing. `StdoutLogger` prints to stdout |

Constructors: `NewGRPCConfig`, `NewHTTPConfig`, `NewQUICConfig`, `NewUnixConfig`, `NewMemoryConfig` and `NewTLSConfig`. For libp2p, set `Protocol` yourself. MCP does not use `Config`.

`Config.Validate` checks the address form, that TLS files exist and come in pairs, and that limits are positive. Call it yourself before you create a coordinator.

### `transport.SessionConfig`

`NewSessionConfig(threshold, numParticipants, ciphersuite)` sets `Timeout` to 5 minutes. The other fields are `SessionID` and `AllowPartialSessions`. `Validate` requires `1 <= Threshold <= NumParticipants`, a positive timeout and a ciphersuite. Transport constructors do not call it either.

### Codecs

`NewSerializer` accepts `json`, `msgpack`, `cbor`, `yaml`, `bson` and `toml`. `Config.Validate` accepts only `json`, `msgpack` and `cbor`. libp2p always uses JSON.

## TLS

| Transport | Server | Client |
|---|---|---|
| gRPC, HTTP | Optional. Set both certificate and key | On if a certificate or CA is set (HTTP: if any TLS field is set) |
| QUIC | Required: certificate and key, else `ErrTLSRequired` | Required: certificate or CA, else `ErrTLSRequired` |
| Unix socket | Never, with `NewUnixServer` | Never, with `NewUnixClient` |
| libp2p | Always encrypted with libp2p Noise or TLS, keyed to the peer ID. Certificate files are loaded but not used on connections | Same |
| MCP | None | None |
| Memory | Not applicable | Not applicable |

**For gRPC and HTTP, always set the certificate and the key together, and call `Config.Validate` before you start the server.**

Where file-based TLS is on, the minimum and maximum version is TLS 1.3. A CA on the server requires a valid client certificate from every client. To build these configurations in your own code, see [TLS helpers](api.md#tls-helpers).

## Transport details

### gRPC

`NewGRPCServer(cfg, sessionCfg)`, `NewGRPCClient(cfg)`. One bidirectional stream, `DKGCoordinator.ParticipantStream`, defined in `pkg/transport/grpc/proto/dkg.proto`.

- One session per server. The ID is `SessionConfig.SessionID`, or a random `session-<hex>`.
- The participant chooses its index and sends it in the join. The server rejects an index that is out of range or taken.
- A message sent before the join is rejected with `ErrUnexpectedMessage`.
- The server relays later messages to the other participants. Do not send secrets through it.
- A disconnect lowers the participant count. There is no automatic rejoin.
- Both constructors also accept `ProtocolUnix`. The CLI uses them for its `unix` protocol.

### Unix socket

`NewUnixServer(cfg, sessionCfg)` and `NewUnixClient(cfg)`, also in `pkg/transport/grpc`, use the same gRPC service. The server removes a stale socket file at start, sets the socket to mode `0600`, and removes it at stop. File permissions are the only access control. `NewGRPCServer` with `ProtocolUnix` does not remove stale files or set the mode.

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

### QUIC

`NewQUICServer(cfg, sessionCfg)`, `NewQUICClient(cfg)`. The behaviour matches gRPC, with these differences:

- ALPN is `frostdkg-quic`. 0-RTT is disabled.
- Each message is a 4-byte big-endian length and a serialized `Envelope`. Sending more than `MaxMessageSize` gives the sender `ErrMessageTooLarge`.
- Session info does not include the participant index.
- `Disconnect` is final. A later `Connect` returns `ErrSessionClosed`.

### HTTP

`NewHTTPServer(cfg, sessionCfg, sessionID)`, `NewHTTPClient(cfg)`. The session ID is required. `Connect` takes `host:port` without a scheme and calls the health check.

| Method and path | Behaviour |
|---|---|
| `GET /v1/health` | Returns `OK` |
| `POST /v1/sessions` | Returns the server's one session. Creates nothing |
| `GET /v1/sessions/{id}` | Returns session info |
| `POST /v1/sessions/{id}/join` | Assigns the next index. 409 if full or the key already joined |
| `POST /v1/sessions/{id}/round1`, `/round2` | Stores the message. Needs the `participant_idx` query parameter |
| `GET /v1/sessions/{id}/round1`, `/round2` | 202 until all have submitted, then all messages. `/round2` needs `participant_idx`. Do not send secrets through these endpoints |
| `POST /v1/sessions/{id}/certeq` | Stores a signature. Needs `participant_idx` |
| `GET /v1/sessions/{id}/certificate` | Always 202. The server never makes a certificate |

- The index follows arrival order. `DKGParams.ParticipantIdx` does not set it, but must be in range: it selects the host public key that the client sends.
- `Content-Type` and `Accept` choose JSON, CBOR or MessagePack. Errors are always JSON.
- The client stops after joining. It never uses the round endpoints.

### libp2p

`NewP2PCoordinator(sessionID, sessionCfg, hostCfg)`, `NewP2PParticipant(hostCfg)`, and `...FromTransportConfig` variants.

- The protocol ID is `/frost-dkg/1.0.0`. The message limit is 10 MiB, not `Config.MaxMessageSize`.
- `NewP2PCoordinatorFromTransportConfig` listens on port 9000 unless told otherwise. `NewP2PCoordinator` and `NewP2PParticipant` with a nil or default `HostConfig` use a random port.
- For `NewP2PParticipantFromTransportConfig`, `Config.Address` is the participant's own listen address, not the coordinator's. Leave it empty for a random port, and pass the coordinator's address to `Connect`.
- `Connect` needs a full multiaddress ending in `/p2p/<peer-id>`. `Address()` returns one.
- The coordinator gives each peer a permanent index in arrival order. It drops a message whose `SenderIdx` differs, and records `ErrSenderIdentityMismatch` internally. The sender gets no error.
- The host starts listening in the constructor. Call `Stop` or `Disconnect` even if you never start or connect it.
- `WaitForParticipants` accepts only the session's full participant count.
- `TLSCertFile`, `TLSKeyFile` and `TLSCAFile` are loaded into `DKGHost.TLSConfig()`, but connections do not use them. They do not give you mutual TLS.
- A nil `HostConfig.PrivateKey` creates a new Ed25519 identity, so the peer ID changes at each start. Set the key to keep it.
- `DefaultHostConfig()` listens on `/ip4/0.0.0.0/tcp/0`, a random port on all IPv4 interfaces.
- `ListenMultiaddr` turns a coordinator address into a multiaddress. An empty address becomes `/ip4/0.0.0.0/tcp/9000`. It accepts `host:port` or a host, where a missing or zero port becomes 9000, or a multiaddress, which it does not change. `ParticipantListenMultiaddr` does the same, but a missing or zero port means a random port.

This starts a coordinator on a random port and connects one participant:

```go
func join(ctx context.Context) error {
	session := transport.NewSessionConfig(2, 3, "FROST-ED25519-SHA512-v1")

	coordinator, err := libp2p.NewP2PCoordinator("my-session", session, libp2p.DefaultHostConfig())
	if err != nil {
		return err
	}
	defer func() { _ = coordinator.Stop(context.Background()) }()
	if err := coordinator.Start(ctx); err != nil {
		return err
	}

	participant, err := libp2p.NewP2PParticipant(libp2p.DefaultHostConfig())
	if err != nil {
		return err
	}
	defer func() { _ = participant.Disconnect() }()

	// Address() ends in /p2p/<peer-id>, which Connect requires.
	return participant.Connect(ctx, coordinator.Address())
}
```

The coordinator and participant do not use [DHT discovery](../peer-discovery/engineering.md). For relay, pooling, QoS, GossipSub and metrics, see [Optional libp2p components](#optional-libp2p-components). For host options, see the [API reference](api.md#host-options).

### MCP

`NewMCPServer(sessionID, sessionCfg, transportType, address)`, `NewMCPClient(participantID, transportType)`. JSON-RPC 2.0 over stdio or plain HTTP. The tools accept a whole session, but verify nothing and return placeholders. Never use their output as keys.

**There is no TLS and no authentication. Do not expose the HTTP server to a network.**

- The server does not implement the MCP methods `initialize`, `tools/list` or `tools/call`, so standard MCP clients cannot use it.
- `Start` creates one session, with the ID and configuration given to `NewMCPServer`. Clients can create more.
- `Start` does not report a failure to listen on the HTTP address. Send a request to check that the server is up.
- A session can reach the status `completed`. Its certificate is then the hex of the text `mock_certificate`, and the public key and recovery data from `dkg_get_result` are zero bytes.
- The session timeout is stored but not enforced.
- Only the last participant to submit round 1 gets the collected round 1 data. No tool returns round 2 messages.
- `SetStdio` replaces the stdio streams. The server uses stdin and stdout without it. The client requires it.
- `MCPClient` uses the address given to `Connect` as both the session ID and the HTTP base URL. Over HTTP, its join fails unless the session is named after that URL.

```go
func startServer(ctx context.Context) (*mcp.MCPServer, error) {
	session := transport.NewSessionConfig(2, 3, "FROST-ED25519-SHA512-v1")

	server, err := mcp.NewMCPServer("my-session", session, mcp.TransportHTTP, "127.0.0.1:8080")
	if err != nil {
		return nil, err
	}
	if err := server.Start(ctx); err != nil {
		return nil, err
	}
	return server, nil
}
```

Read the session:

```bash
curl -X POST http://127.0.0.1:8080/jsonrpc \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","method":"dkg_get_session","params":{"session_id":"my-session"},"id":1}'
```

The tools, their inputs and results, and the error codes are in the [API reference](api.md#mcp-methods-and-tools).

### Memory

`NewMemoryCoordinator(sessionID, sessionCfg)`, `NewMemoryParticipant(id)`. Call `SetCoordinator` before `Connect`. Both sides must be in one process. Use it only in tests.

## Optional libp2p components

Package `pkg/transport/libp2p` has five more components, and [peer discovery](../peer-discovery/engineering.md). You use them from Go code. The CLI has no flags for them, and none of them makes `RunDKG` work. Fields, defaults, methods and metric names are in the [API reference](api.md#optional-libp2p-components).

| Component | Default | How to switch it on | Used by the libp2p coordinator and participant |
|---|---|---|---|
| Circuit relay | No relay manager | `RelayConfig` with `EnableRelay`, set in `HostConfig` or passed to `NewRelayEnabledHost` | Only at host level, if you pass a `HostConfig` with it. They do not join over a limited relayed connection |
| Connection pool | Off | `HostConfig.EnableConnectionPool` or `HostConfig.ConnectionPool` | Only at host level, if you pass a `HostConfig` with it. They do not tag peers or record streams |
| QoS | Off | `HostConfig.EnableQoS` or `HostConfig.QoS` | **No.** The manager is created, but no DKG message passes through it |
| GossipSub | Not created | `NewPubSubManager` on your own host | **No** |
| Metrics | Not created | `NewMetricsCollector` | **No.** Every value stays at zero until your code records it |

- `NewP2PCoordinator` and `NewP2PParticipant` accept a `HostConfig`. The `...FromTransportConfig` variants do not, so all of these stay off there.
- The coordinator and participant do not expose their host. To call the pool, QoS, relay or GossipSub methods, create your own host with `NewHost`.
- Start from the `Default...Config()` functions and change fields. In a configuration that you build yourself, a zero field can mean "reject everything".

This creates a host with a relay, a pool and a limit for each peer:

```go
func newHost(ctx context.Context, relayAddr string) (*libp2p.DKGHost, error) {
	relay := libp2p.DefaultRelayConfig()
	relay.EnableRelay = true
	relay.StaticRelays = []string{relayAddr} // ends in /p2p/<peer-id>
	relay.ReservationRefreshInterval = 10 * time.Minute

	qos := libp2p.DefaultQoSConfig()
	qos.MaxPeerBandwidth = 1 << 20 // bytes per second

	cfg := libp2p.DefaultHostConfig()
	cfg.RelayConfig = relay
	cfg.EnableConnectionPool = true
	cfg.QoS = qos
	return libp2p.NewHost(ctx, cfg)
}
```

`ctx` must live as long as the host: the relay manager stops its work when `ctx` ends. `DKGHost.Close()` stops all three components.

### Circuit relay

A relay lets a peer behind NAT accept connections. You need a relay that both peers can reach: this package does not find one.

- **What `EnableRelay` in `HostConfig` does.** Little: go-libp2p enables its relay client by default. Only `RelayConfig` adds static relays, reservations and hole punching.
- **Static relays.** The manager reserves a slot with each one in the background, up to `MaxReservations`, and tries again every 30 seconds. Failures are not reported. Check `GetActiveReservations()`.
- **Set the refresh interval.** The manager renews a reservation only when less than a fifth of `ReservationTTL` is left. With the defaults, the check after 45 minutes finds about 15 minutes left and renews nothing, and the reservation expires before the next check. Use an interval below a fifth of the TTL, such as 10 minutes for 1 hour. Do not set a TTL above the one the relay grants.
- **Address.** `GetRelayAddresses()` returns the addresses that the relay sent with the reservation. By default, a go-libp2p relay sends only its public addresses, so the list is empty for a relay on a loopback or private address. Others reach your host at `<relay-address>/p2p-circuit/p2p/<your-peer-id>`. `Address()` of the coordinator does not include it.
- **Limited connections.** A relay with a time or data limit, which includes this package's relay service, gives a limited connection. `P2PParticipant.Connect` opens its stream without allowing such a connection. It succeeds only if hole punching creates a direct one in time.
- **Run a relay.** Set both `EnableRelay` and `EnableRelayService` on a host that others can reach.
- **`NewRelayEnabledHost`** returns the manager separately. Call `Stop` on it before you close the host. It ignores the pool, QoS and TLS file fields of `HostConfig`.

A stopped manager cannot start again. Call `Start` before `Stop`: after an early `Stop`, later calls to `Stop` do nothing.

### Connection pool

The pool does two separate things:

1. **It sets limits on the host.** go-libp2p closes the lowest-priority connections when their number reaches `HighWatermark`, and applies resource limits. This also works for a coordinator or participant.
2. **It keeps counts for your code.** `NewHost` registers connects and disconnects. Your code calls `TagSession`, `RecordActivity`, `RecordStreamOpen` and `RecordStreamClose`. These counts do not open, close or reuse a connection.

- Tag a peer after it connects, else `TagSession` returns `ErrPeerNotTracked`. `SessionPriorityCritical` protects the peer from trimming. Call `UntagSession` when the session ends.
- A connection above `HighWatermark` can exist without being tracked.
- For a coordinator, set `HighWatermark` above the number of participants. The coordinator does not protect their connections.
- Without `NewHost`, pass `LibP2POptions()` to go-libp2p, register `Notifiee()` on the network, and call `Close()` yourself.

### QoS

`QoSManager` is a rate limiter and a queue. It sends and receives nothing.

- **Bandwidth.** All limits are off by default, also after `EnableQoS`. Set at least one. Call `AllowOutgoing` or `WaitOutgoing` before you send, and `AllowIncoming` or `WaitIncoming` when you receive. `Allow` answers at once, and `Wait` blocks for at most `BackpressureTimeout`.
- **Burst.** While a limit is set, a message larger than `BurstSize` always fails. The default is 64 KiB, so raise it to your largest message.
- **Priority.** `EnqueueMessage` sorts by message type. Your code must call `DequeueMessage` in a loop and send the result. The queue does not check bandwidth.
- **Check that QoS is on.** `DKGHost.EnqueueMessage` returns nil and discards the message if the host has no QoS manager. Test `HasQoS()` first.
- **Clean up.** Call `RemovePeer` when a peer disconnects. The host does not do this.

### GossipSub

`NewPubSubManager` needs a `DKGHost` that your code created, because `HostConfig.EnablePubSub` has no effect:

```go
func broadcast(ctx context.Context, h *libp2p.DKGHost, sessionID string, env *transport.Envelope) error {
	ps, err := libp2p.NewPubSubManager(ctx, h, libp2p.DefaultPubSubConfig())
	if err != nil {
		return err
	}
	defer func() { _ = ps.Close() }()

	if _, err := ps.JoinSession(ctx, sessionID); err != nil {
		return err
	}
	return ps.BroadcastEnvelope(ctx, sessionID, env)
}
```

In a real program, create one manager for each host and keep it. Peers must be connected and subscribed before you publish: a nil error does not mean that anyone received the message. Connect the hosts yourself, and check `SessionPeers`.

- **Every subscriber gets every message**, also with `PublishTargeted`. Never publish secret data.
- You also receive your own messages. A slow reader loses messages.
- `PublishWithAck` does not confirm delivery. With acknowledgments on, it waits for the full timeout and returns nil.
- GossipSub has its own limit of 1 MiB, so a larger `MaxMessageSize` does not help. JSON makes byte fields about a third larger.
- `Close()` leaves the sessions. GossipSub itself stops when the `ctx` of `NewPubSubManager` ends.

### Metrics

No transport calls the collector. Create it and call its record methods from your own code:

```go
func startMetrics(ctx context.Context) (*libp2p.MetricsCollector, error) {
	cfg := libp2p.DefaultMetricsConfig()
	cfg.HTTPEnabled = true
	cfg.HTTPAddr = "127.0.0.1:9090"

	mc, err := libp2p.NewMetricsCollector(cfg)
	if err != nil {
		return nil, err
	}
	return mc, mc.StartHTTPServer(ctx)
}
```

- The endpoint is off by default. Bind it to a loopback or private address.
- `StartHTTPServer` returns before the server listens and does not report a failure. If the port is taken, `HTTPServerRunning()` becomes `false`. The end of `ctx` does not stop the server: call `StopHTTPServer`.
- To use your own endpoint, leave `HTTPEnabled` off and serve `Registry()`.
- Keep label values to a small fixed set, such as message type names. Do not use session or peer IDs.

## Security

The [security page](../security.md) covers the whole project. For transports:

- **Required:** DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted.
- **Indexes are claims.** Only libp2p ties an index to an authenticated identity. On other transports, do not use the index to identify a sender.
- **Host keys are not proven.** A join carries a host public key, except on libp2p. No transport checks that the sender owns it.

## Errors

The shared sentinels are in `pkg/transport/errors.go`. The `tls` and `libp2p` packages define their own. The [API reference](api.md#exported-errors) lists them all. Use `errors.Is`. The wrappers `ConnectionError`, `SessionError`, `ProtocolError`, `TLSError`, `ParticipantError` and `SenderIdentityError` add context.

| Error | When |
|---|---|
| `ErrDKGNotImplemented` | `RunDKG` reached the end of what a network transport does |
| `ErrNotConnected` | `RunDKG` before `Connect` |
| `ErrTLSRequired` | QUIC without TLS files |
| `ErrInvalidHostKey`, `ErrInvalidRandomness` | Wrong key or randomness size |
| `ErrDuplicateParticipant` | Memory: the participant ID has already joined. On gRPC, Unix socket and QUIC the server detects a taken index, but the client gets a different error |
| `ErrInvalidParticipantCount` | A session with fewer than one participant (libp2p, MCP, memory; the others return `ErrInvalidThreshold`), or `WaitForParticipants` with a count outside the session's range. There, MCP checks only the lower bound, HTTP does not check the count, and libp2p returns a plain error |
| `ErrSessionTimeout` | The context ended in `WaitForParticipants`, or in `RunDKG` before session info arrived (gRPC, Unix socket, QUIC; QUIC also stops waiting after `Config.Timeout`), or in QUIC `Stop`. In `WaitForParticipants`, HTTP returns the context error, libp2p wraps it in a `SessionError`, MCP and memory return `ErrConnectionTimeout` |
| `ErrMessageTooLarge` | The QUIC message you send is over the limit. The other transports report their own errors |

## Persistence and observability

Sessions live in memory and end with the coordinator. Nothing is written to disk except the Unix socket file. Only the gRPC and HTTP servers use `Config.Logger`. libp2p has a separate [metrics collector](#metrics) that no transport feeds.

## Tests

| Command | Runs |
|---|---|
| `make test` | Unit tests. This leaves out all HTTP tests and most QUIC and libp2p tests, which need the `integration` build tag |
| `make integration-test-local` | Unit tests and those with the `integration` tag, but not the PKCS#11 tests, which also need the `pkcs11` tag |
| `make integration-test` | The `test/integration` suite in Docker |
| `make integration-test-libp2p` | The multi-container libp2p suite |

A passing network test shows that sessions form and that `RunDKG` fails closed. It does not show a completed DKG.
