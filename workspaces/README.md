# Local artifacts

User workspaces and generated artifacts are ignored by Git. The future artifact
service will own per-course directories and resolve validated relative storage keys
under `CF_ARTIFACT_ROOT`. This foundation does not read or write course artifacts.
Path resolution must reject symlink escapes and enforce ownership before future I/O.
