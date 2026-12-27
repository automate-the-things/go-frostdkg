# Peer discovery: Go API reference

> **Status: NORMATIVE** · Scope: exported identifiers of `pkg/transport/libp2p/discovery.go` · Last verified: 2026-12-27
> Conflicts with this document are defects. Fix them here first.

You can use discovery only from Go. No `frostdkg` flag, environment variable or configuration key switches it on. The package is `github.com/jeremyhahn/go-frostdkg/pkg/transport/libp2p`.

**No network transport completes a DKG.** `RunDKG` returns `transport.ErrDKGNotImplemented` on every network transport, including libp2p. Finding a peer does not run a DKG.

For an example, the choice of mode, and security, see [Peer discovery](engineering.md).

## Create a host with discovery

```go
func DefaultDiscoveryHostConfig() *DiscoveryHostConfig
func NewHostWithDiscovery(ctx context.Context, cfg *DiscoveryHostConfig) (*DKGHostWithDiscovery, error)
func (c *DiscoveryHostConfig) ToDiscoveryConfig() (*DiscoveryConfig, error)

func (h *DKGHostWithDiscovery) Discovery() *DiscoveryService
func (h *DKGHostWithDiscovery) Close() error
```

| Function | Does | Errors |
|---|---|---|
| `NewHostWithDiscovery` | Creates a host. If `EnableDHT` is true, also creates and starts the service. A nil `cfg` means the defaults, so the DHT is off | Errors from `NewHost`, `ToDiscoveryConfig` and `Start`. The host is closed if discovery fails |
| `ToDiscoveryConfig` | Parses the bootstrap addresses and builds a `DiscoveryConfig` | `invalid bootstrap peer address <address>: ...` |
| `Discovery` | Returns the service, or nil if `EnableDHT` was false | |
| `Close` | Stops the service, then closes the host | The first error. This is `ErrDHTClosed` if you already stopped the service |

`DKGHostWithDiscovery` embeds `*DKGHost`.

### `DiscoveryHostConfig`

