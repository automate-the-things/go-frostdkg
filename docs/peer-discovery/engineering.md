# Peer discovery

> **Status: NORMATIVE** · Scope: `pkg/transport/libp2p/discovery.go` · Last verified: 2026-12-27
> Conflicts with this document are defects. Fix them here first.

`DiscoveryService` lets libp2p peers find each other through a Kademlia DHT. A peer advertises a name, and other peers look that name up.

**Nothing uses it by default.** The libp2p coordinator, the libp2p participant and the CLI do not call it. They need the coordinator's full address, as described in [DKG transports](../dkg-transports/engineering.md#libp2p). To use discovery, create the service in your own program. Finding peers does not run a DKG: `RunDKG` over libp2p still returns `transport.ErrDKGNotImplemented`.

There is no mDNS or other local-network discovery.

## Names

| Purpose | Name in the DHT |
|---|---|
| Peers of a session | `/frost-dkg/v1/session/<sessionID>` |
| Coordinator of a session | `/frost-dkg/v1/coordinator/<sessionID>` |
| Peers that support a ciphersuite | `/frost-dkg/v1/ciphersuite/<ciphersuite>` |

## Example

This joins the DHT, waits for a DHT peer, advertises a session and looks for its other peers:

```go
func findPeers(ctx context.Context, bootstrap, sessionID string) ([]peer.AddrInfo, error) {
	cfg := libp2p.DefaultDiscoveryHostConfig()
	cfg.EnableDHT = true
	cfg.BootstrapPeers = []string{bootstrap} // multiaddress ending in /p2p/<peer-id>

	h, err := libp2p.NewHostWithDiscovery(ctx, cfg)
	if err != nil {
		return nil, err
	}
	defer func() { _ = h.Close() }() // also stops advertising

	d := h.Discovery()
	for d.DHT().RoutingTable().Size() == 0 { // wait for the first DHT peer
		select {
		case <-ctx.Done():
			return nil, ctx.Err()
		case <-time.After(100 * time.Millisecond):
		}
	}
	if err := d.AdvertiseSession(ctx, sessionID); err != nil {
		return nil, err
	}
	return d.FindSessionPeers(ctx, sessionID)
}
```

The package clause and imports are left out. `context` and `time` are from the standard library. `libp2p` is `github.com/jeremyhahn/go-frostdkg/pkg/transport/libp2p`. `peer` is `github.com/libp2p/go-libp2p/core/peer`.

The function closes its host when it returns, and other peers can then no longer reach it. In a long-running program, keep the host open. An empty list means that no other peer was found, so look again later.

To use a host you already have, call `NewDiscoveryService(dkgHost.Host(), cfg)` and then `Start(ctx)`.

Configuration fields, defaults, methods and errors are in the [API reference](api.md).

## Modes

| Mode | Behaviour |
|---|---|
| `DHTModeAuto` | Maps to `dht.ModeAutoServer` in the Kademlia library |
| `DHTModeServer` | Answers queries and stores records |
| `DHTModeClient` | Only sends queries |

Use server mode for stable hosts that others can reach. Use client mode for hosts behind NAT or hosts that only look up names.

## Behaviour to plan for

- **Wait for a peer in the routing table before you advertise or look up a name.** The table is still empty just after `Start` or `NewHostWithDiscovery` returns. A lookup then finds nothing. An advertisement fails and is tried again only after 2 minutes.
- At least one bootstrap peer must answer DHT queries. If all of them use client mode, the routing table stays empty.
- **A nil error from an advertise call does not mean the record was published.** Publishing runs in the background and its failure is not reported.
- **Stopping an advertisement does not withdraw it.** It only stops publishing the record again. Lookups can return this host until the DHT peers that store the record drop it. `AdvertiseTTL` does not shorten that time.
- The context you pass to `Start` or `NewHostWithDiscovery` must live as long as the service. The DHT keeps using it, so do not pass one with a short timeout.
- `Start` fails if you give bootstrap peers and none can be reached. With no bootstrap peers it succeeds, and the DHT is empty until a peer connects.
- An empty lookup result is not an error. Records take time to spread, so retry. `GetCachedPeers` gives the last result without a new lookup.
- Give more than one bootstrap peer. `Start` succeeds if at least one can be reached.
- Use a unique session ID for each session. Peers that share an ID also share a name in the DHT.
- Pass a context with a timeout to `ConnectToPeer`, which sets no limit of its own. Lookups stop after `FindPeersTimeout`. The context of an advertise call must live as long as the advertisement.
- `AdvertiseCoordinator` advertises the host of the discovery service. `P2PCoordinator` does not expose its own host, so a lookup does not return the address that `P2PParticipant.Connect` needs. Pass that address yourself.

## Security

- A lookup result is a claim. Anyone on the DHT can advertise any name. Check the peer ID against one you received through a trusted channel.
- Do not treat a session ID as a secret. Anyone who knows it can look up the session's peers.
- Choose bootstrap peers you trust.
- The DHT library has a known vulnerability. See [Known vulnerabilities](../security.md#known-vulnerabilities).
- DKG messages must travel over confidential, authenticated channels, and the coordinator must be trusted.

## Persistence, observability and tests

The service writes nothing to disk and emits no logs or metrics. `ActiveAdvertisements()` and `GetCachedPeers` show its state.

The tests are in `pkg/transport/libp2p/discovery_test.go` and need the `integration` build tag. Run them with `make test-libp2p-integration`.

## References

- [libp2p Kademlia DHT specification](https://github.com/libp2p/specs/tree/master/kad-dht)
- [libp2p routing discovery](https://github.com/libp2p/go-libp2p/tree/master/p2p/discovery/routing)
- [Kademlia paper](https://pdos.csail.mit.edu/~petar/papers/maymounkov-kademlia-lncs.pdf)
