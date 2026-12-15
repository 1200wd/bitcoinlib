# Contributing to bitcoinlib

Thank you for considering a contribution! bitcoinlib is a small project with a
small maintainer team, so this document exists to make contributions smooth
for both sides: good preparation on your side, fast review on ours.

## Where to start

- **Questions and usage problems:** please use
  [GitHub Discussions](https://github.com/1200wd/bitcoinlib/discussions),
  not issues. Questions in the issue tracker delay real bug reports.
- **Bugs:** open an issue with the bitcoinlib version, Python version, network,
  a minimal code snippet that reproduces the problem, and the exact error
  output. A bug we can reproduce is usually fixed quickly; a vague report
  usually stalls.
- **Feature requests:** open an issue *before* writing large amounts of code.
  Several planned items (PSBT, timelock script support, Taproot) are already
  tracked — a comment there tells you whether someone else is already working
  on it.
- **Security issues:** see [SECURITY.md](SECURITY.md). Do not open public
  issues or PRs for suspected key-leaking or fund-loss vulnerabilities.

## What makes a good pull request

bitcoinlib handles real money. That sets the bar for changes:

1. **One topic per PR.** A bug fix, a feature, or a refactor — not a mixture.
   Unrelated cleanups bundled into a fix make review harder and bisection
   of regressions nearly impossible.
2. **Tests are not optional.** Every behavior change ships with tests that
   *fail on the current master* and pass with your change. Where a standard
   defines behavior (BIP32, BIP39, BIP67, BIP143, …), pin it with the
   official test vectors — they are worth more than hand-rolled asserts.
3. **Quantified claims beat adjectives.** If you fix a hashing bug, run the
   relevant vector suite and report the exact numbers ("280 of 500 legacy
   sighash vectors now match, remaining failures are unrelated to this
   change and tracked in #NNN"). 
4. **Say what you did NOT fix.** Explicitly scoped-out work (with a follow-up
   issue) is welcome; silently incomplete fixes are not.
5. **Run the test suite** for the modules you touch, e.g.: python -m unittest tests.test_keys tests.test_transactions tests.test_wallets.
   Tests that need network access are allowed to fail in your environment;
   everything else should be green.

## Code conventions

- Python 3.11+ compatible; no features requiring newer interpreters without
  discussing it first.
- Methods that can fail on user input raise `bitcoinlib.errors` subclasses
  (`EncodingError`, `KeyError`, `TransactionError`, …) — never `assert`
  (asserts vanish under `python -O`) and never bare `Exception`.
- New optional dependencies must have a fallback path, and the fallback must
  be exercised by CI, not just tolerated (see the scrypt/backend history).
- Keep method changes additive where possible; breaking changes need a
  changelog note and a deprecation period.
- Docstrings follow the existing numpydoc style — they are published on
  Read the Docs, so write them for users, not for yourself.

## Adding support for a new network / coin

Adding a network is **not just an entry in `networks.py`**: the wallet logic,
transaction handling and service layer all assume working providers and
tests. A new coin will only be accepted if:

1. **At least five independent service providers support it**, verified
   working at review time. Service providers have to be unpaid and with reasonable rate-limiting. One service provider must be a local server such as ElectrumX or Bitcoin-core.
2. **The full test suite passes against it** — not just network-definition
   tests: transaction parsing, signing/verification round trips and wallet
   creation on the new network.
3. **You name yourself as contact** for network-specific issues afterwards.
   Networks whose submitters disappear after merge rot and break CI for
   everyone.

Please open a discussion issue *before* writing code for a new coin — if the
provider infrastructure doesn't exist yet, code review is the wrong place to
find that out.

## Commit and PR hygiene

- PRs target `master`.
- Descriptive commit messages; the title becomes the changelog line.
- Reference the issue you fix (`Fixes #NNN`) so the changelog and issue
  history stay linked.

## Recognition

Contributors are credited by name in the release notes of the version that
ships their change, unless they prefer otherwise. Regular contributors may be
invited as co-maintainers over time — the current maintainer team watches
quality and review interactions, not just volume.

## License

By contributing, you agree that your contributions are licensed under the
GNU LGPL 3.0 (see [LICENSE](LICENSE)).