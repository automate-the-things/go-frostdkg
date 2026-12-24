# libp2p transport

Package `libp2p` connects a DKG coordinator and its participants over libp2p streams.

**It does not complete a DKG.** A participant joins in `Connect` and receives the session info. `RunDKG` checks its parameters, sends nothing, and returns an error that wraps `transport.ErrDKGNotImplemented`. The coordinator only relays messages between participants.

DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted. Every connection uses libp2p Noise or TLS and is tied to the peer ID. The TLS file fields do not give you mutual TLS.

- [libp2p](../../../docs/dkg-transports/engineering.md#libp2p): behaviour, addresses, identity and an example
- [Optional components](../../../docs/dkg-transports/engineering.md#optional-libp2p-components): connection pool, QoS, GossipSub, relay and metrics
- [API reference](../../../docs/dkg-transports/api.md#optional-libp2p-components): fields, defaults, errors and metric names
- [Peer discovery](../../../docs/peer-discovery/engineering.md): the DHT

## Tests

```bash
make test-libp2p              # tests without a build tag
make test-libp2p-integration  # all tests in this package
make integration-test-libp2p  # multi-container suite, needs Docker
```
