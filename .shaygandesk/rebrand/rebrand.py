#!/usr/bin/env python3
"""Apply ShayganDesk branding to a RustDesk checkout at build time.

`main` keeps upstream source untouched, which keeps upstream merges free of
conflicts. CI runs this script right before building. Each patch is an exact
text replacement with an expected count:

* old text found the expected number of times: replaced
* old text gone and new text present: already applied (re-runs are safe)
* anything else: upstream moved the code, so the script fails and names the
  patch. A person updates it in the sync pull request.

Usage (from the repository root):

    python3 .shaygandesk/rebrand/rebrand.py            # apply (needs pub_key)
    python3 .shaygandesk/rebrand/rebrand.py --dev      # allow a missing pub_key
    python3 .shaygandesk/rebrand/rebrand.py --check    # verify only, no writes
    python3 .shaygandesk/rebrand/rebrand.py --icons agent   # agent build icon set
    python3 .shaygandesk/rebrand/rebrand.py --profile support      # rebrand for one build
    python3 .shaygandesk/rebrand/rebrand.py --print-profile support  # JSON for SHAYGANDESK_PROFILE
    python3 .shaygandesk/rebrand/rebrand.py --scan     # list leftover upstream brand strings

Needs Python 3.11+ (tomllib) and the libs/hbb_common submodule checked out.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
ICON_SETS = {"customer": HERE / "assets", "agent": HERE / "assets-agent"}
ALLOWLIST = HERE / "leftovers-allow.txt"
PROFILES = HERE / "profiles"
# Which icon set each build uses.
PROFILE_ICONS = {"agent": "agent", "support": "customer", "host": "customer"}
# Top-level profile keys the client reads as hard settings (config.rs).
HARD_KEYS = {"conn-type", "disable-tcp-listen", "disable-settings", "disable-ab",
             "disable-account", "disable-installation"}
# Every profile must lock these to our server, so nothing at runtime can move it.
PINNED = ("custom-rendezvous-server", "relay-server", "key", "api-server")

ENV_OVERRIDES = {
    "SHAYGANDESK_RENDEZVOUS": ("server", "rendezvous"),
    "SHAYGANDESK_RS_PUB_KEY": ("server", "pub_key"),
    "SHAYGANDESK_API": ("server", "api"),
}


@dataclass(frozen=True)
class Patch:
    path: str
    old: str
    new: str
    count: int = 1
    # Patches that need the server public key are skipped in --dev mode.
    needs_key: bool = False


def p(path: str, old: str, new: str, count: int = 1, needs_key: bool = False) -> Patch:
    return Patch(path, old, new, count, needs_key)


HBB = "libs/hbb_common/src"
DART = "flutter/lib"

# @@section.key@@ placeholders are filled from brand.toml. Plain replace is
# used instead of str.format because the patched code is full of braces.
PATCHES: list[Patch] = [
    # --- identity and servers (hbb_common submodule) ---
    p(f"{HBB}/config.rs",
      'pub static ref APP_NAME: RwLock<String> = RwLock::new("RustDesk".to_owned());',
      'pub static ref APP_NAME: RwLock<String> = RwLock::new("@@app.name@@".to_owned());'),
    p(f"{HBB}/config.rs",
      'pub const RENDEZVOUS_SERVERS: &[&str] = &["rs-ny.rustdesk.com"];',
      'pub const RENDEZVOUS_SERVERS: &[&str] = &["@@server.rendezvous@@"];'),
    p(f"{HBB}/config.rs",
      'pub const RS_PUB_KEY: &str = "OeVuKk5nlHiXp+APNn0Y3pC1Iwpwn44JGqrQCsWqmBw=";',
      'pub const RS_PUB_KEY: &str = "@@server.pub_key@@";',
      needs_key=True),
    p(f"{HBB}/config.rs",
      'pub const LINK_DOCS_HOME: &str = "https://rustdesk.com/docs/en/";',
      'pub const LINK_DOCS_HOME: &str = "@@links.docs@@";'),
    p(f"{HBB}/config.rs",
      'pub const LINK_DOCS_X11_REQUIRED: &str = "https://rustdesk.com/docs/en/manual/linux/#x11-required";',
      'pub const LINK_DOCS_X11_REQUIRED: &str = "@@links.docs@@";'),
    p(f"{HBB}/lib.rs",
      'const URL: &str = "https://api.rustdesk.com/version/latest";',
      'const URL: &str = "@@links.update_api@@";'),

    # --- Console (API server) default ---
    p("src/common.rs",
      '"https://admin.rustdesk.com".to_owned()',
      '"@@server.api@@".to_owned()'),

    # --- links in the Flutter UI ---
    p(f"{DART}/common.dart",
      "launchUrl(Uri.parse('https://rustdesk.com'));",
      "launchUrl(Uri.parse('@@links.website@@'));"),
    p(f"{DART}/desktop/pages/connection_page.dart",
      'const url = "https://rustdesk.com/pricing";',
      'const url = "@@links.website@@";'),
    p(f"{DART}/desktop/pages/desktop_home_page.dart",
      "Uri.parse('https://rustdesk.com/download')",
      "Uri.parse('@@links.download@@')"),
    p(f"{DART}/desktop/pages/desktop_home_page.dart",
      "'https://github.com/rustdesk/rustdesk/releases/tag/${bind.mainGetNewVersion()}'",
      "'@@links.download@@'"),
    p(f"{DART}/desktop/pages/desktop_setting_page.dart",
      "launchUrlString('https://rustdesk.com/privacy.html');",
      "launchUrlString('@@links.privacy@@');"),
    p(f"{DART}/desktop/pages/desktop_setting_page.dart",
      "launchUrlString('https://rustdesk.com');",
      "launchUrlString('@@links.website@@');"),
    p(f"{DART}/desktop/pages/install_page.dart",
      "'https://rustdesk.com/privacy.html'",
      "'@@links.privacy@@'",
      count=2),
    p(f"{DART}/mobile/pages/connection_page.dart",
      "final url = 'https://rustdesk.com/download';",
      "final url = '@@links.download@@';"),
    p(f"{DART}/mobile/pages/settings_page.dart",
      "const url = 'https://rustdesk.com/';",
      "const url = '@@links.website@@';",
      count=2),
    p(f"{DART}/mobile/pages/settings_page.dart",
      "Text('rustdesk.com',",
      "Text('@@links.website_host@@',",
      count=2),
    p(f"{DART}/mobile/pages/settings_page.dart",
      "launchUrlString('https://rustdesk.com/privacy.html'),",
      "launchUrlString('@@links.privacy@@'),"),
    # About screen: our name first, upstream copyright kept (AGPL credit).
    p(f"{DART}/desktop/pages/desktop_setting_page.dart",
      "'Copyright © ${DateTime.now().toString().substring(0, 4)} Purslane Tech Pte. Ltd.\\n$license',",
      "'Copyright © ${DateTime.now().toString().substring(0, 4)} @@app.company@@. "
      "Based on RustDesk, © Purslane Tech Pte. Ltd. (AGPL-3.0)\\n$license',"),
    p(f"{DART}/mobile/pages/home_page.dart",
      'fakelink = "rustdesk://${list.join(s)}";',
      'fakelink = "@@app.url_scheme@@://${list.join(s)}";'),

    # --- Windows ---
    p("flutter/windows/runner/Runner.rc",
      'VALUE "CompanyName", "Purslane Tech Pte. Ltd." "\\0"',
      'VALUE "CompanyName", "@@app.company@@" "\\0"'),
    p("flutter/windows/runner/Runner.rc",
      'VALUE "FileDescription", "RustDesk Remote Desktop" "\\0"',
      'VALUE "FileDescription", "@@app.description@@" "\\0"'),
    p("flutter/windows/runner/Runner.rc",
      'VALUE "LegalCopyright", "Copyright © 2026 Purslane Tech Pte. Ltd. All rights reserved." "\\0"',
      'VALUE "LegalCopyright", "@@app.copyright@@" "\\0"'),
    p("flutter/windows/runner/Runner.rc",
      'VALUE "ProductName", "RustDesk" "\\0"',
      'VALUE "ProductName", "@@app.name@@" "\\0"'),
    p("flutter/windows/runner/main.cpp",
      'std::wstring app_name = L"RustDesk";',
      'std::wstring app_name = L"@@app.name@@";'),
    p("Cargo.toml",
      'description = "RustDesk Remote Desktop"',
      'description = "@@app.description@@"'),
    p("Cargo.toml",
      'LegalCopyright = "Copyright © 2026 Purslane Tech Pte. Ltd. All rights reserved."',
      'LegalCopyright = "@@app.copyright@@"'),
    p("Cargo.toml",
      'ProductName = "RustDesk"',
      'ProductName = "@@app.name@@"'),
    p("Cargo.toml",
      'FileDescription = "RustDesk Remote Desktop"',
      'FileDescription = "@@app.description@@"'),
    p("Cargo.toml",
      'name = "RustDesk"\nidentifier = "com.carriez.rustdesk"',
      'name = "@@app.name@@"\nidentifier = "@@app.bundle_id@@"'),
    # Portable single-exe wrapper: this is the "ShayganDesk Support" file
    # customers download, so its file properties matter most.
    p("libs/portable/Cargo.toml",
      'LegalCopyright = "Copyright © 2026 Purslane Tech Pte. Ltd. All rights reserved."',
      'LegalCopyright = "@@app.copyright@@"'),
    p("libs/portable/Cargo.toml",
      'ProductName = "RustDesk"',
      'ProductName = "@@app.name@@"'),
    p("libs/portable/Cargo.toml",
      'FileDescription = "RustDesk Remote Desktop"',
      'FileDescription = "@@app.description@@"'),
    p("res/msi/Package/Fragments/AddRemoveProperties.wxs",
      'Value="https://github.com/rustdesk/rustdesk"',
      'Value="@@links.website@@"',
      count=5),
    p("res/msi/preprocess.py",
      '"--app-name", type=str, default="RustDesk",',
      '"--app-name", type=str, default="@@app.name@@",'),
    p("res/msi/preprocess.py",
      'default="Purslane Tech Pte. Ltd.",',
      'default="@@app.company@@",'),
    p("res/msi/preprocess.py",
      '"v": "https://github.com/rustdesk/rustdesk",',
      '"v": "@@links.website@@",',
      count=2),
    p("res/msi/preprocess.py",
      '"v": "https://github.com/rustdesk/rustdesk/issues/",',
      '"v": "@@links.docs@@",'),

    # --- macOS ---
    # ORG (config directory) and the com.carriez. launchd label prefix stay:
    # the privileged install scripts hard-code both and must match. Changing
    # them is tracked for when the Mac build host exists.
    p("flutter/macos/Runner/Configs/AppInfo.xcconfig",
      "PRODUCT_NAME = RustDesk",
      "PRODUCT_NAME = @@app.name@@"),
    p("flutter/macos/Runner/Configs/AppInfo.xcconfig",
      "PRODUCT_BUNDLE_IDENTIFIER = com.carriez.flutterHbb",
      "PRODUCT_BUNDLE_IDENTIFIER = @@app.bundle_id@@"),
    p("flutter/macos/Runner/Configs/AppInfo.xcconfig",
      "PRODUCT_COPYRIGHT = Copyright © 2026 Purslane Tech Pte. Ltd. All rights reserved.",
      "PRODUCT_COPYRIGHT = @@app.copyright@@"),
    p("flutter/macos/Runner.xcodeproj/project.pbxproj",
      "PRODUCT_BUNDLE_IDENTIFIER = com.carriez.rustdesk;",
      "PRODUCT_BUNDLE_IDENTIFIER = @@app.bundle_id@@;",
      count=3),
    p("flutter/macos/Runner/Info.plist",
      "<string>com.carriez.rustdesk</string>",
      "<string>@@app.bundle_id@@</string>"),
    p("flutter/macos/Runner/Info.plist",
      "\t\t\t\t<string>rustdesk</string>",
      "\t\t\t\t<string>@@app.url_scheme@@</string>"),

    # --- Android ---
    # Only applicationId changes; the Kotlin package and namespace stay
    # com.carriez.flutter_hbb to keep the diff small.
    p("flutter/android/app/build.gradle",
      'applicationId "com.carriez.flutter_hbb"',
      'applicationId "@@app.bundle_id@@"'),
    p("flutter/android/app/src/main/AndroidManifest.xml",
      'android:label="RustDesk"',
      'android:label="@@app.name@@"'),
    p("flutter/android/app/src/main/AndroidManifest.xml",
      'android:label="RustDesk Input"',
      'android:label="@@app.name@@ Input"'),
    p("flutter/android/app/src/main/AndroidManifest.xml",
      '<data android:scheme="rustdesk" />',
      '<data android:scheme="@@app.url_scheme@@" />'),
    p("flutter/android/app/src/main/res/values/strings.xml",
      '<string name="app_name">RustDesk</string>',
      '<string name="app_name">@@app.name@@</string>'),
    p("flutter/android/app/src/main/res/values/ic_launcher_background.xml",
      '<color name="ic_launcher_background">#ffffff</color>',
      '<color name="ic_launcher_background">#1E1E1E</color>'),

    # --- build profiles (Agent / Support / Host) ---
    # The profile JSON is baked in at compile time via SHAYGANDESK_PROFILE.
    # With it, the client ignores custom.txt files and runtime config strings
    # (upstream trusts any custom.txt signed by RustDesk's own key) and never
    # takes a server from the exe file name.
    p("src/common.rs",
      'pub fn load_custom_client() {\n'
      '    #[cfg(debug_assertions)]\n',
      'pub fn load_custom_client() {\n'
      '    // ShayganDesk: the build-time profile wins; custom.txt files are ignored.\n'
      '    if let Some(profile) = option_env!("SHAYGANDESK_PROFILE") {\n'
      '        apply_custom_client(profile.as_bytes());\n'
      '        return;\n'
      '    }\n'
      '    #[cfg(debug_assertions)]\n'),
    p("src/common.rs",
      'pub fn read_custom_client(config: &str) {\n'
      '    let Ok(data) = decode64(config) else {\n',
      'pub fn read_custom_client(config: &str) {\n'
      '    // ShayganDesk: runtime config strings are ignored when a profile is baked in.\n'
      '    if let Some(profile) = option_env!("SHAYGANDESK_PROFILE") {\n'
      '        apply_custom_client(profile.as_bytes());\n'
      '        return;\n'
      '    }\n'
      '    let Ok(data) = decode64(config) else {\n'),
    p("src/common.rs",
      '        log::error!("Failed to dec custom client config");\n'
      '        return;\n'
      '    };\n'
      '    let Ok(mut data) =\n'
      '        serde_json::from_slice::<std::collections::HashMap<String, serde_json::Value>>(&data)\n',
      '        log::error!("Failed to dec custom client config");\n'
      '        return;\n'
      '    };\n'
      '    apply_custom_client(&data);\n'
      '}\n'
      '\n'
      'fn apply_custom_client(data: &[u8]) {\n'
      '    let Ok(mut data) =\n'
      '        serde_json::from_slice::<std::collections::HashMap<String, serde_json::Value>>(data)\n'),
    p("src/platform/windows.rs",
      'pub fn get_license_from_exe_name() -> ResultType<CustomServer> {\n'
      '    let mut exe',
      'pub fn get_license_from_exe_name() -> ResultType<CustomServer> {\n'
      '    // ShayganDesk: never take a server from the exe file name.\n'
      '    if option_env!("SHAYGANDESK_PROFILE").is_some() {\n'
      '        bail!("server settings from the exe name are disabled");\n'
      '    }\n'
      '    let mut exe'),
]

# Patterns for --scan: upstream brand strings that should not ship.
LEFTOVER_PATTERNS = [
    r"rustdesk\.com",
    r"github\.com/rustdesk/",
    r"Purslane",
    r"carriez",
]
# Not shipped in any Windows, macOS or Android build, or not code.
LEFTOVER_EXCLUDES = [
    ":!*.md", ":!docs/", ":!fastlane/", ":!flatpak/", ":!appimage/",
    ":!res/*.spec", ":!res/rpm*", ":!res/pacman_install", ":!res/PKGBUILD",
    ":!res/DEBIAN/", ":!res/vcpkg/", ":!.github/", ":!src/lang/",
    ":!*.lock", ":!.shaygandesk/",
]


class RebrandError(Exception):
    pass


def load_brand() -> dict:
    with open(HERE / "brand.toml", "rb") as f:
        brand = tomllib.load(f)
    for env, (section, key) in ENV_OVERRIDES.items():
        if os.environ.get(env):
            brand[section][key] = os.environ[env]
    website = brand["links"]["website"]
    brand["links"]["website_host"] = re.sub(r"^https?://", "", website).rstrip("/")
    return brand


def fill(text: str, brand: dict) -> str:
    def sub(m: re.Match) -> str:
        section, key = m.group(1), m.group(2)
        try:
            value = brand[section][key]
        except KeyError:
            raise RebrandError(f"brand.toml has no {section}.{key}")
        if '"' in value or "\n" in value:
            raise RebrandError(f"{section}.{key} must not contain quotes or newlines")
        return value

    return re.sub(r"@@(\w+)\.(\w+)@@", sub, text)


def apply_patches(brand: dict, write: bool, dev: bool) -> list[str]:
    problems: list[str] = []
    key_missing = not brand["server"]["pub_key"]
    if key_missing and not dev:
        problems.append(
            "server.pub_key is empty: set it in brand.toml or SHAYGANDESK_RS_PUB_KEY, "
            "or pass --dev for a local test build"
        )
    for patch in PATCHES:
        label = f"{patch.path}: {patch.old[:60]!r}"
        if patch.needs_key and key_missing:
            print(f"skip   {label} (no pub_key, --dev)")
            continue
        path = ROOT / patch.path
        if not path.is_file():
            problems.append(f"missing file {patch.path}")
            continue
        text = path.read_text(encoding="utf-8")
        new = fill(patch.new, brand)
        n_old, n_new = text.count(patch.old), text.count(new)
        if n_old == patch.count:
            if write:
                path.write_text(text.replace(patch.old, new), encoding="utf-8")
            print(f"apply  {label}")
        elif n_old == 0 and n_new >= patch.count:
            print(f"done   {label}")
        else:
            problems.append(
                f"drift  {label}: expected {patch.count}, found {n_old} (new text {n_new})"
            )
    return problems


def known_option_keys() -> set[str]:
    """Option names the client understands, from upstream's key lists."""
    consts: dict[str, str] = {}
    for f in ("libs/base/src/config/keys.rs", f"{HBB}/config.rs"):
        consts.update(re.findall(r'pub const (OPTION_\w+): &str =\s*"([^"]+)"',
                                 (ROOT / f).read_text(encoding="utf-8")))
    src = (ROOT / "libs/base/src/config/keys.rs").read_text(encoding="utf-8")
    keys: set[str] = set()
    for arr in ("KEYS_DISPLAY_SETTINGS", "KEYS_LOCAL_SETTINGS", "KEYS_SETTINGS",
                "KEYS_BUILDIN_SETTINGS"):
        m = re.search(r"pub const " + arr + r"\b[^=]*=\s*&?\[(.*?)\];", src, re.S)
        if not m:
            raise RebrandError(f"cannot find {arr} in libs/base/src/config/keys.rs")
        for name in re.findall(r"(OPTION_\w+)", m.group(1)):
            if name not in consts:
                raise RebrandError(f"cannot resolve {name} (upstream renamed it?)")
            keys.add(consts[name].replace("_", "-"))
    return keys


