# Installing a frostdkg release

> **Status: NORMATIVE** · Scope: release binaries, the container image and source builds · Last verified: 2026-12-23
> Conflicts with this document are defects. Fix them here first.

Each version tag, such as `v0.3.0-alpha`, produces a
[GitHub release](https://github.com/jeremyhahn/go-frostdkg/releases) with
`frostdkg` binaries. Some versions also have a container image.

**`frostdkg` cannot finish a distributed key generation (DKG), however you
install it.** See [Getting started](../dkg/user.md) for what it can do.

> **Warning: do not use a key from a version before `0.3.0-alpha`.** In those
> versions, joining a session over a network reports success and returns a fixed,
> publicly known value instead of a key. From `0.3.0-alpha` on it returns an
> error. The [changelog](../../CHANGELOG.md) has the details.

## Release files

File names use the version without the leading `v`.

| Platform | Binary |
|----------|--------|
| Linux, x86-64 | `frostdkg-<version>-linux-amd64` |
| Linux, ARM64 | `frostdkg-<version>-linux-arm64` |
| macOS, Intel | `frostdkg-<version>-darwin-amd64` |
| macOS, Apple silicon | `frostdkg-<version>-darwin-arm64` |
| Windows, x86-64 | `frostdkg-<version>-windows-amd64.exe` |
| Windows, ARM64 | `frostdkg-<version>-windows-arm64.exe` |

Each file is the program itself, not an archive. Checksums come in two forms:

| File | Contents |
|------|----------|
| `<binary>.sha256` | SHA-256 checksum of that binary |
| `checksums.txt` | The checksums of all the binaries. A release can lack this file; the `.sha256` files are always the reference |

A version that contains `alpha`, `beta` or `rc` is marked as a pre-release.

## Download and check a binary

### Linux and macOS

Set the version and platform, then download the binary and its checksum:

```bash
VERSION=0.3.0-alpha
PLATFORM=linux-amd64
FILE="frostdkg-${VERSION}-${PLATFORM}"
URL="https://github.com/jeremyhahn/go-frostdkg/releases/download/v${VERSION}"

curl -fLO "${URL}/${FILE}"
curl -fLO "${URL}/${FILE}.sha256"
```

Check it on Linux:

```bash
sha256sum -c "${FILE}.sha256"
```

Or on macOS:

```bash
shasum -a 256 -c "${FILE}.sha256"
```

The result must be the file name followed by `OK`. If it is not, delete both
files and download them again. Then make the binary executable and run it:

```bash
chmod +x "${FILE}"
"./${FILE}" --help
```

To run it as `frostdkg`, move it to a directory on your `PATH` under that name.

### Windows

In PowerShell, in the directory that holds both files:

```powershell
$File = "frostdkg-0.3.0-alpha-windows-amd64.exe"
(Get-FileHash $File -Algorithm SHA256).Hash
Get-Content "$File.sha256"
```

The two checksums must match. Upper and lower case do not matter.

### Identify the version

`frostdkg version` may print `dev` for the version and `unknown` for the commit
and build date in a release binary or image. Use the file name or image tag to
tell which release you have.

## Run the container image

```bash
docker run --rm ghcr.io/jeremyhahn/frostdkg:0.1.1-alpha --help
```

The newest published image is `0.1.1-alpha`. Versions `0.2.0-alpha` and
`0.3.0-alpha` have no image: use a binary or build from source.

The warning above applies to this image. Use it only for `certgen`, or to try out
connections.

| Property | Value |
|----------|-------|
| Image | `ghcr.io/jeremyhahn/frostdkg` |
| Platforms | `linux/amd64`, `linux/arm64` |
| Entrypoint | `/usr/local/bin/frostdkg`. Arguments after the image name go to `frostdkg` |
| Default command | None. With no arguments it prints help |
| User | `frostdkg`, user ID 1000 |
| Ports | None declared. Publish the one you pass to `--listen` |
| Volumes | None declared. Mount a directory for any file you want to keep |

| Tag | Points to |
|-----|-----------|
| `<version>`, such as `0.1.1-alpha` | That release |
| `<major>.<minor>` and `<major>` | The last release tagged in that series. Pre-releases do not get these tags |
| `latest` | The last image published, pre-releases included |

Use the full version tag when you need the same image each time.

### Run a coordinator in a container

Create a test certificate in a mounted directory. `--user` runs the container
under your own account, so that it can write there and read the key:

```bash
mkdir -p certs
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/certs:/certs" \
  ghcr.io/jeremyhahn/frostdkg:0.1.1-alpha \
  certgen --output /certs --name server --hosts server.example.com
```

Then start the coordinator. The default listen address accepts connections only
from inside the container, so set `--listen` and publish the port:

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/certs:/certs:ro" \
  -p 9000:9000 ghcr.io/jeremyhahn/frostdkg:0.1.1-alpha \
  coordinator --protocol http --listen 0.0.0.0:9000 \
  --threshold 2 --participants 3 \
  --tls-cert /certs/server.crt --tls-key /certs/server.key
```

For `--protocol quic`, publish a UDP port with `-p 9000:9000/udp`. To join from
another machine, see
[Accept participants from other machines](../dkg/user.md#accept-participants-from-other-machines).

## Build from source

You need Git, Make and the Go version in [go.mod](../../go.mod) or later.

```bash
git clone https://github.com/jeremyhahn/go-frostdkg.git
cd go-frostdkg
make build-cli
./bin/frostdkg version
```

To build a release, run `git checkout v<version>` before `make build-cli`. A
binary built with `make` reports its version, commit and build date. For
`make install` and `go install`, see
[Build and install](../dkg/cli.md#build-and-install).

`make docker-build` builds an image for the project's integration tests, not the
release image.

## Troubleshooting

| Problem | What to do |
|---------|------------|
| `curl` reports a 404 error | Check the version and platform. The tag in the URL starts with `v`; the file name does not |
| `Permission denied` when you start the binary | Run `chmod +x` on it |
| `certgen` cannot write in the container | Mount a directory with `-v`, pass it to `--output`, and add `--user "$(id -u):$(id -g)"` |
| Nothing can connect to a coordinator in a container | Pass `--listen 0.0.0.0:9000` and publish the port with `-p` |
| `frostdkg version` prints `dev` | See [Identify the version](#identify-the-version) |

For messages from `frostdkg` itself, see
[Troubleshooting](../dkg/user.md#troubleshooting).
