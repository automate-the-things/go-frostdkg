# DKG transports: API and wire reference

> **Status: NORMATIVE** · Scope: `pkg/transport` and its subpackages · Last verified: 2026-12-23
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
| `Stop` | gRPC, Unix socket: always nil. QUIC: nil, or `ErrSessionTimeout` if the context ends first. HTTP, MCP: the shutdown error of the Go HTTP server, if any. libp2p: the context error, a timeout error after 5 seconds, or the error from closing the host. libp2p, MCP and memory return an error if the coordinator was never started |
| `Address` | See the next table |
| `SessionID` | The session ID. gRPC, Unix socket and QUIC use `SessionConfig.SessionID`, or `session-` and 32 random hex characters if it is empty. The others use the constructor argument, which must not be empty |
| `WaitForParticipants` | nil when `n` participants have joined. For its errors, see [Errors](engineering.md#errors) |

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
| `Disconnect` | nil when disconnected. `ErrNotConnected` if it is not connected. libp2p returns nil on a repeated call |
| `RunDKG` | On every network transport: a nil result and an error. The error is `ErrDKGNotImplemented` once the parameter checks and the join succeed. Memory: a fixed test result |

| Transport | What `Connect` does | Errors |
|---|---|---|
| gRPC | Waits until the connection is ready, for at most `Config.Timeout` | `ConnectionError`, `TLSError` |
| Unix socket | Same as gRPC | `ConnectionError` |
| QUIC | Opens a connection and one stream | `ConnectionError`, `TLSError`, `ErrSessionClosed` after `Disconnect` |
| HTTP | Calls `GET /v1/health` and expects 200 | `ConnectionError`. `NewHTTPClient` returns the `TLSError` |
| libp2p | Opens a stream and waits up to 30 seconds for session info | `ConnectionError`, `ErrConnectionTimeout`, `ErrConnectionClosed`, the context error |
| MCP | Stores the address. Uses no network | none |
| Memory | Joins the coordinator set with `SetCoordinator` | `ConnectionError` |

`RunDKG` returns these errors before `ErrDKGNotImplemented`:

| Error | When |
|---|---|
| `ErrNotConnected` | `Connect` did not succeed |
| `ErrInvalidDKGParams` | `params` is nil. MCP, memory: also when `HostPubkeys` is empty |
| `ErrInvalidHostKey` | A host key has the wrong size. For a public key, all transports except HTTP and libp2p wrap it in a `ParticipantError` |
| `ErrInvalidRandomness` | `Random` has the wrong size |
| `ErrInvalidParticipantIndex` | The index does not fit the host public keys |
| `ErrInvalidThreshold` | The threshold does not fit the host public keys |

While gRPC, Unix sockets and QUIC wait for session info, `RunDKG` can also return `ErrSessionTimeout`, `ErrUnexpectedMessage` or a connection or stream error. On QUIC, an error message from the server becomes `ErrUnexpectedMessage`.

The fields of `DKGParams` and `DKGResult` are in [Interfaces](engineering.md#interfaces).

### Constructors

Each one returns a pointer to its type and an error. `cfg` is a `*transport.Config`, `session` is a `*transport.SessionConfig`, and `host` is a `*libp2p.HostConfig`.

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
| `ErrInvalidConfig` | A `cfg` or `session` is nil, or a required ID is empty. For an empty session ID, `NewHTTPServer` returns a plain error instead. A nil `host` is allowed and selects the defaults |
| `ProtocolError` | gRPC, Unix socket, QUIC: `Config.Protocol` is for another transport. MCP: unknown transport type |
| `ErrInvalidThreshold` | The threshold does not fit the participant count |
| `ErrInvalidParticipantCount` | libp2p, MCP, memory: fewer than one participant |
| `SerializerError` | gRPC, Unix socket, HTTP, QUIC: unknown `CodecType` |
| `TLSError` | `NewQUICServer` without a certificate and key: it wraps `ErrTLSRequired`. `NewHTTPClient`: the TLS files do not load |
| `ErrInvalidAddress` | `NewMCPServer` over HTTP without an address. The libp2p `...FromTransportConfig` functions wrap it in a `ConnectionError` |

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
| HTTP | none | `Content-Type` and `Accept`: JSON, CBOR or MessagePack |
| MCP | JSON-RPC 2.0 | JSON, with byte values as hex |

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

The network coordinators create only session info messages and, on QUIC, error messages. They relay what participants send.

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
| Memory | The assigned index | Set |

## gRPC service

Defined in [`dkg.proto`](../../pkg/transport/grpc/proto/dkg.proto), package `dkg`. Unix sockets use the same service.

```protobuf
service DKGCoordinator {
  rpc ParticipantStream(stream DKGMessage) returns (stream DKGMessage);
}
```

The full method name is `/dkg.DKGCoordinator/ParticipantStream`. The fields of `DKGMessage` are in [Message envelope](#message-envelope).

1. The participant sends type 1 with its index in `sender_idx`.
2. The coordinator replies with type 2.
3. The coordinator sends each later message to all other participants.

When the server ends a stream with an error, the client sees gRPC status `Unknown` and the error text. `errors.Is` does not match the server's sentinel on the client.

| Server error | When |
|---|---|
| `ErrUnexpectedMessage` | A message arrives before the join |
| `ErrDuplicateParticipant` | The index is taken |
| Text only | The index is out of range |
| `ErrSessionClosed` | A stream or message arrives while the server is stopping |

On QUIC, the first three errors arrive as a type 9 message with `code` 1 and the error text. A message that the server cannot read gives the text of `ErrInvalidMessage` in the same way. When a QUIC server stops, it closes the connection.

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
| 404 | Unknown session, participant or endpoint |
| 405 | The endpoint does not support this method |
| 409 | The session is full, or the host public key has already joined |
| 500 | The response cannot be serialized |

- Error and 202 bodies are always a JSON `ErrorMessage`. Its `code` is the HTTP status.
- `Content-Type` and `Accept` take `application/json`, `application/cbor` or `application/msgpack`. A missing or other value selects `Config.CodecType`. Send one type in `Accept`: a comma-separated list also selects `Config.CodecType`.
- The body limit is `Config.MaxMessageSize`, or 1 MiB if not set.

Package `pkg/transport/http` exports the paths as constants (`PathHealth`, `PathSessions`, `PathSession`, `PathJoinSession`, `PathRound1`, `PathRound2`, `PathCertEq`, `PathCertificate`). `SessionPath`, `JoinSessionPath`, `Round1Path`, `Round2Path`, `CertEqPath` and `CertificatePath` build a path for a session ID.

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
| | `host_pubkey` | string, 32 bytes | yes |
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
| `dkg_get_session` | `session_id`, `threshold`, `num_participants`, `current_participants`, `ciphersuite`, `status`, `host_pubkeys` | 1000, 1001 |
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

### `pkg/transport/http`

| Type | Fields | When |
|---|---|---|
| `HTTPError` | `StatusCode`, `Message` | The client receives a status of 400 or higher, or 202 |
| `RouteError` | `Path`, `Method`, `Err` | Reserved: no code in this repository returns it |

### `pkg/transport/mcp`

The package has no sentinels. `ToolError` (`Code`, `Message`) is the server-side form of a tool error. `MCPClient` methods return the code and message as text only: `RPC error <code>: <message>`.

### `pkg/transport/tls`

These values are separate from the ones in `pkg/transport`, also where the names match. When a gRPC, HTTP or QUIC endpoint cannot load its TLS files, the `TLSError` wraps one of them.

`ErrCertificateNotFound`, `ErrKeyNotFound`, `ErrCANotFound`, `ErrInvalidCertificate`, `ErrInvalidKey`, `ErrCertKeyMismatch`, `ErrInvalidCAPool`, `ErrEmptyCertificate`, `ErrEmptyKey`. `ErrInvalidKey` and `ErrCertKeyMismatch` are reserved.

### `pkg/transport/libp2p`

These belong to the [optional components](../../pkg/transport/libp2p/README.md#optional-components). The DKG coordinator and participant do not return them, with one exception: their constructors can return a wrapped `ErrInvalidPoolConfig` or `ErrInvalidQoSConfig` if `HostConfig` turns on the pool or QoS with invalid settings.

These are reserved: `ErrPeerConnectionLimitReached`, `ErrHealthCheckFailed`, `ErrNoBootstrapPeers`, `ErrInvalidRendezvous`, `ErrAdvertiseFailed`, `ErrMetricsNotStarted`, `ErrMetricsRegistrationFailed`, `ErrMetricsServerShutdown`, `ErrPubSubAckTimeout`, `ErrRelayConnectionFailed`, `ErrRelayReservationFailed`, `ErrRelayReservationExpired`, `ErrInvalidRelayAddress` and `ErrRelayHopLimitExceeded`.

| Component | Errors |
|---|---|
| Connection pool | `ErrPoolClosed`, `ErrConnectionLimitReached`, `ErrPeerConnectionLimitReached`, `ErrStreamLimitReached`, `ErrHealthCheckFailed`, `ErrInvalidPoolConfig`, `ErrPeerNotTracked`, type `PoolError` |
| Discovery | `ErrDHTNotStarted`, `ErrDHTAlreadyStarted`, `ErrDHTBootstrapFailed`, `ErrDHTClosed`, `ErrNoBootstrapPeers`, `ErrInvalidRendezvous`, `ErrAdvertiseFailed`, `ErrFindPeersFailed`, `ErrInvalidSessionID`, `ErrInvalidCiphersuite` |
| Metrics | `ErrMetricsAlreadyStarted`, `ErrMetricsNotStarted`, `ErrMetricsRegistrationFailed`, `ErrMetricsInvalidConfig`, `ErrMetricsServerShutdown`, type `MetricsError` |
| PubSub | `ErrPubSubNilHost`, `ErrPubSubTopicExists`, `ErrPubSubTopicNotFound`, `ErrPubSubInvalidSessionID`, `ErrPubSubClosed`, `ErrPubSubMessageTooLarge`, `ErrPubSubInvalidMessage`, `ErrPubSubInvalidPeer`, `ErrPubSubAckTimeout`, type `PubSubError` |
| Quality of service | `ErrBandwidthExceeded`, `ErrPeerBandwidthExceeded`, `ErrQueueFull`, `ErrBackpressureTimeout`, `ErrQoSManagerClosed`, `ErrInvalidQoSConfig` |
| Relay | `ErrRelayNotEnabled`, `ErrRelayNotStarted`, `ErrRelayAlreadyStarted`, `ErrRelayAlreadyStopped`, `ErrNoRelaysAvailable`, `ErrRelayConnectionFailed`, `ErrRelayReservationFailed`, `ErrRelayReservationExpired`, `ErrInvalidRelayAddress`, `ErrRelayHopLimitExceeded`, type `RelayError` |
