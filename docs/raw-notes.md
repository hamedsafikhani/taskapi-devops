# TaskAPI — DevOps Hardening Log

FastAPI service with PostgreSQL and Redis, taken from "code handed over by a
developer" to a hardened, containerised stack. Every number below was measured,
not estimated.

---

## Phase 1 — Secret detection and removal

### Detection

| Method | Findings | Blind spots |
|---|---|---|
| `grep` over working tree | partial | misses git history entirely |
| gitleaks, default rules | 3 | low-entropy passwords, config files |
| gitleaks + custom rules | 8 | — |
| After history rewrite | 0 | — |

The three findings gitleaks caught by default were a GitHub PAT, a Stripe live
key, and a JWT secret. It missed `DB_PASSWORD = "SuperSecret123!"` (entropy too
low to look random), the AWS key (it is the documented example key, which ships
in gitleaks' own allowlist), and the entire `config.ini` — SMTP password and a
Postgres connection string.

### Custom rules — two bugs worth recording

**Wrong capture group.** First version wrapped the *variable name* in parens, so
gitleaks reported `Secret: DB_PASSWORD` instead of the actual password. Fixed
with non-capturing groups `(?:...)` plus an explicit `secretGroup = 1`.

**Non-greedy match truncated passwords.** `([^@\s]+)@` stops at the first `@` —
but strong passwords contain `@`. `Pr0d_P@ss_2024` was reported as `Pr0d_P`.
Fixed with `(\S+)@[\w.-]+`, which runs greedy to the last `@` followed by a host
pattern. The same fix also caught `REDIS_URL` (no username, starts straight
after `//`) once `[^:\s/]*` replaced `[^:\s/]+`.

Findings by iteration: 3 → 7 (wrong secrets) → 6 (regression) → **8, all exact**.

### Pre-commit hook

Runs `gitleaks protect --staged` via Docker before each commit. `protect`
scans only staged changes; `detect` walks the whole history. Two tests:

- Planted `ghp_...` → **blocked**.
- Same commit with `--no-verify` → **went through unchallenged**.

A pre-commit hook is developer assistance, not a control. It runs on a machine
the developer owns and can disable. The real control belongs server-side: CI
pipeline or a push rule.

### History rewrite

`git-filter-repo --replace-text` over 3 commits. Ran `--dry-run` first and
diffed `fast-export.original` against `fast-export.filtered` before committing
to it.

Two guardrails hit along the way, both instructive:
- *dubious ownership* — container runs as root, repo files are UID 1000. Fixed
  with `--user "$(id -u):$(id -g)"` plus `-e HOME=/tmp`, which also keeps any
  written files owned by the right user.
- *refusing to rewrite a non-fresh clone* — filter-repo checks the reflog and
  demands `--force`. Backed the repo up first.

All commit hashes changed; the `origin` remote was removed automatically to
prevent an accidental push of the rewritten history.

**Caveat that matters more than the cleanup:** a committed secret is burned.
Rewriting history does not revoke it. Anyone who cloned earlier still has it.
Rotation at the source is the actual remediation.

### Allowlist

Post-rewrite, gitleaks still reported 3 findings — the `***REMOVED***`
placeholders still match the *shape* of a secret. Left unfixed, this is how CI
noise starts and how real findings get ignored. Added an allowlist for
redaction placeholders and for `.env.example` / `.gitleaks.toml`.

---

## Phase 2 — Dockerfile

| Version | Base | Size | Change |
|---|---|---|---|
| v1 | `python:3.12` | **1.18 GB** | baseline |
| v2 | `python:3.12-slim-bookworm` | **178 MB** | **−85%** |

Six defects in v1: full Debian base, `COPY . .` before `pip install` (any code
change invalidates the dependency layer), no `.dockerignore`, runs as root,
shell-form `CMD`, no healthcheck.

v2: multi-stage build, `.dockerignore`, `--mount=type=cache` for pip, non-root
user (UID 10001), exec-form `CMD`, `HEALTHCHECK`.

**Why slim over alpine:** alpine uses musl instead of glibc, so Python packages
shipping compiled wheels — `psycopg2-binary` here — often have no musl wheel and
must build from source. Slower builds, larger images, occasional runtime
surprises.

Verified in the built image, not assumed:
- `id` → `uid=10001(appuser)` — non-root confirmed.
- `ls -la /app` → no `.git`, no `.env`, no `config.ini`.
- Startup with no env vars → `ConfigError: Missing required environment
  variable: DB_NAME`. Fail-fast works.
- Startup log printed `db_password='***'` — the custom `__repr__` kept the
  password out of the logs, where it would otherwise have been shipped to
  whatever aggregator collects them.
- `Started server process [1]` — uvicorn really is PID 1, so it receives
  SIGTERM directly.

---

## Phase 3 — Compose

Three services on an isolated bridge network: `api`, `db` (postgres:16-alpine),
`cache` (redis:7-alpine).

`depends_on` uses `condition: service_healthy`, not the bare form. The bare form
waits for the container to *start*, not to be *ready* — Postgres takes several
seconds before it accepts connections, so the API would come up first and fail.

Neither `db` nor `cache` publishes a port. Verified:
- `curl localhost:5432` from the host → exit 52, refused.
- `getent hosts db cache` from inside the API → resolves to internal IPs.

Data persists across `docker compose down` / `up` via named volumes.
`down -v` deletes them.

---

## Phase 4 — Vulnerability scanning (Trivy, HIGH + CRITICAL)

| Image | Base | Size | Vulns | App works |
|---|---|---|---|---|
| v2 | slim-bookworm 12.15 | 178 MB | 37 OS (31H/6C) + 3 Python | yes |
| v3 | + patched starlette/fastapi | 178 MB | 37 OS, **0 Python** | yes |
| v4 | + `apt upgrade`, curl removed | 177 MB | **25** (19H/6C) | yes |
| v5 | distroless python3-debian12 | 102 MB | 42 (40H/2C) | **no** |

### Python vulnerabilities (v3)

All three were in `starlette 0.41.3` — a transitive dependency, never chosen
directly. `fastapi 0.115.6` pins `starlette<0.42.0`, while every fixed version
was above it, so starlette could not be bumped alone. Upgrading fastapi to
0.141.1 brought starlette 1.6.0 and cleared all three.

Checked the compatibility range with `md.requires('fastapi')` *before*
upgrading. Blind remediation breaks applications.

Pinned starlette explicitly despite it being transitive, so a later resolve
cannot silently downgrade it again.

**Exploitability assessment** — the number alone means nothing:

| CVE | Attack path | Reachable here? |
|---|---|---|
| CVE-2026-48818 | SSRF via UNC paths in `StaticFiles` | no — not used |
| CVE-2026-54283 | DoS via `request.form()` limits | no — JSON only |
| CVE-2025-62727 | DoS via Range header merging | marginal — no file responses |

### OS vulnerabilities (v4)

`apt-get upgrade -y`, dropped `curl` (healthcheck rewritten against Python's
`urllib`), purged docs and man pages. 37 → 25. Five of the removed findings were
curl and libcurl4 directly; dropping the binary also removes a convenient
download tool for anyone who lands inside the container.

The 6 CRITICALs are unfixable at this base: `zlib` CVE-2023-45853
(`will_not_fix`), `perl-base` CVE-2026-13221, `libsqlite3` CVE-2025-7458 — all
either declined upstream or without a patch.

### Distroless was tried and rejected

Smaller (102 MB) but **worse on every axis that matters**:

- Built on debian **12.13**, two patch releases behind slim's 12.15.
- No package manager, so `apt-get upgrade` — the single change that removed 12
  CVEs in v4 — is impossible. The image cannot be patched at all.
- Broke `redis` at import: `ModuleNotFoundError: No module named
  'async_timeout'`. Distroless is a genuinely different environment; packages
  that make assumptions about it fail there and nowhere else.
- No shell, so no `docker exec` and no in-container debugging.

75 MB saved against 17 more vulnerabilities, a broken app, and no patch path.
Rejected in favour of v4.

The general point: distroless reduces *attack surface* (fewer tools for an
intruder) but does not guarantee *fewer CVEs*. Which matters more depends on the
threat model, and the marketing rarely makes that distinction.

### Runtime hardening (4.4)

| Service | Settings |
|---|---|
| api | `cap_drop: ALL`, `read_only: true` + tmpfs `/tmp`, `no-new-privileges`, 1 CPU / 512M |
| cache | `user: "999:1000"`, `cap_drop: ALL`, `no-new-privileges`, 256M |
| db | `no-new-privileges`, 512M |

Verified: `CapEff: 0000000000000000`, writes to `/` refused, writes to `/tmp`
succeed, app healthy throughout.

`read_only` only worked because `PYTHONDONTWRITEBYTECODE=1` was already set —
without it Python tries to write `.pyc` files and the container fails to start.

**`cap_drop: ALL` broke redis.** Its entrypoint uses `setpriv` to drop from root
to the redis user, which needs `CAP_SETUID`/`CAP_SETGID`:
`setpriv: setresuid failed: Operation not permitted`, then a restart loop. Two
fixes: add those capabilities back, or start the container as the redis user so
no switch is needed. Chose the second — fewer privileges, same outcome.

Postgres deliberately keeps more than the others: its entrypoint chowns the data
directory and needs it writable.

**Hardening is not one-size-fits-all.** Start from the strictest configuration,
observe what breaks, and restore exactly what each service needs — no more. That
is the difference between copying a "secure" compose file and understanding one.

---

## Phase 5 — Operations

### Backups

`pg_dump` via `docker compose exec -T` — the `-T` matters: without it the
output is polluted with TTY control characters and the SQL file is corrupt.

A naive `command > backup.sql` has a trap: the shell creates the output file
*before* running the command, so a failed dump leaves a zero-byte file behind.
A nightly job that only checks for the file's existence will report success
indefinitely. The script writes to a temp file and only promotes it after two
checks: non-empty, and containing pg_dump's completion marker (catches
truncated dumps).

