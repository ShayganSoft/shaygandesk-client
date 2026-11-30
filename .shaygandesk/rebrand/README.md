# Rebrand

This folder turns a RustDesk checkout into ShayganDesk at build time. `main` keeps the upstream source unchanged, so merging a new RustDesk release does not cause conflicts. Only these files need maintenance.

| File | What it does |
|---|---|
| `brand.toml` | Brand values: name, company, bundle id, URL scheme, server, Console URL, links |
| `rebrand.py` | Exact-text patches with expected counts, plus copying the icon files. It is safe to run more than once. |
| `icon/` | Product icon sources, described in the Icons section below. |
| `assets/`, `assets-agent/` | Generated icon files that replace upstream's, at the same relative paths: customer builds and the agent build. |
| `make-icons.py` | Regenerates both icon sets from `icon/` plus the one-colour S from the Shaygan Soft brand pack. Run on a Mac; needs `rsvg-convert`, Pillow and `iconutil`. |
| `leftovers-allow.txt` | Upstream brand strings we accept: tests, comments, Linux-only code, internal identifiers kept on purpose. |

## Build steps

Run these before building.

1. Check out the `libs/hbb_common` submodule:
   ```bash
   git submodule update --init libs/hbb_common
   ```
2. Run the rebrand script with the production server's public key:
   ```bash
   SHAYGANDESK_RS_PUB_KEY="<hbbs id_ed25519.pub>" python3 .shaygandesk/rebrand/rebrand.py
   ```
   - For a local test build without the key, add `--dev`. The upstream key stays in that build, so it will not connect to our server.
   - For staging, also set `SHAYGANDESK_RENDEZVOUS` and `SHAYGANDESK_API`.
   - For the agent build, add `--icons agent`. The default is `customer` (Support and Host).
3. Build as usual.

Each run lists every patch under one of three outcomes:

| Result | Meaning |
|---|---|
| `apply` | The patch was applied in this run. |
| `done` | The patch was already applied earlier; nothing changed. |
| `ERROR drift` | Upstream changed that code. Fix the patch in `rebrand.py`. |

## Icons

The product icon is the official Shaygan Soft S on charcoal, with a small screen overlapping its lower-right corner. This was decided 2026-11-30; the concepts and the reasoning are in the private repository under `design/icon-concepts/`.

| Source | Used for |
|---|---|
| `icon/shaygandesk.svg` | Customer builds, 48 px and up. Volt Lime screen. |
| `icon/shaygandesk-small.svg` | Customer builds, 32 px and below. Same icon without the screen's stand, so it stays clean in the taskbar and tray. |
| `icon/shaygandesk-agent*.svg` | Agent build. Sage screen instead of lime, so staff can tell it apart from the customer app. |
| Brand pack S (one colour) | macOS menu bar and Android notifications, where a screen would not survive at 16 px. |

After changing a source, run `make-icons.py` and commit `assets/` and `assets-agent/`. The designer may refine the artwork (plan step 9) without touching anything else.

## When a sync pull request fails the rebrand check

The workflow `shaygandesk-rebrand-check.yml` runs on every pull request to `main`. It can fail for two reasons.

**Drift.** A patch's old text moved or changed upstream.
1. Find the new location in the upstream diff.
2. Update that patch's `old` text, or its `count`, in `rebrand.py`.

**New leftover.** Upstream added a new `rustdesk.com`, `Purslane` or `carriez` string. Decide which applies:
- If customers would see it or the app would call it, add a patch.
- Otherwise, accept it with:
  ```bash
  python3 .shaygandesk/rebrand/rebrand.py --scan --write-allowlist
  ```
  Run this after applying the rebrand.

## What is intentionally not changed (v1)

- **Build file names.**
  - `rustdesk.exe` and `librustdesk.dll` keep their names inside the build.
  - The installed copy is named after the app (`ShayganDesk.exe`).
  - The download file is renamed by CI.
  - Renaming the binaries touches the portable packer, the MSI and the Flutter runner. That is planned after the first working Windows build.
- **macOS internal identifiers.**
  - The `ORG` value stays `com.carriez`.
  - So do the `com.carriez.<App>_service` launchd labels.
  - The privileged install scripts hard-code them, and the Rust code must match. To be changed and tested once the Mac build host exists.
  - The visible bundle id is `ir.shaygansoft.desk`.
- **Android internal identifiers.**
  - The Kotlin package and `namespace` stay `com.carriez.flutter_hbb`; only `applicationId` changes.
  - JNI symbol names depend on the package.
- **`is_public()`.** It still matches `*.rustdesk.com`. Our hosts are not public RustDesk hosts, which is what we want.
- **The About screen.** It keeps "Based on RustDesk, © Purslane Tech Pte. Ltd." as AGPL credit.
- **Linux, iOS and the legacy Sciter UI** (`src/ui/*.tis`). They are not shipped.

## Not done yet

These come next in plan step 8.

- **Signed build profiles** (Agent / Support / Host), via `SHAYGANDESK_PROFILE` and our own profile-signing key. This needs the key pair from step 6.
- **App theme from the brand pack**, and the Support window (step 9).
- **First real Windows build**, on the office runner (step 7).
  - Check the WiX 8-character name issue.
  - Check that the client makes no network calls to `*.rustdesk.com`.
