"""What the BasHarness runner does to Windows itself: processes, links, the registry, a desktop of its own.
Imported on Windows only. The decisions are in windows_logic.py."""

from __future__ import annotations

import _winapi
import ctypes
import os
import shutil
import subprocess
import time
import winreg
from ctypes import wintypes as w
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import harness_logic as logic
import windows_logic as win

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

GENERIC_ALL = 0x10000000
CREATE_UNICODE_ENVIRONMENT = 0x00000400
WAIT_OBJECT_0 = 0
CSIDL_PERSONAL = 5


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("lpReserved", w.LPWSTR), ("lpDesktop", w.LPWSTR), ("lpTitle", w.LPWSTR),
                ("dwX", w.DWORD), ("dwY", w.DWORD), ("dwXSize", w.DWORD), ("dwYSize", w.DWORD),
                ("dwXCountChars", w.DWORD), ("dwYCountChars", w.DWORD), ("dwFillAttribute", w.DWORD),
                ("dwFlags", w.DWORD), ("wShowWindow", w.WORD), ("cbReserved2", w.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", w.HANDLE), ("hStdOutput", w.HANDLE),
                ("hStdError", w.HANDLE)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", w.HANDLE), ("hThread", w.HANDLE), ("dwProcessId", w.DWORD), ("dwThreadId", w.DWORD)]


user32.CreateDesktopW.restype = w.HANDLE
user32.CreateDesktopW.argtypes = [w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p]
user32.CloseDesktop.argtypes = [w.HANDLE]
kernel32.CreateProcessW.restype = w.BOOL
kernel32.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL, w.DWORD,
                                    ctypes.c_void_p, w.LPCWSTR, ctypes.POINTER(STARTUPINFOW),
                                    ctypes.POINTER(PROCESS_INFORMATION)]
kernel32.WaitForSingleObject.restype = w.DWORD
kernel32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
kernel32.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
kernel32.CloseHandle.argtypes = [w.HANDLE]
shell32.SHGetFolderPathW.argtypes = [w.HWND, ctypes.c_int, w.HANDLE, w.DWORD, w.LPWSTR]
WNDENUMPROC = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
user32.EnumDesktopWindows.argtypes = [w.HANDLE, WNDENUMPROC, w.LPARAM]
user32.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]


class GameProcess:
    """A process started on the user's desktop, or (hidden) on a desktop of its own: its windows are created there,
    are never shown and never take the keyboard or the mouse."""

    def __init__(self, command: Sequence[str], env: Dict[str, str], cwd: str, hidden: bool):
        self.desktop = None
        startup = STARTUPINFOW()
        startup.cb = ctypes.sizeof(STARTUPINFOW)
        if hidden:
            self.desktop = user32.CreateDesktopW(win.DESKTOP, None, None, 0, GENERIC_ALL, None)
            if not self.desktop:
                raise ctypes.WinError(ctypes.get_last_error())
            startup.lpDesktop = "WinSta0\\" + win.DESKTOP
        info = PROCESS_INFORMATION()
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline(list(command)))
        block = ctypes.create_unicode_buffer(win.env_block(env))
        if not kernel32.CreateProcessW(None, line, None, None, False, CREATE_UNICODE_ENVIRONMENT, block, cwd,
                                       ctypes.byref(startup), ctypes.byref(info)):
            error = ctypes.WinError(ctypes.get_last_error())
            self._close_desktop()
            raise error
        kernel32.CloseHandle(info.hThread)
        self.handle = info.hProcess
        self.pid = int(info.dwProcessId)

    def poll(self) -> Optional[int]:
        """None while it runs, else its exit code (as subprocess.Popen.poll)."""
        if kernel32.WaitForSingleObject(self.handle, 0) != WAIT_OBJECT_0:
            return None
        code = w.DWORD()
        kernel32.GetExitCodeProcess(self.handle, ctypes.byref(code))
        return int(code.value)

    def window_titles(self) -> List[str]:
        """Titles of the windows on the process's own desktop (hidden runs only)."""
        titles: List[str] = []

        def each(hwnd, _):
            text = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, text, 256)
            if text.value:
                titles.append(text.value)
            return True

        if self.desktop:
            user32.EnumDesktopWindows(self.desktop, WNDENUMPROC(each), 0)
        return titles

    def stop(self, wait_seconds: float = 15) -> None:
        """Ends the process and everything it started, then lets go of its desktop."""
        if self.poll() is None:
            subprocess.run(["taskkill", "/PID", str(self.pid), "/T", "/F"], capture_output=True)
            kernel32.WaitForSingleObject(self.handle, int(wait_seconds * 1000))
        kernel32.CloseHandle(self.handle)
        self._close_desktop()

    def _close_desktop(self) -> None:
        if self.desktop:
            user32.CloseDesktop(self.desktop)
            self.desktop = None


