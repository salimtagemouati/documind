# Security reporting

Use the repository's Security tab if a private reporting option is available. Otherwise open an issue titled “Private security contact requested” containing only a request for a private channel. Wait for a maintainer to establish that channel before sharing technical details. Keep credentials, uploaded files, source excerpts and customer identifiers private.

In private, include the affected revision, deployment mode, impact and a minimal synthetic reproducer. Maintainers should verify scope, coordinate a fix and agree on disclosure timing with the reporter. Private vulnerability reporting was disabled at the December review. A monitored private contact and response coverage are release prerequisites.

Development targets the current main branch. There is no established backport or response-time commitment. Deployment operators should review the [architecture and trust boundaries](docs/ARCHITECTURE.md).