### Restore, actually tested

Restored into a separate `restore_test` database rather than over the live one —
a restore test that goes wrong should not destroy the thing it was protecting.

Verified: schema recreated, `COPY 2` rows returned, and `setval 2` restored the
sequence. That last one is easy to miss: without it the first INSERT after a
restore collides on a duplicate primary key.

### Logging

Docker's default `json-file` driver has **no size limit** — logs grow until the
disk fills. Set `max-size: 10m` / `max-file: 3` per service in compose, which
works regardless of host daemon config.

### Image tagging

Tag format `<version>-<git-sha>` (e.g. `1.0.0-df7f4f7`), plus a moving
`<version>` tag for convenience. No `latest`: it carries no semantic meaning,
makes rollback impossible, and two hosts can run different content while both
reporting the same tag.

`build.sh` refuses to build when `git status --porcelain` is non-empty. A tag
built from uncommitted code lies about its own provenance — three months later
you check out that commit and the code does not match production behaviour.

OCI labels (`org.opencontainers.image.revision`) embed the commit inside the
image, so provenance survives even if tags are lost or reused.

### Registry

Pushed to the GitLab container registry. Two observations worth recording:

- The second tag pushed transferred **zero bytes** (`Layer already exists`) —
  layers are content-addressed, so each is stored once no matter how many tags
  or images reference it.
