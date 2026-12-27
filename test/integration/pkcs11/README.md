# PKCS#11 integration tests

These tests are a scaffold. No test here runs a DKG, signs, or stores a key with an HSM, and go-frostdkg has no PKCS#11 implementation. To use an HSM today, implement the `HostKey` interface yourself; see [Host keys](../../../docs/host-keys/engineering.md).

All files need both build tags, `integration` and `pkcs11`.

## What runs

| Test | Checks |
|------|--------|
| `TestPKCS11Available` | The module file exists, and so does the `SOFTHSM2_CONF` file if that variable is set. Fails if not. |
| `TestCLIPkcs11Prerequisites` | The module file exists. Skips if not. |
| `TestCLIHelpOutput` | `frostdkg --help` works. Skips without a binary or if the command fails. |
| `TestCLIVersionOutput` | `frostdkg version` works. Skips without a binary or if the command fails. |

Every other test always skips with a `TODO` message. Some skip in their subtests, so Go reports the parent test as passed. That includes key generation, DKG, share storage, threshold signing, key refresh, share repair, mixed software and HSM participants, and all PKCS#11 CLI tests.

`AllCiphersuites()` in `pkcs11_test.go` lists `FROST-P384-SHA384-v1`, which `pkg/dkg` does not support.

## Setup

The devcontainer installs SoftHSM2 and creates the token. On Debian or Ubuntu:

```bash
sudo apt-get install softhsm2 opensc
softhsm2-util --init-token --slot 0 --label "test-token" --pin 1234 --so-pin 12345678
```

The helpers in `helpers.go` call `softhsm2-util` and `pkcs11-tool` (from `opensc`).

| Variable | Default | Use |
|----------|---------|-----|
| `PKCS11_MODULE` | `/usr/lib/softhsm/libsofthsm2.so` | PKCS#11 module |
| `SOFTHSM2_CONF` | None in the tests; the devcontainer sets `/etc/softhsm/softhsm2.conf` | SoftHSM2 configuration |
| `FROSTDKG_BINARY` | First match of `../../../cmd/frostdkg/frostdkg`, `./frostdkg`, `frostdkg` | CLI binary to test |

The default token is `test-token`, with PIN `1234` and SO-PIN `12345678`. The devcontainer also creates `ed25519-token`, `secp256k1-token` and `p256-token`; no test uses them.

## Run

```bash
make integration-test-pkcs11
make coverage-pkcs11   # writes coverage/pkcs11.out and coverage/pkcs11.html
```

Both targets fail if the PKCS#11 module file does not exist, because `TestPKCS11Available` fails. `make coverage-pkcs11` then writes no HTML report.

`make integration-test-pkcs11-ed25519` and `make integration-test-pkcs11-secp256k1` run no tests: their `-run` filters match no test name.

## Troubleshooting

- **Module not found:** set `PKCS11_MODULE` to the path of `libsofthsm2.so` on your system.
- **CLI tests skip:** run `make build-cli`, then set `FROSTDKG_BINARY` to the absolute path of `bin/frostdkg`. The tests do not look in `bin/`.
