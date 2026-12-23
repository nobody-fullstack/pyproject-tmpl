# === pyproject-tmpl: managed file (do not edit; overwritten by `make update-pyproject`) ===
import datetime
import json
import pathlib
import re
import sys
import urllib.request
from typing import Any

# The template's minimum Python version (keep in sync with `requires-python` in
# pyproject.toml). Older cycles that endoflife.date still lists are ignored.
MINIMUM_PYTHON = (3, 12)


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def supported_versions(data: list[dict[str, Any]], today: str) -> list[str]:
    versions = sorted(
        [
            cycle["cycle"]
            for cycle in data
            if cycle.get("eol") and cycle["eol"] > today and not cycle["cycle"].startswith("2.")
        ],
        key=version_key,
    )
    return [v for v in versions if version_key(v) >= MINIMUM_PYTHON]


def patch(path: str, pattern: str, replacement: str) -> None:
    p = pathlib.Path(path)
    if not p.exists():
        return
    original = p.read_text()
    updated = re.sub(pattern, replacement, original, flags=re.M)
    if updated != original:
        p.write_text(updated)
        print(f"  patched {path}")


def main() -> int:
    with urllib.request.urlopen("https://endoflife.date/api/python.json") as resp:
        data = json.load(resp)

    today = datetime.date.today().isoformat()
    versions = supported_versions(data, today)
    if not versions:
        floor = ".".join(str(part) for part in MINIMUM_PYTHON)
        print(f"ERROR: no supported Python versions >= {floor} returned", file=sys.stderr)
        return 1
    print(f"Currently supported Python: {', '.join(versions)}")

    oldest = versions[0]
    patch(
        "pyproject.toml",
        r'^(requires-python\s*=\s*">=)\d+\.\d+(")',
        rf"\g<1>{oldest}\g<2>",
    )
    quoted = ", ".join(f'"{v}"' for v in versions)
    patch(
        ".github/workflows/test.yml",
        r"(python-version:\s*)\[[^\]]*\]",
        rf"\g<1>[{quoted}]",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