def processes() -> List[Tuple[int, str, str]]:
    script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | "
              "Select-Object ProcessId,Name,CommandLine,ExecutablePath | ConvertTo-Json -Compress")
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True)
    return win.process_rows(done.stdout.decode("utf-8", "replace"))


def kill_mirror_game(mirror: Path) -> None:
    for pid in win.mirror_pids(processes(), str(mirror)):
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)


def documents_dir() -> Path:
    """The player's own Documents folder, as the game asks for it (SHGetFolderPath)."""
    buffer = ctypes.create_unicode_buffer(260)
    if shell32.SHGetFolderPathW(None, CSIDL_PERSONAL, None, 0, buffer) != 0:
        return Path(os.environ["USERPROFILE"]) / "Documents"
    return Path(buffer.value)


def default_game() -> Path:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = Path(winreg.QueryValueEx(key, "SteamPath")[0])
        library = win.steam_library((steam / "steamapps/libraryfolders.vdf").read_text(errors="replace"), logic.APP_ID)
    except OSError:
        library = None
    return Path(library or "C:/Program Files (x86)/Steam") / "steamapps/common/Blade & Sorcery"


def default_home() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "bas-harness"


def prepare_profile(profile: Path) -> None:
    """The folders Windows looks up, and the game's options in English (win.options_in_english)."""
    for name in win.PROFILE_DIRS:
        (profile / name).mkdir(parents=True, exist_ok=True)
    options = profile / win.OPTIONS_FILE
    options.parent.mkdir(parents=True, exist_ok=True)
    options.write_text(win.options_in_english(read_text(options)), encoding="utf-8")


def read_text(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8-sig")
    except OSError:
        return None


def profile_language(profile: Path) -> Optional[str]:
    return win.language_of(read_text(profile / win.OPTIONS_FILE))


def remove_link(target: Path) -> None:
    """Takes a link, a junction or a mirror-owned file or folder away; a junction's target is never entered."""
    if os.path.isjunction(target):
        os.rmdir(target)
    elif target.is_symlink() or target.is_file():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)


def link(source: Path, target: Path) -> None:
    """A folder becomes a junction, a file a hard link: neither needs the right to create symbolic links.
    A hard link keeps the old content when Steam replaces the game's file, so it is compared on every run."""
    if source.is_dir():
        if os.path.isjunction(target) and win.same_path(os.readlink(target), str(source)):
            return
        remove_link(target)
        _winapi.CreateJunction(str(source), str(target))
        return
    if target.is_file() and not target.is_symlink() and os.path.samefile(source, target):
        return
    remove_link(target)
    os.link(source, target)


def registry_snapshot() -> Dict[str, tuple]:
    values: Dict[str, tuple] = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, win.REGISTRY_KEY) as key:
            for index in range(winreg.QueryInfoKey(key)[1]):
                name, data, kind = winreg.EnumValue(key, index)
                values[name] = (data, kind)
    except FileNotFoundError:
        pass
    return values


def registry_put_back(before: Dict[str, tuple]) -> List[str]:
    """Puts the game's Unity settings back as they were before the run; returns the names it had to touch."""
    to_set, to_delete = win.registry_restore(before, registry_snapshot())
    if not to_set and not to_delete:
        return []
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, win.REGISTRY_KEY, 0, winreg.KEY_SET_VALUE) as key:
        for name, (data, kind) in to_set.items():
            winreg.SetValueEx(key, name, 0, kind, data)
        for name in to_delete:
            winreg.DeleteValue(key, name)
    return sorted(to_set) + to_delete


def player_files() -> Dict[str, tuple]:
    """(size, mtime) of the player's own saves, options and logs: a run must leave them as they are."""
    roots = [documents_dir() / "My Games" / "BladeAndSorcery",
             Path(os.environ["USERPROFILE"]) / "AppData/LocalLow/Warpfrog/BladeAndSorcery"]
    stamps: Dict[str, tuple] = {}
    for root in roots:
        files = [p for p in root.rglob("*") if p.is_file()] if root == roots[0] else list(root.glob("Player*.log"))
        for path in files:
            try:
                stat = path.stat()
            except OSError:
                continue
            stamps[str(path)] = (stat.st_size, stat.st_mtime_ns)
    return stamps


def play(command: Sequence[str], env: Dict[str, str], mirror: Path, log: Path, hidden: bool, timeout: float,
         watch: Callable[[object, Path, float, float], bool]) -> Tuple[bool, List[str]]:
    """One scenario's game run. Returns (timed out, the player's own files the run changed)."""
    files_before, registry_before = player_files(), registry_snapshot()
    started = time.time()
    process = GameProcess(command, env, str(mirror), hidden)
    try:
        timed_out = watch(process, log, timeout, started)
    finally:
        process.stop()
        kill_mirror_game(mirror)
        registry_put_back(registry_before)
    return timed_out, win.changed_files(files_before, player_files())
