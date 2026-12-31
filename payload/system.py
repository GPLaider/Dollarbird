# SPDX-License-Identifier: GPL-3.0-or-later
"""Closed set of system operations. No desktop calls, paths or commands from the CLI."""

import os
import subprocess
import sys
from pathlib import Path

from boot import DEST, SELECTED, Initramfs, finish_job, select, theme_files
from detect import PLM_CONF, PLY_CONF, Probe, lookup, patch, read
from storage import (
    Error,
    Journal,
    Skip,
    check_path,
    cleanup_dirs,
    decode,
    dump,
    locked,
    new_dirs,
    put,
    read_json,
    record,
    sha,
    snapshot,
)

STATE = "/var/lib/dollarbird-kde"
NEON = "/usr/share/backgrounds/dollarbird-kde/dollarbird-neon.png"
PLM_SECTION = "[Greeter][Wallpaper][org.kde.image][General]"
COMPONENTS = ("login", "boot")


def sddm_config(probe):
    # sddm.conf has priority over both sets of drop-ins. Do not switch themes.
    paths = []
    for folder in ("/usr/lib/sddm/sddm.conf.d", "/etc/sddm.conf.d"):
        paths.extend(sorted(probe.path(folder).glob("*.conf")))
    paths.append(probe.path("/etc/sddm.conf"))
    defaults = probe.query("sddm", "--example-config")
    current = lookup(defaults, "[Theme]", "Current")
    themes = lookup(defaults, "[Theme]", "ThemeDir", "/usr/share/sddm/themes")
    for path in paths:
        data = read(path)
        current = lookup(data, "[Theme]", "Current", current)
        themes = lookup(data, "[Theme]", "ThemeDir", themes)
    if themes.rstrip("/") != "/usr/share/sddm/themes":
        raise Skip("SDDM uses a custom theme directory")
    base_dir = probe.path("/usr/share/sddm/themes")
    if current in ("debian-theme", "ubuntu-theme"):
        # Debian builds SDDM with an alternatives-managed default theme name.
        # Only write to the canonical, allowlisted sibling, never through that link.
        resolved = (base_dir / current).resolve()
        if resolved.parent != base_dir:
            raise Skip("Unexpected SDDM theme alias")
        current = resolved.name
    if current not in ("breeze", "breeze-fedora", "kubuntu"):
        raise Skip("SDDM requires an active Breeze-compatible theme")
    folder = base_dir / current
    metadata = read(folder / "metadata.desktop")
    if lookup(metadata, "[SddmGreeterTheme]", "ConfigFile", "theme.conf") != "theme.conf":
        raise Skip("SDDM uses a custom config file")
    base = read(folder / "theme.conf")
    if (not (folder / "Main.qml").is_file()
            or lookup(base, "[General]", "background", None) is None):
        raise Skip("SDDM theme has no supported background key")
    changes = {"background": NEON}
    if lookup(base, "[General]", "type", None) is not None:
        changes["type"] = "image"
    user = folder / "theme.conf.user"
    return user, patch(read(user), "[General]", changes).encode()


def login_files(probe, wallpaper):
    if probe.manager == "plasmalogin" and probe.plasma.startswith("6."):
        path = probe.path(PLM_CONF)
        config = patch(read(path), "[Greeter]", {"WallpaperPluginId": "org.kde.image"})
        config = patch(config, PLM_SECTION, {"Image": NEON, "PreviewImage": NEON})
        content = config.encode()
    elif probe.manager == "sddm":
        path, content = sddm_config(probe)
    else:
        raise Skip("No supported active Plasma Login or SDDM configuration")
    return {probe.path(NEON): wallpaper, path: content}


def version(files, detail):
    return sha(dump([detail, {str(p): sha(data) for p, data in files.items()}]))


