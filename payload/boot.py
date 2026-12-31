# SPDX-License-Identifier: GPL-3.0-or-later
"""Derive a private theme from the installed BGRT. Stage one conventional initramfs."""

import os
import re
import shutil
import stat
import subprocess
import uuid
from pathlib import Path

from detect import BGRT, DISTROS, PLY_CONF, THEMES, lookup, patch, read
from storage import Error, Skip, check_path, sync_dir

NAME = "dollarbird-kde-bgrt"
DEST = f"{THEMES}/{NAME}"
LISTERS = {"dracut": "lsinitrd", "mkinitramfs": "lsinitramfs", "mkinitcpio": "lsinitcpio"}
REQUIRED = {"entry.png", "bullet.png", "lock.png", "throbber-0001.png"}
ALTERNATIVE = "default.plymouth"
LINK = f"{THEMES}/{ALTERNATIVE}"
THEME = f"{DEST}/{NAME}.plymouth"
SELECTED = {"mode": "manual", "value": THEME, "registered": True}


def check_conventional(image):
    # lsinitrd can inspect unified kernel images too. Never replace a PE/COFF binary.
    with image.open("rb") as stream:
        if stream.read(2) == b"MZ":
            raise Error("Unified kernel images are not supported")


def storage_markers(paths):
    names = {re.sub(r"\.(?:xz|gz|zst)$", "", Path(p).name) for p in paths}
    return names & {"cryptsetup", "systemd-cryptsetup", "crypttab", "cryptroot", "dm-crypt.ko",
                    "systemd-cryptsetup-generator", "clevis", "cryptsetup-nuke-password"}


def selection(probe):
    """Read Ubuntu's theme group without sourcing any shell configuration."""
    data = probe.query("update-alternatives", "--query", ALTERNATIVE)
    header = dict(line.split(": ", 1) for line in data.partition("\n\n")[0].splitlines()
                  if ": " in line)
    value = header.get("Value", "")
    if (header.get("Link") != LINK or header.get("Status") not in ("auto", "manual")
            or not re.fullmatch(THEMES + r"/[\w.+-]+/[\w.+-]+\.plymouth", value)):
        raise Skip("Cannot safely identify default.plymouth alternative")
    return {"mode": header["Status"], "value": value,
            "registered": "Alternative: " + THEME in data.splitlines()}


def update_alternative(probe, *args):
    if probe.root != Path("/"):
        raise Error("A fixture cannot update the system alternatives")
    subprocess.run([probe.command("update-alternatives"), *args],
                   check=True, stdin=subprocess.DEVNULL, timeout=60)


def select(probe, desired):
    """Only add/remove our own alternative. Preserve other candidates and priorities."""
    if desired is None:
        return
    current = selection(probe)
    if current == desired:
        return

    if desired["registered"] and not current["registered"]:
        update_alternative(probe, "--install", LINK, ALTERNATIVE, THEME, "1")
    if current["registered"] and not desired["registered"]:
        update_alternative(probe, "--remove", ALTERNATIVE, THEME)
    if desired["mode"] == "manual":
        update_alternative(probe, "--set", ALTERNATIVE, desired["value"])
    else:
        update_alternative(probe, "--auto", ALTERNATIVE)
    actual = selection(probe)
    if (actual["registered"] != desired["registered"] or actual["mode"] != desired["mode"]
            or (desired["mode"] == "manual" and actual["value"] != desired["value"])):
        raise Error("Could not verify default.plymouth selection")