| Field | Type | Default | Meaning |
|---|---|---|---|
| `HostConfig` (embedded) | `*HostConfig` | `DefaultHostConfig()` | See [Host options](../dkg-transports/api.md#host-options) |
| `EnableDHT` | `bool` | `false` | Create and start the service. If false, `NewHostWithDiscovery` ignores the fields below |
| `DHTMode` | `DHTMode` | `DHTModeAuto` | Becomes `Mode` |
| `BootstrapPeers` | `[]string` | none | Multiaddresses that end in `/p2p/<peer-id>` |
| `AdvertiseTTL` | `time.Duration` | 10 min | As in `DiscoveryConfig` |
| `RefreshInterval` | `time.Duration` | 30 s | As in `DiscoveryConfig` |
| `EnableAutoRefresh` | `bool` | `true` | As in `DiscoveryConfig` |

This type has no `FindPeersTimeout` or `MaxPeers`. They are always 30 s and 100. To change them, use `NewDiscoveryService`.

## Create a service on your own host

```go
func DefaultDiscoveryConfig() *DiscoveryConfig
func NewDiscoveryService(h host.Host, cfg *DiscoveryConfig) (*DiscoveryService, error)
```

`NewDiscoveryService` does not start the service. A nil `cfg` means the defaults. A nil host gives the error `discovery: host is nil`. The service keeps the pointer to `cfg`, so do not change it afterwards.

### `DiscoveryConfig`

| Field | Type | Default | Meaning |
|---|---|---|---|
| `Mode` | `DHTMode` | `DHTModeAuto` | See [Modes](engineering.md#modes) |
| `BootstrapPeers` | `[]peer.AddrInfo` | none | Peers to connect to in `Start` |
| `AdvertiseTTL` | `time.Duration` | 10 min | Sets how often an advertisement is published again: after 7/8 of this value. It does not set how long other peers keep the record. 0, or more than 3 h, counts as 3 h |
| `RefreshInterval` | `time.Duration` | 30 s | Time between routing table refreshes. Used only if `EnableAutoRefresh` is true, and must then be positive |
| `FindPeersTimeout` | `time.Duration` | 30 s | Limit for one lookup. 0 ends every lookup at once |
| `EnableAutoRefresh` | `bool` | `true` | Refresh the routing table in the background. Does not repeat lookups |
| `MaxPeers` | `int` | 100 | Most peers one lookup returns. 0 does not mean unlimited: the lookup ends at the first other peer. A value above 100 has no effect: a lookup returns at most 100 |

Values are not validated. Start from `DefaultDiscoveryConfig()` and change the fields you need.

### Constants

| Constant | Value |
|---|---|
| `DHTModeAuto`, `DHTModeServer`, `DHTModeClient` | 0, 1, 2. Any other value acts as `DHTModeAuto` |
| `DefaultAdvertiseTTL` | 10 min |
| `DefaultRefreshInterval` | 30 s |
| `DefaultFindPeersTimeout` | 30 s |
| `RendezvousPrefix` | `/frost-dkg/v1/` |
| `SessionRendezvousPrefix` | `/frost-dkg/v1/session/` |
| `CoordinatorRendezvousPrefix` | `/frost-dkg/v1/coordinator/` |
| `CiphersuiteRendezvousPrefix` | `/frost-dkg/v1/ciphersuite/` |

A full DHT name is a prefix followed by the session ID or ciphersuite.

## `DiscoveryService`

### Start and stop

```go
func (ds *DiscoveryService) Start(ctx context.Context) error
func (ds *DiscoveryService) Stop(ctx context.Context) error
```

| Method | Does | Errors |
|---|---|---|
| `Start` | Creates the DHT and connects to the bootstrap peers. `ctx` must live as long as the service. You can call it again after it fails with `ErrDHTBootstrapFailed` | `ErrDHTAlreadyStarted`, `ErrDHTClosed`, `ErrDHTBootstrapFailed` |
| `Stop` | Ends all advertisements and closes the DHT. Does not close the host. The service cannot be started again | `ErrDHTNotStarted`, `ErrDHTClosed` on a second call, the error of `ctx`, `discovery: shutdown timeout` after 10 s, or an error from closing the DHT |

Wait for `Start` to return before you call other methods.

### Advertise

```go
func (ds *DiscoveryService) AdvertiseSession(ctx context.Context, sessionID string) error
func (ds *DiscoveryService) AdvertiseCoordinator(ctx context.Context, sessionID string) error
func (ds *DiscoveryService) AdvertiseCiphersuite(ctx context.Context, ciphersuite string) error

func (ds *DiscoveryService) StopAdvertising(rendezvous string) error
func (ds *DiscoveryService) StopAdvertisingSession(sessionID string) error
func (ds *DiscoveryService) StopAdvertisingCoordinator(sessionID string) error
```

| Method | Does | Errors |
|---|---|---|
| `AdvertiseSession`, `AdvertiseCoordinator` | Publish the name in the background until `ctx` ends or you stop it. A second call for the same name replaces the first | `ErrDHTNotStarted`, `ErrDHTClosed`, `ErrInvalidSessionID` if the ID is empty |
| `AdvertiseCiphersuite` | The same, for a ciphersuite. Does not check that the ciphersuite is known | `ErrDHTNotStarted`, `ErrDHTClosed`, `ErrInvalidCiphersuite` if the name is empty |
| `StopAdvertising` | Stops one advertisement, given its full DHT name. An unknown name is not an error | `ErrDHTNotStarted` |
| `StopAdvertisingSession`, `StopAdvertisingCoordinator` | The same, given the session ID | `ErrInvalidSessionID`, `ErrDHTNotStarted` |

To stop a ciphersuite advertisement, call `StopAdvertising(CiphersuiteRendezvousPrefix + ciphersuite)`.

### Find and connect

```go
func (ds *DiscoveryService) FindSessionPeers(ctx context.Context, sessionID string) ([]peer.AddrInfo, error)
func (ds *DiscoveryService) FindCoordinator(ctx context.Context, sessionID string) ([]peer.AddrInfo, error)
func (ds *DiscoveryService) FindCiphersuitePeers(ctx context.Context, ciphersuite string) ([]peer.AddrInfo, error)

func (ds *DiscoveryService) GetCachedPeers(rendezvous string) []peer.AddrInfo
func (ds *DiscoveryService) ClearCache()
func (ds *DiscoveryService) ConnectToPeer(ctx context.Context, peerInfo peer.AddrInfo) error
```

| Method | Does | Errors |
|---|---|---|
| `FindSessionPeers`, `FindCoordinator` | Look up a name. Leave out this host and peers without addresses. If `FindPeersTimeout` passes, return the peers found so far and a nil error | `ErrDHTNotStarted`, `ErrDHTClosed`, `ErrInvalidSessionID`, `ErrFindPeersFailed` |
| `FindCiphersuitePeers` | The same, for a ciphersuite | As above, with `ErrInvalidCiphersuite` in place of `ErrInvalidSessionID` |
| `GetCachedPeers` | Returns the last lookup result for a full DHT name. An empty result replaces an earlier one | |
| `ClearCache` | Forgets all lookup results | |
| `ConnectToPeer` | Connects the host to a peer | `ErrDHTNotStarted`, `ErrDHTClosed`, or the libp2p connection error |

### State

| Method | Returns |
|---|---|
| `IsStarted() bool` | True after a successful `Start`. Stays true after `Stop` |
| `IsClosed() bool` | True once `Stop` has been called on a started service |
| `ActiveAdvertisements() int` | Advertisements not yet stopped. One whose `ctx` ended still counts |
| `Host() host.Host` | The host you passed in |
| `DHT() *dht.IpfsDHT` | The DHT. Nil before `Start` |
| `RoutingDiscovery() *drouting.RoutingDiscovery` | The libp2p routing discovery object. Nil before `Start` |

## Errors

Test for these with `errors.Is`:

| Error | Text | When |
|---|---|---|
| `ErrDHTNotStarted` | `discovery: DHT not started` | A call that needs the DHT, before `Start` |
| `ErrDHTAlreadyStarted` | `discovery: DHT already started` | `Start` on a running service |
| `ErrDHTClosed` | `discovery: DHT closed` | `Start`, `Stop`, or an advertise, find or connect call, after `Stop` |
| `ErrDHTBootstrapFailed` | `discovery: DHT bootstrap failed` | The DHT could not start, or no bootstrap peer was reachable |
| `ErrFindPeersFailed` | `discovery: find peers failed` | A lookup could not start |
| `ErrInvalidSessionID` | `discovery: invalid session ID` | The session ID is empty |
| `ErrInvalidCiphersuite` | `discovery: invalid ciphersuite` | The ciphersuite is empty |

`ErrDHTBootstrapFailed` and `ErrFindPeersFailed` carry their cause as text only. `errors.Is` does not match the cause.

`ErrNoBootstrapPeers`, `ErrAdvertiseFailed` and `ErrInvalidRendezvous` are exported, but no exported function returns them.
