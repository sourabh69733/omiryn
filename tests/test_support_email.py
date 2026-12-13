"""The support address lives in one place: apps/shared/support.ts."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Built from parts so this file does not match itself.
PERSONAL_ADDRESS = "sourabhsahu69733" + "@" + "gmail.com"
ALLOWED = {"scripts/gcp/gcp-env.example"}  # admin login list, not a support address


def _tracked_files(*folders: str) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", *folders],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [line for line in out.splitlines() if line]


def test_personal_address_not_in_shipped_code():
    found = []
    for name in _tracked_files("apps", "src"):
        if name in ALLOWED or "/dist/" in name or "node_modules/" in name:
            continue
        path = ROOT / name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if PERSONAL_ADDRESS in text:
            found.append(name)
    assert found == []


def test_support_address_set_in_one_place():
    shared = (ROOT / "apps/shared/support.ts").read_text(encoding="utf-8")
    assert 'export const SUPPORT_EMAIL = "hello@omiryn.com";' in shared
    others = [
        name
        for name in _tracked_files("apps", "src")
        if name != "apps/shared/support.ts"
        and not name.endswith((".test.ts", ".test.tsx"))
        and (ROOT / name).is_file()
        and "hello@omiryn.com" in (ROOT / name).read_text(encoding="utf-8", errors="ignore")
    ]
    assert others == []


def test_landing_contact_uses_placeholder():
    html = (ROOT / "apps/landing/contact.html").read_text(encoding="utf-8")
    assert 'href="mailto:%SUPPORT_EMAIL%">%SUPPORT_EMAIL%</a>' in html
    config = (ROOT / "apps/landing/vite.config.js").read_text(encoding="utf-8")
    assert "withSupportEmail" in config
    script = (ROOT / "apps/landing/public/static/landing.js").read_text(encoding="utf-8")
    assert "root.dataset.supportEmail" in script