class System:
    def __init__(self, probe, assets, initramfs=Initramfs):
        self.probe = probe
        self.assets = assets
        self.initramfs = initramfs
        self.state = probe.path(STATE)
        self.journal = Journal(self.state)

    def manifest(self, name):
        if name not in COMPONENTS:
            raise Error("Unknown system component")
        return self.state / (name + ".json")

    def plan(self, action, name):
        """The same read-only plan is rechecked after confirmation and elevation."""
        if self.journal.path.exists():
            raise Error("An interrupted system transaction needs recover")
        active = self.manifest(name).exists()
        if action == "remove" and not active:
            raise Skip("Not installed by Dollarbird")
        if action == "apply" and active:
            raise Skip("Already installed. Original backup retained.")
        if action == "apply":
            self.probe.require_writable_system()
        elif action != "remove":
            raise Error("Invalid system operation")
        initrd = self.initramfs(self.probe) if name == "boot" else None
        files = {}
        if action == "remove":
            detail = f"Restore {name} from {self.manifest(name)}"
        elif name == "login":
            files = login_files(self.probe, self.assets["dollarbird-neon.png"])
            detail = f"{self.probe.manager}: " + ", ".join(map(str, files))
            if self.probe.path(NEON).exists():
                raise Skip("Unmanaged Dollarbird login image already exists")
        else:
            if self.probe.path(DEST).exists():
                raise Skip("Unmanaged Dollarbird boot theme already exists")
            files = theme_files(self.probe, self.assets["watermark.png"])
            detail = f"{DEST}, {PLY_CONF} (stock BGRT dialog)"
        if initrd:
            detail += " | " + initrd.describe()
            if initrd.alternative:
                if action == "apply" and initrd.alternative["registered"]:
                    raise Skip("Unmanaged Dollarbird Plymouth alternative")
                if action == "remove" and initrd.alternative != SELECTED:
                    raise Error("Plymouth alternative changed since installation. Check it first.")
        for path in files:
            check_path(path)
        return detail, version(files, detail), files, initrd

    def prepare(self, action, name, files, initrd):
        target = self.manifest(name)
        if action == "apply":
            before = {str(p): snapshot(p) for p in files}
            baseline = {"original": before, "hashes": {str(p): sha(v) for p, v in files.items()},
                        "dirs": new_dirs(files), "alternative": initrd.alternative if initrd else None}
            updates = {}
            for p, data in files.items():
                original = before[str(p)]
                updates[p] = {**(original or record(b"")), "bytes": record(data)["bytes"]}
            updates[target] = record(dump(baseline), 0o600)
            return updates, []
        baseline = read_json(target)
        if initrd and bool(initrd.alternative) != bool(baseline.get("alternative")):
            raise Error("Plymouth selection method changed since installation")
        updates = {}
        for filename, value in baseline["original"].items():
            path = Path(filename)
            check_path(path)
            if not path.exists() or sha(path.read_bytes()) != baseline["hashes"][filename]:
                raise Error(f"File changed since installation: {path}. "
                            "Back up your edits and reconcile with the recorded version before removal.")
            updates[path] = value
        updates[target] = None
        return updates, baseline["dirs"]

    def recover(self):
        def before_files(job):
            if job:
                finish_job(job, restore=True)
                # On a failed install, unregister the theme while its file still exists.
                # During uninstall rollback, re-create the file before re-registration.
                previous = job.get("alternative")
                if previous and not previous["registered"]:
                    select(self.probe, previous)

        def after_files(job):
            previous = job and job.get("alternative")
            if previous and previous["registered"]:
                select(self.probe, previous)

        self.journal.rollback(after_files, before_files)

    def execute(self, action, expected):
        if action == "recover":
            if self.journal.path.exists():
                with locked(self.state, 0o755):
                    self.recover()
            return
        if not expected or set(expected) - set(COMPONENTS):
            raise Error("Invalid system components")
        with locked(self.state, 0o755):
            changes, cleanup, initrd = {}, [], None
            for name in expected:
                _, token, files, build = self.plan(action, name)
                if token != expected[name]:
                    raise Error("System configuration changed. Preview again.")
                updates, dirs = self.prepare(action, name, files, build)
                changes.update(updates)
                cleanup.extend(dirs)
                initrd = build or initrd
            job = initrd.job() if initrd else None
            self.journal.begin(changes, job)
            try:
                if initrd and initrd.alternative and action == "remove":
                    select(self.probe, read_json(self.manifest("boot"))["alternative"])
                for path, value in changes.items():
                    put(path, value)
                    if value is not None and path.read_bytes() != decode(value["bytes"]):
                        raise Error(f"Write verification failed: {path}")
                if initrd:
                    if initrd.alternative and action == "apply":
                        select(self.probe, SELECTED)
                    initrd.replace(job, installing=action == "apply")
                self.journal.commit()
            except BaseException:
                self.recover()
                raise
            cleanup_dirs(cleanup)
            finish_job(job)


def privileged(request):
    """Called solely by the integrity-checked, isolated helper process."""
    if os.geteuid() != 0:
        raise Error("System changes require sudo")
    os.chdir("/")
    os.environ.clear()
    os.environ.update(PATH="/usr/sbin:/usr/bin:/sbin:/bin", HOME="/root", LC_ALL="C")
    os.umask(0o022)
    try:
        assets = {name: decode(data) for name, data in request["assets"].items()}
        System(Probe(), assets).execute(request["action"], request["expected"])
    except (OSError, ValueError, Error, subprocess.SubprocessError) as exc:
        print(f"Dollarbird: {exc}", file=sys.stderr)
        raise SystemExit(1)
