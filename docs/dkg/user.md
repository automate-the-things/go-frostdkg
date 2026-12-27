# Getting started with frostdkg

> **Status: NORMATIVE** · Scope: using the `frostdkg` command · Last verified: 2026-12-27
> Conflicts with this document are defects. Fix them here first.

Distributed key generation (DKG) lets a group create a shared signing key
without any one member holding all of it.

**`frostdkg` cannot finish a DKG.** You can start a coordinator and have
participants join it. Each participant then stops with this error, and no key
share is written:

```
Error: DKG execution failed: transport: DKG is not implemented for this transport
```

This guide takes you to that point. Use it to check your build, certificates and
network.

## Before you start

You need Git, Make, the Go version in [go.mod](../../go.mod) or later, and four terminals, all in the same
directory.

```bash
git clone https://github.com/jeremyhahn/go-frostdkg.git
cd go-frostdkg
make install
frostdkg version
```

If the command is not found, add the `bin` directory under `go env GOPATH` to
your `PATH`.

## First run: a 2-of-3 session

Three participants join, and any two would be enough to sign.

### 1. Create a test certificate

```bash
frostdkg certgen
```

This writes `certs/localhost.crt` and `certs/localhost.key`. It replaces files
with those names. The certificate is self-signed and for testing only.

### 2. Start the coordinator

In the first terminal:

```bash
frostdkg coordinator --protocol http \
  --threshold 2 --participants 3 \
  --tls-cert ./certs/localhost.crt --tls-key ./certs/localhost.key
```

It prints a session ID and waits:

```
Coordinator started successfully
Session ID: <session-id>
Listening on: 127.0.0.1:9000
Waiting for 3 participants to connect...
```

The other steps must happen within 300 seconds. Use `--timeout` to change that.

### 3. Join as each participant

In the second terminal:

```bash
frostdkg participant --protocol http --coordinator localhost:9000 \
  --id 0 --threshold 2 --output share0.json \
  --tls-cert ./certs/localhost.crt --tls-key ./certs/localhost.key \
  --tls-ca ./certs/localhost.crt
```

Run the same command in the other two terminals. Use `--id 1 --output share1.json`
and `--id 2 --output share2.json`.

### 4. See where it stops

Each participant joins, then exits with code 1 and the error shown at the top of
this page. No `share0.json`, `share1.json` or `share2.json` is created.

The coordinator reports each arrival. After the third it prints:

```
All 3 participants connected. DKG session in progress...
```

This only means that all three joined. No DKG is running. Press Ctrl+C to stop
the coordinator.

## Common tasks

### Accept participants from other machines

The coordinator accepts only local connections by default. Create a certificate
for its host name, then listen on all interfaces:

```bash
frostdkg certgen --name server --hosts server.example.com
frostdkg coordinator --protocol http --listen 0.0.0.0:9000 \
  --threshold 2 --participants 3 \
  --tls-cert ./certs/server.crt --tls-key ./certs/server.key
```

Copy `server.crt` to each participant, but never `server.key`. On the
participant's machine, run `frostdkg certgen` to create its own certificate, then:

```bash
frostdkg participant --protocol http --coordinator server.example.com:9000 \
  --id 0 --threshold 2 --output share0.json \
  --tls-cert ./certs/localhost.crt --tls-key ./certs/localhost.key \
  --tls-ca ./server.crt
```

### Use another protocol

`--protocol` accepts `grpc` (the default), `http`, `quic`, `unix` and `libp2p`.
All of them stop at the same point. Address formats and TLS rules differ; see
[Protocols](cli.md#protocols).

With any protocol except `http`, the coordinator may keep waiting after every
participant has joined, because it counts only those still connected.

### Check a key share file

```bash
frostdkg verify --share share.json
```

This checks the format of an existing file. `frostdkg` cannot create one itself.
See [verify](cli.md#verify) for the format. Never share the `secret_share` value.

## Troubleshooting

| Message | What to do |
|---------|------------|
| `DKG is not implemented for this transport` | Expected. There is no setting that avoids it |
| `TLS is required for network transports` | Pass `--tls-cert` and `--tls-key`. Every protocol needs this, unless you use `--insecure` for a test. `quic` needs the files even then |
| `certificate signed by unknown authority` | Pass the coordinator's certificate with `--tls-ca` |
| `connection refused` | Check that the coordinator is running and the address is right |
| `context deadline exceeded` | The timeout passed. Check the address, protocol and TLS files. With `grpc` and `unix`, a refused connection or a TLS problem also shows up this way |
| `timeout: no recent network activity` | Over `quic`, nothing answered. Check that the coordinator is running and the address is right |
| `session full` | Over `http`, the session has all its participants. Restart the coordinator to run again |
| `participant ID ... exceeds number of host public keys` | `--id` cannot be higher than `--threshold` |
| `--hostpubkeys parsing not yet implemented` | Leave out `--hostpubkeys` |
| `transport: invalid host key` | Use `FROST-ED25519-SHA512-v1` or `FROST-RISTRETTO255-SHA512-v1` |

A setting in your config file or environment seems to have no effect? The
commands read their flags only, with one exception: `participant.listen`, for
`libp2p` participants. See [Configuration](cli.md#configuration).

## Next steps

- [CLI reference](cli.md): every command and flag
- [Security](../security.md): security policy
- [Architecture](../architecture.md): how the project fits together