- Both tags resolved to the same digest. Tags are movable labels; the digest is
  the immutable identity. Production deploys pinned to a digest cannot silently
  change underneath you.

The registry runs plain HTTP, so Docker refused to talk to it
(`server gave HTTP response to HTTPS client`) until it was added to
`insecure-registries`. Acceptable on an isolated LAN, never in production: both
the access token and every image layer cross the network unencrypted.

Logged in with `--password-stdin` rather than `-p`, keeping the token out of
shell history and out of `ps` output. Note that Docker then stores it
base64-encoded — not encrypted — in `~/.docker/config.json`; a credential
helper is the real answer.

## Phase 6 — Docker secrets

Environment variables are visible in `docker inspect` — anyone in the `docker`
group can read the database password without sudo. Fine for config, weak for
secrets. Moved to file-mounted secrets instead.

Generated with `openssl rand -hex 24 | tr -d '\n'`. Two details matter: the
trailing newline must go (it would otherwise become part of the password), and
hex beats base64 here because `+` and `/` cause trouble in SQL, URLs and YAML.

Both Postgres and the app read `<NAME>_FILE` in preference to `<NAME>`, so the
same code works with env vars in development and mounted files in production.

**The finding that cost the most time:** `uid`, `gid` and `mode` in a compose
secrets block are **Swarm-only**. Plain Compose ignores them (with a warning)
and bind-mounts the file with its host ownership. Since the app runs as UID
10001 and the file was owned by 1000 with mode 600, it got
`PermissionError: /run/secrets/db_password`. The fix is to chown the file on
the host — the compose-level options are decorative.

