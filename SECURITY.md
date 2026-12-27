# Reporting a vulnerability

Please [open a private report](https://github.com/Bloodstride-Labs/pulse-asgi/security/advisories/new). Private vulnerability reporting is enabled for this repository. Include the tag or commit, Python and compiler versions, operating system, expected behavior and a minimal reproduction on an isolated test service. Redact secrets, authentication headers and client data. Keep sensitive details out of public issues.

The current alpha line receives fixes on the default branch. There is no guaranteed response time or support for older prereleases. Maintainers should verify privately, identify affected versions and dependencies, add a regression test and coordinate a patched release and disclosure with the reporter.

Treat the application and imported modules as trusted code. The CPython extension runs in the application process. It is not a sandbox. Keep the worker behind a trusted TLS proxy and apply independent request, connection, memory and CPU budgets. There has been no independent security audit.
