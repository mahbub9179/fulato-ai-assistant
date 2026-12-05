# Security policy

FULATO can control a real computer, so security reports are taken seriously.

## Reporting a vulnerability

**Please do not open a public issue.** Report it privately through
[GitHub private vulnerability reporting](https://github.com/mahbub9179/fulato-ai-assistant/security/advisories/new).

Please include:
- what an attacker can do, and from where (same PC, the Wi-Fi network, the internet, a customer account),
- the steps to reproduce it,
- the version (Releases page, or the commit) and your Windows / Android version.

## What to expect

- We aim to acknowledge a report within 7 days.
- We work on a fix privately and publish a security advisory together with the release that fixes it.
- We credit reporters in the advisory unless they ask us not to.

## Supported versions

Only the latest release gets security fixes.

## Scope

In scope: the engine (`assistant/`), the desktop app, the Android app, the installer and the CI workflows.
Out of scope: the third-party models and tools the installer downloads (report those to their own projects),
and anything that needs the attacker to already control the owner's Windows account.

## How FULATO protects you

See the [Security section of the README](README.md#security): customer accounts can never control the PC,
per-device pairing, owner approval for risky actions, an emergency stop, encrypted secrets (Windows DPAPI)
and an audit log.
