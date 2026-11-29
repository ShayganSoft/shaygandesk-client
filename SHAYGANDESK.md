# ShayganDesk client

ShayganDesk is Shaygan Soft's remote-support app. This repository is its client source: a fork of [RustDesk](https://github.com/rustdesk/rustdesk), published under the same licence, [AGPL-3.0](LICENCE).

Owner: mehdirt (Shaygan Soft)

The upstream `README.md` is left unchanged so that merges stay clean. This file describes what is different here.

## Branches

| Branch | Contents |
|---|---|
| `main` | The RustDesk release named in [`.shaygandesk/upstream-tag`](.shaygandesk/upstream-tag), plus ShayganDesk's own commits. Changes arrive only through pull requests. |
| `upstream` | A copy of the latest RustDesk release tag, never edited by hand. It is moved by the sync job. |
| `sync/<tag>` | Created by the sync job: `main` with a new RustDesk release merged in. Opened as an "Update to RustDesk &lt;tag&gt;" pull request. |

## How the branding is applied

Branding is applied at build time by [`.shaygandesk/rebrand/rebrand.py`](.shaygandesk/rebrand/README.md). The upstream source on `main` stays untouched, which keeps merges free of conflicts.

The rebrand changes:
- the name, server, Console URL and links;
- the Windows, macOS and Android identifiers;
- the icons.

The `shaygandesk-rebrand-check.yml` workflow runs on every pull request. It confirms that the rebrand still applies cleanly and that no new RustDesk brand strings have appeared.

## Keeping up with RustDesk

The daily workflow [`shaygandesk-upstream-sync.yml`](.github/workflows/shaygandesk-upstream-sync.yml) does four things:

1. **RustDesk client releases.** When a new release appears, it opens an issue labelled `upstream-release`. It then tries to merge the release into `main`:
   - If the merge is clean, it opens a pull request.
   - If the merge conflicts, it adds `sync-conflict` to the issue, with the list of conflicting files.
2. **RustDesk server releases.** It opens an issue when `rustdesk/rustdesk-server` publishes a version other than [`.shaygandesk/server-tag`](.shaygandesk/server-tag).
3. **Security advisories.** It opens an issue labelled `security` for each new RustDesk security advisory. Security fixes must reach customers within 72 hours.
4. **Upstream workflows.** RustDesk's own workflows are kept disabled here, including any new ones a merge brings in.

A person reviews and merges every sync pull request. Releases then reach customers in stages: office machines first (1–2 days), then pilot customers (about a week), then everyone.

### Setup (once)

The job needs a repository secret named `SYNC_TOKEN`. The built-in `GITHUB_TOKEN` cannot be used for two reasons:
- It cannot push changes to workflow files, and upstream merges sometimes contain them.
- Pull requests it opens do not trigger CI.

Create a fine-grained personal access token with these settings:
- **Resource owner:** ShayganSoft
- **Repository:** only `shaygandesk-client`
- **Read and write:** Contents, Pull requests, Issues, Workflows, Actions
- **Expiry:** 1 year

Store it as `SYNC_TOKEN` in the repository's Actions secrets, then run the workflow once by hand (Actions, then Run workflow).

## Licence

AGPL-3.0, the same as RustDesk. Anyone who receives a ShayganDesk build can get the matching source from this repository. The app's About screen keeps the "Based on RustDesk" credit.

Shaygan Soft's licensed fonts, signing keys, server keys and other secrets are never committed here.
