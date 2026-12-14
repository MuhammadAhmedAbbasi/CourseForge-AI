# Mandatory offline architecture

CourseForge AI must support normal use with no internet connection. Private LAN
communication between explicitly approved computers is allowed. Every later CF task
inherits this requirement. Cloud inference, databases, vector stores, embeddings,
analytics, telemetry, document parsing, and automatic data export are prohibited.
There is no external fallback when a local service fails.

## Topology

```mermaid
flowchart LR
  UI[Browser on approved LAN] -->|local HTTP API| API[Primary workstation: FastAPI]
  API --> DB[(Local PostgreSQL)]
  API --> FS[(Local artifact filesystem)]
  API -. future bounded queue .-> REDIS[(Local Redis)]
  API -->|approved private LAN| O1[Primary workstation Ollama]
  API -->|approved private LAN| O2[Secondary workstation Ollama]
```

The assumed primary workstation hosts the frontend, backend, PostgreSQL, future
Redis, artifact filesystem, and one Ollama server. The primary system has an NVIDIA
GeForce RTX 4070 SUPER with 12 GB VRAM. The second inference workstation has an AMD
Radeon RX 7900 XT with 20 GB VRAM and a separate Ollama server. The secondary server
is reachable only over the private LAN. Its IP, port, model names, and concurrency
limits are deployment configuration, never source-code constants. The GPUs and
candidate model sizes are planning assumptions; ROCm, Vulkan, or other AMD
acceleration and actual fit/performance must be verified on that machine.

Initial benchmark candidates are Qwen3 8B, Qwen2.5-Coder 7B, and BGE-M3 embeddings
on the primary; Qwen3 14B and Qwen2.5-Coder 14B on the secondary. They are not
requirements or proof that a model fits. Benchmark quantization, context length,
memory pressure, latency, quality, and concurrent-load behavior before assignment.
Larger quantized models require measured VRAM and context budgets. Model tags,
endpoint URLs, and task-role selections remain configurable.

## Local data and inference boundaries

PostgreSQL stores course metadata. Course files and future parsed chunks stay under
local artifact/workspace roots. Future parsing, embedding, indexing, and search run
locally; document chunks and vectors use local disk/PostgreSQL or a later reviewed
local vector index. No external embeddings or vector service is permitted. No
telemetry/analytics exporter is added. Logs must omit course outlines, prompts,
credentials, and connection URLs. Model requests go only to operator-configured
Ollama endpoints on the local host or approved LAN.

The future model gateway owns endpoint health, model availability checks, bounded
queues, independent in-flight concurrency limits per endpoint/model, routing policy,
timeouts, cancellation, and local health reporting. Agents may share configured
models, but do not own provider credentials or endpoint permissions. If one Ollama
host is offline, jobs explicitly routed to it pause or fail with a visible local
status. Policy may route a retry to another approved local endpoint only when that
fallback is configured for that task. It must never route to a cloud provider.
Avoid unbounded retries and queue growth; expose queued/running/failed states and
support cancellation before implementing scheduling.

## Network and privacy

Bind the operator UI/API to loopback by default. A deployment that serves other
approved LAN devices must use an explicit interface and authenticated transport and
identity before exposing course data. CORS is not authentication. Ollama must bind
only to loopback or a firewall-restricted private interface. Never port-forward or
publish it to the public internet. Network policy should allow the application only
to the local database, local filesystem, and explicitly configured private Ollama
addresses. A disconnected internet route must not alter inference behavior.

CF-003 parsing and document extraction execute locally in bounded child processes and
do not call either Ollama server. The worker blocks Python socket APIs and uses POSIX
CPU/address-space limits where supported; it is not a kernel sandbox, and Windows
has timeout and concurrency bounds but no hard per-process CPU/memory limit. Ingestion
remains usable when both inference workstations are unavailable.

CF-004 inventory and metadata extraction are local-only. Directory imports require
operator-configured `CF_IMPORT_ROOTS`; requests carry an approved root ID and relative
path. The workflow performs no internet requests, model calls, package installation,
repository cloning, archive extraction, or file execution. Large model and dataset
files are streamed for checksums and can remain external references rather than being
copied. File, depth, byte, time, and concurrency limits bound each scan; proposed
technical facts remain unapproved until an operator confirms them.
The model gateway, Ollama calls, authentication, and local network scheduler remain
future work. No integration is claimed to be running.

## Offline provisioning

Online acquisition is a separate operator-authorized preparation step. Pin dependency
versions and hashes, obtain trusted Python/npm packages into wheel/package caches,
and record source/version/checksum manifests. For disconnected installation, build a
wheelhouse (including platform-specific wheels) and use `pip install --no-index
--find-links <wheelhouse> ...`; use an npm cache or archived registry mirror with the
existing lockfile and `npm ci --offline` where the cache is complete. Validate
installations in a clean disconnected environment before declaring the bundle ready.

Acquire approved Docker base images and build application images while connected,
tag and record their immutable digests, then export them with `docker save` to a
controlled transfer medium. Verify checksums, scan according to the operator's
policy, import with `docker load`, and launch with `docker compose --pull never`.
Do not use `latest` tags for a release bundle. Compose must not trigger pulls during
offline startup. Document image digest, architecture, SBOM/provenance, and bundled
dependency/model versions. Model downloads are a separate approved acquisition and
verification step; CF-002-R1 does not download models or configure Ollama.

Local credentials and endpoint addresses are supplied through untracked local
configuration. A private LAN Ollama endpoint may carry course content only after
its host, identity, firewall boundary, retention, and logging have been reviewed.
