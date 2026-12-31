# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixture-only tests. No elevated processes, package manager or live desktop."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "payload"))

import boot
import cli
import desktop
import detect
import storage
import system

ASSETS = {p.name: p.read_bytes() for p in (ROOT / "payload/assets").glob("*.png")}
MATRIX = ("fedora", "arch", "ubuntu", "kubuntu", "debian")
KERNEL = "6.12.1+test-amd64"
AUTH = b"[Autologin]\n#User=\nSession=original\n[Users]\nRememberLastUser=false\n"
BGRT = """[Plymouth Theme]
Name[ko]=BGRT
Name=BGRT
ModuleName=two-step

[two-step]
ImageDir=/usr/share/plymouth/themes//spinner
DialogClearsFirmwareBackground=true
DialogVerticalAlignment=.382
WatermarkVerticalAlignment=.96

[boot-up]
UseFirmwareBackground=true
"""
ORIGINAL_ALT = {"mode": "auto", "value": detect.BGRT, "registered": False}
NATIVE = "usr/lib/systemd/systemd\ninit -> usr/lib/systemd/systemd\nusr/bin/cryptsetup\n"


class FixtureProbe(detect.Probe):
    def query(self, name, *args):
        if name == "update-alternatives":
            current = self.alt
            return (f"Link: {boot.LINK}\nStatus: {current['mode']}\nValue: {current['value']}\n\n"
                    f"Alternative: {detect.BGRT}\n"
                    + (f"Alternative: {boot.THEME}\n" if current["registered"] else ""))
        return {"rpm": "6.8.4", "pacman": "plasma-workspace 6.8.4-1",
                "dpkg-query": "installed 4:5.27.12-0ubuntu0.1" if self.distro in ("ubuntu", "kubuntu")
                else "installed 4:6.3.6-2"}.get(name, "")


def alternatives(probe, operation, *args):
    probe.commands.append([operation, *args])
    if operation == "--install":
        assert args == (boot.LINK, boot.ALTERNATIVE, boot.THEME, "1")
        probe.alt["registered"] = True
    elif operation == "--set":
        probe.alt.update(mode="manual", value=args[1])
    elif operation == "--remove":
        assert args == (boot.ALTERNATIVE, boot.THEME)
        probe.alt.update(ORIGINAL_ALT)
    elif operation == "--auto":
        probe.alt.update(mode="auto", value=detect.BGRT)
    else:
        raise AssertionError(operation)


class FakeBuild(boot.Initramfs):
    def run(self, args, capture=False):
        self.probe.commands.append(args)
        if not capture:
            self.probe.build_count += 1
            if self.probe.failure == "command":
                raise subprocess.CalledProcessError(1, args)
            stage = Path(args[2] if self.tool == "dracut" else args[-1] if self.tool == "mkinitcpio" else args[2])
            stage.write_bytes(b"rebuilt" * 500)
            return ""
        if args[1] == str(self.image):
            return NATIVE
        if self.probe.failure == "unsafe":
            return "init\n"
        if self.probe.failure == "theme":
            return NATIVE
        lines = [NATIVE, "usr/lib64/plymouth/two-step.so", "usr/bin/plymouthd"]
        lines.extend(str(p.relative_to(self.probe.root))
                     for p in self.probe.path(boot.DEST).glob("*"))
        return "\n".join(lines)

    def replace(self, job, installing):
        super().replace(job, installing)
        if self.probe.failure == "after-rename":
            raise OSError("injected failure after initramfs exchange")


class FakePlasma:
    def __init__(self):
        self.images = {"1": "file:///tmp/a's.png", "3": ""}
        self.writes = []

    def read(self):
        return self.images.copy()

    def write(self, values):
        self.writes.append(values)
        self.images.update(values)


def file_tree(root):
    return {str(p.relative_to(root)): (p.stat().st_mode, storage.sha(p.read_bytes()))
            for p in root.rglob("*") if not p.is_symlink() and p.is_file()}


def put(root, name, content=b"placeholder", executable=False):
    path = root / name.lstrip("/")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    if executable:
        path.chmod(0o755)
    return path


