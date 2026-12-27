# DKG transports: API and wire reference

> **Status: NORMATIVE** · Scope: `pkg/transport` and its subpackages · Last verified: 2026-12-27
> Conflicts with this document are defects. Fix them here first.

**No network transport completes a DKG.** On gRPC, Unix sockets, HTTP, QUIC, libp2p and MCP, `RunDKG` returns `transport.ErrDKGNotImplemented`. These interfaces carry messages, but they do not complete a ceremony. The in-memory transport is a test double that returns a fixed result.

This page lists signatures, wire formats and error values. For behavior, configuration, TLS and a Go example, see [DKG transports](engineering.md).

## Capabilities by transport

| Capability | Go call | gRPC, Unix socket | QUIC, libp2p | HTTP | MCP |
|---|---|---|---|---|---|
| Check health | none | none | none | `GET /v1/health` | none |
| Create a session | server constructor | none | none | none: `POST /v1/sessions` returns the existing session | `dkg_create_session` |
| Read a session | none | session info, sent after the join | session info, sent after the join | `GET /v1/sessions/{id}` | `dkg_get_session` |
| List sessions | none | none | none | none | `dkg_list_sessions` |
| Join | `RunDKG` (libp2p: `Connect`) | message type 1 | QUIC: message type 1. libp2p: opening the stream | `POST /v1/sessions/{id}/join` | `dkg_join_session` |
| Submit round 1 | none | message type 3 | message type 3 | `POST /v1/sessions/{id}/round1` | `dkg_submit_round1` |
| Submit round 2 | none | message type 5 | message type 5 | `POST /v1/sessions/{id}/round2` | `dkg_submit_round2` |
| Submit a CertEq signature | none | message type 7 | message type 7 | `POST /v1/sessions/{id}/certeq` | `dkg_submit_certeq` |
| Read round messages | none | relayed from the other participants | relayed from the other participants | `GET .../round1`, `GET .../round2` | round 1: in the last `dkg_submit_round1` result. Round 2: none |
| Read the certificate | none | none | none | `GET /v1/sessions/{id}/certificate`, always 202 | in the last `dkg_submit_certeq` result (placeholder) |
| Read the result | `RunDKG`, memory only | none | none | none | `dkg_get_result` (placeholder) |

"Go call" means a method of the shared interfaces. `MCPClient` also has `SubmitRound1`, `SubmitRound2`, `SubmitCertEq`, `GetSession` and `GetResult`.

Versions: HTTP paths start with `/v1`, and the libp2p protocol ID ends in `/1.0.0`. The gRPC package, the QUIC ALPN value and the MCP tools have no version. Nothing is deprecated. No result is paginated.

## Go interfaces

### `Coordinator`

```go
type Coordinator interface {
	Start(ctx context.Context) error
	Stop(ctx context.Context) error
	Address() string
	SessionID() string
	WaitForParticipants(ctx context.Context, n int) error
}
```

| Method | Returns |
|---|---|
| `Start` | nil when the coordinator runs. An error if it is already started. gRPC, Unix socket, HTTP and QUIC return a `ConnectionError` if they cannot listen. gRPC, HTTP and QUIC return a `TLSError` if TLS files do not load |
| `Stop` | gRPC, Unix socket: always nil. QUIC: nil, or `ErrSessionTimeout` if the context ends first. HTTP, MCP over HTTP: the shutdown error of the Go HTTP server, if any. MCP over stdio: nil, but only after the next input line or the end of the input, also when the context has ended. libp2p: the context error, a timeout error after 5 seconds, or the error from closing the host. libp2p, MCP and memory return an error if the coordinator was never started |
| `Address` | See the next table |
| `SessionID` | The session ID. gRPC, Unix socket and QUIC use `SessionConfig.SessionID`, or `session-` and 32 random hex characters if it is empty. The others use the constructor argument, which must not be empty |
| `WaitForParticipants` | nil when `n` participants are joined. On gRPC, Unix sockets, QUIC and libp2p, a participant that has called `Disconnect` does not count. libp2p accepts only the session's full participant count as `n`. For its errors, see [Errors](engineering.md#errors) |

| Transport | `Address()` |
|---|---|
| gRPC, HTTP, QUIC | The bound listener address. Before `Start`, the configured address |
| Unix socket | The socket path |
| libp2p | The first multiaddress, ending in `/p2p/<peer-id>` |
| MCP | stdio: the session ID. HTTP: the configured address |
| Memory | The session ID |

### `Participant`

```go
type Participant interface {
	Connect(ctx context.Context, addr string) error
	Disconnect() error
	RunDKG(ctx context.Context, params *DKGParams) (*DKGResult, error)
}
```

| Method | Returns |
|---|---|
| `Connect` | nil when connected. `ErrAlreadyConnected` if it is already connected. Other errors are in the next table |
| `Disconnect` | nil when disconnected. `ErrNotConnected` if it is not connected. libp2p returns nil on a repeated call. For gRPC and Unix sockets, create a new client after `Disconnect` |
| `RunDKG` | On every network transport: a nil result and an error. The error is `ErrDKGNotImplemented` once the parameter checks and the join succeed. Memory: a fixed test result |

| Transport | What `Connect` does | Errors |
|---|---|---|
| gRPC | Waits until the connection is ready, for at most `Config.Timeout` | `ConnectionError`, `TLSError` |
| Unix socket | Same as gRPC | `ConnectionError` |
| QUIC | Opens a connection and one stream | `ConnectionError`, `TLSError`, `ErrSessionClosed` after `Disconnect` |
| HTTP | Calls `GET /v1/health` and expects 200 | `ConnectionError`. `NewHTTPClient` returns the `TLSError` |
| libp2p | Opens a stream and waits up to 30 seconds for session info | `ConnectionError`, `ErrConnectionTimeout`, `ErrConnectionClosed`, the context error, or a `SerializerError` if the session info cannot be read |
| MCP | Stores the address. Uses no network. `RunDKG` later uses this address as the session ID and, over HTTP, also as the base URL of `/jsonrpc`. Over HTTP the join therefore fails with `RPC error 1001` unless the session ID is that URL | none |
| Memory | Joins the coordinator set with `SetCoordinator` | `ConnectionError` |

`RunDKG` returns these errors before `ErrDKGNotImplemented`:

| Error | When |
|---|---|
| `ErrNotConnected` | `Connect` did not succeed |
| `ErrInvalidDKGParams` | `params` is nil. MCP, memory: also when `HostPubkeys` is empty |
| `ErrInvalidHostKey` | A host key has the wrong size. For a public key, gRPC, Unix socket, QUIC, MCP and memory wrap it in a `ParticipantError`, and HTTP returns it unwrapped. libp2p checks only the secret key |
| `ErrInvalidRandomness` | `Random` has the wrong size |
| `ErrInvalidParticipantIndex` | The index does not fit the host public keys |
| `ErrInvalidThreshold` | The threshold does not fit the host public keys |

While gRPC, Unix sockets and QUIC wait for session info, `RunDKG` can also return `ErrSessionTimeout`, `ErrUnexpectedMessage`, a `SerializerError` (for example, when the two sides use different codecs) or a connection or stream error. On QUIC, an error message from the server becomes `ErrUnexpectedMessage`.

### Parameters and results

