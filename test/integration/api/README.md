# Transport integration tests

This package runs the same setup, connect and join steps against several transports. All files need the `integration` build tag.

No network transport completes a DKG. For gRPC, HTTP, QUIC and Unix sockets, the tests start a coordinator, connect the participants, and then require `RunDKG` to fail with `transport.ErrDKGNotImplemented` and return no results. Only the in-memory transport returns results. It is a test double with deterministic output, so its results say nothing about the security or correctness of a real DKG.

## Tests

| Test | Where | Covers |
|------|-------|--------|
| `TestProtocolParity_2of3_Threshold`, `TestProtocolParity_3of5_Threshold` | `protocol_parity_test.go` | Memory, gRPC, HTTP, QUIC, Unix |
| `TestProtocolParity_ErrorCases` | `protocol_parity_test.go` | Threshold 0, threshold above n, and a timeout while waiting for participants |
| `TestMemoryTransport_*` | `memory_test.go` | In-memory transport |
| `TestGRPC_*` | `grpc/` | gRPC |
| `TestHTTP_*` | `http/` | HTTP |
| `TestQUIC_*` | `quic/` | QUIC |
| `TestUnix_*` | `unix/` | gRPC over a Unix socket |

The tests use `FROST-ED25519-SHA512-v1`. The libp2p tests are in [`../libp2p`](../libp2p). MCP has no tests here.

## Run

```bash
# All integration tests, in Docker
make integration-test

# This package
go test -tags=integration -v ./test/integration/api -run TestProtocolParity
go test -tags=integration -v ./test/integration/api -run TestMemory

# One transport
go test -tags=integration -v ./test/integration/api/grpc
```

## Framework

**Actions** (`commands.go`) implement `TestAction`:

```go
type TestAction interface {
	Execute(ctx context.Context) error
	Name() string
}
```

| Action | Does |
|--------|------|
| `CreateSessionAction` | Starts the coordinator |
| `JoinSessionAction` | Connects a participant |
| `WaitForParticipantsAction` | Waits until the participants have joined |
| `RunDKGAction` | Calls `RunDKG` for one participant |
| `VerifyResultAction` | Checks the session ID, the size and count of the keys and shares, and that recovery data is present |
| `CompareResultsAction` | Checks that participants agree on the shared fields |
| `DisconnectParticipantAction` | Disconnects a participant |
| `StopCoordinatorAction` | Stops the coordinator |

`VerifyResultAction` expects 32-byte secret shares and public keys, so it fits only 32-byte ciphersuites. Both result actions are useful only with the in-memory transport.

**Runners** (`runner.go`): `TestRunner` runs actions in order (`Run`) or together (`RunParallel`). `ConcurrentDKGRunner` calls `RunDKG` for all participants at once. `ErrorCollector` gathers errors.

**Helpers** (`helpers.go`, `helpers_transports.go`): session IDs, host keys, DKG parameters, TLS certificates, and a `Create...Coordinator` and `Create...Participants` pair for each transport. `CleanupManager` releases resources in reverse order.

## Example

This is the pattern for a network transport. Put it in a test file in its own folder, with the `integration` build tag. Import `context`, `testing`, `time`, `github.com/stretchr/testify/require`, and this module's `pkg/transport` and `test/integration/api`:

```go
func TestMyTransport(t *testing.T) {
	const suite = "FROST-ED25519-SHA512-v1"
	ctx := context.Background()
	cleanup := api.NewCleanupManager()
	defer cleanup.Cleanup()

	certs, err := api.GenerateTestCertificates()
	require.NoError(t, err)
	cleanup.AddCertificates(certs)

	coord, address, err := api.CreateGRPCCoordinator(api.GenerateSessionID(), 2, 3, suite, certs)
	require.NoError(t, err)
	cleanup.AddCoordinator(coord)
	require.NoError(t, coord.Start(ctx))

	participants, err := api.CreateGRPCParticipants(3, certs, suite)
	require.NoError(t, err)

	seckeys, pubkeys, err := api.GenerateHostKeys(3)
	require.NoError(t, err)

	params := make([]*transport.DKGParams, 3)
	for i, p := range participants {
		cleanup.AddParticipant(p)
		require.NoError(t, p.Connect(ctx, address))
		params[i], err = api.GenerateDKGParams(i, 2, seckeys, pubkeys)
		require.NoError(t, err)
	}

	results, err := api.NewConcurrentDKGRunner(2*time.Minute).RunParticipants(ctx, participants, params)
	api.RequireDKGNotImplemented(t, results, err)
}
```

## Add a transport

1. Add its helpers to `helpers_transports.go`.
2. Add its factory to the tables in `protocol_parity_test.go`. Set `runsCeremony` to `false` unless `RunDKG` returns results.
3. Add a test file in its own folder.