@contextlib.contextmanager
def fixture(distro="fedora", *, manual=False):
    with tempfile.TemporaryDirectory() as directory, patch.object(boot, "update_alternative", alternatives):
        root = Path(directory)
        with patch.dict(os.environ, {"HOME": str(root / "home/tester"),
                                     "XDG_DATA_HOME": str(root / "home/tester/.local/share"),
                                     "XDG_STATE_HOME": str(root / "home/tester/.local/state")}):
            put(root, "/etc/os-release", f'ID="{distro}"\nID_LIKE=fedora\nVERSION_ID="44"\n')
            put(root, "/etc/crypttab", b"untouched\n")
            put(root, "/etc/pam.d/sddm", b"untouched\n")
            put(root, "/etc/pam.d/plasmalogin", b"untouched\n")
            put(root, "/etc/default/grub", b"untouched\n")
            put(root, "/etc/mkinitcpio.conf", "HOOKS=(base systemd plymouth block filesystems)\n")
            put(root, "/etc/mkinitcpio.d/linux.preset", 'default_image="/boot/initramfs-linux.img"\n')
            put(root, f"/usr/lib/modules/{KERNEL}/pkgbase", "linux\n")
            put(root, "/usr/lib64/plymouth/two-step.so")
            put(root, detect.BGRT, BGRT)
            put(root, detect.PLY_CONF, "# preserve\n[Daemon]\nTheme=bgrt\nShowDelay=3\n")
            for item in boot.REQUIRED | {"watermark.png", "keyboard.png", "keymap-render.png"}:
                put(root, f"{detect.THEMES}/spinner/{item}", b"stock-" + item.encode())
            put(root, detect.PLM_CONF, AUTH + b"[Greeter]\nShowClock=false\n").chmod(0o640)
            put(root, "/usr/lib/sddm/sddm.conf.d/00-default.conf", "[Theme]\nCurrent=unknown\n")
            put(root, "/etc/sddm.conf.d/30-breeze.conf", "[Theme]\nCurrent=breeze\n")
            folder = "/usr/share/sddm/themes/breeze"
            put(root, folder + "/theme.conf", "[General]\ntype=image\nbackground=stock.png\n")
            put(root, folder + "/theme.conf.user", "# Local\n[General]\nfontSize=12\nbackground=prior.png\n")
            put(root, folder + "/Main.qml", "// native")
            put(root, "/etc/sddm.conf", AUTH)
            manager = "plasmalogin" if distro in ("fedora", "arch") else "sddm"
            manager_link = root / "etc/systemd/system/display-manager.service"
            manager_link.parent.mkdir(parents=True)
            manager_link.symlink_to(f"/usr/lib/systemd/system/{manager}.service")
            tool = detect.DISTROS.get(distro, ("", ("dracut",)))[1][0]
            for exe in ("sddm", "plasmalogin", "plasmashell", "plymouth", "plymouthd",
                        tool, boot.LISTERS[tool], "update-alternatives"):
                put(root, f"/usr/bin/{exe}", b"NEVER EXECUTE", executable=True)
            if tool == "mkinitramfs":
                put(root, "/usr/share/initramfs-tools/hooks/plymouth",
                    "update-alternatives --query default.plymouth" if distro in ("ubuntu", "kubuntu")
                    else "/usr/sbin/plymouth-set-default-theme")
            images = {"mkinitcpio": "/boot/initramfs-linux.img", "dracut": f"/boot/initramfs-{KERNEL}.img",
                      "mkinitramfs": f"/boot/initrd.img-{KERNEL}"}
            image = put(root, images[tool], b"stock-kernel" * 300)
            probe = FixtureProbe(root, KERNEL)
            probe.image = image
            probe.alt = dict(ORIGINAL_ALT)
            if manual:
                probe.alt["mode"] = "manual"
            probe.commands = []
            probe.failure = ""
            probe.build_count = 0
            yield (probe, system.System(probe, ASSETS, FakeBuild),
                   desktop.Desktop(probe, ASSETS["dollarbird-neon.png"], FakePlasma()))


def plan(syskit, action="apply", names=("boot", "login")):
    return {name: syskit.plan(action, name)[1] for name in names}


