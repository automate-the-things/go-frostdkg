# Peer discovery

> **Status: NORMATIVE** · Scope: `pkg/transport/libp2p/discovery.go` · Last verified: 2026-12-23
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

This joins the DHT, advertises a session and looks for its other peers:

```go
func findPeers(ctx context.Context, bootstrap, sessionID string) ([]peer.AddrInfo, error) {
	cfg := libp2p.DefaultDiscoveryHostConfig()
	cfg.EnableDHT = true
	cfg.BootstrapPeers = []string{bootstrap} // multiaddress ending in /p2p/<peer-id>

	h, err := libp2p.NewHostWithDiscovery(ctx, cfg)
	if err != nil {
		return nil, err
	}
	defer func() { _ = h.Close() }() // also stops the advertisement

	d := h.Discovery()
	if err := d.AdvertiseSession(ctx, sessionID); err != nil {
		return nil, err
	}
	return d.FindSessionPeers(ctx, sessionID)
}
```

The package clause and imports are left out. `context` is from the standard library. `libp2p` is `github.com/jeremyhahn/go-frostdkg/pkg/transport/libp2p`. `peer` is `github.com/libp2p/go-libp2p/core/peer`.

To use a host you already have, call `NewDiscoveryService(dkgHost.Host(), cfg)` and then `Start(ctx)`.

## Configuration

`DiscoveryConfig`, with defaults from `DefaultDiscoveryConfig()`:

| Field | Default | Meaning |
|---|---|---|
| `Mode` | `DHTModeAuto` | See below |
| `BootstrapPeers` | none | Peers to connect to at start (`[]peer.AddrInfo`) |
| `AdvertiseTTL` | 10 min | Lifetime of an advertisement |
| `RefreshInterval` | 30 s | How often the routing table is refreshed |
| `FindPeersTimeout` | 30 s | Limit for one lookup |
| `EnableAutoRefresh` | `true` | Refresh the DHT routing table. Does not repeat lookups |
| `MaxPeers` | 100 | Peers returned per lookup |

`DiscoveryHostConfig` embeds `*HostConfig` and adds `EnableDHT`, `DHTMode`, `BootstrapPeers` (`[]string`), `AdvertiseTTL`, `RefreshInterval` and `EnableAutoRefresh`. `EnableDHT` is `false` by default, and `Discovery()` then returns nil.

| Mode | Behaviour |
|---|---|
| `DHTModeAuto` | Maps to `dht.ModeAutoServer` in the Kademlia library |
| `DHTModeServer` | Answers queries and stores records |
| `DHTModeClient` | Only sends queries |

Use server mode for stable hosts that others can reach. Use client mode for hosts behind NAT or hosts that only look up names.

## Methods

| Method | Behaviour |
|---|---|
| `Start(ctx)`, `Stop(ctx)` | `Stop` waits up to 10 seconds. A stopped service cannot be restarted |
| `AdvertiseSession`, `AdvertiseCoordinator`, `AdvertiseCiphersuite` `(ctx, id) error` | Advertise in the background until `ctx` ends or the advertisement is stopped |
| `StopAdvertising(rendezvous)`, `StopAdvertisingSession(id)`, `StopAdvertisingCoordinator(id)` | Stop one advertisement |
| `FindSessionPeers`, `FindCoordinator`, `FindCiphersuitePeers` `(ctx, id) ([]peer.AddrInfo, error)` | Look up a name. Leaves out this host and peers without addresses |
| `GetCachedPeers(rendezvous)`, `ClearCache()` | Read or clear the last result for each full DHT name |
| `ConnectToPeer(ctx, peerInfo)` | Connect the host to a peer |
| `IsStarted()`, `IsClosed()`, `ActiveAdvertisements()` | State |
| `DHT()`, `Host()`, `RoutingDiscovery()` | The underlying libp2p objects |

## Behaviour to plan for

- **A nil error from an advertise call does not mean the record was published.** Publishing runs in the background and its failure is not reported.
- `Start` fails if you give bootstrap peers and none can be reached. With no bootstrap peers it succeeds, and the DHT is empty until a peer connects.
- An empty lookup result is not an error. Records take time to spread, so retry. `GetCachedPeers` gives the last result without a new lookup.
- Give more than one bootstrap peer. `Start` succeeds if at least one can be reached.
- Use a unique session ID for each session. Peers that share an ID also share a name in the DHT.
- Pass a context with a timeout to `ConnectToPeer`, which sets no limit of its own. Lookups stop after `FindPeersTimeout`. The context of an advertise call must live as long as the advertisement.
- `AdvertiseCoordinator` advertises the host of the discovery service. `P2PCoordinator` does not expose its own host, so a lookup does not return the address that `P2PParticipant.Connect` needs. Pass that address yourself.

## Errors

| Error | When |
|---|---|
| `ErrDHTNotStarted` | A call that needs the DHT before `Start` |
| `ErrDHTAlreadyStarted` | A second `Start` |
| `ErrDHTClosed` | `Start`, `Stop`, or an advertise, find or connect call after `Stop` |
| `ErrDHTBootstrapFailed` | The DHT could not start, or no bootstrap peer was reachable |
| `ErrInvalidSessionID`, `ErrInvalidCiphersuite` | An empty name |
| `ErrFindPeersFailed` | A lookup could not start |

`ErrNoBootstrapPeers`, `ErrAdvertiseFailed` and `ErrInvalidRendezvous` are defined but never returned.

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
