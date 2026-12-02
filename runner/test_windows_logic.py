"""Unit tests for the Windows runner's pure logic: python -m unittest discover -s runner"""

import json
import unittest

import harness_logic as logic
import windows_logic as win

VDF = '''"libraryfolders"
{
	"0"
	{
		"path"		"C:\\\\Program Files (x86)\\\\Steam"
		"apps"
		{
			"228980"		"1"
		}
	}
	"1"
	{
		"path"		"D:\\\\Games\\\\SteamLibrary"
		"apps"
		{
			"629730"		"34000000000"
		}
	}
}
'''


class LaunchTests(unittest.TestCase):
    def test_the_game_starts_from_its_own_exe_with_its_log_in_the_run_folder(self):
        cmd = win.launch_command("C:\\h\\game\\BladeAndSorcery.exe", ["-level", "Arena"], "C:\\run\\Player.log")
        self.assertEqual(cmd, ["C:\\h\\game\\BladeAndSorcery.exe", "-level", "Arena", "-logFile", "C:\\run\\Player.log"])

    def test_env_moves_the_documents_folder_and_passes_the_scenario(self):
        env = win.launch_env({"PATH": "C:\\bin", "USERPROFILE": "C:\\Users\\p"}, "C:\\h\\profile", "C:\\run\\s.txt", "C:\\run", (1280, 720))
        self.assertEqual(env["USERPROFILE"], "C:\\h\\profile")
        self.assertEqual(env["SteamAppId"], logic.APP_ID)
        self.assertEqual(env["SteamGameId"], logic.APP_ID)
        self.assertEqual(env["BAS_HARNESS_SCENARIO"], "C:\\run\\s.txt")
        self.assertEqual(env["BAS_HARNESS_OUTPUT"], "C:\\run")
        self.assertEqual(env["PATH"], "C:\\bin")
        # The window's size goes to the harness mod: nothing given to the game at startup lasts (see launch_env).
        self.assertEqual(env["BAS_HARNESS_SIZE"], "1280x720")

    def test_env_does_not_change_the_callers_dict(self):
        base = {"USERPROFILE": "C:\\Users\\p"}
        win.launch_env(base, "C:\\h\\profile", "s", "o", (1, 1))
        self.assertEqual(base, {"USERPROFILE": "C:\\Users\\p"})

    def test_env_block_is_sorted_without_case_and_double_terminated(self):
        self.assertEqual(win.env_block({"b": "2", "A": "1"}), "A=1\0b=2\0\0")

    def test_the_profile_has_the_folders_windows_looks_up(self):
        self.assertIn("Documents", win.PROFILE_DIRS)
        self.assertIn("AppData/Local", win.PROFILE_DIRS)


class PathTests(unittest.TestCase):
    def test_a_junctions_target_reads_with_a_prefix_and_any_case(self):
        self.assertTrue(win.same_path("\\\\?\\C:\\Steam\\Game\\Managed", "c:/steam/game/Managed/"))

    def test_different_folders_differ(self):
        self.assertFalse(win.same_path("C:\\Steam\\Game\\Managed", "C:\\Steam\\Game\\Plugins"))

    def test_same_drive_is_needed_for_hard_links(self):
        self.assertTrue(win.same_drive("C:\\Steam\\x", "c:\\Users\\y"))
        self.assertFalse(win.same_drive("C:\\Steam\\x", "D:\\h"))

    def test_inside(self):
        self.assertTrue(win.inside("C:\\h\\game\\Data\\Mods", "c:\\h\\game"))
        self.assertFalse(win.inside("C:\\Steam\\Game\\Data\\Mods", "C:\\h\\game"))
        self.assertFalse(win.inside("C:\\h\\game2\\Mods", "C:\\h\\game"))