These are the main fields of `DKGParams` and `DKGResult`. For `HostPubkeys` and `Random`, see [Interfaces](engineering.md#interfaces).

| Struct | Field | Meaning |
|---|---|---|
| `DKGParams` | `HostSeckey *secmem.SecretBytes` | Host secret key, 32 bytes |
| | `Threshold int` | Signing threshold, from 1 to the number of host public keys |
| | `ParticipantIdx int` | Zero-based index of this participant in `HostPubkeys` |
| `DKGResult` | `SecretShare *secmem.SecretBytes` | Secret share of this participant |
| | `ThresholdPubkey []byte` | Threshold public key |
| | `PublicShares [][]byte` | Public share of each participant, in index order |
| | `RecoveryData []byte` | Serialized data to recover the DKG output |

| Function or method | What it does |
|---|---|
| `SealSecret(secret []byte) *secmem.SecretBytes` | Seals a copy of `secret`. It does not clear the original. Returns nil for empty input |
| `(*DKGParams).Zeroize()` | Destroys `HostSeckey` and `Random` and sets them to nil |
| `(*DKGResult).Zeroize()` | Destroys `SecretShare` and sets it to nil |

### Constructors

| Package | Coordinator types | Participant types |
|---|---|---|
| `grpc` | `GRPCServer`, `UnixServer` | `GRPCClient`, `UnixClient` |
| `quic` | `QUICServer` | `QUICClient` |
| `http` | `HTTPServer` | `HTTPClient` |
| `libp2p` | `P2PCoordinator` | `P2PParticipant` |
| `mcp` | `MCPServer` | `MCPClient` |
| `memory` (tests only) | `MemoryCoordinator` | `MemoryParticipant` |

Each constructor returns a pointer to its type and an error. `cfg` is a `*transport.Config`, `session` is a `*transport.SessionConfig`, and `host` is a `*libp2p.HostConfig`.

| Package | Coordinator | Participant |
|---|---|---|
| `grpc` | `NewGRPCServer(cfg, session)`, `NewUnixServer(cfg, session)` | `NewGRPCClient(cfg)`, `NewUnixClient(cfg)` |
| `quic` | `NewQUICServer(cfg, session)` | `NewQUICClient(cfg)` |
| `http` | `NewHTTPServer(cfg, session, sessionID string)` | `NewHTTPClient(cfg)` |
| `libp2p` | `NewP2PCoordinator(sessionID string, session, host)`, `NewP2PCoordinatorFromTransportConfig(sessionID string, cfg, session)` | `NewP2PParticipant(host)`, `NewP2PParticipantFromTransportConfig(cfg)` |
| `mcp` | `NewMCPServer(sessionID string, session, transportType TransportType, address string)` | `NewMCPClient(participantID string, transportType TransportType)` |
| `memory` | `NewMemoryCoordinator(sessionID string, session)` | `NewMemoryParticipant(participantID string)` |

| Constructor error | When |
|---|---|
| `ErrInvalidConfig` | A `cfg` or `session` is nil, or a required ID is empty. For an empty session ID, `NewHTTPServer` returns a plain error instead. A nil `host` is allowed and selects the defaults. gRPC, Unix sockets and QUIC generate a session ID if `SessionConfig.SessionID` is empty |
| `ProtocolError` | gRPC, Unix socket, QUIC: `Config.Protocol` is for another transport. The gRPC constructors also accept `ProtocolUnix`. The HTTP constructors do not check `Protocol`. MCP: unknown transport type |
| `ErrInvalidThreshold` | The threshold does not fit the participant count. On gRPC, Unix sockets, HTTP and QUIC this is also the error for fewer than one participant |
| `ErrInvalidParticipantCount` | libp2p, MCP, memory: fewer than one participant |
| `SerializerError` | gRPC, Unix socket, HTTP, QUIC: unknown `CodecType` |
| `TLSError` | `NewQUICServer` without a certificate and key: it wraps `ErrTLSRequired`. `NewHTTPClient` and the libp2p constructors: the TLS files do not load |
| `ErrInvalidAddress` | `NewMCPServer` over HTTP without an address. The libp2p `...FromTransportConfig` functions wrap it in a `ConnectionError` |

### Configuration

For defaults and validation, see [Configuration](engineering.md#configuration).

| Function | Returns |
|---|---|
| `NewConfig()` | `*Config` for gRPC with the default values |
| `NewGRPCConfig(address)`, `NewHTTPConfig(address)`, `NewQUICConfig(address)` | `*Config` with the defaults, this protocol and this address |
| `NewUnixConfig(socketPath)` | The same for a Unix socket |
| `NewMemoryConfig(identifier)` | The same for the memory transport. Tests only |
| `NewTLSConfig(protocol, address, certFile, keyFile, caFile)` | `*Config` with the defaults and these values |
| `NewSessionConfig(threshold, numParticipants int, ciphersuite string)` | `*SessionConfig` with a timeout of 5 minutes. Does not validate |

| Method | Result |
|---|---|
| `Config.HasTLS()` | `true` if any of the three TLS files is set |
| `Config.IsMutualTLS()` | `true` if all three TLS files are set |
| `Config.IsServerTLS()` | `true` if the certificate and key are set, but no CA file |
| `Config.Clone()` | A copy of every field except `Logger`, which is nil in the copy |
| `Config.String()` | Protocol, address, TLS mode, codec and timeout. No file paths |
| `SessionConfig.String()` | Threshold, participant count, ciphersuite and timeout |

| Struct | Field | Meaning |
|---|---|---|
| `Config` | `TLSCertFile`, `TLSKeyFile`, `TLSCAFile` `string` | Paths of PEM files: certificate, private key and CA certificate |
| | `Ciphersuite string` | No transport reads it. The coordinator uses `SessionConfig.Ciphersuite` |
| | `KeepAlive bool` | Turns on keepalive in `GRPCServer` and `GRPCClient`. The other transports do not read it |
| | `KeepAliveInterval time.Duration` | Keepalive interval for `GRPCServer`, `GRPCClient` and QUIC. 0 or less means 30 seconds. QUIC uses it whatever the value of `KeepAlive` |
| | `Logger Logger` | Used by `GRPCServer` and `HTTPServer`. nil logs nothing |
| `SessionConfig` | `Threshold int` | Signing threshold |
| | `NumParticipants int` | Number of participants |
| | `Ciphersuite string` | Ciphersuite ID. Sent in the session info |
| | `AllowPartialSessions bool` | No transport reads it |

| Constant | Value |
|---|---|
| `DefaultTimeout` | 30 s |
| `DefaultMaxMessageSize` | 1 MiB |
| `DefaultKeepAliveInterval` | 30 s |
| `DefaultCodec` | `json` |
| `DefaultSessionTimeout` | 5 min |
| `SecretKeySize`, `PublicKeySize` | 32 bytes each |

| `Protocol` constant | Value | Transport |
|---|---|---|
| `ProtocolGRPC` | `grpc` | gRPC |
| `ProtocolHTTP` | `http` | HTTP |
| `ProtocolQUIC` | `quic` | QUIC |
| `ProtocolLibp2p` | `libp2p` | libp2p |
| `ProtocolMCP` | `mcp` | MCP |
| `ProtocolUnix` | `unix` | gRPC over a Unix socket |
| `ProtocolMemory` | `memory` | In-process. Tests only |

### Logging

| Type | What it does |
|---|---|
| `Logger` | Interface with `Info`, `Debug` and `Error`, each `(format string, args ...interface{})` |
| `NopLogger` | Discards every message |
| `StdoutLogger` | Prints to stdout. `Prefix string` starts each line. `Debug` prints only if `Verbose bool` is `true`. Use a pointer: `&StdoutLogger{}` |

## Message envelope

`transport.Envelope` in `pkg/transport/messages.go` wraps each message on gRPC, Unix sockets, QUIC, libp2p and memory. HTTP and MCP do not use it.

| Key | CBOR key | Go field and type | Protobuf field | Meaning |
|---|---|---|---|---|
| `session_id` | 1 | `SessionID string` | `string session_id = 1` | Session ID. Empty in a join message on gRPC, Unix sockets and QUIC |
| `type` | 2 | `Type MessageType` (`uint8`) | `MessageType type = 2` | A value from [Message types](#message-types) |
| `sender_idx` | 3 | `SenderIdx int` | `int32 sender_idx = 3` | Zero-based participant index. `-1` for the coordinator |
| `payload` | 4 | `Payload []byte` | `bytes payload = 4` | The serialized message |
| `timestamp` | 5 | `Timestamp int64` | `int64 timestamp = 5` | Unix time: milliseconds on gRPC, Unix sockets and QUIC, seconds in libp2p session info and on memory |

### Serialization

| Transport | Envelope | Payload |
|---|---|---|
| gRPC, Unix socket | Protobuf (`DKGMessage`) | `Config.CodecType` |
| QUIC | `Config.CodecType` | `Config.CodecType` |
| libp2p | JSON | JSON |
| HTTP | none | `Content-Type` and `Accept`: JSON, CBOR or MessagePack. Any other value selects `Config.CodecType` |
| MCP | JSON-RPC 2.0 | JSON, with byte values as hex |
| Memory | none, passed as a Go value | JSON |

- There is no codec negotiation. On gRPC, Unix sockets and QUIC, both sides must set the same `CodecType`.
- JSON, MessagePack, YAML and BSON use the keys in the tables on this page. CBOR uses the integer keys. TOML uses the Go field names.
- JSON writes a byte field as standard base64, except on MCP.
- In JSON, fields that are not set stay in the message, as zero, an empty string or null.

`transport.Serializer` does the encoding:

| Function or method | Returns |
|---|---|
| `NewSerializer(codecType string)` | `(*Serializer, error)`. The error is a `*SerializerError` for an unknown codec |
| `Marshal(msg any)` | `([]byte, error)` |
| `Unmarshal(data []byte, msg any)` | `error` |
| `MarshalEnvelope(sessionID string, msgType MessageType, senderIdx int, msg any, timestamp int64)` | `([]byte, error)`: a serialized envelope with `msg` as its payload |
| `UnmarshalEnvelope(data []byte, envelope *Envelope)` | `error` |
| `UnmarshalPayload(envelope *Envelope, msg any)` | `error` |

### Framing

| Transport | Frame | Size limit |
|---|---|---|
| gRPC, Unix socket | gRPC message | `Config.MaxMessageSize`, 1 MiB if not set |
| QUIC | 4-byte big-endian length, then the envelope | `Config.MaxMessageSize`, 1 MiB if not set |
| libp2p | 4-byte big-endian length, then the envelope | 10 MiB |

QUIC uses ALPN `frostdkg-quic` and one bidirectional stream per participant. libp2p uses protocol ID `/frost-dkg/1.0.0`.

## Message types

| Value | Go constant | Protobuf constant | Payload type |
|---|---|---|---|
| 0 | none | `MSG_TYPE_UNSPECIFIED` | none |
| 1 | `MsgTypeJoin` | `MSG_TYPE_JOIN` | `JoinMessage` |
| 2 | `MsgTypeSessionInfo` | `MSG_TYPE_SESSION_INFO` | `SessionInfoMessage` |
| 3 | `MsgTypeRound1` | `MSG_TYPE_ROUND1` | `Round1Message` |
| 4 | `MsgTypeRound1Agg` | `MSG_TYPE_ROUND1_AGG` | `Round1AggMessage` |
| 5 | `MsgTypeRound2` | `MSG_TYPE_ROUND2` | `Round2Message` |
| 6 | `MsgTypeRound2Agg` | `MSG_TYPE_ROUND2_AGG` | none defined |
| 7 | `MsgTypeCertEqSign` | `MSG_TYPE_CERT_EQ_SIGN` | `CertEqSignMessage` |
| 8 | `MsgTypeCertificate` | `MSG_TYPE_CERTIFICATE` | `CertificateMessage` |
| 9 | `MsgTypeError` | `MSG_TYPE_ERROR` | `ErrorMessage` |
| 10 | `MsgTypeComplete` | `MSG_TYPE_COMPLETE` | `CompleteMessage` |

The gRPC, Unix socket, QUIC and libp2p coordinators create only session info messages and, on QUIC, error messages. They relay what participants send. The HTTP coordinator also creates `Round1AggMessage` and `ErrorMessage` bodies. The memory coordinator answers round messages with empty messages of types 4, 6 and 8.

### Payload fields

| Payload type | Key | CBOR key | Go type |
|---|---|---|---|
| `JoinMessage` | `host_pubkey` | 1 | `[]byte` |
| `SessionInfoMessage` | `session_id` | 1 | `string` |
| | `threshold` | 2 | `int` |
| | `num_participants` | 3 | `int` |
| | `participant_idx` | 4 | `int` |
| | `host_pubkeys` | 5 | `[][]byte` |
| | `ciphersuite` | 6 | `string` |
| `Round1Message` | `commitment` | 1 | `[][]byte` |
| | `pop` | 2 | `[]byte` |
| | `pubnonce` | 3 | `[]byte` |
| `Round1AggMessage` | `all_commitments` | 1 | `[][][]byte` |
| | `all_pops` | 2 | `[][]byte` |
| | `all_pubnonces` | 3 | `[][]byte` |
| `Round2Message` | `encrypted_shares` | 1 | `[]byte` |
| `CertEqSignMessage` | `signature` | 1 | `[]byte` |
| `CertificateMessage` | `certificate` | 1 | `[]byte` |
| `ErrorMessage` | `code` | 1 | `int` |
| | `message` | 2 | `string` |
| `CompleteMessage` | `threshold_pubkey` | 1 | `[]byte` |
| | `public_shares` | 2 | `[][]byte` |

Not every transport fills all `SessionInfoMessage` fields:

| Source | `participant_idx` | `host_pubkeys` |
|---|---|---|
| gRPC, Unix socket | The index from the join | Not set |
| QUIC | Not set (0) | Not set |
| HTTP join | The assigned index | One entry per participant, null for those who have not joined |
| HTTP session endpoints | Not set (0) | Not set |
| libp2p | The assigned index | Empty |
| Memory | The assigned index | One entry per connected participant, 32 zero bytes for those who have not joined |

## gRPC service

Defined in [`dkg.proto`](../../pkg/transport/grpc/proto/dkg.proto), package `dkg`. Unix sockets use the same service.

```protobuf
service DKGCoordinator {
  rpc ParticipantStream(stream DKGMessage) returns (stream DKGMessage);
}
```

`dkg.pb.go` and `dkg_grpc.pb.go` in the same directory are generated from `dkg.proto`. Do not edit them by hand. Your own code needs these names from them:

| Name | Use |
|---|---|
| `DKGCoordinatorClient` | Client interface with `ParticipantStream` |
| `DKGCoordinatorServer` | Server interface with `ParticipantStream` |
| `UnimplementedDKGCoordinatorServer` | Struct to embed by value in your own server. Its `ParticipantStream` returns the gRPC status `Unimplemented` |

The full method name is `/dkg.DKGCoordinator/ParticipantStream`. The fields of `DKGMessage` are in [Message envelope](#message-envelope).

1. The participant sends type 1 with its index in `sender_idx`.
2. The coordinator replies with type 2.
3. The coordinator sends each later message to all other participants.

When the server ends a stream with one of the errors below, the client sees gRPC status `Unknown` and the error text. gRPC itself uses other statuses: `ResourceExhausted` for a message over the size limit, and `Unavailable` when the server is stopped or `Stop` ends the stream because its context has ended. `errors.Is` does not match the server's sentinel on the client.

| Server error | When |
|---|---|
| `ErrUnexpectedMessage` | A message arrives before the join |
| `ErrDuplicateParticipant` | The index is taken |
| Text only | The index is out of range |
| `ErrSessionClosed` | A stream or message arrives while the server is stopping. One more message may be handled on an open stream before it ends |
| Text of a `ParticipantError` | A message could not be sent on to another participant |

On QUIC, the server sends the first three errors, join payload errors and relay errors as a type 9 message with `code` 1 and the error text. After one of the first three errors it closes the connection at once, so the message may not arrive. A message that the server cannot read gives the text of `ErrInvalidMessage`. When a QUIC server stops, it closes the connections of the participants that have joined.

## HTTP endpoints

All paths start with `/v1`. `{id}` is the session ID.

| Method and path | Request | Success | Errors |
|---|---|---|---|
| `GET /v1/health` | none | 200, `text/plain`, `OK` | 405 |
| `POST /v1/sessions` | none, a body is ignored | 200 `SessionInfoMessage` | 405 |
| `GET /v1/sessions/{id}` | none | 200 `SessionInfoMessage` | 404, 405 |
| `POST /v1/sessions/{id}/join` | `JoinMessage` | 201 `SessionInfoMessage` | 400, 404, 405, 409 |
| `POST /v1/sessions/{id}/round1` | `participant_idx` query, `Round1Message` | 201 `{"status":"accepted"}` | 400, 404, 405 |
| `GET /v1/sessions/{id}/round1` | none | 200 `Round1AggMessage`, or 202 | 404, 405 |
| `POST /v1/sessions/{id}/round2` | `participant_idx` query, `Round2Message` | 201 `{"status":"accepted"}` | 400, 404, 405 |
| `GET /v1/sessions/{id}/round2` | `participant_idx` query | 200 array of `Round2Message`, or 202 | 400, 404, 405 |
| `POST /v1/sessions/{id}/certeq` | `participant_idx` query, `CertEqSignMessage` | 201 `{"status":"accepted"}` | 400, 404, 405 |
| `GET /v1/sessions/{id}/certificate` | none | Always 202 | 404, 405 |

| Status | Meaning |
|---|---|
| 202 | Not all participants have submitted, or the certificate is not ready. Try again later |
| 400 | The body cannot be read or decoded, the body is over the limit, `participant_idx` is missing or invalid, or the path has no session ID |
| 404 | Unknown session, participant or endpoint. `GET .../round2` does not check that the participant exists |
| 405 | The endpoint does not support this method |
| 409 | The session is full, or the host public key has already joined |
| 500 | The response cannot be serialized |

- Error and 202 bodies from the endpoints above are a JSON `ErrorMessage`. Its `code` is the HTTP status. A path outside `/v1/health` and `/v1/sessions` gets the plain-text 404 of Go's `net/http`.
- `Content-Type` and `Accept` take `application/json`, `application/cbor` or `application/msgpack`. A missing or other value selects `Config.CodecType`. Send one type in `Accept`: a comma-separated list also selects `Config.CodecType`.
- The body limit is `Config.MaxMessageSize`, or 1 MiB if not set.

Package `pkg/transport/http` exports the paths as constants (`PathHealth`, `PathSessions`, `PathSession`, `PathJoinSession`, `PathRound1`, `PathRound2`, `PathCertEq`, `PathCertificate`). `SessionPath`, `JoinSessionPath`, `Round1Path`, `Round2Path`, `CertEqPath` and `CertificatePath` build a path for a session ID.

The package also exports header names, content types and two conversion functions:

| Name | Value or result |
|---|---|
| `HeaderContentType`, `HeaderAccept` | `Content-Type`, `Accept` |
| `HeaderRequestID`, `HeaderSessionID` | `X-Request-ID`, `X-Session-ID`. The server and client do not use them |
| `ContentTypeJSON`, `ContentTypeCBOR`, `ContentTypeMsgPack` | `application/json`, `application/cbor`, `application/msgpack` |
| `ContentTypeText` | `text/plain`, for the health check |
| `ParseContentType(contentType string) string` | `json`, `cbor` or `msgpack`, or an empty string for another type. Ignores parameters after `;` |
| `CodecToContentType(codecType string) string` | The content type of the codec. `application/json` for an unknown codec |

## MCP methods and tools

The JSON-RPC method is the tool name. The server has no `initialize`, `tools/list` or `tools/call` method.

| Transport | Endpoint | Behavior |
|---|---|---|
| `TransportStdio` (`stdio`) | stdin and stdout | One JSON object per line. A line must be shorter than 64 KiB |
| `TransportHTTP` (`http`) | `POST /jsonrpc` | 200 with a response, also for a JSON-RPC error. 204 for a notification. 400 if the body cannot be read or is over 1 MiB. 405 for other methods |
| | `GET /tools` | 200 with `{"tools":[...]}`. Each tool has `name`, `description` and `inputSchema`. 405 for other methods |

| Object | Fields |
|---|---|
| Request | `jsonrpc` (`"2.0"`), `method`, `params`, `id` |
| Response | `jsonrpc`, `id`, and `result` or `error` |
| `error` | `code`, `message`, `data` |

A request with a missing or null `id` is a notification: the tool runs, and the server sends no response. Batches are not supported.

```json
{"jsonrpc":"2.0","id":1,"method":"dkg_create_session","params":{"session_id":"example","threshold":2,"num_participants":3,"ciphersuite":"FROST-ED25519-SHA512-v1"}}
```

### Tool inputs

Byte values are hex strings. "Required" is what the published tool schema says. The server does not check `ciphersuite`.

| Tool | Input | Type | Required |
|---|---|---|---|
| `dkg_create_session` | `session_id` | string | yes |
| | `threshold` | integer | yes |
| | `num_participants` | integer | yes |
| | `ciphersuite` | string | yes |
| | `timeout_seconds` | integer | no, default 300 |
| `dkg_join_session` | `session_id` | string | yes |
| | `host_pubkey` | string, hex of 32 bytes. The schema text says 33, but the server accepts only 32 | yes |
| `dkg_get_session` | `session_id` | string | yes |
| `dkg_submit_round1` | `session_id` | string | yes |
| | `participant_idx` | integer | yes |
| | `commitment` | array of strings | yes |
| | `pop` | string | yes |
| | `pubnonce` | string | yes |
| `dkg_submit_round2` | `session_id` | string | yes |
| | `participant_idx` | integer | yes |
| | `encrypted_shares` | string | yes |
| `dkg_submit_certeq` | `session_id` | string | yes |
| | `participant_idx` | integer | yes |
| | `signature` | string | yes |
| `dkg_get_result` | `session_id` | string | yes |
| `dkg_list_sessions` | `include_completed` | boolean | no, default false |

### Tool results

| Tool | Result fields | Error codes |
|---|---|---|
| `dkg_create_session` | `session_id`, `threshold`, `num_participants`, `ciphersuite`, `status` | 1000, 1002 |
| `dkg_join_session` | `session_id`, `participant_idx`, `threshold`, `num_participants`, `host_pubkeys`, `ciphersuite` | 1000, 1001, 1003 |
| `dkg_get_session` | `session_id`, `threshold`, `num_participants`, `current_participants`, `ciphersuite`, `status`, `host_pubkeys` (left out while no participant has joined) | 1000, 1001 |
| `dkg_submit_round1` | `status`, `waiting_for`. For the last submitter also `all_commitments`, `all_pops`, `all_pubnonces` | 1000, 1001, 1004 |
| `dkg_submit_round2` | `status`, `waiting_for` | 1000, 1001, 1004 |
| `dkg_submit_certeq` | `status`, `waiting_for`. For the last submitter also `certificate`, a placeholder | 1000, 1001, 1004 |
| `dkg_get_result` | `session_id`, `threshold_pubkey`, `public_shares`, `recovery_data`, `status`. The key values are placeholders | 1000, 1001, 1004 |
| `dkg_list_sessions` | `sessions`: an array of `session_id`, `threshold`, `num_participants`, `current_participants`, `status`, `ciphersuite` | 1000 |

A submit `status` is `received` or `complete`. `waiting_for` is the number of missing submissions and is left out at zero. A session `status` is `created`, `waiting_participants`, `round1`, `round2`, `certeq` or `completed`. `completed` means that all signatures were submitted, not that a DKG ran. `failed` is defined but never set.

### JSON-RPC error codes

| Code | Go constant | Meaning |
|---|---|---|
| -32700 | `JSONRPCParseError` | The request is not a valid JSON object |
| -32600 | `JSONRPCInvalidRequest` | `jsonrpc` is not `"2.0"`, or `method` is empty |
| -32601 | `JSONRPCMethodNotFound` | Unknown tool |
| -32602 | `JSONRPCInvalidParams` | Defined, not sent. Invalid parameters give 1000 |
| -32603 | `JSONRPCInternalError` | An error without a tool code. No current tool causes it |
| 1000 | `ErrorCodeInvalidParams` | Invalid parameters |
| 1001 | `ErrorCodeSessionNotFound` | Unknown session |
| 1002 | `ErrorCodeSessionExists` | The session ID is taken |
| 1003 | `ErrorCodeSessionFull` | All participants have joined |
| 1004 | `ErrorCodeInvalidState` | The session is in another phase |
| 1005 | `ErrorCodeTimeout` | Defined, not sent |
| 1006 | `ErrorCodeInternal` | Defined, not sent |

The constants from 1000 to 1006 have the type `ToolErrorCode`, an `int`.

### MCP Go types

JSON-RPC messages:

| Name | What it is or does |
|---|---|
| `JSONRPCVersion` | The version string `2.0` |
| `JSONRPCRequest` | Request with `JSONRPC`, `Method`, `Params` and `ID` |
| `JSONRPCResponse` | Response with `JSONRPC`, `Result`, `Error` and `ID` |
| `JSONRPCError` | Error object with `Code`, `Message` and `Data` |
| `JSONRPCNotification` | Message without an ID, with `JSONRPC`, `Method` and `Params` |
| `NewJSONRPCRequest(method, params, id)`, `NewJSONRPCNotification(method, params)` | Build a message. Return a pointer, and an error if `params` cannot be encoded |
| `NewJSONRPCResponse(result, id)`, `NewJSONRPCErrorResponse(code, message, data, id)` | Build a `*JSONRPCResponse`. Return an error if `result` or `data` cannot be encoded |
| `JSONRPCRequest.IsNotification() bool` | `true` if the request has no ID |
| `JSONRPCResponse.GetError() error` | The error in the response, or nil |
| `JSONRPCResponse.GetResult(v) error` | Decodes the result into `v`. An error if the response has an error or no result |
| `Validate() error` on `JSONRPCRequest` and `JSONRPCResponse` | Checks the version. Also checks that a request has a method, and that a response has either a result or an error |

`JSONRPCRequest` and `JSONRPCResponse` also have `MarshalJSON` and `UnmarshalJSON`, for use by `encoding/json`.

Tools:

| Name | What it is or does |
|---|---|
| `Tool` | Tool definition with `Name`, `Description` and `InputSchema` |
| `GetToolDefinitions() []Tool` | All tool definitions |
| `MarshalParams(params) (json.RawMessage, error)` | Encodes tool parameters as JSON |
| `UnmarshalParams(data json.RawMessage, params) error` | Decodes tool parameters from JSON |
| `NewToolError(code int, message string) *ToolError` | Builds a `ToolError` |

Each tool has a constant of the string type `ToolName` and two structs. Their JSON keys are in [Tool inputs](#tool-inputs) and [Tool results](#tool-results).

| Constant | Tool | Input struct | Result struct |
|---|---|---|---|
| `ToolCreateSession` | `dkg_create_session` | `CreateSessionParams` | `CreateSessionResult` |
| `ToolJoinSession` | `dkg_join_session` | `JoinSessionParams` | `JoinSessionResult` |
| `ToolGetSession` | `dkg_get_session` | `GetSessionParams` | `GetSessionResult` |
| `ToolSubmitRound1` | `dkg_submit_round1` | `SubmitRound1Params` | `SubmitRound1Result` |
| `ToolSubmitRound2` | `dkg_submit_round2` | `SubmitRound2Params` | `SubmitRound2Result` |
| `ToolSubmitCertEq` | `dkg_submit_certeq` | `SubmitCertEqParams` | `SubmitCertEqResult` |
| `ToolGetResult` | `dkg_get_result` | `GetResultParams` | `GetResultResult` |
| `ToolListSessions` | `dkg_list_sessions` | `ListSessionsParams` | `ListSessionsResult`, with one `SessionSummary` per session |

Sessions:

| Name | What it is or does |
|---|---|
| `MCPSession` | A session on the server: `SessionID`, `Config`, `State`, `Participants`, `Round1Messages`, `Round2Messages`, `CertEqSignatures`, `Result`, `CreatedAt` and `UpdatedAt`. The maps use the participant index as key |
| `MCPParticipant` | A participant in a session: `Index`, `HostPubkey` and `JoinedAt` |
| `SessionState` | String type of a session `status` |
| `MCPClient.GetParticipantID() string` | The participant ID given to `NewMCPClient` |
| `MCPClient.GetParticipantIndex() int` | The index assigned by the join |
| `MCPClient.GetSessionInfo() *JoinSessionResult` | The result of the join |
| `MCPServer.SetStdio(reader, writer)`, `MCPClient.SetStdio(reader, writer)` | Replace the stdio streams. Meant for tests, but a stdio `MCPClient` has no streams until you set them |
| `MCPClient.SetHTTPClient(*http.Client)` | Replaces the HTTP client. Meant for tests |

| `SessionState` constant | Value |
|---|---|
| `StateCreated` | `created` |
| `StateWaitingParticipants` | `waiting_participants` |
| `StateRound1` | `round1` |
| `StateRound2` | `round2` |
| `StateCertEq` | `certeq` |
| `StateCompleted` | `completed` |
| `StateFailed` | `failed`, never set |

## Memory transport

Package `pkg/transport/memory` is for tests only.

| `MemoryTransport` function or method | Result |
|---|---|
| `NewMemoryTransport(codecType string)` | `(*MemoryTransport, error)`. An empty codec means JSON |
| `CreateSession(sessionID, *transport.SessionConfig)` | `(*Session, error)`. `ErrSessionExists` if the ID is taken |
| `GetSession(sessionID)` | `(*Session, error)`. `ErrSessionNotFound` for an unknown ID |
| `CloseSession(sessionID) error` | Closes and removes the session. `ErrSessionNotFound` for an unknown ID |
| `AddParticipant(sessionID, participantID, hostPubkey)` | `(*ParticipantConnection, error)`. `ErrSessionFull` or `ErrDuplicateParticipant` |
| `GetParticipant(sessionID, participantID)` | `(*ParticipantConnection, error)`. A `ParticipantError` with `ErrNotConnected` for an unknown participant |
| `RemoveParticipant(sessionID, participantID) error` | Closes the connection and removes the participant. Same error for an unknown participant |
| `SendToParticipant(ctx, sessionID, participantID, *transport.Envelope) error` | Puts a message in the participant's `MessageChan`. `ErrMessageTimeout` if `ctx` ends first |
| `BroadcastToParticipants(ctx, sessionID, *transport.Envelope) error` | Sends to every participant. Stops at the first error |
| `Serializer()` | The `*transport.Serializer` in use |

| Coordinator or participant method | Result |
|---|---|
| `MemoryCoordinator.GetTransport()` | The `*MemoryTransport` |
| `MemoryCoordinator.GetSession()` | The `*Session`, or nil before `Start` |
| `MemoryParticipant.SendToCoordinator(ctx, *transport.Envelope) error` | Sends a message to the coordinator. No answer comes back |
| `MemoryParticipant.ReceiveFromCoordinator(ctx)` | `(*transport.Envelope, error)`. No code fills the queue that it reads, so it waits until `ctx` ends and returns `ErrMessageTimeout`, or until `Disconnect` and returns `ErrConnectionClosed` |
| `MemoryParticipant.GetParticipantID()`, `GetParticipantIndex()` | The ID (`string`) and the index (`int`) |
| `MemoryParticipant.GetSessionInfo()` | The `*transport.SessionInfoMessage` that `RunDKG` received. nil before that |

| Struct | Fields |
|---|---|
| `Message` | `Envelope`, `ParticipantID`, and the channels `ResponseChan` and `ErrorChan` for the answer |
| `Session` | `ID`, `Config`, `Participants` (by participant ID), `MessageChan` (messages to the coordinator), `Started` and `Closed`. The locks are `ParticipantsMu` and `CloseMu` |
| `ParticipantConnection` | `ID`, `Index`, `HostPubkey`, `SessionID`, `MessageChan` (messages to the participant) and `Connected`. The lock is `ConnectedMu` |

## libp2p addresses and streams

These names in `pkg/transport/libp2p` are for the coordinator, the participant and your own hosts.

| Name | Value or result |
|---|---|
| `DefaultCoordinatorPort` | 9000 |
| `ListenMultiaddr(address string) (string, error)` | Turns `host:port`, a host or a multiaddress into a listen multiaddress. A missing or zero port becomes 9000. Resolves DNS names. A `ConnectionError` for an invalid address |
| `ParticipantListenMultiaddr(address string) (string, error)` | The same, but a missing or zero port means a random port |
| `ProtocolID` | `/frost-dkg/1.0.0` |
| `MaxMessageSize` | 10 MiB |
| `StreamHandler` | Function type `func(network.Stream)` |
| `OpenStream(ctx, *DKGHost, peerID string) (network.Stream, error)` | Opens a stream to a peer with `ProtocolID` |
| `WriteMessage(network.Stream, data []byte) error` | Writes a 4-byte length and the data. An error above `MaxMessageSize` |
| `ReadMessage(network.Stream) ([]byte, error)` | Reads one such message. `io.EOF` if the stream has ended |
| `HasTLS()`, `TLSEnabled()` on `P2PCoordinator` and `P2PParticipant` | Both return `true` if TLS files are loaded. libp2p encrypts connections in either case |

## Optional libp2p components

These types are in `pkg/transport/libp2p`. All are off by default, and none runs a DKG. To switch them on, see [Optional libp2p components](engineering.md#optional-libp2p-components). Peer discovery has its [own page](../peer-discovery/engineering.md).

"Not used" in a table means that the field is accepted but no code acts on its value.

### Host options

`NewHost(ctx, *HostConfig) (*DKGHost, error)` reads these `HostConfig` fields:

| Field | Type | Default | Effect |
|---|---|---|---|
| `EnableRelay` | `bool` | `false` | Sets the relay client option of go-libp2p. go-libp2p also turns that option on by default, so `false` does not turn it off. Creates no `RelayManager` |
| `RelayConfig` | `*RelayConfig` | nil | With `RelayConfig.EnableRelay`, creates and starts a `RelayManager`. If set, `HostConfig.EnableRelay` is ignored |
| `EnableConnectionPool` | `bool` | `false` | Creates a pool with `DefaultPoolConfig()` |
| `ConnectionPool` | `*PoolConfig` | nil | Creates a pool with this configuration |
| `EnableQoS` | `bool` | `false` | Creates a QoS manager with `DefaultQoSConfig()` |
| `QoS` | `*QoSConfig` | nil | Creates a QoS manager with this configuration |
| `EnablePubSub`, `PubSubConfig` | `bool`, `*PubSubConfig` | `false`, nil | Not used |
| `TLSCertFile`, `TLSKeyFile`, `TLSCAFile` | `string` | empty | Loaded into `DKGHost.TLSConfig()`. Connections do not use them |

`DefaultHostConfig()` listens on `/ip4/0.0.0.0/tcp/0`, a random port, with Noise and TLS on. `NewHostFromTransportConfig(ctx, *transport.Config) (*DKGHost, error)` takes the listen address and TLS files from a `Config`, and returns `ErrInvalidConfig` for nil.

`DefaultHostConfigWithPool()`, `DefaultHostConfigWithQoS()` and `DefaultHostConfigWithRelay()` return a `*HostConfig` with one component on. `DefaultHostConfigFull()` turns on the pool and QoS, but not relay. It and `DefaultHostConfigWithPubSub()` set the PubSub fields, which have no effect.

| `DKGHost` method | Without the component |
|---|---|
| `ConnectionPool()`, `QoSManager()`, `RelayManager()` | nil |
| `HasConnectionPool()`, `HasQoS()`, `HasRelay()` | `false` |
| `GetRelayAddresses()` | nil |
| `ConnectionPoolStats()`, `QoSStats()` | Zero values |
| `TagSession`, `UntagSession`, `RecordActivity` | Do nothing. `TagSession` returns nil |
| `AllowIncoming`, `AllowOutgoing`, `WaitIncoming`, `WaitOutgoing` | Return nil |
| `EnqueueMessage` | Returns nil and discards the message |

| Other `DKGHost` method | Result |
|---|---|
| `Addrs()` | `[]multiaddr.Multiaddr`: the listen addresses |
| `AddrStrings()` | `[]string`: the listen addresses, each ending in `/p2p/<peer-id>` |
| `TLSConfig()` | The `*tls.Config` from the TLS files, or nil without them |
| `HasTLS()` | `true` if TLS files are loaded |

`DKGHost.Close()` also closes the pool, the QoS manager and the relay manager that `NewHost` created.

### Circuit relay

| Function | Returns |
|---|---|
| `NewRelayManager(h host.Host, *RelayConfig)` | `(*RelayManager, error)`, not started. nil configuration means the defaults, with relay off. In your configuration, zero or negative values of `RelayHopLimit`, `ReservationTTL`, `ReservationRefreshInterval` and `MaxReservations` are replaced by the defaults |
| `NewRelayEnabledHost(ctx, *HostConfig, *RelayConfig)` | `(*DKGHost, *RelayManager, error)`, with the manager started. The host does not know this manager: call its `Stop` before you close the host |
| `NewHostWithRelayOptions(ctx, *HostConfig, *RelayConfig)` | `(*DKGHost, error)`, without a manager |
| `BuildRelayHostOptions(*RelayConfig)` | `[]libp2p.Option`: relay client, hole punching and, if set, relay service. nil unless `EnableRelay` is set |

`NewRelayEnabledHost` and `NewHostWithRelayOptions` read only `ListenAddrs`, `PrivateKey`, `EnableNoise` and `EnableTLS` from `HostConfig`.

| `RelayConfig` field | `DefaultRelayConfig()` | Meaning |
|---|---|---|
| `EnableRelay` | `false` | Use relays, and allow hole punching |
| `EnableRelayService` | `false` | Act as a relay for others. The host options also need `EnableRelay` |
| `StaticRelays` | nil | Relay multiaddresses, each ending in `/p2p/<peer-id>` |
| `RelayHopLimit` | 1 | Not used |
| `ReservationTTL` | 1 h | How long this side treats a reservation as valid |
| `ReservationRefreshInterval` | 45 min | How often to look for reservations to renew. Only those with less than a fifth of `ReservationTTL` left are renewed. With the defaults no check falls in that time, so a reservation expires before it is renewed. Set a value below a fifth of `ReservationTTL` |
| `MaxReservations` | 3 | Limit for reservations with static relays. `ReserveRelay` does not check it |
| `EnableAutoRelay` | `false` | Not used |
| `RelayServiceConfig` | nil | Limits of the relay service. nil means `DefaultRelayServiceConfig()` |

The constants `DefaultRelayHopLimit`, `DefaultReservationTTL`, `DefaultReservationRefreshInterval` and `DefaultMaxReservations` hold these numbers.

| `RelayServiceConfig` field | `DefaultRelayServiceConfig()` |
|---|---|
| `MaxReservations` | 128 |
| `MaxCircuits` | 16 |
| `MaxReservationsPerPeer` | 4. Not used: go-libp2p keeps one reservation per peer |
| `MaxReservationsPerIP` | 8 |
| `ReservationTTL` | 1 h |
| `MaxDuration` | 2 min per relayed connection |
| `MaxData` | 128 KiB per relayed connection |

If you pass your own `RelayServiceConfig`, set every field. Zero fields are not replaced by defaults. The limit per network (ASN) is not set, so the relay refuses reservations from IPv6 addresses whose ASN is known.

| `RelayManager` method | Result |
|---|---|
| `Start(ctx) error`, `Stop(ctx) error` | `ErrRelayAlreadyStarted`, `ErrRelayAlreadyStopped` or `ErrRelayNotStarted` if called in the wrong order. A second `Stop` returns nil. Do not call `Stop` before `Start`: the manager can then no longer be stopped. `Stop` can also return the context error or an error from closing the relay |
| `ReserveRelay(ctx, peer.AddrInfo)` | `(*RelayReservation, error)`. `ErrRelayNotEnabled`, `ErrRelayNotStarted`, or a `RelayError` if it cannot connect or reserve |
| `RefreshReservation(ctx, peer.ID)` | `(*RelayReservation, error)`. `ErrNoRelaysAvailable` if there is no reservation with that relay. Otherwise as `ReserveRelay` |
| `RemoveReservation(peer.ID)` | Forgets the reservation on this side only |
| `GetActiveReservations()` | `[]*RelayReservation` that have not expired |
| `GetRelayAddresses()` | `[]multiaddr.Multiaddr` from the last reservation change |
| `IsRelayEnabled()`, `IsRelayServiceEnabled()` | The configuration flags |

`RelayReservation` has `RelayPeerID`, `RelayAddrs`, `Expiry` and `Reservation`, and the methods `IsExpired()` and `TTL()`. `RelayError` has `Op`, `PeerID`, `Address` and `Wrapped`. `NewRelayManager` returns `ErrRelayNotEnabled` for a nil host, and a `RelayError` for an invalid static relay address.

### Connection pool

`NewConnectionPool(*PoolConfig)` and `NewConnectionPoolWithOptions(...PoolConfigOption)` return `(*ConnectionPool, error)`. nil configuration means the defaults. The error is `ErrInvalidPoolConfig`, or a `PoolError` if a go-libp2p manager cannot be created.

| `PoolConfig` field | `DefaultPoolConfig()` | Option | Meaning |
|---|---|---|---|
| `LowWatermark` | 64 | `WithLowWatermark` | Trimming stops at about this many connections |
| `HighWatermark` | 128 | `WithHighWatermark` | Trimming starts at this many connections. Also the limit for tracked peers |
| `MaxConnectionsPerPeer` | 4 | `WithMaxConnectionsPerPeer` | Not used, but must be at least 1 |
| `MaxStreamsPerConnection` | 256 | `WithMaxStreamsPerConnection` | Limit for `RecordStreamOpen`, counted per peer. Together with `HighWatermark`, also sets the go-libp2p resource limits |
| `GracePeriod` | 30 s | `WithGracePeriod` | A new connection is not trimmed during this time |
| `IdleTimeout` | 5 min | `WithIdleTimeout` | At the next cleanup after this, an idle peer is no longer tracked, unless it has open streams or critical priority. Its connection stays open |
| `HealthCheckInterval` | 30 s | `WithHealthCheckInterval` | How often idle peers are counted as health check failures. A peer counts at every check while it is past both `GracePeriod` and `IdleTimeout` and has no open streams. 0 turns this off |
| `EnablePriorityTagging` | `true` | `WithPriorityTagging` | If `false`, `TagSession` and `UntagSession` do nothing |
| `CleanupInterval` | 1 min | `WithCleanupInterval` | How often idle peers are removed. Must be positive. `Validate` does not check it, and another value makes the program panic |

`Validate` returns `ErrInvalidPoolConfig` if a watermark, connection or stream limit is below 1, if `HighWatermark` is below `LowWatermark`, or if `GracePeriod`, `IdleTimeout` or `HealthCheckInterval` is negative. It does not check `CleanupInterval`.

| `ConnectionPool` method | Result |
|---|---|
| `LibP2POptions()`, `ConnManager()`, `ResourceManager()` | What a go-libp2p host needs to apply the limits |
| `Notifiee()` | A `network.Notifiee` that tracks connects and disconnects |
| `TrackConnection(peer.ID) error` | `ErrPoolClosed`, or `ErrConnectionLimitReached` when `HighWatermark` peers are tracked |
| `UntrackConnection(peer.ID)`, `RecordActivity(peer.ID)`, `RecordStreamClose(peer.ID)` | No result |
| `RecordStreamOpen(peer.ID) error` | `ErrPoolClosed`, `ErrPeerNotTracked` or `ErrStreamLimitReached` |
| `TagSession(peer.ID, sessionID string, SessionPriority) error` | `ErrPoolClosed` or `ErrPeerNotTracked` |
| `UntagSession(peer.ID, sessionID string)` | No result |
| `ShouldReuseConnection(peer.ID) bool` | `true` if the peer is tracked, not idle and below the stream limit |
| `GetPeerPriority(peer.ID)`, `GetPeerStreamCount(peer.ID)` | `SessionPriorityNormal` and 0 for an unknown peer. A tracked peer has `SessionPriorityLow` after its last session tag is removed |
| `Stats()` | `PoolStats`: `ActivePeers`, `TotalConnections`, `ReuseCount`, `TrimmedConnections`, `HealthCheckFailures` |
| `Close() error` | A `PoolError` if shutdown fails. A second call returns nil |

`SessionPriority` is `SessionPriorityLow`, `SessionPriorityNormal`, `SessionPriorityHigh` or `SessionPriorityCritical`. Its `String()` returns `low`, `normal`, `high`, `critical` or, for another value, `unknown`. A critical peer is never trimmed. `TrimmedConnections` counts peers removed for being idle, not closed connections. `PoolError` has `Op`, `Peer` and `Err`.

### Quality of service

`NewQoSManager(*QoSConfig)` returns `(*QoSManager, error)`. nil configuration means the defaults.

| `QoSConfig` field | `DefaultQoSConfig()` | Meaning |
|---|---|---|
| `MaxBandwidthIn`, `MaxBandwidthOut` | 0 | Bytes per second for all peers. 0 means no limit |
| `MaxPeerBandwidth` | 0 | Bytes per second for each peer and direction. 0 means no limit |
| `BurstSize` | 64 KiB | Largest size that one call can pass while a limit is set. 0 means the same number as the limit |
| `EnablePrioritization` | `true` | If `false`, every queued message has normal priority |
| `QueueSize` | 1000 | Queued messages. 0 rejects every message |
| `BackpressureTimeout` | 5 s | Limit for the `Wait` methods. 0 means 5 s |

`Validate` returns `ErrInvalidQoSConfig` if a field other than `BackpressureTimeout` is negative.

| `QoSManager` method | Result |
|---|---|
| `AllowIncoming`, `AllowOutgoing` `(ctx, peer.ID, size int) error` | Answer at once: `ErrBandwidthExceeded` or `ErrPeerBandwidthExceeded` |
| `WaitIncoming`, `WaitOutgoing` `(ctx, peer.ID, size int) error` | Wait for capacity: `ErrBackpressureTimeout`, or `context.Canceled`. The timeout error comes at once if the wait would be too long or `size` is above the burst. A deadline on `ctx` also gives `ErrBackpressureTimeout` |
| `EnqueueMessage(data []byte, peer.ID, transport.MessageType) error` | `ErrQueueFull` when `QueueSize` messages wait |
| `DequeueMessage(ctx)` | `(*QueuedMessage, error)`. Blocks while the queue is empty, until `ctx` ends. Then it returns the context error |
| `TryDequeueMessage()` | `*QueuedMessage`, or nil if the queue is empty |
| `SetGlobalInLimit(int64)`, `SetGlobalOutLimit(int64)` | Change a global limit. 0 or less removes it. The burst becomes the smaller of `BurstSize` and the new limit |
| `Stats()`, `QueueLength()`, `ResetStats()` | `Stats()` returns `QoSStats`: `TotalBytesIn`, `TotalBytesOut`, `DroppedMessages`, `QueueLength`, `PeerCount`. `QueueLength()` returns an `int`. `ResetStats()` returns nothing and sets the byte and dropped-message counters to 0 |
| `PeerStats(peer.ID)` | `(PeerQoSStats, bool)`: `BytesIn`, `BytesOut`. Filled only if `MaxPeerBandwidth` is set |
| `RemovePeer(peer.ID)` | Deletes the limits and counters of a peer |
| `Close() error`, `IsClosed()` | A second `Close` returns `ErrQoSManagerClosed` |

After `Close`, the `Allow`, `Wait`, `EnqueueMessage` and `DequeueMessage` methods also return `ErrQoSManagerClosed`.

`QueuedMessage` has `Data`, `PeerID`, `Priority` and `Timestamp`. The highest priority leaves the queue first, then the oldest message:

| `MessagePriorityLevel` | Message types |
|---|---|
| `MsgPriorityCritical` | `MsgTypeSessionInfo`, `MsgTypeError` |
| `MsgPriorityHigh` | `MsgTypeRound1`, `MsgTypeRound1Agg`, `MsgTypeRound2`, `MsgTypeRound2Agg`, `MsgTypeCertEqSign`, `MsgTypeCertificate` |
| `MsgPriorityNormal` | `MsgTypeJoin`, `MsgTypeComplete` |
| `MsgPriorityLow` | Any other value |

### GossipSub

`NewPubSubManager(ctx, *DKGHost, *PubSubConfig)` returns `(*PubSubManager, error)`. It returns `ErrPubSubNilHost` for a nil host, or a `PubSubError`. nil configuration means the defaults. The topic of a session is `TopicPrefix` (`/frost-dkg/session/`) and the session ID.

| `PubSubConfig` field | `DefaultPubSubConfig()` | Meaning |
|---|---|---|
| `MaxMessageSize` | 1 MiB | Limit for a published message, after JSON wrapping. 0 rejects every message that is not empty. GossipSub drops messages above its own limit of 1 MiB, so a higher value has no use |
| `EnableAcknowledgments` | `false` | See `PublishWithAck` |
| `ValidateMessages` | `true` | Validates nothing |
| `EnableGossipSub` | `true` | Not used: the manager always uses GossipSub |
| `HeartbeatInterval` | 1 s | Not used: the library default applies |
| `MessageBufferSize` | 256 | Not used |
| `AckTimeout` | 10 s | Not used: `PublishWithAck` takes a timeout |

The constants `DefaultMaxMessageSize`, `DefaultHeartbeatInterval`, `DefaultMessageBufferSize` and `DefaultAckTimeout` hold these values.

| `PubSubManager` method | Result |
|---|---|
| `JoinSession(ctx, sessionID)` | `(*SessionSubscription, error)`. `ErrPubSubInvalidSessionID` if the ID is empty, `ErrPubSubTopicExists` if already joined |
| `LeaveSession(sessionID) error` | `ErrPubSubTopicNotFound` if not joined |
| `Publish(ctx, sessionID, data) error` | `ErrPubSubInvalidMessage` for nil data, `ErrPubSubMessageTooLarge`, `ErrPubSubTopicNotFound` |
| `PublishTargeted(ctx, sessionID, data, peer.ID) error` | Publishes a JSON `TargetedMessage` to every subscriber. Also `ErrPubSubInvalidPeer` for an empty peer ID |
| `PublishWithAck(ctx, sessionID, data, msgID, timeout) error` | With acknowledgments off, the same as `Publish`. With them on, publishes a JSON `AckMessage`, waits for `timeout` or for `Close` and returns nil, or returns the context error if `ctx` ends first. No code sends or receives acknowledgments |
| `BroadcastEnvelope(ctx, sessionID, *transport.Envelope) error` | Publishes the envelope as JSON. `ErrPubSubInvalidMessage` for nil |
| `ReceiveEnvelope(ctx, sessionID)` | `(*transport.Envelope, error)`. `ErrPubSubTopicNotFound`, or a `PubSubError` if the read or the decoding fails |
| `HasSession(sessionID)`, `Sessions()`, `SessionPeers(sessionID)` | `bool`, `[]string`, `[]peer.ID` |
| `Close() error` | Leaves all sessions. A second call returns nil |

After `Close`, the join, leave, publish, broadcast and receive methods return `ErrPubSubClosed`.

`SessionSubscription` has `Next(ctx)`, which returns the raw GossipSub message, and `Cancel()`. `TargetedMessage` has the JSON keys `target` and `data`, and `AckMessage` has `message_id` and `data`. `PubSubError` has `Op`, `SessionID` and `Err`.

### Metrics

`NewMetricsCollector(*MetricsConfig)` returns `(*MetricsCollector, error)`. nil configuration means the defaults. It returns a `MetricsError` if a metric cannot be registered.

| `MetricsConfig` field | `DefaultMetricsConfig()` | Meaning |
|---|---|---|
| `Enabled` | `true` | If `false`, the record methods do nothing and `Registry()` returns nil |
| `Namespace` | `frost_dkg` | First part of each metric name. Empty means the default |
| `Subsystem` | `libp2p` | Second part of each metric name. Empty means the default |
| `HTTPEnabled` | `false` | Lets `StartHTTPServer` open an endpoint |
| `HTTPAddr` | empty | Listen address. Required if `Enabled` and `HTTPEnabled` are set, else `ErrMetricsInvalidConfig` |
| `HTTPPath` | `/metrics` | Path of the endpoint. Must start with `/`. Empty means the default |
| `HistogramBuckets` | 0.0001, 0.0005, 0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1 | Buckets for message latency, in seconds. nil means the default |
| `RoundDurationBuckets` | 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120 | Buckets for round duration, in seconds. nil means the default |

With the default namespace and subsystem, the metrics are:

| Metric | Type | Labels | Changed by |
|---|---|---|---|
| `frost_dkg_libp2p_messages_total` | counter | `type`, `direction` (`sent`, `received`) | `RecordMessageSent`, `RecordMessageReceived` `(msgType string, sizeBytes int)` |
| `frost_dkg_libp2p_bandwidth_bytes` | counter | `direction` (`in`, `out`) | The same two methods |
| `frost_dkg_libp2p_connections_total` | counter | `status` (`opened`, `closed`, `failed`) | `RecordConnectionOpened()`, `RecordConnectionClosed()`, `RecordConnectionFailed()` |
| `frost_dkg_libp2p_errors_total` | counter | `type` | `RecordError(errorType string)` |
| `frost_dkg_libp2p_active_sessions` | gauge | none | `SessionStarted()`, `SessionEnded()`, `SetActiveSessions(int64)` |
| `frost_dkg_libp2p_connected_peers` | gauge | none | `RecordConnectionOpened()`, `RecordConnectionClosed()`, `SetConnectedPeers(int64)` |
| `frost_dkg_libp2p_message_latency_seconds` | histogram | `type` | `RecordMessageLatency(msgType string, time.Duration)`, or `NewMessageTimer(msgType)` and `Stop()` |
| `frost_dkg_libp2p_round_duration_seconds` | histogram | `round` | `RecordRoundDuration(round string, time.Duration)`, or `NewRoundTimer(round)` and `Stop()` |

The caller chooses the values of `type` and `round`. `NewMessageTimer` returns a `*MessageTimer` and `NewRoundTimer` a `*RoundTimer`. `Stop()` records the time since the timer was created.

| Other `MetricsCollector` method | Result |
|---|---|
| `Registry()` | The collector's own `*prometheus.Registry`. Nothing goes to the global registry |
| `StartHTTPServer(ctx) error` | `ErrMetricsAlreadyStarted` if it runs. nil if the endpoint is off. A failure to listen is not returned |
| `StopHTTPServer(ctx) error` | A `MetricsError` if shutdown fails |
| `HTTPServerRunning()`, `Enabled()` | `bool` |
| `GetActiveSessions()`, `GetConnectedPeers()` | `int64` |
| `Reset()` | Clears all values |

`MetricsError` has `Op` and `Err`.

## TLS helpers

Package `pkg/transport/tls` builds `crypto/tls` configurations. The gRPC, HTTP and QUIC transports use it. libp2p loads TLS files with it, but its connections do not use them. For which transports need TLS, see [TLS](engineering.md#tls).

| Function | Result |
|---|---|
| `ServerConfig(certFile, keyFile, caFile)` | Server configuration. A CA file requires a valid client certificate from every client |
| `ClientConfig(certFile, keyFile, caFile, serverName)` | Client configuration. Certificate and key are optional. Without a CA file, the system roots apply |
| `InsecureClientConfig()` | Client configuration that does not verify the server. Tests only |
| `LoadCertificate(certFile, keyFile)` | A certificate and its key |
| `LoadCAPool(caFile)` | A certificate pool |
| `GenerateSelfSigned(hosts, validFor)` | PEM certificate and key, ECDSA P-256. Zero `validFor` means one year. Tests only |

The minimum and maximum version are both TLS 1.3. Go chooses the cipher suites.

**An empty `serverName` does not turn off verification.** `net/http`, gRPC and quic-go fill it in from the address. With a plain `tls.Client` you must set it, or the handshake fails.

For mutual TLS, use both functions with a CA file. `frosttls` stands for `github.com/jeremyhahn/go-frostdkg/pkg/transport/tls`, and `tls` for `crypto/tls`.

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

[example_test.go](../../pkg/transport/tls/example_test.go) has more examples. For the errors, see [`pkg/transport/tls`](#pkgtransporttls).

## Exported errors

### `pkg/transport`

Test these with `errors.Is`. Each text starts with `transport: `. "Reserved" means that no code in this repository returns the value.

| Error | Text after the prefix | Reserved |
|---|---|---|
| `ErrConnectionFailed` | connection failed | yes |
| `ErrConnectionClosed` | connection closed | |
| `ErrConnectionTimeout` | connection timeout | |
| `ErrAlreadyConnected` | already connected | |
| `ErrNotConnected` | not connected | |
| `ErrListenerFailed` | listener failed to start | yes |
| `ErrAddressInUse` | address already in use | yes |
| `ErrSessionNotFound` | session not found | |
| `ErrSessionExists` | session already exists | |
| `ErrSessionClosed` | session closed | |
| `ErrSessionTimeout` | session timeout | |
| `ErrSessionFull` | session full | |
| `ErrDuplicateParticipant` | duplicate participant | |
| `ErrInsufficientParticipants` | insufficient participants | yes |
| `ErrInvalidMessage` | invalid message | |
| `ErrMessageTooLarge` | message too large | |
| `ErrMessageTimeout` | message timeout | |
| `ErrUnexpectedMessage` | unexpected message | |
| `ErrProtocolMismatch` | protocol version mismatch | yes |
| `ErrCiphersuiteMismatch` | ciphersuite mismatch | yes |
| `ErrInvalidConfig` | invalid configuration | |
| `ErrInvalidProtocol` | invalid protocol | |
| `ErrInvalidAddress` | invalid address | |
| `ErrInvalidThreshold` | invalid threshold (must have 1 <= t <= n) | |
| `ErrInvalidParticipantCount` | invalid participant count (must have n >= 1) | |
| `ErrInvalidParticipantIndex` | invalid participant index | |
| `ErrInvalidHostKey` | invalid host key | |
| `ErrInvalidRandomness` | invalid randomness (must be 32 bytes) | |
| `ErrSenderIdentityMismatch` | sender index does not match the authenticated peer | |
| `ErrTLSRequired` | TLS required but not configured | |
| `ErrCertificateInvalid` | TLS certificate invalid | |
| `ErrCertificateExpired` | TLS certificate expired | yes |
| `ErrCertificateNotFound` | certificate file not found | |
| `ErrPrivateKeyNotFound` | private key file not found | |
| `ErrCANotFound` | CA certificate file not found | |
| `ErrPeerVerificationFailed` | peer certificate verification failed | yes |
| `ErrHandshakeFailed` | TLS handshake failed | yes |
| `ErrCodecNotSupported` | codec not supported | |
| `ErrEncodingFailed` | message encoding failed | yes |
| `ErrDecodingFailed` | message decoding failed | yes |
| `ErrDKGFailed` | DKG execution failed | yes |
| `ErrDKGAborted` | DKG aborted | yes |
| `ErrInvalidDKGParams` | invalid DKG parameters | |
| `ErrInvalidDKGResult` | invalid DKG result | yes |
| `ErrDKGNotImplemented` | DKG is not implemented for this transport | |

Read the wrapper types with `errors.As`. Each one unwraps to the error it holds.

| Type | Fields |
|---|---|
| `ConnectionError` | `Address`, `Err` |
| `SessionError` | `SessionID`, `Err` |
| `ProtocolError` | `Protocol`, `Err` |
| `TLSError` | `Message`, `Err` |
| `ParticipantError` | `ParticipantID`, `Index`, `Err` |
| `SenderIdentityError` | `PeerID`, `BoundIndex`, `ClaimedIndex`. Unwraps to `ErrSenderIdentityMismatch` |
| `SerializerError` | `Operation`, `CodecType`, `Err` |

The `Unwrap` method of these types, and of `RouteError`, `PoolError`, `PubSubError`, `RelayError` and `MetricsError` in the subpackages, returns the wrapped error.

| Function | Returns |
|---|---|
| `NewConnectionError(address, err)` | A `ConnectionError`, or nil if `err` is nil |
| `NewSessionError(sessionID, err)` | A `SessionError`, or nil if `err` is nil |
| `NewProtocolError(protocol, err)` | A `ProtocolError`, or nil if `err` is nil |
| `NewParticipantError(participantID, index, err)` | A `ParticipantError`, or nil if `err` is nil |
| `NewTLSError(message, err)` | A `TLSError`, also if `err` is nil |
| `NewSenderIdentityError(peerID, boundIndex, claimedIndex)` | A `SenderIdentityError` |

### `pkg/transport/http`

| Type | Fields | When |
|---|---|---|
| `HTTPError` | `StatusCode`, `Message` | The client receives a status of 400 or higher, or 202 |
| `RouteError` | `Path`, `Method`, `Err` | Reserved: no code in this repository returns it |

### `pkg/transport/mcp`

The package has no sentinels. `ToolError` (`Code`, `Message`) is the server-side form of a tool error. `MCPClient` methods return the code and message as text only: `RPC error <code>: <message>`.

### `pkg/transport/tls`

These values are separate from the ones in `pkg/transport`, also where the names match. When a gRPC, HTTP, QUIC or libp2p endpoint cannot load its TLS files, the `TLSError` wraps one of them, except when a CA file exists but cannot be read.

| Error | When |
|---|---|
| `ErrCertificateNotFound`, `ErrKeyNotFound`, `ErrCANotFound` | The file does not exist. `LoadCAPool("")` also returns `ErrCANotFound` |
| `ErrEmptyCertificate`, `ErrEmptyKey` | A required path is empty |
| `ErrInvalidCertificate` | The pair cannot be loaded, including when the key does not match |
| `ErrInvalidCAPool` | The CA file has no usable certificate |

`ErrInvalidKey` and `ErrCertKeyMismatch` are reserved. `errors.Is` does not match these values to the ones in `pkg/transport`.

### `pkg/transport/libp2p`

These belong to the [optional components](#optional-libp2p-components). The DKG coordinator and participant do not return them, with these exceptions: their constructors can return a wrapped `ErrInvalidPoolConfig`, `ErrInvalidQoSConfig`, `PoolError` or `RelayError` if `HostConfig` turns on the pool, QoS or relay and it cannot be set up. `Stop` and `Disconnect` can also return a `PoolError` if the pool does not shut down.

These are reserved: `ErrPeerConnectionLimitReached`, `ErrHealthCheckFailed`, `ErrNoBootstrapPeers`, `ErrAdvertiseFailed`, `ErrMetricsNotStarted`, `ErrMetricsRegistrationFailed`, `ErrMetricsServerShutdown`, `ErrPubSubAckTimeout`, `ErrRelayConnectionFailed`, `ErrRelayReservationFailed`, `ErrRelayReservationExpired`, `ErrInvalidRelayAddress` and `ErrRelayHopLimitExceeded`. `ErrInvalidRendezvous` belongs to a check that cannot fail, so no call returns it.

| Component | Errors |
|---|---|
| Connection pool | `ErrPoolClosed`, `ErrConnectionLimitReached`, `ErrPeerConnectionLimitReached`, `ErrStreamLimitReached`, `ErrHealthCheckFailed`, `ErrInvalidPoolConfig`, `ErrPeerNotTracked`, type `PoolError` |
| Discovery | `ErrDHTNotStarted`, `ErrDHTAlreadyStarted`, `ErrDHTBootstrapFailed`, `ErrDHTClosed`, `ErrNoBootstrapPeers`, `ErrInvalidRendezvous`, `ErrAdvertiseFailed`, `ErrFindPeersFailed`, `ErrInvalidSessionID`, `ErrInvalidCiphersuite` |
| Metrics | `ErrMetricsAlreadyStarted`, `ErrMetricsNotStarted`, `ErrMetricsRegistrationFailed`, `ErrMetricsInvalidConfig`, `ErrMetricsServerShutdown`, type `MetricsError` |
| PubSub | `ErrPubSubNilHost`, `ErrPubSubTopicExists`, `ErrPubSubTopicNotFound`, `ErrPubSubInvalidSessionID`, `ErrPubSubClosed`, `ErrPubSubMessageTooLarge`, `ErrPubSubInvalidMessage`, `ErrPubSubInvalidPeer`, `ErrPubSubAckTimeout`, type `PubSubError` |
| Quality of service | `ErrBandwidthExceeded`, `ErrPeerBandwidthExceeded`, `ErrQueueFull`, `ErrBackpressureTimeout`, `ErrQoSManagerClosed`, `ErrInvalidQoSConfig` |
| Relay | `ErrRelayNotEnabled`, `ErrRelayNotStarted`, `ErrRelayAlreadyStarted`, `ErrRelayAlreadyStopped`, `ErrNoRelaysAvailable`, `ErrRelayConnectionFailed`, `ErrRelayReservationFailed`, `ErrRelayReservationExpired`, `ErrInvalidRelayAddress`, `ErrRelayHopLimitExceeded`, type `RelayError` |
