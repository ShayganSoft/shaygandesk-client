#!/usr/bin/env bash
# Daily upstream sync for the ShayganDesk client fork.
#
#   1. Alert (issue) on new RustDesk client releases, server releases and
#      published security advisories.
#   2. Merge a new client release into a sync/<tag> branch and open a PR to main.
#   3. Keep upstream RustDesk workflows disabled in this repository.
#
# Runs in GitHub Actions (see .github/workflows/shaygandesk-upstream-sync.yml).
# Needs: git, gh, GH_TOKEN with contents/pull-requests/issues/workflows/actions
# write on this repository, and a checkout of main with full history.
#
# DRY_RUN=1 prints what would change instead of changing anything.
set -euo pipefail

UPSTREAM_REPO="rustdesk/rustdesk"
SERVER_REPO="rustdesk/rustdesk-server"
REPO="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY not set}"
DRY_RUN="${DRY_RUN:-0}"
ADVISORY_WINDOW_DAYS=14
OUR_WORKFLOW_PREFIX=".github/workflows/shaygandesk-"

log() { printf '%s\n' "$*" >&2; }

run() {
  if [ "$DRY_RUN" = "1" ]; then log "DRY_RUN: $*"; else "$@"; fi
}

ensure_labels() {
  run gh label create upstream-release --repo "$REPO" --color 5F8B85 --force \
    --description "New RustDesk release"
  run gh label create sync-conflict --repo "$REPO" --color D93F0B --force \
    --description "Upstream merge needs a person"
  run gh label create security --repo "$REPO" --color B60205 --force \
    --description "Security fix: ship within 72 hours"
}

# Print the number of an issue (open or closed) whose title matches exactly.
find_issue() {
  local title="$1"
  gh issue list --repo "$REPO" --state all --limit 20 \
    --search "\"$title\" in:title" --json number,title \
    | jq -r --arg t "$title" '.[] | select(.title == $t) | .number' | head -n1
}

# Open an issue unless one with the same title exists. Print its number.
open_issue_once() {
  local title="$1" body="$2" labels="$3" existing
  existing="$(find_issue "$title")"
  if [ -n "$existing" ]; then
    log "issue exists: #$existing $title"
    printf '%s' "$existing"
    return
  fi
  if [ "$DRY_RUN" = "1" ]; then
    log "DRY_RUN: open issue '$title' [$labels]"
    return
  fi
  gh issue create --repo "$REPO" --title "$title" --body "$body" --label "$labels" \
    | sed -E 's#.*/issues/([0-9]+).*#\1#'
}

looks_like_security() {
  grep -qiE 'security|vulnerab|CVE-|GHSA-|exploit' <<<"$1"
}

check_advisories() {
  local cutoff
  # GNU date on the runner; BSD date fallback for local runs on macOS.
  cutoff="$(date -u -d "-$ADVISORY_WINDOW_DAYS days" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null \
    || date -u -v-"${ADVISORY_WINDOW_DAYS}"d +%Y-%m-%dT%H:%M:%SZ)"
  gh api "repos/$UPSTREAM_REPO/security-advisories?state=published&per_page=50" \
    --jq ".[] | select(.published_at >= \"$cutoff\") | [.ghsa_id, .severity, .html_url, .summary] | @tsv" \
    | while IFS=$'\t' read -r ghsa severity url summary; do
        open_issue_once "Security advisory $ghsa ($severity): $summary" \
          "RustDesk published security advisory [$ghsa]($url), severity **$severity**.

Target: fixed build on all customer machines within 72 hours of publication.

- [ ] Client lead: check whether ShayganDesk is affected
- [ ] Merge or back-port the fix
- [ ] Office machines, then pilot, then everyone (shortened stages)" \
          "security" >/dev/null
      done
}

