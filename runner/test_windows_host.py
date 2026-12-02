"""Tests of the Windows host layer against Windows itself (skipped elsewhere): python -m unittest discover -s runner"""

import ctypes
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

WINDOWS = os.name == "nt"
if WINDOWS:
    import windows_host as host

TITLE = "bas-harness-probe-window"
PROFILE = "C:" + chr(92) + "harness profile"
# A top-level window that is never shown: found by its title, takes no focus and flashes nothing on the screen.
CHILD = (f"import ctypes, time; ctypes.windll.user32.CreateWindowExW(0, 'STATIC', '{TITLE}', 0, 0, 0, 10, 10, 0, 0, 0, 0); "
         "time.sleep(30)")


def wait_for(check, seconds=10.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.1)
    return False


@unittest.skipUnless(WINDOWS, "Windows only")
class HiddenDesktopTests(unittest.TestCase):
    def test_a_hidden_process_shows_its_window_on_its_own_desktop_only(self):
        process = host.GameProcess([sys.executable, "-c", CHILD], dict(os.environ), os.getcwd(), hidden=True)
        try:
            self.assertTrue(wait_for(lambda: TITLE in process.window_titles()), "no window on the harness desktop")
            self.assertEqual(ctypes.windll.user32.FindWindowW(None, TITLE), 0, "the window is on the user's desktop")
            self.assertIsNone(process.poll())
        finally:
            process.stop()

    def test_a_visible_process_shows_its_window_on_the_users_desktop(self):
        process = host.GameProcess([sys.executable, "-c", CHILD], dict(os.environ), os.getcwd(), hidden=False)
        try:
            self.assertTrue(wait_for(lambda: ctypes.windll.user32.FindWindowW(None, TITLE) != 0))
        finally:
            process.stop()
        self.assertTrue(wait_for(lambda: ctypes.windll.user32.FindWindowW(None, TITLE) == 0), "the process outlived stop()")

    def test_the_child_gets_the_environment_it_was_given(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "out.txt"
            code = "import os; open(os.environ['PROBE_OUT'], 'w').write(os.environ['USERPROFILE'])"
            env = dict(os.environ, USERPROFILE=PROFILE, PROBE_OUT=str(out))
            process = host.GameProcess([sys.executable, "-c", code], env, folder, hidden=True)
            try:
                self.assertTrue(wait_for(lambda: process.poll() is not None))
                self.assertEqual(process.poll(), 0)
            finally:
                process.stop()
            self.assertEqual(out.read_text(), PROFILE)


@unittest.skipUnless(WINDOWS, "Windows only")
class LinkTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        (self.root / "game/Managed").mkdir(parents=True)
        (self.root / "game/Managed/a.dll").write_text("one")
        (self.root / "game/data.unity3d").write_text("data")
        (self.root / "mirror").mkdir()

    def tearDown(self):
        for child in (self.root / "mirror").iterdir():
            host.remove_link(child)
        self.folder.cleanup()

    def test_a_folder_becomes_a_junction_and_a_file_a_hard_link(self):
        host.link(self.root / "game/Managed", self.root / "mirror/Managed")
        host.link(self.root / "game/data.unity3d", self.root / "mirror/data.unity3d")
        self.assertTrue(os.path.isjunction(self.root / "mirror/Managed"))
        self.assertEqual((self.root / "mirror/Managed/a.dll").read_text(), "one")
        self.assertTrue(os.path.samefile(self.root / "game/data.unity3d", self.root / "mirror/data.unity3d"))

    def test_linking_again_changes_nothing(self):
        for _ in range(2):
            host.link(self.root / "game/Managed", self.root / "mirror/Managed")
            host.link(self.root / "game/data.unity3d", self.root / "mirror/data.unity3d")
        self.assertEqual(os.stat(self.root / "game/data.unity3d").st_nlink, 2)

    def test_a_file_the_game_update_replaced_is_linked_again(self):
        host.link(self.root / "game/data.unity3d", self.root / "mirror/data.unity3d")
        os.remove(self.root / "game/data.unity3d")
        (self.root / "game/data.unity3d").write_text("updated")
        self.assertEqual((self.root / "mirror/data.unity3d").read_text(), "data")
        host.link(self.root / "game/data.unity3d", self.root / "mirror/data.unity3d")
        self.assertEqual((self.root / "mirror/data.unity3d").read_text(), "updated")

    def test_removing_a_junction_leaves_the_games_folder_alone(self):
        host.link(self.root / "game/Managed", self.root / "mirror/Managed")
        host.remove_link(self.root / "mirror/Managed")
        self.assertFalse((self.root / "mirror/Managed").exists())
        self.assertEqual((self.root / "game/Managed/a.dll").read_text(), "one")

    def test_a_junction_to_another_folder_is_pointed_at_the_right_one(self):
        (self.root / "game/Other").mkdir()
        host.link(self.root / "game/Other", self.root / "mirror/Managed")
        host.link(self.root / "game/Managed", self.root / "mirror/Managed")
        self.assertEqual((self.root / "mirror/Managed/a.dll").read_text(), "one")


@unittest.skipUnless(WINDOWS, "Windows only")
class ProfileTests(unittest.TestCase):
    def test_the_documents_folder_follows_the_profile_the_game_is_given(self):
        # The measurement the save isolation rests on: SHGetFolderPath (what the game's Mono calls) builds the
        # Documents folder from the process's USERPROFILE.
        with tempfile.TemporaryDirectory() as folder:
            host.prepare_profile(Path(folder))
            out = Path(folder) / "out.txt"
            code = ("import ctypes, os; b = ctypes.create_unicode_buffer(260); "
                    "ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, b); open(os.environ['PROBE_OUT'], 'w').write(b.value)")
            env = dict(os.environ, USERPROFILE=folder, PROBE_OUT=str(out))
            process = host.GameProcess([sys.executable, "-c", code], env, folder, hidden=True)
            try:
                self.assertTrue(wait_for(lambda: process.poll() is not None))
            finally:
                process.stop()
            self.assertTrue(os.path.samefile(out.read_text(), Path(folder) / "Documents"))


if __name__ == "__main__":
    unittest.main()
