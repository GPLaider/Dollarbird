#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pin install.sh to a committed payload. No network access or publishing."""

import argparse
import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ("storage.py", "detect.py", "boot.py", "system.py", "desktop.py", "cli.py",
         "assets/dollarbird-neon.png", "assets/watermark.png")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("revision", nargs="?", default="HEAD")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    launcher = ROOT / "install.sh"
    text = launcher.read_text(encoding="utf-8")
    if args.check:
        revision = re.search(r"(?m)^    revision=([a-f0-9]{40})$", text).group(1)
    else:
        revision = git("rev-parse", "--verify", "--end-of-options",
                       args.revision + "^{commit}").decode().strip()
    lines = [f"    revision={revision}"]
    for filename in FILES:
        content = (ROOT / "payload" / filename).read_bytes()
        if not args.check and git("show", f"{revision}:payload/{filename}") != content:
            raise SystemExit(f"Commit payload/{filename} before updating the pin.")
        lines.append(f"    get_checked {filename} {hashlib.sha256(content).hexdigest()}")
    start = "    # BEGIN PIN (tools/pin.py)\n"
    end = "    # END PIN\n"
    updated = text[:text.index(start) + len(start)] + "\n".join(lines) + "\n" + text[text.index(end):]
    if args.check:
        if updated != text:
            raise SystemExit("Payload differs from the launcher's digest list")
    else:
        launcher.write_text(updated, encoding="utf-8")
    print(revision)


if __name__ == "__main__":
    main()
