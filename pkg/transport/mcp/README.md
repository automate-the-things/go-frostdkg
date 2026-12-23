# MCP transport

Package `mcp` exposes DKG sessions as JSON-RPC 2.0 tools, over stdio or plain HTTP.

**It does not complete a DKG, and its results are placeholders.**

- `MCPClient.RunDKG` calls `dkg_join_session`, then returns an error that wraps `transport.ErrDKGNotImplemented`.
- The server stores submitted messages without verifying them.
- A session can still reach the status `completed`. Its certificate is then the hex of the text `mock_certificate`, and `dkg_get_result` returns zero bytes. Never use these values as keys.

See [DKG transports](../../../docs/dkg-transports/engineering.md) for how it compares with the other transports.

## Security

There is no TLS and no authentication. Do not expose the HTTP server to a network. DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted.

## Protocol

The JSON-RPC method is the tool name. The server does not implement the MCP methods `initialize`, `tools/list` or `tools/call`, so standard MCP clients cannot use it.

| Transport | Constant | Format |
|---|---|---|
| stdio | `TransportStdio` | One JSON object per line. `SetStdio` replaces the streams. The client requires it |
| HTTP | `TransportHTTP` | `POST /jsonrpc` for calls, up to 1 MiB. `GET /tools` lists the tools |

## Tools

Byte values are hex strings.

| Tool | Parameters | Behaviour |
|---|---|---|
| `dkg_create_session` | `session_id`, `threshold`, `num_participants`, `ciphersuite`, optional `timeout_seconds` | Creates a session. The timeout (default 300) is stored but not enforced |
| `dkg_join_session` | `session_id`, `host_pubkey` | Assigns the next index. The key must be 32 bytes |
| `dkg_get_session` | `session_id` | Returns session information and status |
| `dkg_submit_round1` | `session_id`, `participant_idx`, `commitment`, `pop`, `pubnonce` | Stores the message. Only the last submitter gets the collected round 1 data |
| `dkg_submit_round2` | `session_id`, `participant_idx`, `encrypted_shares` | Stores the message. No tool returns it |
| `dkg_submit_certeq` | `session_id`, `participant_idx`, `signature` | Stores the signature. The last submitter gets the placeholder certificate |
| `dkg_get_result` | `session_id` | Returns the placeholder result |
| `dkg_list_sessions` | optional `include_completed` | Lists sessions |

Status moves through `created`, `waiting_participants`, `round1`, `round2`, `certeq` and `completed`.

## Start a server

`Start` creates one session, with the ID and configuration given to `NewMCPServer`. Clients can create more.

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

`Start` does not report a failure to listen on the address. Send a request to check that the server is up.

`MCPClient` uses the address given to `Connect` as both the session ID and the HTTP base URL. Over HTTP, its join fails unless the session is named after that URL.

## Error codes

| Code | Meaning |
|---|---|
| 1000 | Invalid parameters |
| 1001 | Session not found |
| 1002 | Session already exists |
| 1003 | Session full |
| 1004 | Wrong state for this call |

The standard JSON-RPC codes `-32700`, `-32600` and `-32601` also apply.

## Tests

```bash
go test -race ./pkg/transport/mcp
```
