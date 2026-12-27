# Running a session over each protocol

> **Status: NORMATIVE** · Scope: operating `frostdkg coordinator` and `frostdkg participant` over each protocol · Last verified: 2026-12-27
> Conflicts with this document are defects. Fix them here first.

**No protocol can finish a distributed key generation (DKG).** Every participant
ends with this error, and no key share is written:

```
Error: DKG execution failed: transport: DKG is not implemented for this transport
```

What does work: the coordinator starts, participants connect, TLS is checked where
it is in use, and each participant joins and receives the session details. Use this
guide to test your network and certificates. **For a participant, the error above
means that the connection and the join worked.** Any other error is a real problem.

New to `frostdkg`? Do the [first run](../dkg/user.md#first-run-a-2-of-3-session)
first. For every flag and default, see the [CLI reference](../dkg/cli.md).

## Before you start

- Install `frostdkg` on each machine. See [Before you start](../dkg/user.md#before-you-start).
- Choose one protocol. The coordinator and all participants must use the same one.
- Open the coordinator's port in your firewall: TCP for `grpc`, `http` and
  `libp2p`, UDP for `quic`. `unix` needs none.
- Agree on the threshold and the number of participants. The CLI
  [limits `--id`](../dkg/cli.md#host-keys-and-the-participant-limit) to the
  value of `--threshold`.

## Choose a protocol

| Your situation | Use | Certificates |
|----------------|-----|--------------|
| You want the coordinator to confirm that everyone joined | `http` | Yes |
| Machines connect directly over TCP | `grpc` | Yes |
| There is an HTTP proxy in between | `http` | Yes |
| UDP is open and connections are unreliable | `quic` | Yes, always |
| Everything runs on one machine | `unix` | No, with `--insecure` |
| You do not want to manage certificate files | `libp2p` | No, with `--insecure` |

If you have no preference, use `http`. It counts everyone who has joined. The
others count only participants that are still connected, and each participant
leaves as soon as it fails. On those protocols the coordinator can therefore wait
until its timeout even though every join worked.

`libp2p` encrypts its connections even with `--insecure`. The command still prints
`WARNING: Running without TLS`. On `grpc` and `http`, `--insecure` without
certificate files means no encryption.

## Generate certificates

You need these for `grpc`, `http` and `quic`. Skip this step for `unix` and
`libp2p`.

On the coordinator's machine, list every name or address that participants will
use to reach it:

```bash
frostdkg certgen --name server --hosts server.example.com,localhost,127.0.0.1
```

On each participant's machine, use a different name for each one:

```bash
frostdkg certgen --name alice --hosts alice.example.com
```

Copy `certs/server.crt` from the coordinator to each participant's `certs`
directory. Never copy a `.key` file. These certificates are self-signed and for
testing only.

### Require client certificates

To accept only known participants, collect their `.crt` files on the coordinator's
machine and join them into one file:

```bash
cat alice.crt bob.crt carol.crt > ./certs/participants.crt
```

Then add `--tls-ca ./certs/participants.crt` to the coordinator command below.
This works for `grpc`, `http` and `quic`.

## Start the coordinator

Run one of these. Each waits 300 seconds for participants; use `--timeout` to
change that.

`grpc`, `http` or `quic`. Change only `--protocol`:

```bash
frostdkg coordinator --protocol http --listen 0.0.0.0:9000 \
  --threshold 2 --participants 3 \
  --tls-cert ./certs/server.crt --tls-key ./certs/server.key
```

`unix`. Always set `--listen` to a file path, in a directory that only you can
access:

```bash
frostdkg coordinator --protocol unix --listen ./frostdkg.sock \
  --threshold 2 --participants 3 --insecure
```

`libp2p`:

```bash
frostdkg coordinator --protocol libp2p --listen 0.0.0.0:9000 \
  --threshold 2 --participants 3 --insecure
```

The coordinator is ready when it prints `Waiting for 3 participants to connect...`.

For `libp2p`, give participants the `Listening on:` address, including the
`/p2p/<peer-id>` part. If its IP address cannot be reached from other machines,
such as `127.0.0.1`, replace only the IP address. The peer ID changes each time
the coordinator starts.

## Join as a participant

**Expect the "not implemented" error here.** The participant connects, joins and
receives the session details. It then stops with exit code 1 and writes no file.

Run the command once for each participant, with `--id` 0, 1 and 2 and a different
`--output`.

`grpc`, `http` or `quic`. Use the coordinator's protocol, and do not put
`https://` before the address:

```bash
frostdkg participant --protocol http --coordinator server.example.com:9000 \
  --id 0 --threshold 2 --output share0.json \
  --tls-cert ./certs/alice.crt --tls-key ./certs/alice.key \
  --tls-ca ./certs/server.crt
```

`unix`, with the coordinator's socket path:

```bash
frostdkg participant --protocol unix --coordinator ./frostdkg.sock \
  --id 0 --threshold 2 --output share0.json --insecure
```

`libp2p`, with the address from the coordinator:

```bash
frostdkg participant --protocol libp2p \
  --coordinator /ip4/192.0.2.10/tcp/9000/p2p/<peer-id> \
  --id 0 --threshold 2 --output share0.json --insecure
```

On `libp2p` the final error also names the session.

Over `http`, the coordinator prints `All 3 participants connected. DKG session in
progress...` after the third join. No DKG is running. Press Ctrl+C to stop it.

## Use a config file

**A config file does not replace the flags above.** The commands read one setting
from it: `participant.listen`, the address a `libp2p` participant listens on. Set
it if your firewall needs a fixed port:

```yaml
participant:
  listen: 0.0.0.0:9100
```

Save this as `config.yaml` and add `--config ./config.yaml` to the participant
command. The `--listen` flag does the same and takes priority.

See [Configuration](../dkg/cli.md#configuration) for file locations, and
[config init](../dkg/cli.md#config-init) for the sample file and its known errors.

## Troubleshooting

The [getting started guide](../dkg/user.md#troubleshooting) covers the common
errors, such as `TLS is required for network transports`, `connection refused` and
`certificate signed by unknown authority`. The tables below cover the rest. Look
for the quoted text inside the full message.

### The coordinator does not start

| Message contains | Cause and fix |
|------------------|---------------|
| `QUIC requires TLS certificate and key` | `--insecure` is not enough for `quic`. Pass `--tls-cert` and `--tls-key` |
| `certificate file not found: <path>` or `private key file not found: <path>` | Check the path. It is relative to the directory you run the command in |
| `invalid certificate: ` | The files cannot be read as a pair. Use the `.crt` and `.key` from the same `certgen` run |
| `CA certificate file not found: <path>` | Check the `--tls-ca` path |
| `address already in use` | Another program has the port. For `unix`, the socket file may be left over from a crash: check that no coordinator is running, then delete it |
| `participants (2) must be >= threshold (3)` | Raise `--participants` or lower `--threshold` |
| `unsupported protocol: <name>` | Use `grpc`, `http`, `quic`, `unix` or `libp2p` |

### The coordinator stops waiting

It prints `Error waiting for participants:` and one of these, then exits with code 1:

| Protocol | Message |
|----------|---------|
| `grpc`, `unix`, `quic` | `transport: session timeout` |
| `http` | `context deadline exceeded` |
| `libp2p` | `session error (session=<id>): context deadline exceeded` |

Look at the participants' output. If they all ended with "not implemented", they
all joined, and on every protocol except `http` this timeout is expected. With
`http`, someone did not join in time.

### A participant cannot connect

These follow `failed to connect to coordinator:`, or `failed to create participant:`
for some certificate file errors.

| Protocol | Message contains | Cause and fix |
|----------|------------------|---------------|
| `quic` | `QUIC requires TLS configuration` | Pass `--tls-cert`, `--tls-key` and `--tls-ca` |
| `http` | `https://https//` or `http://https//` | Remove the scheme from `--coordinator` |
| `http` | `health check failed with status 400` | The coordinator uses TLS and you do not. Pass the TLS files |
| `http` | `server gave HTTP response to HTTPS client` | You use TLS and the coordinator does not. Restart it with `--tls-cert` and `--tls-key` |
| `http`, `quic` | `certificate is valid for`, or `doesn't contain any IP SANs` | The name or address in `--coordinator` is not in the certificate. Run `certgen` again with it in `--hosts` |
| `grpc` | `context deadline exceeded` | It covers every connection failure, and comes only after `--timeout` (300 seconds by default). Check the address, firewall, protocol and TLS files. To see the TLS error itself, try both sides with `http` |
| `unix` | `context deadline exceeded` | Check that `--coordinator` is the same file as the coordinator's `--listen`. The default is a TCP address and does not work |
| `libp2p` | `invalid multiaddr` | Use the full address that the coordinator printed, not `host:port` |
| `libp2p` | `failed to extract peer info from` | The address has no `/p2p/<peer-id>` at the end |
| `libp2p` | `failed to connect to peer` | Check the IP address and port. If the coordinator was restarted, use its new peer ID |
| `libp2p` | `transport: connection timeout` | The session may be full. A participant that runs again counts as a new one. Restart the coordinator |

If the coordinator requires client certificates, an error with
`remote error: tls:` means it refused yours. Add your `.crt` to its `--tls-ca`
file and restart it. On `quic` the message is `(remote): tls: certificate required`
and follows `DKG execution failed:`. On `grpc` this also appears as
`context deadline exceeded`.

### A participant connects but cannot join

These follow `DKG execution failed:`.

| Protocol | Message contains | Cause and fix |
|----------|------------------|---------------|
| `grpc`, `unix` | `participant index 3 out of range [0, 3)` | `--id` starts at 0 and must be below the coordinator's `--participants` |
| `grpc`, `unix` | `transport: duplicate participant` | Another connected participant has this `--id`. Use a different one |
| `quic` | `transport: unexpected message` or `session complete` | The coordinator refused the `--id`, for one of the two reasons above |
| `grpc`, `unix`, `quic` | `serializer: unmarshal failed for codec` | Use the same `--codec` on both sides |
| `http` | `session full` | All places are taken, including by earlier runs. Restart the coordinator |

## Next steps

- [CLI reference](../dkg/cli.md): every command, flag and exit code
- [Security](../security.md): read this before you use the project for real keys
- [DKG transports](engineering.md): how each protocol works, for Go developers