@unittest.skipIf(os.geteuid() == 0, "Use a normal user, just like install.sh")
class InstallationTests(unittest.TestCase):
    def test_matrix_full_lifecycle(self):
        for distro in MATRIX:
            with self.subTest(distro=distro), fixture(distro) as (probe, kit, desk):
                before, old = file_tree(probe.root), desk.plasma.read()
                expected = plan(kit)
                _, user = desk.plan("apply")
                self.assertEqual(before, file_tree(probe.root))
                self.assertEqual(probe.plasma, "6.8.4" if distro in ("fedora", "arch")
                                 else "6.3.6" if distro == "debian" else "5.27.12")
                with desk.transaction("apply", user):
                    kit.execute("apply", expected)
                self.assertEqual(probe.build_count, 1)
                self.assertEqual(desk.plasma.read(), dict.fromkeys(old, desk.image.as_uri()))
                self.assertEqual(probe.path(system.NEON).read_bytes(), ASSETS["dollarbird-neon.png"])
                self.assertEqual(probe.path(boot.DEST + "/watermark.png").read_bytes(), ASSETS["watermark.png"])
                for filename in boot.REQUIRED | {"keyboard.png", "keymap-render.png"}:
                    self.assertEqual(probe.path(boot.DEST + "/" + filename).read_bytes(),
                                     b"stock-" + filename.encode())
                descriptor = probe.path(boot.THEME).read_text()
                for line in ("ModuleName=two-step", "DialogClearsFirmwareBackground=true",
                             "UseFirmwareBackground=true", "DialogVerticalAlignment=.382"):
                    self.assertIn(line, descriptor)
                self.assertTrue(probe.path(detect.PLM_CONF).read_bytes().startswith(AUTH))
                self.assertEqual(probe.path(detect.PLM_CONF).stat().st_mode & 0o777, 0o640)
                self.assertEqual(probe.path("/etc/sddm.conf").read_bytes(), AUTH)
                if probe.manager == "plasmalogin":
                    self.assertIn("PreviewImage=" + system.NEON, probe.path(detect.PLM_CONF).read_text())
                else:
                    text = probe.path("/usr/share/sddm/themes/breeze/theme.conf.user").read_text()
                    self.assertIn("background=" + system.NEON, text)
                    self.assertIn("fontSize=12", text)
                for name in system.COMPONENTS:
                    self.assertEqual(kit.manifest(name).stat().st_mode & 0o777, 0o600)
                if distro in ("ubuntu", "kubuntu"):
                    self.assertEqual(probe.alt, boot.SELECTED)
                installed = file_tree(probe.root)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.resolve("apply", cli.FEATURES, desk, kit), (None, {}))
                self.assertEqual(file_tree(probe.root), installed)
                self.assertEqual(probe.build_count, 1)
                with desk.transaction("remove", desk.plan("remove")[1]):
                    kit.execute("remove", plan(kit, "remove"))
                self.assertEqual(probe.build_count, 2)
                self.assertEqual(probe.alt, ORIGINAL_ALT)
                self.assertEqual(desk.plasma.read(), old)
                # Successful uninstall regenerates the running image with the stock config.
                before[str(probe.image.relative_to(probe.root))] = (
                    probe.image.stat().st_mode, storage.sha(b"rebuilt" * 500))
                self.assertEqual(file_tree(probe.root), before)
                self.assertFalse(probe.path(boot.DEST).exists())
                self.assertFalse(any(probe.image.parent.glob(".dollarbird-*")))
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.resolve("remove", cli.FEATURES, desk, kit), (None, {}))

    def test_failure_including_after_final_rename_rolls_back_every_distro(self):
        for distro in MATRIX:
            for failure in ("command", "theme", "unsafe", "after-rename"):
                with self.subTest(distro=distro, failure=failure), fixture(distro) as (probe, kit, desk):
                    before, old = file_tree(probe.root), desk.plasma.read()
                    probe.failure = failure
                    errors = storage.Error, OSError, subprocess.CalledProcessError
                    with self.assertRaises(errors), desk.transaction("apply", desk.plan("apply")[1]):
                        kit.execute("apply", plan(kit))
                    self.assertEqual(file_tree(probe.root), before)
                    self.assertEqual(desk.plasma.read(), old)
                    self.assertEqual(probe.alt, ORIGINAL_ALT)
                    self.assertFalse(any(probe.image.parent.glob(".dollarbird-*")))

    def test_failed_remove_keeps_managed_files_and_original_backup(self):
        for distro in MATRIX:
            with self.subTest(distro=distro), fixture(distro) as (probe, kit, _):
                kit.execute("apply", plan(kit))
                before, previous = file_tree(probe.root), probe.alt.copy()
                probe.failure = "command"
                with self.assertRaises(subprocess.CalledProcessError):
                    kit.execute("remove", plan(kit, "remove"))
                self.assertEqual(file_tree(probe.root), before)
                self.assertEqual(probe.alt, previous)
                probe.failure = ""
                kit.execute("remove", plan(kit, "remove"))

    def test_manual_alternative_preserved(self):
        with fixture("ubuntu", manual=True) as (probe, kit, _):
            previous = probe.alt.copy()
            kit.execute("apply", plan(kit))
            kit.execute("remove", plan(kit, "remove"))
            self.assertEqual(previous, probe.alt)
            self.assertNotIn("--auto", [c[0] for c in probe.commands])

    def test_login_only_and_drift_protection(self):
        with fixture() as (probe, kit, _):
            kit.execute("apply", plan(kit, names=["login"]))
            self.assertFalse(probe.path(boot.DEST).exists())
            self.assertEqual(probe.build_count, 0)
            cfg = probe.path(detect.PLM_CONF)
            changed = cfg.read_bytes() + b"\n[Admin]\nPreference=true\n"
            cfg.write_bytes(changed)
            with self.assertRaisesRegex(storage.Error, "changed"):
                kit.execute("remove", plan(kit, "remove", ["login"]))
            self.assertEqual(cfg.read_bytes(), changed)
            self.assertTrue(kit.manifest("login").exists())

    def test_missing_config_created_and_removed(self):
        with fixture("arch") as (probe, kit, _):
            for path in (detect.PLM_CONF, detect.PLY_CONF):
                probe.path(path).unlink()
            kit.execute("apply", plan(kit))
            kit.execute("remove", plan(kit, "remove"))
            for path in (detect.PLM_CONF, detect.PLY_CONF):
                self.assertFalse(probe.path(path).exists())

    def test_preview_token_detects_changed_settings(self):
        with fixture() as (probe, kit, _):
            expected = plan(kit)
            probe.path(detect.PLM_CONF).write_bytes(AUTH + b"# unexpected change\n")
            before = file_tree(probe.root)
            with self.assertRaisesRegex(storage.Error, "Preview again"):
                kit.execute("apply", expected)
            self.assertEqual(file_tree(probe.root), before)

    def test_interrupted_system_recovery_only(self):
        with fixture() as (probe, kit, _):
            cfg = probe.path(detect.PLY_CONF)
            original = cfg.read_bytes()
            kit.state.mkdir(mode=0o755, parents=True)
            kit.journal.begin([cfg], None)
            cfg.write_bytes(b"partial")
            with self.assertRaisesRegex(storage.Error, "interrupted"):
                kit.plan("apply", "login")
            kit.execute("recover", {})
            self.assertEqual(cfg.read_bytes(), original)
            self.assertFalse(kit.journal.path.exists())
            kit.execute("recover", {})

    def test_group_writable_state_rejected_even_with_matching_owner(self):
        with fixture() as (_, kit, _):
            kit.state.mkdir(parents=True)
            kit.state.chmod(0o775)
            with self.assertRaisesRegex(storage.Error, "Unsafe backup directory"):
                kit.execute("apply", plan(kit, names=["login"]))
            self.assertFalse(kit.journal.path.exists())

    def test_existing_wp_changes_survive_uninstall(self):
        with fixture() as (_, _, desk):
            original = desk.plasma.read()
            with desk.transaction("apply", desk.plan("apply")[1]):
                pass
            desk.plasma.images["1"] = "file:///new.png"
            with desk.transaction("remove", desk.plan("remove")[1]):
                pass
            self.assertEqual(desk.plasma.read(), {**original, "1": "file:///new.png"})
            self.assertFalse(desk.image.exists())

    def test_rollback_after_partial_desktop_change(self):
        with fixture() as (_, _, desk):
            old = desk.plasma.read()
            write = desk.plasma.write

            def partial(values):
                desk.plasma.write = write
                desk.plasma.images["1"] = values["1"]
                raise storage.Error("detached screen")

            desk.plasma.write = partial
            with self.assertRaisesRegex(storage.Error, "detached screen"), \
                    desk.transaction("apply", desk.plan("apply")[1]):
                self.fail("no system code should run")
            self.assertEqual(old, desk.plasma.read())
            self.assertFalse(desk.image.exists())
            self.assertFalse(desk.journal.path.exists())

    def test_unsupported_platform_does_not_fall_through_id_like(self):
        with fixture("custom") as (probe, kit, desk):
            before = file_tree(probe.root)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.resolve("apply", cli.FEATURES, desk, kit), (None, {}))
            self.assertEqual(before, file_tree(probe.root))

    def test_missing_or_invalid_prerequisites(self):
        for target in ("/usr/bin/plymouth", "/usr/bin/dracut", "/usr/bin/lsinitrd", detect.BGRT,
                       "/usr/lib64/plymouth/two-step.so", f"{detect.THEMES}/spinner/entry.png",
                       f"/boot/initramfs-{KERNEL}.img", "/usr/bin/plasmashell"):
            with self.subTest(target=target), fixture() as (p, _, _):
                p.path(target).unlink()
                kit = system.System(FixtureProbe(p.root, KERNEL), ASSETS)
                with self.assertRaises(storage.Skip):
                    kit.plan("apply", "boot")

    def test_other_manager_lite_and_missing_hook_are_skipped(self):
        with fixture("arch") as (p, kit, _):
            p.path("/etc/mkinitcpio.conf").write_text("HOOKS=(base filesystems)\n")
            with self.assertRaisesRegex(storage.Skip, "HOOKS"):
                kit.plan("apply", "boot")
            for dm in ("gdm", "lightdm", "unknown"):
                p.manager = dm
                with self.assertRaises(storage.Skip):
                    kit.plan("apply", "login")
            p.manager = "sddm"
            p.path("/etc/sddm.conf").write_text("[Theme]\nCurrent=dollarbird-lite\n")
            with self.assertRaises(storage.Skip):
                kit.plan("apply", "login")

    def test_symlink_and_unmanaged_destination_guards(self):
        with fixture() as (p, kit, _):
            original = p.path("/etc/crypttab")
            cfg = p.path(detect.PLM_CONF)
            cfg.unlink()
            cfg.symlink_to(original)
            with self.assertRaisesRegex(storage.Error, "linked"):
                kit.plan("apply", "login")
            self.assertEqual(original.read_text(), "untouched\n")
            p.path(boot.DEST).mkdir()
            with self.assertRaisesRegex(storage.Skip, "Unmanaged"):
                kit.plan("apply", "boot")

    def test_concurrent_install_refused(self):
        with fixture() as (_, kit, _), storage.locked(kit.state, 0o755), \
                self.assertRaisesRegex(storage.Error, "transaction"):
            kit.execute("apply", plan(kit))

    def test_non_default_uki_and_immutable_installations(self):
        with fixture("arch") as (probe, kit, _):
            path = probe.path("/etc/mkinitcpio.d/linux.preset")
            path.write_text(path.read_text() + 'default_uki="/efi/EFI/Linux/arch.efi"\n')
            with self.assertRaisesRegex(storage.Skip, "UKI"):
                kit.plan("apply", "boot")
            put(probe.root, "/run/ostree-booted")
            for name in system.COMPONENTS:
                with self.assertRaisesRegex(storage.Skip, "Immutable"):
                    kit.plan("apply", name)
        with fixture() as (probe, kit, _):
            probe.image.write_bytes(b"MZ" + b"_" * 3000)
            before = file_tree(probe.root)
            with self.assertRaisesRegex(storage.Error, "Unified kernel"):
                kit.execute("apply", plan(kit))
            self.assertEqual(probe.build_count, 0)
            self.assertEqual(file_tree(probe.root), before)

    def test_other_kernel_writer_is_not_overwritten(self):
        with fixture() as (probe, kit, _):
            previous = FakeBuild.run

            def concurrent_build(builder, args, capture=False):
                result = previous(builder, args, capture)
                if not capture:
                    probe.image.write_bytes(b"another kernel update")
                return result

            with patch.object(FakeBuild, "run", concurrent_build), \
                    self.assertRaisesRegex(storage.Error, "changed during"):
                kit.execute("apply", plan(kit))
            self.assertEqual(probe.image.read_bytes(), b"another kernel update")
            self.assertFalse(kit.manifest("boot").exists())

    def test_debian_theme_alias_must_stay_in_allowlisted_directory(self):
        with fixture("debian") as (p, kit, _):
            p.path("/etc/sddm.conf").write_text("[Theme]\nCurrent=debian-theme\n")
            alias = p.path("/usr/share/sddm/themes/debian-theme")
            alias.symlink_to("breeze")
            self.assertIn("/breeze/theme.conf.user", kit.plan("apply", "login")[0])
            alias.unlink()
            alias.symlink_to("../../../backgrounds/breeze")
            with self.assertRaisesRegex(storage.Skip, "alias"):
                kit.plan("apply", "login")

    def test_desktop_preview_never_activates_a_session(self):
        bus = desktop.Plasma()
        bus.client = "/usr/bin/gdbus"
        with patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": "test"}), \
                patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
                    args=[], returncode=0, stdout="(false,)")) as call, \
                self.assertRaisesRegex(storage.Skip, "not running"):
            bus.read()
        self.assertEqual(call.call_count, 1)
        self.assertIn("org.freedesktop.DBus.NameHasOwner", call.call_args.args[0])

    def test_alternative_restored_before_removing_theme_on_failed_apply(self):
        with fixture("ubuntu", manual=True) as (p, kit, _):
            selection = p.alt.copy()
            p.failure = "command"

            def require_theme(probe, operation, *args):
                self.assertTrue(p.path(boot.THEME).exists())
                alternatives(probe, operation, *args)

            with patch.object(boot, "update_alternative", require_theme), \
                    self.assertRaises(subprocess.CalledProcessError):
                kit.execute("apply", plan(kit))
            self.assertEqual(p.alt, selection)
            self.assertFalse(p.path(boot.THEME).exists())

    def test_no_privilege_for_preview_status_or_wallpaper(self):
        with fixture() as (p, _, desk), patch.object(cli, "Probe", return_value=p), \
                patch.object(cli, "Desktop", return_value=desk), patch.object(cli, "elevate") as elevate, \
                contextlib.redirect_stdout(io.StringIO()):
            cli.main(["plan"])
            cli.main(["preview"])
            cli.main(["--dry-run"])
            cli.main(["apply", "all", "--yes", "--dry-run"])
            self.assertFalse(desk.plasma.writes)
            cli.main(["status"])
            cli.main(["apply", "--yes", "wallpaper"])
            cli.main(["remove", "wallpaper", "--yes", "--dry-run"])
            self.assertTrue(desk.image.exists())
            cli.main(["remove", "wallpaper", "--yes"])
            elevate.assert_not_called()

    def test_privilege_boundary_omits_ui_and_unselected_images(self):
        request = json.loads(cli.system_request("apply", {"boot": "token"}, ASSETS))
        self.assertEqual(set(request["assets"]), {"watermark.png"})
        self.assertNotIn("desktop", request)
        self.assertNotIn("cli", request)
        proc = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", cli.LOADER, "bad"],
                              input=b"{}", capture_output=True, check=False)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(b"integrity check failed", proc.stderr)


