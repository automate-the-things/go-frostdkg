# frostdkg CLI reference

> **Status: NORMATIVE** · Scope: the `frostdkg` command in `cmd/frostdkg` · Last verified: 2026-12-27
> Conflicts with this document are defects. Fix them here first.

**The CLI cannot complete a distributed key generation (DKG).** A participant
connects, joins the session, then fails with
`transport: DKG is not implemented for this transport`. No key share file is
written, on any protocol. For a walkthrough up to that point, see
[user.md](user.md).

| Command | Purpose | Needs a coordinator |
|---------|---------|---------------------|
| [`coordinator`](#coordinator) | Start a session and wait for participants | It is the coordinator |
| [`participant`](#participant) | Join a session | Yes |
| [`certgen`](#certgen) | Write a self-signed TLS certificate and key | No |
| [`verify`](#verify) | Check the format of a key share file | No |
| [`config init`](#config-init) | Write a sample config file | No |
| [`config show`](#config-show) | Print the loaded settings | No |
| [`version`](#version) | Print build information | No |
| [`completion`](#completion-and-help) | Print a shell completion script | No |
| [`help`](#completion-and-help) | Print help for a command | No |

Only `help` takes positional arguments. The commands from `coordinator` to
`version` ignore extra ones without a message. `--help` works on every command.
`frostdkg` and `frostdkg config` on their own print help and exit 0.

## Build and install

| Command | Result |
|---------|--------|
| `make build-cli` | Binary at `./bin/frostdkg` |
| `make install` | Same build, then `go install` |
| `go install github.com/jeremyhahn/go-frostdkg/cmd/frostdkg@latest` | Installs the latest tagged release without a checkout. `version` then reports `dev` |

## Global flags

Accepted by every command. None is required.

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--config` | string | empty | Config file path. See [Configuration](#configuration) |
| `--protocol` | string | `grpc` | `grpc`, `http`, `quic`, `unix` or `libp2p` |
| `--codec` | string | `json` | `json`, `msgpack` or `cbor`. Must match on both sides, except over `http`, where the server follows the client. `libp2p` ignores it and uses JSON |
| `--ciphersuite` | string | `FROST-ED25519-SHA512-v1` | See [Ciphersuites](#ciphersuites) |
| `--tls-cert` | string | empty | TLS certificate file (PEM) |
| `--tls-key` | string | empty | TLS private key file (PEM) |
| `--tls-ca` | string | empty | CA certificate file (PEM) |
| `--insecure` | bool | `false` | Allow running without `--tls-cert`. Testing only |
| `-v`, `--verbose` | bool | `false` | Print more detail |

### Ciphersuites

| Identifier | Public key size |
|------------|-----------------|
| `FROST-ED25519-SHA512-v1` | 32 bytes |
| `FROST-RISTRETTO255-SHA512-v1` | 32 bytes |
| `FROST-P256-SHA256-v1` | 33 bytes |
| `FROST-secp256k1-SHA256-v1` | 33 bytes |
| `FROST-ED448-SHAKE256-v1` | 57 bytes |

The CLI does not reject an unknown identifier. It treats it as having 32-byte keys.

On `grpc`, `unix`, `http` and `quic`, a participant with a ciphersuite whose
keys are not 32 bytes fails before joining, with `transport: invalid host key`.

## TLS

`coordinator` and `participant` need `--tls-cert` or `--insecure`. This holds
for every protocol, including `unix` and `libp2p`. With neither, they fail:

```
TLS is required for network transports (use --tls-cert/--tls-key, or --insecure for testing)
```

- `--tls-ca` alone does not satisfy the check.
- Always pass `--tls-cert` and `--tls-key` together. A coordinator needs both to
  serve TLS.
- TLS connections use TLS 1.3 only.
- On a coordinator, `--tls-ca` turns on mutual TLS: every client must present a
  certificate signed by that CA.
- On a participant, `--tls-ca` is the CA used to check the coordinator. Without
  it, the system roots are used, so a self-signed certificate is rejected.
- `--insecure` does not turn off certificate checks. It only lets the command
  run without `--tls-cert`, and prints
  `WARNING: Running without TLS. Do NOT use in production.`

## Protocols

| Protocol | `coordinator --listen` | `participant --coordinator` | Notes |
|----------|------------------------|-----------------------------|-------|
| `grpc` | `host:port` | `host:port` | |
| `http` | `host:port` | `host:port`, without `https://` | The CLI adds the scheme. A participant uses HTTPS when any TLS file is given, a coordinator when it has both `--tls-cert` and `--tls-key` |
| `quic` | `host:port` (UDP) | `host:port` | Always needs TLS files. `--insecure` alone fails on both sides |
| `unix` | Socket path | Same socket path | Always set both flags. The defaults are TCP addresses |
| `libp2p` | `host:port` or multiaddr | Multiaddr ending in `/p2p/<peer-id>` | Copy the `Listening on:` value. Connections are always encrypted by libp2p. TLS files do not affect the connection, but a participant fails if it cannot load them |

Any other value, including `mcp` and `memory`, is rejected:
`unsupported protocol: <name> (supported: grpc, http, quic, unix, libp2p)`.

Start the coordinator in one terminal and a participant in another. On every
protocol a participant that joins ends with the "not implemented" error.

`quic`, with the certificate that `frostdkg certgen` writes. For `grpc`, change
only `--protocol`:

```bash
frostdkg coordinator --protocol quic --threshold 2 --participants 3 \
  --tls-cert ./certs/localhost.crt --tls-key ./certs/localhost.key

frostdkg participant --protocol quic --coordinator localhost:9000 \
  --id 0 --threshold 2 --output share0.json \
  --tls-cert ./certs/localhost.crt --tls-key ./certs/localhost.key \
  --tls-ca ./certs/localhost.crt
```

`unix`, on one machine:

```bash
frostdkg coordinator --protocol unix --listen ./frostdkg.sock \
  --threshold 2 --participants 3 --insecure

frostdkg participant --protocol unix --coordinator ./frostdkg.sock \
  --id 0 --threshold 2 --output share0.json --insecure
```

`libp2p`, with the address that the coordinator prints:

```bash
frostdkg coordinator --protocol libp2p --threshold 2 --participants 3 --insecure

frostdkg participant --protocol libp2p \
  --coordinator /ip4/127.0.0.1/tcp/9000/p2p/<peer-id> \
  --id 0 --threshold 2 --output share0.json --insecure
```

For `http`, see the examples under [coordinator](#coordinator) and
[participant](#participant).

For how each transport works, see
[DKG transports](../dkg-transports/engineering.md).

## coordinator

Starts a session, waits for participants and relays messages. It holds no key
material.

| Flag | Type | Default | Required | Description |
|------|------|---------|----------|-------------|
| `-t`, `--threshold` | int | `2` | Yes | Signers needed. At least 1 |
| `-n`, `--participants` | int | `3` | Yes | Total participants. At least the threshold |
| `--listen` | string | `127.0.0.1:9000` | No | Listen address. The default accepts local connections only |
| `--session-id` | string | empty | No | Session ID, used by `http` and `libp2p`; a UUID if empty. `grpc`, `unix` and `quic` ignore it and generate `session-<32 hex digits>` |
| `--ciphersuite` | string | `FROST-ED25519-SHA512-v1` | No | Replaces the global flag for this command |
| `--timeout` | int | `300` | No | Seconds to wait for all participants |

A required flag must be given even though it has a default.

```bash
frostdkg coordinator --protocol http --threshold 2 --participants 3 \
  --session-id my-session \
  --tls-cert ./certs/localhost.crt --tls-key ./certs/localhost.key
```

```
Coordinator started successfully
Session ID: my-session
Listening on: 127.0.0.1:9000
Waiting for 3 participants to connect...
```

`--verbose` prints the settings first. On `grpc`, `unix` and `quic`, the session
ID in that block is not the one in use. Use the `Session ID:` line printed after
`Coordinator started successfully`.

What happens next:

| Event | Result |
|-------|--------|
| All participants are counted | Prints `All 3 participants connected. DKG session in progress...` and runs until interrupted. No DKG takes place |
| SIGTERM | Shuts down, prints `Coordinator stopped`, exits 0 |
| Interrupt (Ctrl+C) | Stops. The exit code can be 1, and `Coordinator stopped` may not be printed |
| `--timeout` passes first | Prints `Error waiting for participants: ...`, exits 1 |

`http` counts every participant that has joined. The other protocols count only
participants that are still connected. Each participant leaves as soon as it
fails, so on those protocols the count can stay below the total until the
timeout.

## participant

Joins a session. It always ends in an error, because no protocol runs the DKG.

| Flag | Type | Default | Required | Description |
|------|------|---------|----------|-------------|
| `--id` | int | `-1` | Yes | Participant number, from 0 up to the value of `--threshold` |
| `-o`, `--output` | string | empty | Yes | Key share file. Never written, because the DKG does not complete |
| `--coordinator` | string | `localhost:9000` | No | Coordinator address. See [Protocols](#protocols) |
| `-t`, `--threshold` | int | `2` | No | Should match the coordinator. At least 1 |
| `--hostkey` | string | empty | No | Host secret key, 32 bytes in hex. Generated if empty |
| `--hostpubkeys` | string | empty | No | **Not implemented.** Any value is an error |
| `--listen` | string | empty | No | `libp2p` only. Local listen address, as `host:port` or multiaddr. If empty, an ephemeral port on all interfaces |
| `--timeout` | int | `300` | No | Seconds allowed for the whole command |

On `grpc`, `unix` and `quic`, the coordinator rejects an `--id` that is already
connected or not below its `--participants`. On `http` and `libp2p` it ignores
`--id` and numbers participants in the order they join. These two never free a
place: after as many joins as `--participants`, every further participant fails
until you restart the coordinator. The error is `HTTP 409: session full` on
`http` and a timeout on `libp2p`.

A key passed with `--hostkey` is visible in the process list and shell history.

```bash
frostdkg participant --protocol http --coordinator localhost:9000 \
  --id 0 --threshold 2 --output share0.json \
  --tls-cert ./certs/localhost.crt --tls-key ./certs/localhost.key \
  --tls-ca ./certs/localhost.crt
```

```
Error: DKG execution failed: transport: DKG is not implemented for this transport
```

On `libp2p` the message includes the session:
`DKG execution failed: session error (session=<id>): transport: DKG is not implemented for this transport`.

### Host keys and the participant limit

There is no way to give the CLI the other participants' host public keys.
`--hostpubkeys` fails with
`--hostpubkeys parsing not yet implemented; host keys should be coordinated via config`,
and no config setting replaces it. The command fills the list with random
placeholders, one more than `--threshold`. They are not related to `--hostkey`.

This limits `--id`. With `--threshold 3`, only 0 to 3 are accepted. A 3-of-5
session therefore cannot use IDs 0 to 4; the last one fails:

```
participant ID 4 exceeds number of host public keys 4
```

## certgen

Writes a self-signed certificate for testing. It is valid for both server and
client use.

| Flag | Type | Default | Required | Description |
|------|------|---------|----------|-------------|
| `--type` | string | `ecdsa` | No | `ecdsa` (P-256) or `ed25519` |
| `-o`, `--output` | string | `./certs` | No | Output directory. Created if missing |
| `--name` | string | `localhost` | No | Common name, and the base of the file names |
| `--days` | int | `365` | No | Validity in days. At least 1 |
| `--hosts` | string list | `localhost,127.0.0.1` | No | Comma-separated host names and IP addresses the certificate covers |

`--name` does not add a host. List every name that clients connect to in `--hosts`.

```bash
frostdkg certgen --name server --hosts localhost,127.0.0.1,server.example.com
```

```
Certificate generated successfully:
  Certificate: certs/server.crt
  Private Key: certs/server.key

Use with --tls-cert and --tls-key flags
```

A new key file has mode `0600` and a new certificate `0644`. **Existing files with
the same names are overwritten without a prompt.** The command warns if the
output directory is more open than `0750`.

## verify

Checks a key share file offline. It checks format and lengths only. It does
**not** prove that the secret share belongs to the public key.

| Flag | Type | Default | Required | Description |
|------|------|---------|----------|-------------|
| `-s`, `--share` | string | empty | Yes | Key share file |
| `--group-key` | string | empty | No | Expected threshold public key in hex. A mismatch is an error |

```bash
frostdkg verify --share share.json
```

The CLI itself cannot create such a file. The expected format is:

```json
{
  "participant_index": 0,
  "ciphersuite": "FROST-ED25519-SHA512-v1",
  "secret_share": "<hex>",
  "threshold_pubkey": "<hex>",
  "public_shares": ["<hex>", "<hex>", "<hex>"],
  "session_id": "<string>",
  "recovery_data": "<hex>",
  "timestamp": 0
}
```

| Field | Check |
|-------|-------|
| `participant_index` | Not checked |
| `ciphersuite` | Sets the public key size. If missing, the global `--ciphersuite` is used |
| `secret_share` | Required. Exactly 32 bytes for every ciphersuite. **Keep it secret** |
| `threshold_pubkey` | Required. The ciphersuite's public key size |
| `public_shares` | Required, at least one. Each the ciphersuite's public key size |
| `session_id` | Required |
| `recovery_data` | Optional. Must be valid hex |
| `timestamp` | Optional Unix time. Not checked |

On success the output is a summary, ending in `Key share is VALID`:

```
Verification Summary:
  Participant Index: 0
  Ciphersuite: FROST-ED25519-SHA512-v1
  Session ID: <session_id>
  Threshold Public Key: <threshold_pubkey>
  Number of Public Shares: 3

Key share is VALID
```

`Timestamp:` is added when it is above 0. `Group key verification: OK` is printed
first when `--group-key` matches. `--verbose` prints each check.

To check that several files belong to the same group, compare them all with the
public key from one of them. This example needs `jq`:

```bash
GROUP_KEY=$(jq -r .threshold_pubkey share0.json)
frostdkg verify --share share1.json --group-key "$GROUP_KEY"
frostdkg verify --share share2.json --group-key "$GROUP_KEY"
```

## config init

Writes a commented sample config file.

| Flag | Type | Default | Required | Description |
|------|------|---------|----------|-------------|
| `-o`, `--output` | string | empty | No | Output path. If empty, `$HOME/.frostdkg/config.yaml` |
| `-f`, `--force` | bool | `false` | No | Overwrite an existing file |

```bash
frostdkg config init --output ./config.yaml
```

A new file has mode `0600`. Without `--force`, an existing file is an error.

Parts of the generated text do not match the CLI:

- It lists `mcp` and `memory` as protocols. The CLI rejects both.
- It says flags override its values. The commands do not read those values at all.
- It sets `coordinator.listen` to `0.0.0.0:9000`. The flag default is `127.0.0.1:9000`.
- It leaves out `participant.listen`, the only setting a command reads.
- The printed `export FROSTDKG_CONFIG=...` hint has no effect. Use `--config`.

## config show

Prints the settings loaded from flags, environment, file and defaults. It has no
flags of its own.

```bash
frostdkg --config ./config.yaml config show
```

Output is one `key: value` line per top-level key, in no fixed order. Nested
settings appear as `map[...]`. `Loaded from:` names the config file. With
`--config` it appears even if that file is missing or invalid; use `--verbose`
to confirm that the file was read.
**A `participant.hostkey` value is printed in clear text.**

## version

Prints the version, Git commit, build date, Go version and platform, one per
line. It has no flags of its own.

```bash
frostdkg version
```

A binary built without `make` reports `dev` for the version and `unknown` for
the commit and build date.

## completion and help

`frostdkg completion <shell>` prints a completion script for `bash`, `zsh`,
`fish` or `powershell`. `--no-descriptions` (bool, default `false`) leaves out
the descriptions. `frostdkg completion <shell> --help` explains how to load the
script.

```bash
frostdkg completion bash > frostdkg.bash
```

`frostdkg help <command>` prints the same text as `frostdkg <command> --help`.

## Configuration

**Config files and environment variables do not configure the commands.**
`coordinator`, `participant`, `certgen` and `verify` use only their flags and
the flag defaults. Settings from a file or the environment appear in
`config show` and have no other effect. Required flags stay required.

There is one exception: `participant.listen`, used by `libp2p` participants.

Settings are resolved in this order, highest first:

1. Command-line flag
2. Environment variable
3. Config file
4. Default

### Config file

With `--config`, that file is used. Otherwise the CLI looks for `config.yaml` in
`$HOME/.frostdkg`, then in the current directory. A missing or invalid file is
ignored without a message, even with `--config`. `--verbose` prints
`Using config file: <path>` when one is loaded.

Keys follow the flag names:

| Section | Keys |
|---------|------|
| Top level | `protocol`, `codec`, `ciphersuite`, `insecure`, `verbose` |
| `tls` | `cert`, `key`, `ca` |
| `coordinator` | `listen`, `threshold`, `participants`, `session_id`, `ciphersuite`, `timeout` |
| `participant` | `coordinator`, `listen`, `id`, `output`, `hostkey`, `hostpubkeys`, `threshold`, `timeout` |
| `certgen` | `type`, `output`, `name`, `days`, `hosts` |
| `verify` | `share`, `group_key` |

### Environment variables

The name is `FROSTDKG_` plus the key in upper case, with `.` replaced by `_`.
For example, `participant.listen` is `FROSTDKG_PARTICIPANT_LISTEN`.

## Output and exit codes

Output is plain text. There is no machine-readable output option. Normal output
and warnings go to stdout. Errors go to stderr. The coordinator also prints
`Error waiting for participants: ...` to stdout.

| Code | Meaning |
|------|---------|
| `0` | Success, or a coordinator stopped by SIGTERM |
| `1` | Any error, including bad flags and a failed DKG. Also possible after Ctrl+C |

A failing command also prints its usage text, and the error line appears twice.

## Related pages

- [User guide](user.md)
- [DKG transports](../dkg-transports/engineering.md)
- [Security](../security.md)
