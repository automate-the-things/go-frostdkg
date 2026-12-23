# libp2p transport

Package `libp2p` connects a DKG coordinator and its participants over libp2p streams.

**It does not complete a DKG.** A participant joins in `Connect` and receives the session info. `RunDKG` checks its parameters, sends nothing, and returns an error that wraps `transport.ErrDKGNotImplemented`. The coordinator only relays messages between participants.

See [DKG transports](../../../docs/dkg-transports/engineering.md#libp2p) for behaviour, configuration and errors, and [Peer discovery](../../../docs/peer-discovery/engineering.md) for the DHT.

## Security

- Every connection uses libp2p Noise or TLS and is tied to the peer ID.
- `TLSCertFile`, `TLSKeyFile` and `TLSCAFile` are loaded into `DKGHost.TLSConfig()`, but connections do not use them. They do not give you mutual TLS.
- A nil `HostConfig.PrivateKey` creates a new Ed25519 identity, so the peer ID changes at each start. Set the key to keep it.
- DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted.

## Example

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

## Addresses

`ListenMultiaddr` turns a coordinator address into a multiaddress. An empty address becomes `/ip4/0.0.0.0/tcp/9000`. It accepts `host:port` or a host, where a missing or zero port becomes 9000, or a multiaddress, which it does not change. `ParticipantListenMultiaddr` keeps port 0, which means a random port.

`DefaultHostConfig()` listens on `/ip4/0.0.0.0/tcp/0`, a random port on all IPv4 interfaces.

## Optional components

All are off by default. The coordinator and participant do not send DKG messages through them. For setup and limits, see [Optional libp2p components](../../../docs/dkg-transports/engineering.md#optional-libp2p-components). For fields, defaults, errors and metric names, see the [API reference](../../../docs/dkg-transports/api.md#optional-libp2p-components).

| Component | Constructor | Purpose |
|---|---|---|
| Connection pool | `NewConnectionPool(*PoolConfig)` | Connection limits and peer tagging |
| QoS | `NewQoSManager(*QoSConfig)` | Bandwidth limits and a priority queue |
| PubSub | `NewPubSubManager(ctx, dkgHost, *PubSubConfig)` | GossipSub topics per session |
| Relay | `NewRelayManager(host, *RelayConfig)`, `NewRelayEnabledHost(ctx, hostCfg, relayCfg)` | Circuit relay |
| Metrics | `NewMetricsCollector(*MetricsConfig)` | Prometheus metrics, `frost_dkg_libp2p_*` |
| Discovery | `NewDiscoveryService(host, *DiscoveryConfig)` | See [Peer discovery](../../../docs/peer-discovery/engineering.md) |

Each configuration type has a `Default...Config()` function.

`HostConfig` can also turn on the pool (`EnableConnectionPool`, `ConnectionPool`), QoS (`EnableQoS`, `QoS`) and relay (`RelayConfig`) for a host. The pool limits and relay reservations then apply to that host. QoS does nothing until your code calls it. `NewHost` ignores `EnablePubSub` and `PubSubConfig`: call `NewPubSubManager` instead.

## Tests

```bash
make test-libp2p              # tests without a build tag
make test-libp2p-integration  # all tests in this package
make integration-test-libp2p  # multi-container suite, needs Docker
```
