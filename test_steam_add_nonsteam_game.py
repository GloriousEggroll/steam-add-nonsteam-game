#!/usr/bin/env python3

from __future__ import annotations

import importlib.machinery
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from urllib.parse import quote


SCRIPT = Path(__file__).with_name("steam-add-nonsteam-game")
LOADER = importlib.machinery.SourceFileLoader("steam_add_nonsteam_game", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
assert SPEC is not None
MODULE = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(MODULE)


class SteamAddNonSteamGameTests(unittest.TestCase):
    def test_url_encodes_the_entire_absolute_path(self) -> None:
        path = Path("/home/test/My Games/example.desktop")
        self.assertEqual(
            MODULE.steam_url(path),
            f"steam://addnonsteamgame/{quote(str(path), safe='')}",
        )

    def test_desktop_name_uses_launcher_name(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            launcher = Path(directory) / "example.desktop"
            launcher.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=Example Game\n"
                "Exec=/usr/bin/example\n",
                encoding="utf-8",
            )
            self.assertEqual(MODULE.desktop_name(launcher), "Example Game")

    def test_duplicate_check_requires_an_exact_nul_terminated_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            shortcuts = Path(directory) / "shortcuts.vdf"
            target = Path("/opt/games/example")
            shortcuts.write_bytes(b"ShortcutPath\0/opt/games/example\0")
            self.assertTrue(MODULE.shortcut_contains_path(shortcuts, target))
            self.assertFalse(
                MODULE.shortcut_contains_path(shortcuts, Path("/opt/games/ex"))
            )

    def test_resolve_accepts_desktop_file_without_exec_bit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            launcher = Path(directory) / "example.desktop"
            launcher.touch(mode=0o600)
            self.assertEqual(MODULE.resolve_program(launcher), launcher.resolve())

    def test_resolve_rejects_non_executable_plain_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            plain_file = Path(directory) / "example"
            plain_file.touch(mode=0o600)
            with self.assertRaisesRegex(ValueError, "is not executable"):
                MODULE.resolve_program(plain_file)

    def test_nonexistent_target_is_preserved_as_literal_text(self) -> None:
        target = "lutris:rungameid/220"
        self.assertEqual(MODULE.resolve_program(target), target)

    def test_literal_target_is_encoded_as_supplied(self) -> None:
        target = "lutris:rungameid/220"
        self.assertEqual(
            MODULE.steam_url(target),
            "steam://addnonsteamgame/lutris%3Arungameid%2F220",
        )

    def test_duplicate_check_accepts_literal_target(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            shortcuts = Path(directory) / "shortcuts.vdf"
            target = "lutris:rungameid/220"
            shortcuts.write_bytes(b"Exe\0lutris:rungameid/220\0")
            self.assertTrue(MODULE.shortcut_contains_target(shortcuts, target))

    def test_custom_launcher_path_is_stable_and_title_specific(self) -> None:
        source = Path("/usr/bin/protonplus")
        data_home = Path("/home/test/.local/share")
        first = MODULE.custom_launcher_path(source, "Proton Plus", data_home)
        second = MODULE.custom_launcher_path(source, "Proton Plus", data_home)
        different = MODULE.custom_launcher_path(source, "Another Name", data_home)
        self.assertEqual(first, second)
        self.assertNotEqual(first, different)
        self.assertEqual(
            first.parent,
            data_home / "applications/steam-add-nonsteam-game",
        )

    def test_render_custom_launcher_for_executable(self) -> None:
        source = Path('/opt/Proton $Tools/proton"plus')
        contents = MODULE.render_custom_launcher(source, "Proton Plus")
        self.assertIn("Name=Proton Plus\n", contents)
        self.assertIn(
            'Exec="/opt/Proton \\$Tools/proton\\"plus"\n',
            contents,
        )
        self.assertIn("Terminal=false\n", contents)

    def test_render_custom_launcher_for_literal_target(self) -> None:
        with mock.patch.object(
            MODULE.shutil,
            "which",
            return_value="/usr/bin/lutris",
        ):
            contents = MODULE.render_custom_launcher(
                "lutris:rungameid/220",
                "My Lutris Game",
            )
            self.assertIn("Name=My Lutris Game\n", contents)
            self.assertIn(
                'Exec="lutris" "lutris:rungameid/220"\n',
                contents,
            )
            self.assertNotIn("\nPath=", contents)

    def test_literal_uri_falls_back_to_xdg_open(self) -> None:
        with mock.patch.object(MODULE.shutil, "which", return_value=None):
            self.assertEqual(
                MODULE.literal_exec_line("custom-scheme:game/1"),
                '"xdg-open" "custom-scheme:game/1"',
            )

    def test_custom_title_copy_preserves_desktop_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            launcher = Path(directory) / "example.desktop"
            launcher.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=Old Name\n"
                "Name[de]=Alter Name\n"
                "Exec=/usr/bin/example --flag\n"
                "Icon=example-icon\n",
                encoding="utf-8",
            )
            contents = MODULE.render_custom_launcher(launcher, "New Name")
            self.assertIn("Name=New Name\n", contents)
            self.assertNotIn("Name[de]", contents)
            self.assertIn("Exec=/usr/bin/example --flag\n", contents)
            self.assertIn("Icon=example-icon\n", contents)

    def test_custom_title_must_be_nonempty_and_single_line(self) -> None:
        with self.assertRaises(ValueError):
            MODULE.validate_title("  ")
        with self.assertRaises(ValueError):
            MODULE.validate_title("One\nTwo")
        self.assertEqual(MODULE.validate_title(" Proton Plus "), "Proton Plus")


if __name__ == "__main__":
    unittest.main()