def theme_files(probe, watermark):
    if not probe.plymouth:
        raise Skip("Plymouth client/daemon missing")
    descriptor = read(probe.path(BGRT))
    if (lookup(descriptor, "[Plymouth Theme]", "ModuleName") != "two-step"
            or lookup(descriptor, "[boot-up]", "UseFirmwareBackground").lower() != "true"):
        raise Skip("Stock two-step BGRT theme not available")
    plugin = any(probe.path(folder).is_file() for folder in (
        "/usr/lib64/plymouth/two-step.so", "/usr/lib/plymouth/two-step.so"))
    if not plugin and not any(probe.path("/usr/lib").glob("*-linux-gnu/plymouth/two-step.so")):
        raise Skip("Plymouth two-step plugin missing")
    source = Path(lookup(descriptor, "[two-step]", "ImageDir"))
    if source.parent != Path(THEMES) or source.name not in ("spinner", "bgrt"):
        raise Skip("Non-standard BGRT image directory")
    folder = probe.path(str(source))
    dest = probe.path(DEST)
    # Copy the distro's exact prompt assets, keyboard, keymap, spinner and update frames.
    # Do not replace vendor images, ship a script, or intercept the passphrase.
    files = {}
    for image in sorted(folder.glob("*.png")):
        if image.name == "watermark.png":
            continue
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+\.png", image.name) or image.is_symlink():
            raise Skip("Unexpected BGRT image layout")
        if not image.is_file() or not 0 < image.stat().st_size < 2 * 1024 * 1024:
            raise Skip("Invalid BGRT image")
        files[dest / image.name] = image.read_bytes()
    if not REQUIRED.issubset({p.name for p in files}):
        raise Skip("Incomplete BGRT password prompt or spinner")
    if sum(map(len, files.values())) > 12 * 1024 * 1024:
        raise Skip("Oversized BGRT theme")
    descriptor = patch(descriptor, "[Plymouth Theme]", {"Name": "Dollarbird BGRT"})
    descriptor = patch(descriptor, "[two-step]", {"ImageDir": DEST})
    files[dest / "watermark.png"] = watermark
    files[dest / (NAME + ".plymouth")] = descriptor.encode()
    conf = probe.path(PLY_CONF)
    files[conf] = patch(read(conf), "[Daemon]", {"Theme": NAME}).encode()
    return files


