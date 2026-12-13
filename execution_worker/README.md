# Future isolated execution workers

No worker implementation or executable entry point exists in CF-001.

Future workers accept an approved job manifest, immutable input artifact references,
resource limits, and a scoped output destination. They return evidence references.
They must not receive the repository, host filesystem, Docker socket, model
credentials, or unrestricted network access. The control plane must provision the
isolation boundary; agents cannot create or broaden their own execution privileges.
Generated course code must never run on the development host.
