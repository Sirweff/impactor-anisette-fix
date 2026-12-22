#!/usr/bin/env python3
"""Patch Impactor v2.7.3 to send Anisette authentication headers as HTTP
headers on GrandSlam (gsa.apple.com) login and app-token requests, and to
always refresh Anisette data so one-time anisette values are not reused.

Apple's GSA endpoint currently responds HTTP 503 Service Temporarily Unavailable
when these headers are missing from the request, or when stale/reused anisette
data is sent. With fresh headers it returns the normal plist response.
"""
import os
import sys

ROOT = sys.argv[1]

MARK = "// ANISETTE_HEADERS_PATCH"

LOGIN = os.path.join(ROOT, "crates/plume_core/src/auth/account/login.rs")
TOKEN = os.path.join(ROOT, "crates/plume_core/src/auth/account/token.rs")
ANISETTE = os.path.join(ROOT, "crates/plume_core/src/auth/anisette_data.rs")

ANCHOR = "let mut gsa_headers = HeaderMap::new();"


def insert_block(var_name: str) -> str:
    return (
        "\n        " + MARK + " (Apple GSA returns HTTP 503 without these)\n"
        "        for (k, v) in " + var_name + ".base_headers.iter() {\n"
        "            if let (Ok(name), Ok(value)) = (\n"
        "                reqwest::header::HeaderName::from_bytes(k.as_bytes()),\n"
        "                HeaderValue::from_str(v),\n"
        "            ) {\n"
        "                gsa_headers.insert(name, value);\n"
        "            }\n"
        "        }"
    )


def patch(path, var_name):
    with open(path, encoding="utf-8") as f:
        s = f.read()
    if MARK in s:
        print("already patched:", path)
        return
    idx = s.find(ANCHOR)
    if idx == -1:
        raise SystemExit("anchor not found in " + path)
    if s.find(ANCHOR, idx + 1) != -1:
        raise SystemExit("anchor not unique in " + path)
    end = idx + len(ANCHOR)
    s = s[:end] + insert_block(var_name) + s[end:]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)
    print("patched:", path)


def patch_anisette():
    with open(ANISETTE, encoding="utf-8") as f:
        s = f.read()
    if "ANISETTE_REFRESH_PATCH" in s:
        print("already patched:", ANISETTE)
        return
    old = (
        "    pub fn needs_refresh(&self) -> bool {\n"
        "        let elapsed = self.generated_at.elapsed().unwrap();\n"
        "        elapsed.as_secs() > 60\n"
        "    }"
    )
    new = (
        "    pub fn needs_refresh(&self) -> bool {\n"
        "        // ANISETTE_REFRESH_PATCH: always fetch fresh anisette data (new OTP and\n"
        "        // client time) so Apple GSA never sees reused one-time values (HTTP 503).\n"
        "        let _ = self.generated_at.elapsed();\n"
        "        true\n"
        "    }"
    )
    if old not in s:
        raise SystemExit("needs_refresh block not found in " + ANISETTE)
    s = s.replace(old, new, 1)
    with open(ANISETTE, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)
    print("patched:", ANISETTE)


patch(LOGIN, "anisette")
patch(TOKEN, "valid_anisette")
patch_anisette()
def patch_os_name():
    with open(ANISETTE, encoding="utf-8") as f:
        s = f.read()
    old = "let base_headers = b.provider.get_authentication_headers().await?;"
    new = """let mut base_headers = b.provider.get_authentication_headers().await?;
        // Apple answers HTTP 503 to "macOS;" in the client info
        for v in base_headers.values_mut() {
            *v = v.replace("<macOS;", "<Mac OS X;");
        }"""
    if old not in s:
        raise SystemExit("base_headers line not found in " + ANISETTE)
    with open(ANISETTE, "w", encoding="utf-8", newline="\n") as f:
        f.write(s.replace(old, new, 1))
    print("patched OS name:", ANISETTE)


patch_os_name()
print("OK")