class ParsingTests(unittest.TestCase):
    def test_os_release_is_data(self):
        self.assertEqual(detect.os_release('ID="$(id)"\nVERSION_ID="45"\nID_LIKE=fedora'),
                         {"VERSION_ID": "45"})

    def test_kconfig_nested_sections_comments_and_crlf(self):
        src = "[Greeter]\r\n# prior\r\nImage=untouched\r\n" + system.PLM_SECTION + "\r\nImage=old\r\n"
        out = detect.patch(src, system.PLM_SECTION, {"Image": "ok"})
        self.assertEqual(out, src.replace("=old", "=ok"))
        self.assertEqual(out, detect.patch(out, system.PLM_SECTION, {"Image": "ok"}))

    def test_immutable_duplicate_and_ambiguous_keys_fail_closed(self):
        for src in ("[A][$i]\n", "[A]\nKey[$i]=1\n", "[A]\nKey=1\nKey=2\n", "[A]\n[A]\n"):
            with self.subTest(src=src), self.assertRaises(storage.Skip):
                detect.patch(src, "[A]", {"Key": "new"})

    def test_menu_rejects_accidental_apply(self):
        with contextlib.redirect_stdout(io.StringIO()):
            for key in (None, "", "p"):
                with patch.object(cli, "ask", return_value=key):
                    self.assertEqual(cli.menu(), ("plan", cli.FEATURES))
            with patch.object(cli, "ask", return_value="1,3"):
                self.assertEqual(cli.menu(), ("apply", ("wallpaper", "boot")))
            with patch.object(cli, "ask", return_value="invalid"), self.assertRaises(storage.Error):
                cli.menu()


if __name__ == "__main__":
    unittest.main()
