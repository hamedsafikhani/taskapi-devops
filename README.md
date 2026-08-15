# TaskAPI — Containerisation and Deployment Pipeline

Taking a small FastAPI service with Postgres and Redis from "code handed over by
a developer" to a hardened container stack with automated scanning, build, and
deployment.

Every number below was measured on the running system, not estimated. The
[detailed notes](docs/raw-notes.md) include the things that went wrong, which
are usually more instructive than the things that worked.

## Results

| | Before | After |
|---|---|---|
| Image size | 1.18 GB | **177 MB** |
| Vulnerabilities (HIGH + CRITICAL) | 40 | **25**, none fixable-and-unfixed |
| Hardcoded secrets | 8 in code and git history | **0** |
| Container privileges | root, full capabilities | UID 10001, `CapEff 0000000000000000` |
| Filesystem | writable | read-only + tmpfs |
| Exposed ports | app directly on :8000 | nginx only |
| Deployment | manual | pipeline, pinned to commit SHA |

## Architecture
developer machine GitLab deploy host
───────────────── ────── ───────────
git push ──► gitleaks
build image
trivy scan
push to registry
│
└──► runner ──SSH──► deployer user
│
├─ fetch config at commit
├─ pull pinned image
└─ up -d + health check
Runtime stack: nginx → FastAPI (uvicorn) → Postgres + Redis, all on an isolated
bridge network with only nginx publishing a port.

## What is here

| Path | |
|---|---|
| `Dockerfile` | multi-stage build, non-root, healthcheck |
| `compose.yaml` | structure shared by all environments |
| `compose.dev.yaml` | hot reload, mounted code, exposed db ports |
| `compose.prod.yaml` | registry image, read-only rootfs, resource limits |
| `nginx/nginx.conf` | reverse proxy, rate limiting, security headers |
| `.gitlab-ci.yml` | security → build → scan → publish → deploy |
| `.gitleaks.toml` | custom secret-detection rules |
| `docs/` | detailed engineering notes |

## Running it

```bash
cp .env.example .env

mkdir -p secrets
openssl rand -hex 24 | tr -d '\n' > secrets/db_password.txt
sudo chown 10001:10001 secrets/db_password.txt
chmod 400 secrets/db_password.txt

echo "COMPOSE_FILE=compose.yaml:compose.dev.yaml" >> .env

docker compose up -d --build
curl localhost:8080/ready
```

The chown is not optional — the app runs as UID 10001 and compose bind-mounts
the secret with its host ownership.

## Decisions worth explaining

**Rejected distroless.** It produced a smaller image (102 MB vs 177 MB) but was
built on an older Debian point release, had *more* vulnerabilities (42 vs 25),
and — having no package manager — could not be patched at all. It also broke
`redis` at import and removed any ability to debug inside a container. Smaller
is not automatically better.

**Chose slim over alpine.** Alpine's musl libc means Python packages shipping
compiled wheels often have to build from source. Slower builds, occasional
runtime surprises.

**Explicit overlays instead of `compose.override.yaml`.** The override file
loads automatically, which is convenient locally and dangerous on a server: it
arrives with a git pull and a plain `docker compose up` silently applies
development settings to production.

**Trivy fails only on fixable CRITICALs.** Six of the remaining CVEs are
`will_not_fix` or have no upstream patch. Failing on those would make the
pipeline permanently red, and a permanently red pipeline is one nobody reads.

**The server is told which image to run, never discovers it.** A deploy that
picks "the newest tag" reinvents `latest` and loses the ability to roll back.

## Known limitations

- No TLS — HTTP only, terminating at nginx
- The `deployer` account is in the `docker` group, which is effectively root;
  the isolation is weaker than it appears
- Registry runs over plain HTTP on a LAN, requiring `insecure-registries`
- Trivy re-downloads its vulnerability database on every run
- The health-check loop has not been tested against a deliberate failure
- The pipeline assumes a single Docker-executor runner sharing the host daemon;
  jobs pass images to each other implicitly rather than explicitly, so it will
  not survive a move to docker-in-docker or a multi-runner setup unchanged
- Mounting the host Docker socket into job containers grants those jobs
  effective root on the runner host

## Notes

Detailed write-ups, including the failures: [docs/raw-notes.md](docs/raw-notes.md)