Also relearned that `POSTGRES_PASSWORD` only applies on **first** initialisation.
With an existing volume Postgres logs `Skipping initialization` and keeps the old
password. Rotating means `ALTER USER` against the running database — and the
connection for that has to go over the Unix socket (`local all all trust` in
pg_hba.conf), because TCP requires the password you are trying to change.

Correct rotation order — which we did not follow, and paid for:
1. patch the code, still reading the old password from a file, test
2. change the password in the database
3. update the secret file
4. restart the app

Changing all three at once meant no way to tell which change broke it.

---

## Phase 7 — Environment separation

One compose file cannot serve both environments: development wants mounted code
and hot reload, production wants immutable images and a read-only filesystem.

First attempt used `compose.override.yaml`, which Compose loads **automatically**.
That is convenient locally and dangerous on a server — the file arrives with a
git pull and a plain `docker compose up` silently applies development settings
to production.

Replaced with explicit overlays:

compose.yaml structure shared by every environment
compose.dev.yaml build, mounted code, --reload, exposed db/cache ports
compose.prod.yaml image from registry, read_only, resource limits, port 80
Selection lives in `COMPOSE_FILE` inside `.env` — a file that is never
committed, so development settings cannot reach production by accident.

Used a YAML anchor (`x-logging: &default-logging`) to collapse four identical
logging blocks into one definition.

**Compose precedence, learned the hard way:** an explicit `-f` on the command
line **overrides** `COMPOSE_FILE`. Having `export COMPOSE_FILE=...` next to
`docker compose -f compose.yaml pull` meant the overlay was silently ignored,
producing `service "api" has neither an image nor a build context`. Both lines
were individually correct; together they contradicted. Use `-f` everywhere or
nowhere.

---

## Phase 8 — Reverse proxy

Uvicorn was directly exposed. `curl -sD -` returned `server: uvicorn`, which
tells any scanner exactly what to probe for.

Put nginx in front, then removed the app's published port entirely — nginx is
now the only way in. Verified: `curl localhost:8000` refused, `curl
localhost:8080` works.

Configuration built up in layers rather than pasted whole:

| Layer | Purpose |
|---|---|
| `proxy_pass` | the actual proxying, resolving `api` via Docker DNS |
| `X-Real-IP` / `X-Forwarded-For` | preserve the caller's address |
| `proxy_http_version 1.1` | keepalive to upstream; without it requests arrive as HTTP/1.0 |
| `server_tokens off` | stop advertising the nginx version |
| `limit_req` 10r/s burst 20 | rate limiting before requests reach Python |
| `client_body_timeout 10s` | drops slow clients — the Slowloris defence |
| security headers | nosniff, DENY framing, no referrer |

Added a temporary `/whoami` endpoint to prove the headers actually arrive:
client: 172.21.0.5 (nginx — the real TCP peer)
x_real_ip: 172.21.0.1 (the caller)
x_forwarded_for: 172.21.0.1
x_forwarded_proto: http
host: localhost
Uvicorn ignores these headers unless started with `--proxy-headers
--forwarded-allow-ips "*"`. The wildcard is only safe **because** the app's port
is unpublished — otherwise anyone could connect directly and forge an
`X-Real-IP`. The two decisions depend on each other.

Behind a proxy, never trust `request.client.host`.

---

## Phase 9 — CI/CD

Pipeline: `security → build → scan → publish → deploy`.

