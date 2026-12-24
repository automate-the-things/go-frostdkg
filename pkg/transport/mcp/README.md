# MCP transport

Package `mcp` exposes DKG sessions as JSON-RPC 2.0 tools, over stdio or plain HTTP.

**It does not complete a DKG, and its results are placeholders.** `MCPClient.RunDKG` calls `dkg_join_session`, then returns an error that wraps `transport.ErrDKGNotImplemented`. The server stores submitted messages without verifying them. A session can still reach the status `completed`, but never use its certificate or result as keys.

**There is no TLS and no authentication. Do not expose the HTTP server to a network.** DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted.

Standard MCP clients cannot use this server.

- [MCP](../../../docs/dkg-transports/engineering.md#mcp): behaviour, limits and an example
- [Methods and tools](../../../docs/dkg-transports/api.md#mcp-methods-and-tools): inputs, results and error codes

## Tests

```bash
go test -race ./pkg/transport/mcp
```