check_server_release() {
  local pinned latest
  pinned="$(tr -d '[:space:]' < .shaygandesk/server-tag)"
  latest="$(gh api "repos/$SERVER_REPO/releases/latest" --jq .tag_name)"
  log "server: pinned $pinned, latest $latest"
  [ "$latest" = "$pinned" ] && return
  open_issue_once "RustDesk Server $latest released" \
    "\`$SERVER_REPO\` published [$latest](https://github.com/$SERVER_REPO/releases/tag/$latest). We run $pinned.

- [ ] Read the release notes
- [ ] In the private \`ShayganSoft/shaygandesk\` repo, pin the new image digest and add the release hashes to \`server/scripts/verify-image.sh\`
- [ ] Deploy to staging, then production
- [ ] Bump \`.shaygandesk/server-tag\` here" \
    "upstream-release" >/dev/null
}

sync_client_release() {
  local pinned latest notes labels issue branch
  pinned="$(tr -d '[:space:]' < .shaygandesk/upstream-tag)"
  latest="$(gh api "repos/$UPSTREAM_REPO/releases/latest" --jq .tag_name)"
  log "client: pinned $pinned, latest $latest"
  [ "$latest" = "$pinned" ] && return

  notes="$(gh api "repos/$UPSTREAM_REPO/releases/latest" --jq .body)"
  labels="upstream-release"
  looks_like_security "$notes" && labels="upstream-release,security"

  issue="$(open_issue_once "RustDesk $latest released" \
    "RustDesk published [$latest](https://github.com/$UPSTREAM_REPO/releases/tag/$latest). \`main\` is on $pinned.

Changes: https://github.com/$UPSTREAM_REPO/compare/$pinned...$latest

The sync job will open a pull request, or label this issue \`sync-conflict\` if the merge needs a person." \
    "$labels")"

  branch="sync/$latest"
  if git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then
    log "branch $branch already exists; nothing to do"
    return
  fi

  git fetch --no-tags "https://github.com/$UPSTREAM_REPO.git" \
    "refs/tags/$latest:refs/tags/$latest"
  git checkout -B "$branch" origin/main

  if ! git merge --no-ff --no-edit -m "Merge RustDesk $latest" "refs/tags/$latest"; then
    local conflicts
    conflicts="$(git diff --name-only --diff-filter=U | sed 's/^/- `/; s/$/`/')"
    git merge --abort
    log "merge conflict:"$'\n'"$conflicts"
    if [ -n "$issue" ]; then
      run gh issue edit "$issue" --repo "$REPO" --add-label sync-conflict
      run gh issue comment "$issue" --repo "$REPO" --body "Merging $latest into \`main\` conflicts in:

$conflicts

Client lead: merge by hand on a \`$branch\` branch and open the PR."
    fi
    return
  fi

  printf '%s\n' "$latest" > .shaygandesk/upstream-tag
  git add .shaygandesk/upstream-tag
  git diff --cached --quiet || git commit -m "chore: track RustDesk $latest"

  run git push origin "$branch"
  # The upstream branch is a plain mirror of the latest release tag.
  run git push --force origin "refs/tags/$latest^{commit}:refs/heads/upstream"

  local closes=""
  [ -n "$issue" ] && closes="Closes #$issue"
  run gh pr create --repo "$REPO" --base main --head "$branch" \
    --title "Update to RustDesk $latest" \
    --label "$labels" \
    --body "Merges RustDesk [$latest](https://github.com/$UPSTREAM_REPO/releases/tag/$latest) into \`main\` (was $pinned). The merge was clean.

Upstream changes: https://github.com/$UPSTREAM_REPO/compare/$pinned...$latest

Before merging:
- [ ] Read the release notes for anything touching config, branding, updater or network endpoints
- [ ] Rebrand script still applies; Windows, macOS and Android builds pass
- [ ] No traffic to \`*.rustdesk.com\` or GitHub from the test builds
- [ ] Smoke test: attended + unattended session through our server

After merging: office machines (1–2 days), then pilot customers (~1 week), then everyone.

$closes"
}

disable_upstream_workflows() {
  gh api "repos/$REPO/actions/workflows?per_page=100" \
    --jq ".workflows[] | select(.state == \"active\") | select(.path | startswith(\"$OUR_WORKFLOW_PREFIX\") | not) | [.id, .path] | @tsv" \
    | while IFS=$'\t' read -r id path; do
        log "disabling upstream workflow $path"
        run gh api -X PUT "repos/$REPO/actions/workflows/$id/disable" --silent
      done
}

main() {
  cd "$(git rev-parse --show-toplevel)"
  git config user.name "github-actions[bot]"
  git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
  ensure_labels
  disable_upstream_workflows
  check_advisories
  check_server_release
  sync_client_release
}

main "$@"
