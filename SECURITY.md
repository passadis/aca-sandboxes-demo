# Security policy

This is a demo template, not a supported product. The latest commit on `main` is the only maintained version.

## Reporting a vulnerability

Please **don't open a public issue** for a security problem. Use GitHub's private reporting instead:
**Security → Report a vulnerability** on this repository. Include what you found, how to reproduce it, and the
impact you see. I'll reply as soon as I can.

Problems in the Azure services themselves (Container Apps Sandboxes, Connector Namespace, Microsoft Foundry)
belong to Microsoft: report them through the [Microsoft Security Response Center](https://msrc.microsoft.com/).

## Design notes

How credentials are kept out of code, and the threat model (self-approval, prompt injection, forged callbacks,
AI-generated code, PII), are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
