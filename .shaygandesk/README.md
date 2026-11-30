# .shaygandesk

ShayganDesk-only files. Upstream RustDesk never touches this folder, so it never conflicts on merge.

| File | What |
|---|---|
| `upstream-tag` | RustDesk release tag that `main` is based on. Changed only by sync PRs. |
| `server-tag` | `rustdesk-server` release we run (must match the server image pinned in the private `ShayganSoft/shaygandesk` repo). Bump it in the same change that deploys a new server. |
| `rebrand/` | Build-time rebrand: brand values, patch script, icons. See [rebrand/README.md](rebrand/README.md). |
| `scripts/upstream-sync.sh` | Daily job: release/security alerts and the "Update to RustDesk x.y.z" PR. |
