"""Pure decisions of the BasHarness runner on Windows (no processes, no files): unit-tested in test_windows_logic.py.

What Linux gets from Proton and gamescope, Windows gets like this (each point measured or read, see README "Windows"):
- the player's saves and options: the game asks Windows for the Documents folder, and Windows builds it from the
  process's USERPROFILE, so the game gets a profile folder of the harness;
- the player's Player.log: Unity writes its log where -logFile says;
- nothing on the desktop: the game's window is created on a desktop of its own.
"""

from __future__ import annotations

import json
import ntpath
import re
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import harness_logic as logic

# Folders Windows looks up under the profile; a lookup of a missing one fails (LocalAppData: 0x80070003, measured).
PROFILE_DIRS = ("Documents", "AppData/Local", "AppData/Roaming", "AppData/LocalLow")
# The game's Unity settings (window size and mode), shared with the player's game: put back after every run.
REGISTRY_KEY = r"Software\Warpfrog\BladeAndSorcery"
DESKTOP = "bas-harness"
# Images that run from the mirror: the game and Unity's crash handler, which the game starts beside itself.
MIRROR_IMAGES = ("bladeandsorcery", "unitycrashhandler64")
GAME_IMAGE = "bladeandsorcery"


def launch_command(exe: str, args: Sequence[str], log_file: str, size: Tuple[int, int]) -> List[str]:
    """The game's own executable. -logFile keeps the player's Player.log theirs; the window is never fullscreen."""
    width, height = size
    return ([exe] + list(args) + ["-logFile", log_file, "-screen-fullscreen", "0",
                                  "-screen-width", str(width), "-screen-height", str(height)])


def launch_env(base: Dict[str, str], profile_dir: str, scenario: str, output: str) -> Dict[str, str]:
    env = dict(base)
    env.update({
        "USERPROFILE": profile_dir,
        "SteamAppId": logic.APP_ID,
        "SteamGameId": logic.APP_ID,
        "BAS_HARNESS_SCENARIO": scenario,
        "BAS_HARNESS_OUTPUT": output,
    })
    return env


def env_block(env: Dict[str, str]) -> str:
    """CreateProcessW's environment: NAME=value entries, sorted without case, each ended by NUL, one more at the end."""
    return "".join(f"{k}={v}\0" for k, v in sorted(env.items(), key=lambda kv: kv[0].upper())) + "\0"


def _norm(path: str) -> str:
    if path.startswith("\\\\?\\"):
        path = path[4:]
    return ntpath.normpath(path).rstrip("\\").lower()


def same_path(a: str, b: str) -> bool:
    """Two spellings of one Windows path (os.readlink gives a junction's target with the \\\\?\\ prefix)."""
    return _norm(a) == _norm(b)


def same_drive(a: str, b: str) -> bool:
    return ntpath.splitdrive(_norm(a))[0] == ntpath.splitdrive(_norm(b))[0]


def inside(path: str, folder: str) -> bool:
    return _norm(path).startswith(_norm(folder) + "\\")


def steam_library(vdf: str, app_id: str) -> Optional[str]:
    """The Steam library that holds an app, from steamapps/libraryfolders.vdf."""
    parts = re.split(r'"path"\s+"((?:[^"\\]|\\.)*)"', vdf)
    for path, rest in zip(parts[1::2], parts[2::2]):
        if re.search(r'"%s"\s+"' % re.escape(app_id), rest):
            return path.replace("\\\\", "\\")
    return None


def process_rows(text: str) -> List[Tuple[int, str, str]]:
    """Win32_Process as JSON -> (pid, image name without .exe in lower case, command line or else the image's path)."""
    if not text.strip():
        return []
    rows = json.loads(text)
    if isinstance(rows, dict):
        rows = [rows]
    result = []
    for row in rows:
        name = (row.get("Name") or "").lower()
        if name.endswith(".exe"):
            name = name[:-4]
        result.append((int(row["ProcessId"]), name, row.get("CommandLine") or row.get("ExecutablePath") or ""))
    return result


def game_pids(processes: Iterable[Tuple[int, str, str]]) -> List[int]:
    return [pid for pid, name, _ in processes if name == GAME_IMAGE]


def mirror_pids(processes: Iterable[Tuple[int, str, str]], mirror: str) -> List[int]:
    """Processes started from the harness's mirror: the only ones a run may end."""
    needle = _norm(mirror) + "\\"
    return [pid for pid, name, cmdline in processes if name in MIRROR_IMAGES and needle in cmdline.lower()]


def registry_restore(before: Dict[str, tuple], after: Dict[str, tuple]) -> Tuple[Dict[str, tuple], List[str]]:
    """Values to write back (changed or removed by the run) and names to delete (added by the run)."""
    to_set = {name: value for name, value in before.items() if after.get(name) != value}
    return to_set, sorted(name for name in after if name not in before)


def changed_files(before: Dict[str, tuple], after: Dict[str, tuple]) -> List[str]:
    """Names whose (size, mtime) differ between two looks at the player's own files, or that came or went."""
    return sorted(name for name in set(before) | set(after) if before.get(name) != after.get(name))


def with_player_files(result: str, reasons: Sequence[str], changed: Sequence[str]) -> Tuple[str, List[str]]:
    """A run that touched the player's saves, options or log is a FAIL, whatever the scenario said."""
    if not changed:
        return result, list(reasons)
    return "FAIL", list(reasons) + [f"the run changed the player's own file: {name}" for name in changed]


def preflight_problem(python: Tuple[int, int], game_pids: Sequence[int], steam: bool, exe_exists: bool,
                      same_drive: bool) -> Optional[str]:
    if python < (3, 12):
        return "Python 3.12 or newer is needed on Windows (junctions)"
    if game_pids:
        return f"Blade & Sorcery is already running (pid {list(game_pids)}); close it first"
    if not steam:
        return "Steam is not running (the game needs it for its entitlement check)"
    if not exe_exists:
        return "game not found"
    if not same_drive:
        return "the harness folder (--home) must be on the same drive as the game (its files are hard links)"
    return None