class Initramfs:
    def __init__(self, probe):
        self.probe = probe
        self.kernel = probe.kernel
        if not re.fullmatch(r"[a-zA-Z0-9._+-]+", self.kernel):
            raise Skip("Unexpected kernel version")
        modules = probe.path("/usr/lib/modules") / self.kernel
        if not modules.is_dir() and not (probe.path("/lib/modules") / self.kernel).is_dir():
            raise Skip("Running kernel modules absent. Reboot into an installed kernel first.")
        if probe.distro not in DISTROS:
            raise Skip("Unknown initramfs layout")
        self.tool = next((t for t in DISTROS[probe.distro][1] if t in probe.tools), None)
        if not self.tool or not probe.command(LISTERS[self.tool]):
            raise Skip("Cannot build and inspect the initramfs")
        self.alternative = None
        if self.tool == "mkinitcpio":
            pkgbase = read(modules / "pkgbase").strip()
            if not re.fullmatch(r"[a-zA-Z0-9._+-]+", pkgbase):
                raise Skip("Unsupported Arch kernel package")
            preset = probe.path(f"/etc/mkinitcpio.d/{pkgbase}.preset")
            image = f"/boot/initramfs-{pkgbase}.img"
            if not re.search(r"""(?m)^\s*default_image=['"]?""" + re.escape(image) + r"""['"]?\s*$""",
                             read(preset)):
                raise Skip("Custom mkinitcpio preset or UKI")
            if re.search(r"(?m)^\s*(?:default_options|default_config|ALL_config|default_uki)=",
                         read(preset)):
                raise Skip("Custom mkinitcpio options or UKI")
            hooks = read(probe.path("/etc/mkinitcpio.conf"))
            if not re.search(r"(?m)^\s*HOOKS=\([^#)]*\bplymouth\b", hooks):
                raise Skip("Existing mkinitcpio HOOKS do not include plymouth")
        elif self.tool == "mkinitramfs":
            image = f"/boot/initrd.img-{self.kernel}"
            hook = read(probe.path("/usr/share/initramfs-tools/hooks/plymouth"))
            if "update-alternatives --query default.plymouth" in hook:
                self.alternative = selection(probe)
            elif "plymouth-set-default-theme" not in hook:
                raise Skip("Unrecognized or missing initramfs-tools Plymouth hook")
        else:
            image = f"/boot/initramfs-{self.kernel}.img"
        self.image = probe.path(image)
        if not self.image.is_file() or self.image.is_symlink():
            raise Skip(f"Missing standard initramfs {image} (UKI/custom layouts are skipped)")
        check_path(self.image)
        self.builder = probe.command(self.tool)
        self.lister = probe.command(LISTERS[self.tool])

    def describe(self):
        alt = " | update-alternatives default.plymouth" if self.alternative else ""
        return f"{self.tool} → {self.image} ({self.kernel} only)" + alt

    def job(self):
        # Private sibling staging allows an atomic rename and hard-linked rollback.
        work = self.image.parent / (".dollarbird-" + uuid.uuid4().hex)
        return {"image": str(self.image), "work": str(work), "alternative": self.alternative}

    def command(self, stage):
        if self.tool == "dracut":
            return [self.builder, "--force", str(stage), self.kernel]
        if self.tool == "mkinitcpio":
            return [self.builder, "-k", self.kernel, "-g", str(stage)]
        return [self.builder, "-o", str(stage), self.kernel]

    def run(self, args, capture=False):
        if self.probe.root != Path("/"):
            raise Error("A fixture cannot run system commands")
        proc = subprocess.run(args, cwd="/", check=True, timeout=900,
                              stdout=subprocess.PIPE if capture else None,
                              stdin=subprocess.DEVNULL, text=True, errors="replace")
        return proc.stdout

    def contents(self, image):
        listing = self.run([self.lister, str(image)], capture=True)
        return {line.partition(" -> ")[0].split()[-1].lstrip("./")
                for line in listing.splitlines() if line.strip()}

    def replace(self, job, installing):
        work = Path(job["work"])
        work.mkdir(mode=0o700)
        stage = work / "new"
        orig = self.image.stat()
        check_conventional(self.image)
        if shutil.disk_usage(work).free < orig.st_size + 16 * 1024 * 1024:
            raise Error("Insufficient /boot space to stage a second initramfs")
        old = self.contents(self.image)
        if not old:
            raise Error("Cannot inspect the current initramfs")
        self.run(self.command(stage))
        check_path(stage)
        if not stage.is_file() or stage.stat().st_size < 1024:
            raise Error("Empty initramfs output")
        check_conventional(stage)
        new = self.contents(stage)
        if "init" not in new:
            raise Error("Staged initramfs is missing init")
        if storage_markers(old) - storage_markers(new):
            raise Error("Staged initramfs is missing previously present storage tools")
        if installing:
            after = {Path(p).name for p in new}
            required = {f"{DEST.lstrip('/')}/{n}" for n in REQUIRED | {"watermark.png", NAME + ".plymouth"}}
            if not required.issubset(new) or not {"two-step.so", "plymouthd"}.issubset(after):
                raise Error("Staged initramfs has no complete Dollarbird BGRT theme. "
                            "The distro's Plymouth hook or theme selection may differ.")
        elif any(p.startswith(DEST.lstrip("/") + "/") for p in new):
            raise Error("Staged initramfs still references the removed theme")
        # Keep any stricter permissions imposed by the distribution's builder.
        os.chmod(stage, stat.S_IMODE(orig.st_mode) & stat.S_IMODE(stage.stat().st_mode))
        os.chown(stage, orig.st_uid, orig.st_gid)
        if "security.selinux" in os.listxattr(self.image):
            label = os.getxattr(self.image, "security.selinux")
            os.setxattr(stage, "security.selinux", label)
        with stage.open("rb") as stream:
            os.fsync(stream.fileno())
        check_path(self.image)
        current = self.image.stat()
        if not os.path.samestat(orig, current) or orig.st_ctime_ns != current.st_ctime_ns:
            raise Error("The running kernel's initramfs changed during the build. Retry later.")
        os.link(self.image, work / "original")
        sync_dir(work)
        os.replace(stage, self.image)
        sync_dir(self.image.parent)


def finish_job(job, restore=False):
    if not job:
        return
    work = Path(job["work"])
    image = Path(job["image"])
    if work.parent != image.parent or not re.fullmatch(r"\.dollarbird-[a-f0-9]{32}", work.name):
        raise Error("Invalid boot recovery paths")
    backup = work / "original"
    if restore and backup.exists():
        os.replace(backup, image)
        sync_dir(image.parent)
    if work.exists():
        shutil.rmtree(work)