Secret scanning runs first because it is cheap and everything after it is
pointless if a secret is present. Trivy runs twice: once reporting everything
with `--exit-code 0`, once failing the build on CRITICAL **with
`--ignore-unfixed`**. Without that flag the pipeline would be permanently red
over the six unfixable CVEs, and a permanently red pipeline is one nobody reads.

This is also where the phase 1 point about client-side controls finally landed.
`git push --force-with-lease` was rejected by GitLab:
GitLab: You are not allowed to force push code to a protected branch
No client-side flag gets around that. A pre-commit hook asks nicely; a protected
branch does not.

### Deploy

Runner → SSH → dedicated `deployer` user → `docker compose`.

The `deployer` account exists so the CI key is not the personal key. Being in
the `docker` group is effectively root, so the isolation is weaker than it
looks — worth stating rather than pretending otherwise.

Two credentials, deliberately different:
- **Deploy Token** (`read_registry` only) so the server can pull images
- **Deploy Key** (read-only) so the server can fetch compose files

Neither can write anything.

Config files come from `git checkout FETCH_HEAD -- compose.yaml
compose.prod.yaml nginx/` pinned to the pipeline's own commit — so the config
matches the image exactly, and `.env` and `secrets/` are untouched because they
are not in the checkout path list. The nobody-edits-files-on-the-server rule is
what makes this work; without it no layout survives.

The image tag is written **to** the server by the pipeline, never discovered by
it. A server that picks "the newest tag" reinvents `latest` and loses rollback.

### Things that went wrong

**Wrong host.** `DEPLOY_HOST` pointed at the GitLab machine rather than the
deploy target. Several rounds of SSH debugging for a problem that was one
`hostname -I` away. Confirm which machine is which before configuring anything.

**File-type CI variables lose the trailing newline.** OpenSSH will not parse a
key without it: `error in libcrypto`. Fixed by appending `\n` after copying.

**`ssh-agent` does not survive between script lines.** GitLab runs each line in
a separate shell, so `SSH_AUTH_SOCK` was gone by the time `ssh` ran — and the
symptom was `Failed password` in auth.log, not a key error, because ssh had
quietly fallen back. Dropped the agent and passed `-i` directly.

**Always set `BatchMode=yes`** in automation. Without it a failed key auth hangs
waiting for a password until timeout, and the error tells you nothing.

**Heredoc variable expansion has two layers.** Variables that must resolve in CI
versus on the server need separating: `<< 'ENDSSH'` (quoted) sends the body
untouched, and the values needed remotely are passed as
`VAR='$CI_VAR' bash -s`.

**Docker credentials are per-user.** `docker login` as one user leaves nothing
for another — `sudo -u deployer -H` (the `-H` matters) or the pull fails with
`denied: access forbidden`.

### Health verification

`docker compose up -d` returns success when containers are *created*, not when
the app *works*. Added a loop polling `/ready` — the readiness endpoint, not
liveness, because it confirms Postgres and Redis are actually reachable — and
failing the job with logs attached if it never comes up.

That check caught its own regression: after nginx took over, the loop was still
polling port 8000, which no longer exists.

---

## Open items

- TLS termination (self-signed for practice, Let's Encrypt for real)
- Trivy DB caching — the scan job is slow on every run
- Negative test for the health loop: break `.env` deliberately, confirm the
  deploy actually goes red. An untested check is not a check.


---

## The assumption nobody wrote down

`build-image` and `push-image` are separate jobs in separate containers, so by
rights the second should not be able to see what the first built. It works only
because the runner mounts the host's Docker socket into every job — all of them
are driving the same daemon, and the image never leaves the host.

Nothing in the pipeline said so. It was decided when the runner was registered,
in a file that is not in the repository, and the pipeline silently depends on it.

Under a docker-in-docker executor, or across more than one runner, `push-image`
would fail with `No such image` and the cause would be nowhere in the project.

Two costs come with that socket mount, both worth stating plainly rather than
discovering later:

- any job that runs on this runner has effective root on the host, since it can
  start a privileged container mounting anything
- every pipeline leaves an image behind on the host, so disk usage grows without
  a prune step

Found this by being asked how the two jobs share an image — a question the
project could not answer from its own documentation.
