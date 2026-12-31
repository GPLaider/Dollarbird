# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only probes. No distro names or version guesses from ID_LIKE or the session."""

import os
import re
import shlex
import subprocess
from pathlib import Path

from storage import Skip

# (package database, preferred supported initramfs backends)
DISTROS = {
    "fedora": ("rpm", ("dracut",)),
    "arch": ("pacman", ("mkinitcpio", "dracut")),
    "ubuntu": ("dpkg", ("mkinitramfs", "dracut")),
    "kubuntu": ("dpkg", ("mkinitramfs", "dracut")),
    "debian": ("dpkg", ("mkinitramfs", "dracut")),
}
QUERIES = {
    "rpm": ("rpm", "-q", "--qf", "%{VERSION}", "plasma-workspace"),
    "pacman": ("pacman", "-Q", "plasma-workspace"),
    "dpkg": ("dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", "plasma-workspace"),
}
INIT_TOOLS = ("dracut", "mkinitcpio", "mkinitramfs", "update-initramfs")
BINDIRS = ("/usr/bin", "/usr/sbin", "/bin", "/sbin")
THEMES = "/usr/share/plymouth/themes"
BGRT = f"{THEMES}/bgrt/bgrt.plymouth"
PLY_CONF = "/etc/plymouth/plymouthd.conf"
PLM_CONF = "/etc/plasmalogin.conf"


def read(path, default=""):
    if not path.exists():
        return default
    if path.stat().st_size > 1024 * 1024:
        raise Skip(f"Oversized config: {path}")
    return path.read_bytes().decode("utf-8")


def os_release(data):
    values = {}
    for line in data.splitlines():
        key, sep, val = line.partition("=")
        if sep and key in ("ID", "VERSION_ID", "VARIANT_ID"):
            try:
                parts = shlex.split(val, comments=True)
            except ValueError:
                continue
            if len(parts) == 1 and re.fullmatch(r"[A-Za-z0-9._-]+", parts[0]):
                values[key] = parts[0]
    return values


def lookup(text, section, key, default=""):
    group, value = "", default
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            group = line
        elif group == section and "=" in line:
            name, raw = line.split("=", 1)
            if name.strip() == key:
                value = raw.strip()
    return value


def patch(text, section, changes):
    """Change only specific keys. Keep foreign sections, comments and line endings."""
    lines = text.splitlines(keepends=True)
    nl = "\r\n" if "\r\n" in text else "\n"
    groups = [i for i, line in enumerate(lines) if line.lstrip().startswith("[")]
    matches = [i for i in groups if lines[i].strip() == section]
    if len(matches) > 1 or any(lines[i].strip().startswith(section + "[$") for i in groups):
        raise Skip(f"Ambiguous or immutable section {section}")
    if not matches:
        return text + (nl if text and not text.endswith("\n") else "") + section + nl + "".join(
            f"{key}={val}{nl}" for key, val in changes.items())
    start = matches[0]
    end = next((i for i in groups if i > start), len(lines))
    missing = dict(changes)
    for i in range(start + 1, end):
        key, sep, val = lines[i].partition("=")
        name = key.strip()
        if not sep:
            continue
        if any(name.startswith(k + "[") for k in changes) and not (
                "Name" in changes and re.fullmatch(r"Name\[[a-zA-Z_@-]+\]", name)):
            raise Skip(f"Decorated or immutable {section} key")
        if name in changes:
            if name not in missing:
                raise Skip(f"Duplicate {section} {name}")
            value = missing.pop(name)
            if val.strip() != value:
                lines[i] = f"{key}={value}" + (nl if val.endswith("\n") else "")
    if missing:
        if not lines[start].endswith("\n"):
            lines[start] += nl
        lines[start + 1:start + 1] = [f"{k}={v}{nl}" for k, v in missing.items()]
    return "".join(lines)


class Probe:
    def __init__(self, root=Path("/"), kernel=None):
        self.root = root
        self.kernel = kernel or os.uname().release
        release = self.path("/etc/os-release")
        if not release.is_file():
            release = self.path("/usr/lib/os-release")
        info = os_release(read(release))
        self.distro = info.get("ID", "unknown")
        self.version = info.get("VERSION_ID", "")
        self.plasma = self.plasma_version()
        self.manager = self.display_manager()
        self.plymouth = bool(self.command("plymouth") and self.command("plymouthd"))
        self.tools = [name for name in INIT_TOOLS if self.command(name)]

    def path(self, name):
        if not name.startswith("/") or ".." in Path(name).parts:
            raise Skip(f"Unexpected path: {name}")
        return self.root / name.lstrip("/")

    def command(self, name):
        for folder in BINDIRS:
            candidate = self.path(f"{folder}/{name}")
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
        return None

    def query(self, name, *args):
        exe = self.command(name)
        if not exe or self.root != Path("/"):
            return ""
        try:
            proc = subprocess.run([exe, *args], check=False, capture_output=True, text=True, timeout=12,
                                  env={"PATH": ":".join(BINDIRS), "LC_ALL": "C",
                                       "QT_QPA_PLATFORM": "offscreen"})
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return proc.stdout.strip() if proc.returncode == 0 else ""

    def plasma_version(self):
        if not self.command("plasmashell"):
            return ""
        pkg, _ = DISTROS.get(self.distro, ("", ()))
        response = self.query(*QUERIES[pkg]) if pkg else ""
        if pkg == "dpkg" and not response.startswith("installed "):
            response = ""
        match = re.search(r"(?:^|[\s:])(\d+\.\d+(?:\.\d+)?)", response)
        if match:
            return match.group(1)
        if os.geteuid() != 0:
            result = self.query("plasmashell", "--version")
            match = re.search(r"\bplasmashell\s+(\d+\.\d+(?:\.\d+)?)", result)
            if match:
                return match.group(1)
        return ""

    def display_manager(self):
        service = self.path("/etc/systemd/system/display-manager.service")
        manager = ""
        if self.path("/run/systemd/system").is_dir():
            loaded = self.query("systemctl", "show", "display-manager.service",
                                "--property=Id", "--value")
            if loaded and loaded != "display-manager.service":
                manager = loaded
        if not manager and service.is_symlink():
            manager = Path(os.readlink(service)).name
        if not manager:
            manager = Path(read(self.path("/etc/X11/default-display-manager")).strip()).name
        name = manager.removesuffix(".service")
        if name in ("plasmalogin", "plasma-login-manager", "sddm") and self.command(name):
            return "sddm" if name == "sddm" else "plasmalogin"
        return name if name and re.fullmatch(r"[a-z0-9-]+", name) and name not in (
            "sddm", "plasmalogin", "plasma-login-manager") else "unknown"

    def require_kde(self):
        if self.distro not in DISTROS:
            raise Skip(f"Unsupported distribution ({self.distro})")
        if not self.plasma or self.plasma.split(".")[0] not in ("5", "6"):
            raise Skip("Installed Plasma 5 or 6 not detected")

    def require_writable_system(self):
        self.require_kde()
        if self.path("/run/ostree-booted").exists() or (
                os.statvfs(self.path("/usr")).f_flag & os.ST_RDONLY):
            raise Skip("Immutable system or read-only /usr")

    def describe(self):
        distro = f"{self.distro} {self.version}".rstrip()
        return (f"{distro} | Plasma {self.plasma or 'unknown'} | "
                f"DM {self.manager} | Plymouth {'yes' if self.plymouth else 'no'} | "
                f"initramfs {', '.join(self.tools) or 'none'}")
