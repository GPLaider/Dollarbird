# SPDX-License-Identifier: GPL-3.0-or-later
"""Change the current user's Plasma image wallpaper without rewriting the panel layout."""

import ast
import contextlib
import json
import os
import subprocess
import time
from pathlib import Path

from storage import (
    Error,
    Journal,
    Skip,
    check_path,
    cleanup_dirs,
    dump,
    locked,
    put,
    read_json,
    record,
    sha,
)

SERVICE = "org.kde.plasmashell"
METHOD = "org.kde.PlasmaShell.evaluateScript"
# The scripting API represents a default/absent Image as an empty string.
# Only select visible image desktops. Never convert slideshows, videos or plugin types.
QUERY = """
var ds = desktops(), result = {};
for (var i = 0; i < ds.length; i++) {
    var d = ds[i];
    if (d.screen < 0 || d.locked || d.wallpaperPlugin !== "org.kde.image") continue;
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    result[String(d.id)] = String(d.readConfig("Image", ""));
}
print(JSON.stringify(result));
"""
WRITE = """
var ds = desktops(), changed = [];
for (var i = 0; i < ds.length; i++) {
    var d = ds[i], key = String(d.id);
    if (!Object.prototype.hasOwnProperty.call(values, key)) continue;
    if (d.screen < 0 || d.locked || d.wallpaperPlugin !== "org.kde.image") continue;
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    d.writeConfig("Image", values[key]);
    changed.push(key);
}
print(JSON.stringify(changed));
"""


class Plasma:
    def __init__(self):
        candidates = ("/usr/bin/qdbus6", "/usr/bin/qdbus-qt6", "/usr/lib64/qt6/bin/qdbus",
                      "/usr/lib/qt6/bin/qdbus", "/usr/lib/qt5/bin/qdbus",
                      "/usr/bin/gdbus", "/usr/bin/qdbus")
        self.client = next((p for p in candidates if os.access(p, os.X_OK)), None)

    def script(self, code):
        if not self.client or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
            raise Skip("No Plasma session bus or qdbus/gdbus client")
        bus = "org.freedesktop.DBus"
        path = "/org/freedesktop/DBus"
        method = bus + ".NameHasOwner"
        if self.client.endswith("/gdbus"):
            owner = [self.client, "call", "--session", "--dest", bus, "--object-path",
                     path, "--method", method, SERVICE]
            cmd = [self.client, "call", "--session", "--dest", SERVICE, "--object-path",
                   "/PlasmaShell", "--method", METHOD, code]
        else:
            owner = [self.client, bus, path, method, SERVICE]
            cmd = [self.client, SERVICE, "/PlasmaShell", METHOD, code]
        try:
            # A preview outside Plasma must not activate a new desktop over D-Bus.
            active = subprocess.run(owner, capture_output=True, text=True, timeout=5, check=True)
            if active.stdout.strip() not in ("true", "(true,)"):
                raise Skip("Plasma is not running on the current session bus")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=True)
            data = result.stdout.strip()
            if self.client.endswith("/gdbus"):
                data, = ast.literal_eval(data)
            return json.loads(data)
        except (ValueError, SyntaxError, OSError, subprocess.SubprocessError) as exc:
            raise Skip("No usable Plasma desktop scripting interface in this session") from exc

    def read(self):
        items = self.script(QUERY)
        if not isinstance(items, dict) or not all(
                k.isdecimal() and isinstance(v, str) for k, v in items.items()):
            raise Error("Unexpected desktop response")
        return items

    def write(self, values):
        if not values:
            return
        # JSON quoting, never shell interpolation of the user's old wallpaper path.
        changed = self.script("var values = " + json.dumps(values) + ";\n" + WRITE)
        if set(changed) == set(values):
            for _ in range(10):
                current = self.read()
                if all(current.get(k) == v for k, v in values.items()):
                    return
                time.sleep(0.1)
        raise Error("Could not verify all wallpaper changes. Restore the original screens and run recover.")


def xdg(name, relative):
    path = Path(os.environ.get(name, ""))
    return path if path.is_absolute() else Path.home() / relative


class Desktop:
    def __init__(self, probe, artwork, plasma=None):
        self.probe = probe
        self.artwork = artwork
        self.plasma = plasma or Plasma()
        self.state = xdg("XDG_STATE_HOME", ".local/state") / "dollarbird-kde"
        self.manifest = self.state / "wallpaper.json"
        self.image = xdg("XDG_DATA_HOME", ".local/share") / "dollarbird-kde/dollarbird-neon.png"
        self.journal = Journal(self.state)

    def plan(self, action):
        if self.journal.path.exists():
            raise Error("An interrupted wallpaper change needs recover")
        if action == "apply":
            self.probe.require_kde()
            if self.manifest.exists():
                raise Skip("Already installed. Original backup retained.")
            check_path(self.image)
            if self.image.exists():
                raise Skip("Unmanaged Dollarbird desktop image already exists")
            previous = self.plasma.read()
            if not previous:
                raise Skip("No visible, unlocked org.kde.image desktops")
            if self.image.as_uri() in previous.values():
                raise Skip("Wallpaper already references the proposed image")
            saved = {"old": previous, "path": str(self.image), "sha256": sha(self.artwork),
                     "dirs": [] if self.image.parent.exists() else [str(self.image.parent)]}
            desired = {key: self.image.as_uri() for key in previous}
        else:
            if not self.manifest.exists():
                raise Skip("Not installed for this user")
            saved = read_json(self.manifest)
            if str(self.image) != saved["path"]:
                raise Error("XDG data directory changed. Restore its original location first.")
            check_path(self.image)
            if not self.image.exists() or sha(self.image.read_bytes()) != saved["sha256"]:
                raise Error(f"Managed wallpaper has changed: {self.image}")
            current = self.plasma.read()
            if not saved["old"].keys() <= current.keys():
                raise Error("Original desktops are unavailable. Reconnect the displays and retry.")
            # Keep any new selection the user has made since installation.
            previous = {k: v for k, v in current.items()
                        if k in saved["old"] and v == self.image.as_uri()}
            desired = {k: saved["old"][k] for k in previous}
            if any(v == self.image.as_uri() and k not in previous for k, v in current.items()):
                raise Error("An additional desktop still uses the managed image")
        return (f"{len(desired)} Plasma desktop(s) | {self.image}",
                {"original": previous, "desired": desired, "saved": saved})

    def recover(self):
        self.journal.rollback(self.plasma.write)

    @contextlib.contextmanager
    def transaction(self, action, expected):
        with locked(self.state, 0o700):
            _, plan = self.plan(action)
            if plan != expected:
                raise Error("Wallpaper settings changed. Preview again.")
            self.journal.begin([self.image, self.manifest], plan["original"])
            try:
                if action == "apply":
                    put(self.image, record(self.artwork))
                    self.plasma.write(plan["desired"])
                    put(self.manifest, record(dump(plan["saved"]), 0o600))
                else:
                    self.plasma.write(plan["desired"])
                    put(self.image, None)
                    put(self.manifest, None)
                yield  # Keep undo data until any selected system changes also succeed.
                self.journal.commit()
            except BaseException:
                self.recover()
                raise
            if action == "remove":
                cleanup_dirs(plan["saved"]["dirs"])
