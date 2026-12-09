# Security Policy

## Supported versions

The latest release on the `master` branch receives security fixes.
Backports to older versions are made case by case: if a fix is important
to you and you cannot upgrade, open an issue and we will assess a backport.

## Reporting a vulnerability

**Please do not report security problems through public GitHub issues,
discussions, or pull requests.**

Instead, report privately using GitHub's
[private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing/privately-reporting-a-security-vulnerability)
for this repository (Security → Report a vulnerability). If GitHub private
reporting is unavailable, contact a maintainer directly (see the
maintainer list on the repository profile).

Please include:

- A description of the issue and its impact
- Steps to reproduce, a proof of concept, or test vectors
- Affected version(s), and whether the issue is triggered by user input,
  network data, or library misuse
- Any tools or affected libraries you compared against

Please report in English. We will acknowledge your report
within a few days and respond with an assessment within two weeks. Complex
reports may take longer; we will keep you informed.

## What to report where

To keep the pipeline fast for everyone, use this rule of thumb:

| Issue | Where |
|---|---|
| Can steal funds or leak keys without user-side mistakes | Private report |
| Broken behavior on wrong user input (typos, unsafe usage), reliability bugs, consensus-mismatch in parsing | Regular issue or PR |
| Fix ready for a user-error bug | Public PR is fine — and welcome |

If in doubt, report privately. Nothing is lost by erring on the side of
discretion, and you can always ask us to review a draft.

## Disclosure process

1. We reproduce and assess the report, and agree on severity and a fix
   timeline with you.
2. Fixes ship in a regular release. Unless a coordinated embargo is
   specifically agreed, we do not delay releases for disclosure
   timelines: for bugs that require user-side mistakes to trigger, a
   fast public fix is safer than a slow private one, since the window
   where the bug ships is itself the risk.
3. Release notes describe security-relevant fixes plainly, including
   which user actions (if any) are needed: e.g. regenerate keys,
   recreate a database, rotate exported material.
4. Credit: reporters and fix authors are named in the release notes and
   advisory unless they prefer otherwise.

We generally do **not** request CVEs for issues that are triggered by
user-side mistakes (typos, unsafe configuration) rather than by an
external attacker, unless there is a realistic third-party exploit path.

## Scope and expectations

- bitcoinlib is a library, not a hosted service: exposure depends on how
  applications use it.
- Wallet databases store private keys by design; a fix that changes how
  private material is handled is described explicitly in release notes.
- Out of scope: attacking third-party services bitcoinlib talks to,
  social engineering, compromises of the user's machine.
- This library is still in development; use at your own risk. Security
  fixes are prioritized highly, but please test sufficiently before
  using bitcoinlib in production — see the README disclaimer.