# Release engineering

> **Status: NORMATIVE** · Scope: how a version tag becomes release files and a container image · Last verified: 2026-12-23
> Conflicts with this document are defects. Fix them here first.

This page is for maintainers who cut a release or change the
[release workflow](../../.github/workflows/release.yml). To install a release, see
[Installing a frostdkg release](user.md).

## Trigger

Pushing a tag that matches `v*` starts the workflow. There is no manual trigger.
The version is the tag without the leading `v`. The workflow does not compare it
with the [VERSION](../../VERSION) file or the [changelog](../../CHANGELOG.md).

The workflow runs no tests. CI runs for pull requests, the merge queue and `main`,
not for tags. Tag only a commit on `main` whose CI run passed.

## Jobs

| Job | Waits for | Result |
|-----|-----------|--------|
| `create-release` | Nothing | The release page, with the commit subjects since the previous tag as notes. A version that contains `alpha`, `beta` or `rc` is marked as a pre-release |
| `build-binaries` | `create-release` | Six binaries, each with a `.sha256` file |
| `build-docker` | `create-release` | The container image |
| `create-checksums` | `create-release`, `build-binaries` | `checksums.txt`, the `.sha256` files joined |

`build-binaries` and `build-docker` do not wait for each other. If one fails, the
other can still publish.

## Binaries

Each binary is built from `./cmd/frostdkg` with `CGO_ENABLED=0` and the linker
flags `-s -w`. The targets are `linux`, `darwin` and `windows`, each on `amd64` and
`arm64`. CI builds the CLI for the same six targets. For the file names, see
[Release files](user.md#release-files).

The Go version is `GO_VERSION` at the top of the workflow. The image's builder stage
names its Go version separately. Change both together, and keep them at or above the
version in [go.mod](../../go.mod).

### Version information

| Build | Linker variables |
|-------|------------------|
| `make build-cli` | `main.Version`, `main.GitCommit`, `main.BuildTime` |
| Release workflow, binaries and image | `main.version`, `main.commit` |

[root.go](../../cmd/frostdkg/root.go) declares the names in the first row. Names are
case-sensitive, and the linker ignores a name that does not exist. Release builds
therefore keep the defaults, and `frostdkg version` prints `dev` and `unknown`.

## Container image

`build-docker` writes `Dockerfile.release` during the run. The file is not in the
repository.

| Stage | Content |
|-------|---------|
| Builder | A `golang` Alpine image. Downloads the modules and builds `./cmd/frostdkg` |
| Final | An Alpine image with `ca-certificates`, the binary, and the user `frostdkg` with ID 1000 |

Before it pushes anything, the job builds a `linux/amd64` image and scans it with Trivy.
The scan fails the job on a `HIGH` or `CRITICAL` vulnerability that has a fix. For the
published platforms and tags, see
[Run the container image](user.md#run-the-container-image).

## Failures

| What fails | Effect |
|------------|--------|
| `create-release` | No other job runs |
| One binary target | `checksums.txt` is not created. Targets still running are cancelled. Files already uploaded stay on the release |
| The image build or scan | No image is pushed. The binaries are not affected |
| The registry login or the image push | The job still passes. A release can therefore have no image. Check the registry after each release |
| Collecting the `.sha256` files | If none are found, the job passes without `checksums.txt`. The file next to each binary remains |

## Cut a pre-release

`make release-alpha VERSION=vX.Y.Z-alpha` creates and pushes the tag. It is for
maintainers: it calls a signing script that is not in this repository, and it refuses
a remote on GitHub.

Before it writes anything, it checks that:

- the version has the form `vX.Y.Z-alpha`;
- the current branch is `main` and the working tree is clean;
- the changelog has a `## [X.Y.Z-alpha]` heading;
- the tag does not exist, locally or on the remote;
- the version is higher than every release tag on the remote, and not lower than
  `VERSION`;
- the module path in `go.mod` fits the major version;
- `go.mod` requires this project's sibling modules at versions the recipe allows.

It then writes `VERSION`, commits it, creates an annotated tag, and pushes the commit
and the tag together. The recipe is in
[release-alpha.mk](../../mk/release-alpha.mk) and
[release-common.mk](../../mk/release-common.mk). There is no Make target for other
kinds of release.

## Not built

- The workflow does not publish a software bill of materials (SBOM).
- The workflow does not sign the binaries, the checksum files or the image.
- No FIPS binary is released. See [FIPS build](../fips-build/engineering.md).
