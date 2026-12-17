"""Windows 시작 시 실행 · 한 번만 실행"""
import ctypes
import os
import sys
import time
import winreg
from ctypes import wintypes as wt

from config import APP_NAME, RUN_KEY


# ---------------------------------------------------------------- 자동 실행 --
def launch_command():
    if getattr(sys, "frozen", False):          # PyInstaller exe
        return f'"{sys.executable}"'
    exe = sys.executable
    pythonw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pythonw):
        exe = pythonw
    return f'"{exe}" "{os.path.join(os.path.dirname(os.path.abspath(__file__)), "pet.pyw")}"'


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


RESTART_FLAG = "--restart"
MUTEX_NAME = "Local\\DesktopPets_SingleInstance"
_MUTEX = None


def already_running(wait=0.0):
    """한 번에 하나만 실행 (이미 실행 중이면 True).
    wait 초 동안은 먼저 실행된 것이 끝나기를 기다림 (다시 시작할 때)."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    global _MUTEX
    deadline = time.time() + wait
    while True:
        _MUTEX = k32.CreateMutexW(None, False, MUTEX_NAME)
        if ctypes.get_last_error() != 183:     # ERROR_ALREADY_EXISTS
            return False
        if time.time() >= deadline:
            return True
        k32.CloseHandle(_MUTEX)
        _MUTEX = None
        time.sleep(0.3)


def release_mutex():
    """단일 실행 뮤텍스 해제 (포스트잇만 남기고 펫 종료 시 새 펫 실행을 허용)."""
    global _MUTEX
    if _MUTEX:
        try:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CloseHandle.argtypes = [ctypes.c_void_p]
            k32.CloseHandle(_MUTEX)
        except Exception:
            pass
        _MUTEX = None


def is_main_running():
    """새 데스크톱 펫 본체가 시작되어 단일 실행 뮤텍스를 잡았는지 확인."""
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenMutexW.restype = ctypes.c_void_p
        k32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        h = k32.OpenMutexW(0x00100000, False, MUTEX_NAME)  # SYNCHRONIZE
        if h:
            k32.CloseHandle(h)
            return True
    except Exception:
        pass
    return False


def relaunch():
    """앱을 새로 하나 띄움 (지금 것이 끝나면 이어서 시작). 실패하면 False."""
    import shell
    env = os.environ.copy()
    try:
        import licensing
        env[licensing.RESTART_TOKEN_ENV] = licensing.make_restart_token()
    except Exception:
        pass
    try:
        shell.popen(launch_command() + " " + RESTART_FLAG, close_fds=True, env=env)
        return True
    except OSError:
        return False