class SteamLibraryTests(unittest.TestCase):
    def test_the_library_that_holds_the_game_is_found(self):
        self.assertEqual(win.steam_library(VDF, "629730"), "D:\\Games\\SteamLibrary")

    def test_another_app_in_the_first_library(self):
        self.assertEqual(win.steam_library(VDF, "228980"), "C:\\Program Files (x86)\\Steam")

    def test_a_game_that_is_not_installed(self):
        self.assertIsNone(win.steam_library(VDF, "1"))
        self.assertIsNone(win.steam_library("", "629730"))


class ProcessTests(unittest.TestCase):
    ROWS = [
        {"ProcessId": 1, "Name": "steam.exe", "CommandLine": "\"C:\\Steam\\steam.exe\"", "ExecutablePath": "C:\\Steam\\steam.exe"},
        {"ProcessId": 2, "Name": "BladeAndSorcery.exe", "CommandLine": None,
         "ExecutablePath": "C:\\H\\game\\BladeAndSorcery.exe"},
        {"ProcessId": 3, "Name": "python.exe", "CommandLine": "python bas_harness.py BladeAndSorcery.exe", "ExecutablePath": "C:\\py\\python.exe"},
        {"ProcessId": 4, "Name": "UnityCrashHandler64.exe", "CommandLine": "\"C:\\h\\game\\UnityCrashHandler64.exe\" --attach 2",
         "ExecutablePath": "C:\\h\\game\\UnityCrashHandler64.exe"},
        {"ProcessId": 5, "Name": "BladeAndSorcery.exe", "CommandLine": "\"C:\\Steam\\g\\BladeAndSorcery.exe\"",
         "ExecutablePath": "C:\\Steam\\g\\BladeAndSorcery.exe"},
        {"ProcessId": 6, "Name": "System", "CommandLine": None, "ExecutablePath": None},
    ]

    def procs(self):
        return win.process_rows(json.dumps(self.ROWS))

    def test_rows_become_pid_name_and_command_line_or_path(self):
        procs = self.procs()
        self.assertEqual(procs[0], (1, "steam", "\"C:\\Steam\\steam.exe\""))
        self.assertEqual(procs[1], (2, "bladeandsorcery", "C:\\H\\game\\BladeAndSorcery.exe"))
        self.assertEqual(procs[5], (6, "system", ""))

    def test_one_process_comes_as_an_object_not_a_list(self):
        self.assertEqual(win.process_rows(json.dumps(self.ROWS[0])), [(1, "steam", "\"C:\\Steam\\steam.exe\"")])

    def test_no_output_is_no_process(self):
        self.assertEqual(win.process_rows(""), [])

    def test_the_game_is_found_by_its_image_name_not_by_a_shell_that_names_it(self):
        self.assertEqual(win.game_pids(self.procs()), [2, 5])

    def test_steam_running_uses_the_same_rule_as_linux(self):
        self.assertTrue(logic.steam_running(self.procs()))

    def test_only_the_mirrors_own_processes_are_ended(self):
        self.assertEqual(win.mirror_pids(self.procs(), "C:\\h\\game"), [2, 4])


class RegistryTests(unittest.TestCase):
    def test_changed_and_removed_values_are_written_back_and_new_ones_deleted(self):
        before = {"Width": (1920, 4), "Mode": (3, 4), "Gone": (1, 4)}
        after = {"Width": (1280, 4), "Mode": (3, 4), "New": (b"1", 3)}
        to_set, to_delete = win.registry_restore(before, after)
        self.assertEqual(to_set, {"Width": (1920, 4), "Gone": (1, 4)})
        self.assertEqual(to_delete, ["New"])

    def test_nothing_changed_nothing_written(self):
        same = {"Width": (1920, 4)}
        self.assertEqual(win.registry_restore(same, dict(same)), ({}, []))

    def test_a_key_that_did_not_exist_is_emptied_again(self):
        self.assertEqual(win.registry_restore({}, {"B": (1, 4), "A": (2, 4)}), ({}, ["A", "B"]))