def load_profile(name: str, brand: dict, dev: bool) -> str:
    """Validate a profile and return it as compact JSON with brand values filled."""
    path = PROFILES / f"{name}.json"
    if not path.is_file():
        raise RebrandError(f"no profile {name}: expected {path.relative_to(ROOT)}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    profile = {k: v for k, v in raw.items() if not k.startswith("_")}
    known = known_option_keys()
    errors: list[str] = []
    for k, v in profile.items():
        if k in ("default-settings", "override-settings"):
            if not isinstance(v, dict):
                errors.append(f"{k} must be an object")
                continue
            for k2, v2 in v.items():
                if k2.replace("_", "-") not in known:
                    errors.append(f"unknown option {k}.{k2}")
                if not isinstance(v2, str):
                    errors.append(f"{k}.{k2} must be a string")
        elif k not in HARD_KEYS:
            errors.append(f"unknown top-level key {k}")
        elif not isinstance(v, str):
            errors.append(f"{k} must be a string")
    if profile.get("conn-type") not in ("incoming", "outgoing"):
        errors.append("conn-type must be incoming or outgoing")
    override = profile.get("override-settings", {})
    for k in PINNED:
        if k not in override:
            errors.append(f"override-settings.{k} must be set (server lock)")
    if errors:
        raise RebrandError(f"profile {name}: " + "; ".join(errors))
    if not brand["server"]["pub_key"]:
        if not dev:
            raise RebrandError("server.pub_key is empty; pass --dev for a local test build")
        override.pop("key", None)
    filled = json.loads(fill(json.dumps(profile), brand))
    return json.dumps(filled, separators=(",", ":"), ensure_ascii=False)


def copy_assets(assets: Path, write: bool) -> list[str]:
    problems: list[str] = []
    if not assets.is_dir():
        return [f"icon set missing: {assets.relative_to(ROOT)}"]
    for src in sorted(assets.rglob("*")):
        if not src.is_file() or src.name.startswith("."):
            continue
        rel = src.relative_to(assets)
        dst = ROOT / rel
        if not dst.is_file():
            problems.append(f"asset target gone upstream: {rel}")
            continue
        if dst.read_bytes() == src.read_bytes():
            print(f"done   asset {rel}")
            continue
        if write:
            shutil.copyfile(src, dst)
        print(f"apply  asset {rel}")
    return problems


def git_grep(pattern: str) -> list[str]:
    cmd = ["git", "-C", str(ROOT), "grep", "-n", "-I", "--recurse-submodules",
           "-E", pattern, "--", "."] + LEFTOVER_EXCLUDES
    out = subprocess.run(cmd, capture_output=True, text=True)
    if out.returncode not in (0, 1):
        raise RebrandError(out.stderr.strip())
    return [line for line in out.stdout.splitlines() if line]


def leftover_key(hit: str) -> str:
    # "path:line:text" -> "path<TAB>text"; line numbers move between releases.
    path, _, rest = hit.partition(":")
    _, _, text = rest.partition(":")
    return f"{path}\t{text.strip()}"


def scan(write_allowlist: bool) -> list[str]:
    keys = sorted({leftover_key(h) for pat in LEFTOVER_PATTERNS for h in git_grep(pat)})
    if write_allowlist:
        header = (
            "# Upstream brand strings accepted in the rebranded tree: tests, code\n"
            "# comments, Linux-only paths, internal identifiers kept on purpose.\n"
            "# Format: path<TAB>line text. Regenerate with --scan --write-allowlist\n"
            "# after review; a new entry in a sync PR diff needs a look.\n"
        )
        ALLOWLIST.write_text(header + "\n".join(keys) + "\n", encoding="utf-8")
        print(f"wrote {len(keys)} entries to {ALLOWLIST.relative_to(ROOT)}")
        return []
    allowed = set()
    if ALLOWLIST.is_file():
        allowed = {
            line for line in ALLOWLIST.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#")
        }
    new = [k for k in keys if k not in allowed]
    for k in new:
        print(f"leftover  {k}")
    print(f"{len(keys)} brand strings found, {len(keys) - len(new)} allowed, {len(new)} new")
    return [f"{len(new)} leftover upstream brand strings (see above)"] if new else []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="verify only, write nothing")
    ap.add_argument("--dev", action="store_true", help="allow an empty server.pub_key")
    ap.add_argument("--scan", action="store_true", help="report leftover brand strings")
    ap.add_argument("--icons", choices=sorted(ICON_SETS),
                    help="icon set: customer (Support, Host) or agent; default follows --profile")
    ap.add_argument("--profile", choices=sorted(PROFILE_ICONS),
                    help="build to rebrand for; picks the icon set and checks the profile")
    ap.add_argument("--print-profile", choices=sorted(PROFILE_ICONS), metavar="NAME",
                    help="print the profile JSON for SHAYGANDESK_PROFILE and exit")
    ap.add_argument("--write-allowlist", action="store_true",
                    help="with --scan: accept every current hit")
    args = ap.parse_args()

    if not (ROOT / f"{HBB}/config.rs").is_file():
        print("libs/hbb_common is not checked out: git submodule update --init libs/hbb_common")
        return 2

    try:
        problems: list[str] = []
        if args.print_profile:
            print(load_profile(args.print_profile, load_brand(), args.dev))
            return 0
        if args.scan:
            problems += scan(args.write_allowlist)
        else:
            brand = load_brand()
            problems += apply_patches(brand, write=not args.check, dev=args.dev)
            if args.check:
                # Both icon sets must still match upstream file paths, and every
                # profile must be valid.
                for assets in ICON_SETS.values():
                    problems += copy_assets(assets, write=False)
                for name in sorted(PROFILE_ICONS):
                    load_profile(name, brand, dev=True)
                    print(f"ok     profile {name}")
            else:
                icons = args.icons or PROFILE_ICONS.get(args.profile, "customer")
                problems += copy_assets(ICON_SETS[icons], write=True)
                if args.profile:
                    load_profile(args.profile, brand, args.dev)
                    print(f"ok     profile {args.profile}; now export SHAYGANDESK_PROFILE "
                          f"from --print-profile {args.profile} and build")
    except RebrandError as e:
        problems = [str(e)]

    for prob in problems:
        print(f"ERROR  {prob}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
