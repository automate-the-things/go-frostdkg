# frostdkg CLI

Command-line tool for FROST distributed key generation (DKG). It starts a
coordinator, joins sessions as a participant, creates test certificates and
checks key share files.

It cannot complete a DKG: every participant stops with
`transport: DKG is not implemented for this transport`.

- [CLI reference](../../docs/dkg/cli.md): commands, flags, configuration and exit codes
- [User guide](../../docs/dkg/user.md): first run and troubleshooting

From the repository root, `make build-cli` builds `./bin/frostdkg`,
`make test-cli` runs the tests and `make coverage-cli` writes a coverage report.