class PlayerFilesTests(unittest.TestCase):
    def test_changed_new_and_removed_files_are_named(self):
        before = {"Options.opt": (10, 1), "Player.log": (5, 1), "old.chr": (1, 1)}
        after = {"Options.opt": (10, 1), "Player.log": (6, 2), "new.chr": (1, 1)}
        self.assertEqual(win.changed_files(before, after), ["Player.log", "new.chr", "old.chr"])

    def test_untouched(self):
        self.assertEqual(win.changed_files({"a": (1, 1)}, {"a": (1, 1)}), [])

    def test_a_touched_player_file_fails_a_passed_run(self):
        result, reasons = win.with_player_files("PASS", [], ["Options.opt"])
        self.assertEqual(result, "FAIL")
        self.assertEqual(reasons, ["the run changed the player's own file: Options.opt"])

    def test_untouched_player_files_keep_the_verdict(self):
        self.assertEqual(win.with_player_files("PASS", [], []), ("PASS", []))
        self.assertEqual(win.with_player_files("FAIL", ["x"], []), ("FAIL", ["x"]))


class LanguageTests(unittest.TestCase):
    # First Windows run (2026-12-02): option-exists ... display=Enabled failed with "is 'Aktiviert'". A new Options
    # object takes Application.systemLanguage (Options.cs, ThunderRoad 1.4.0), German on this machine; the scenarios
    # are written against the English texts.
    SEED = {"version": win.OPTIONS_VERSION, "language": "English"}

    def test_a_new_profile_gets_an_options_file_the_game_accepts_in_english(self):
        self.assertEqual(json.loads(win.options_in_english(None)), self.SEED)

    def test_an_existing_options_file_keeps_everything_but_the_language(self):
        text = json.dumps({"version": 10, "language": "German", "masterVolume": 0.5, "modOptions": [{"modName": "DMCS"}]})
        changed = json.loads(win.options_in_english(text))
        self.assertEqual(changed, {"version": 10, "language": "English", "masterVolume": 0.5, "modOptions": [{"modName": "DMCS"}]})

    def test_a_broken_options_file_is_replaced_by_the_seed(self):
        self.assertEqual(json.loads(win.options_in_english("{ not json")), self.SEED)
        self.assertEqual(json.loads(win.options_in_english("[1, 2]")), self.SEED)

    def test_language_of(self):
        self.assertEqual(win.language_of('{"language": "German"}'), "German")
        self.assertIsNone(win.language_of(None))
        self.assertIsNone(win.language_of("{ not json"))
        self.assertIsNone(win.language_of("{}"))

    def test_a_failed_run_in_another_language_says_so(self):
        result, reasons = win.with_language("FAIL", ["step 6 failed"], "German")
        self.assertEqual(result, "FAIL")
        self.assertEqual(len(reasons), 2)
        self.assertIn("German", reasons[1])

    def test_english_or_a_passed_run_adds_nothing(self):
        self.assertEqual(win.with_language("FAIL", ["x"], "English"), ("FAIL", ["x"]))
        self.assertEqual(win.with_language("PASS", [], "German"), ("PASS", []))
        self.assertEqual(win.with_language("FAIL", ["x"], None), ("FAIL", ["x", win.with_language("FAIL", [], None)[1][0]]))


class PreflightTests(unittest.TestCase):
    OK = dict(python=(3, 12), game_pids=[], steam=True, exe_exists=True, same_drive=True)

    def problem(self, **change):
        return win.preflight_problem(**{**self.OK, **change})

    def test_all_fine(self):
        self.assertIsNone(self.problem())

    def test_each_refusal(self):
        self.assertIn("Python 3.12", self.problem(python=(3, 11)))
        self.assertIn("already running", self.problem(game_pids=[7]))
        self.assertIn("Steam is not running", self.problem(steam=False))
        self.assertIn("game not found", self.problem(exe_exists=False))
        self.assertIn("same drive", self.problem(same_drive=False))


if __name__ == "__main__":
    unittest.main()
