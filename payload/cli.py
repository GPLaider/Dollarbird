# SPDX-License-Identifier: GPL-3.0-or-later
"""Unprivileged frontend. The shell bootstrap has already checked each input file."""

import argparse
import contextlib
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from desktop import Desktop
from detect import Probe
from storage import Error, Skip, dump, encode, locked, sha
from system import COMPONENTS, System

FEATURES = ("wallpaper", *COMPONENTS)
# sudo receives a fixed loader, not a path inside the calling user's writable tree.
# Feed a sealed-in-memory copy of only the system modules and required artwork.
# Python's isolated/no-site mode ignores PYTHONPATH, PYTHONSTARTUP and user site code.
LOADER = """
import hashlib,json,sys,types
data = sys.stdin.buffer.read(4*1024*1024 + 1)
if len(data) > 4*1024*1024 or hashlib.sha256(data).hexdigest() != sys.argv[1]:
    sys.exit('System request integrity check failed')
request = json.loads(data)
for name in ('storage','detect','boot','system'):
    module = sys.modules[name] = types.ModuleType(name)
    exec(compile(request.pop(name), name + '.py', 'exec'), module.__dict__)
module.privileged(request)
"""


def system_request(action, expected, assets):
    request = {name: (HERE / (name + ".py")).read_text(encoding="utf-8")
               for name in ("storage", "detect", "boot", "system")}
    images = {}
    if action == "apply":
        if "login" in expected:
            images["dollarbird-neon.png"] = encode(assets["dollarbird-neon.png"])
        if "boot" in expected:
            images["watermark.png"] = encode(assets["watermark.png"])
    return dump(dict(request, action=action, expected=expected, assets=images))


def elevate(data):
    if not os.access("/usr/bin/sudo", os.X_OK):
        raise Error("sudo missing. Wallpaper alone works without sudo.")
    args = ["/usr/bin/sudo", "--", "/usr/bin/python3", "-I", "-S", "-B", "-c", LOADER, sha(data)]
    if subprocess.run(args, check=False, input=data, cwd="/").returncode:
        raise Error("System changes failed. Check status and run recover if marked pending.")


def ask(prompt):
    try:
        with open("/dev/tty", "r", encoding="utf-8") as tty:
            print(prompt, end="", file=sys.stderr, flush=True)
            reply = tty.readline()
    except OSError:
        return None
    return reply.strip().lower()


def menu():
    print("1  Wallpaper    KDE desktop, current user only\n"
          "2  Login        Existing Plasma Login / SDDM background\n"
          "3  Boot         BGRT logo and running kernel initramfs\n"
          "p  Preview      r  Restore / remove      q  Quit")
    choice = ask("Select numbers (e.g. 1 2), all, p, r or q [p]: ")
    if choice is None or not choice or choice == "p":
        return "plan", FEATURES
    if choice == "q":
        return "quit", ()
    if choice == "r":
        choice = ask("Remove which numbers (e.g. 1 2) or all? [cancel]: ")
        if not choice:
            return "quit", ()
        action = "remove"
    else:
        action = "apply"
    if choice == "all":
        return action, FEATURES
    selected = choice.replace(",", " ").split()
    if not selected or set(selected) - {"1", "2", "3"}:
        raise Error("Invalid selection. No changes made.")
    return action, tuple(name for i, name in enumerate(FEATURES, 1) if str(i) in selected)


def confirm(yes):
    if yes:
        return True
    answer = ask("Proceed with the listed changes? [y/N] ")
    if answer is None:
        raise Error("No controlling terminal. Review plan, then use --yes with an explicit action.")
    return answer in ("y", "yes")


def status(desktop, system):
    print(f"wallpaper: {'installed' if desktop.manifest.exists() else 'absent'} ({desktop.state})")
    for name in COMPONENTS:
        path = system.manifest(name)
        print(f"{name}: {'installed' if path.exists() else 'absent'} ({path})")
    for obj in (desktop, system):
        if obj.journal.path.exists():
            print(f"Recovery pending: {obj.journal.path}")


def recover(desktop, system, yes):
    pending = [obj for obj in (desktop, system) if obj.journal.path.exists()]
    if not pending:
        print("No interrupted operations.")
        return
    for obj in pending:
        print(f"RECOVER  {obj.journal.path}", flush=True)
    if not confirm(yes):
        print("Cancelled.")
        return
    if system in pending:
        elevate(system_request("recover", {}, {}))
    if desktop in pending:
        with locked(desktop.state, 0o700):
            desktop.recover()
    print("Recovery complete.")


def resolve(action, selected, desktop, system):
    verb = "apply" if action == "plan" else action
    expected, user = {}, None
    for name in selected:
        try:
            if name == "wallpaper":
                detail, user = desktop.plan(verb)
                scope = "user"
            else:
                detail, token, _, _ = system.plan(verb, name)
                expected[name] = token
                scope = "sudo"
            print(f"{verb.upper():6} {name:10} [{scope}] {detail}")
        except (Skip, PermissionError) as exc:
            print(f"SKIP   {name:10} {exc}")
    return user, expected


def main(argv=None):
    if os.geteuid() == 0:
        raise Error("Run as a normal user. Only selected system changes use sudo.")
    parser = argparse.ArgumentParser(prog="Dollarbird",
                                     description="Opt-in, reversible KDE branding")
    parser.add_argument("action", nargs="?", choices=("plan", "preview", "apply", "status", "remove",
                                                       "restore", "uninstall", "recover"))
    parser.add_argument("components", nargs="*", metavar="COMPONENT",
                        help="wallpaper, login, boot or all")
    parser.add_argument("--yes", "-y", action="store_true",
                        help="confirm an explicit apply, remove or recover")
    parser.add_argument("--dry-run", action="store_true",
                        help="preview apply or remove without making changes")
    args = parser.parse_intermixed_args(argv)
    probe = Probe()
    assets = {name: (HERE / "assets" / name).read_bytes()
              for name in ("dollarbird-neon.png", "watermark.png")}
    system = System(probe, assets)
    desktop = Desktop(probe, assets["dollarbird-neon.png"])
    print("Dollarbird | " + probe.describe(), flush=True)
    action = args.action
    selected = args.components
    if action == "preview" or (action is None and args.dry_run):
        action = "plan"
    if args.dry_run and action in ("status", "recover"):
        parser.error("--dry-run is for apply and remove")
    if action is None:
        if args.yes:
            parser.error("--yes requires an explicit action")
        action, selected = menu()
    if action == "quit":
        return
    if action in ("restore", "uninstall"):
        action = "remove"
    if action in ("status", "recover"):
        if selected:
            parser.error("status and recover do not take components")
        return status(desktop, system) if action == "status" else recover(desktop, system, args.yes)
    if action in ("apply", "remove") and not selected:
        parser.error("select wallpaper, login, boot or all")
    if not selected or selected == ["all"]:
        selected = FEATURES
    if set(selected) - set(FEATURES):
        parser.error("select wallpaper, login, boot or all")
    user, expected = resolve(action, dict.fromkeys(selected), desktop, system)
    if action == "plan" or args.dry_run:
        print("Preview only. No changes made.")
        return
    if not user and not expected:
        print("Nothing to change.")
        return
    request = system_request(action, expected, assets) if expected else None
    sys.stdout.flush()
    if not confirm(args.yes):
        print("Cancelled.")
        return
    transaction = desktop.transaction(action, user) if user else contextlib.nullcontext()
    with transaction:
        if request:
            elevate(request)
    print("Done. Login and boot changes take effect at the next login or boot as applicable.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Cancelled. Check status for any interrupted operation.")
    except (Error, OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Dollarbird: {error}")
