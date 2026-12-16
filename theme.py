"""
공통 UI 테마 (라이트 / Windows 11 다크 모드 자동 감지 + DWM 다크 타이틀바 + ttk 스타일).

- system_dark(): Windows 레지스트리 AppsUseLightTheme 확인
- palette(dark): 라이트/다크 색상 사전
- apply_window(win, dark): ttk 스타일 + 기본 tk 위젯 재귀 테마 + Win11 다크 타이틀바 적용
"""
import ctypes
import tkinter as tk
from tkinter import ttk
import winreg

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19

PALETTES = {
    False: {
        "bg": "#f7f8fa",
        "surface": "#ffffff",
        "surface_alt": "#eef1f6",
        "fg": "#1e2329",
        "muted": "#667085",
        "border": "#d6dce5",
        "accent": "#3b6fd8",
        "accent_bg": "#e8f0fe",
        "accent_fg": "#1a4f8a",
        "btn_bg": "#ffffff",
        "btn_active": "#e8edf5",
        "entry_bg": "#ffffff",
        "select_bg": "#3b6fd8",
        "select_fg": "#ffffff",
        "chat_me": "#1a4f8a",
        "chat_pet": "#222222",
        "chat_name": "#6d5ba8",
        "chat_url": "#1a5fb4",
        "chat_cmd": "#2e7d32",
        "sugg_bg": "#fff4e0",
        "sugg_fg": "#8a4b00",
        "warn": "#c62828",
        "ok": "#2e7d32",
    },
    True: {
        "bg": "#1e2026",
        "surface": "#262932",
        "surface_alt": "#2f333e",
        "fg": "#e8ecf2",
        "muted": "#9aa4b2",
        "border": "#3c4250",
        "accent": "#6aa1ff",
        "accent_bg": "#2b3a55",
        "accent_fg": "#9ec2ff",
        "btn_bg": "#2e323d",
        "btn_active": "#3a3f4d",
        "entry_bg": "#1a1c22",
        "select_bg": "#3d6fd6",
        "select_fg": "#ffffff",
        "chat_me": "#82b7ff",
        "chat_pet": "#e8ecf2",
        "chat_name": "#b7a2ff",
        "chat_url": "#7ab8ff",
        "chat_cmd": "#7ee081",
        "sugg_bg": "#3b3224",
        "sugg_fg": "#ffcf80",
        "warn": "#ff7b7b",
        "ok": "#7ee081",
    },
}

# 위젯에 명시적으로 지정한 강조 배경/전경색은 테마 일괄 덮어쓰기에서 보존
_KEEP_BG = {"#eef4ff", "#fff4e0", "#fffdf6", "#e0533f", "#2e9d5b", "#2b7bbf", "#d9822b"}
_KEEP_FG = {"#c62828", "#8a4b00", "#b03a2e", "#2e7d32", "#1a5fb4", "#6d5ba8", "#e0533f", "#ffffff", "white"}
_MUTED_FG = {"#777777", "#666666", "#555555", "#888888", "gray", "grey"}


def system_dark():
    """Windows 앱 테마가 다크 모드이면 True."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return int(val) == 0
    except OSError:
        return False


def is_dark_mode(mode="auto"):
    """'auto' / 'dark' / 'light' -> bool."""
    if mode == "dark":
        return True
    if mode == "light":
        return False
    return system_dark()


def palette(dark=False):
    return PALETTES[bool(dark)]


def apply_titlebar(win, dark):
    """Windows 10/11 창 제목 표시줄 다크 모드 반영."""
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        val = ctypes.c_int(1 if dark else 0)
        dwm = ctypes.windll.dwmapi
        if dwm.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(val), ctypes.sizeof(val)) != 0:
            dwm.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE_OLD, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


def configure_ttk(root, dark):
    """ttk 위젯(Notebook, Scale, Combobox, Button 등) 공통 스타일 설정."""
    p = palette(dark)
    try:
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["entry_bg"],
                        bordercolor=p["border"], troughcolor=p["surface_alt"], font=("Malgun Gothic", 10))
        style.configure("TFrame", background=p["bg"])
        style.configure("Surface.TFrame", background=p["surface"])
        style.configure("TLabel", background=p["bg"], foreground=p["fg"])
        style.configure("Muted.TLabel", background=p["bg"], foreground=p["muted"], font=("Malgun Gothic", 9))
        style.configure("TNotebook", background=p["bg"], borderwidth=0, tabmargins=(4, 6, 4, 0))
        style.configure("TNotebook.Tab", background=p["surface_alt"], foreground=p["muted"],
                        padding=(12, 6), borderwidth=0, font=("Malgun Gothic", 10))
        style.map("TNotebook.Tab",
                  background=[("selected", p["surface"]), ("active", p["btn_active"])],
                  foreground=[("selected", p["fg"]), ("active", p["fg"])])
        style.configure("TButton", background=p["btn_bg"], foreground=p["fg"], padding=(10, 5),
                        bordercolor=p["border"], relief="flat")
        style.map("TButton", background=[("active", p["btn_active"])])
        style.configure("Accent.TButton", background=p["accent"], foreground="#ffffff", padding=(12, 5))
        style.map("Accent.TButton", background=[("active", p["select_bg"])])
        style.configure("TScale", background=p["bg"], troughcolor=p["surface_alt"])
        style.configure("TCheckbutton", background=p["bg"], foreground=p["fg"])
        style.map("TCheckbutton", background=[("active", p["bg"])])
    except Exception:
        pass


def _style_widget(w, p, dark):
    cls = w.winfo_class()
    try:
        if cls in ("Toplevel", "Frame", "Labelframe"):
            cur = str(w.cget("bg")).lower()
            if cur not in _KEEP_BG:
                w.configure(bg=p["bg"])
            if cls == "Labelframe":
                w.configure(fg=p["fg"])
        elif cls == "Label":
            cur_bg = str(w.cget("bg")).lower()
            cur_fg = str(w.cget("fg")).lower()
            if cur_bg not in _KEEP_BG:
                w.configure(bg=p["bg"])
            if cur_fg in _MUTED_FG:
                w.configure(fg=p["muted"])
            elif cur_fg not in _KEEP_FG:
                w.configure(fg=p["fg"])
        elif cls in ("Button", "Menubutton"):
            cur_bg = str(w.cget("bg")).lower()
            cur_fg = str(w.cget("fg")).lower()
            if cur_bg == "#fff4e0":
                w.configure(bg=p["sugg_bg"], fg=p["sugg_fg"], activebackground=p["btn_active"],
                            activeforeground=p["sugg_fg"])
            elif cur_bg == "#eef4ff":
                w.configure(bg=p["accent_bg"], fg=p["accent_fg"], activebackground=p["btn_active"],
                            activeforeground=p["accent_fg"])
            elif cur_bg not in _KEEP_BG:
                w.configure(bg=p["btn_bg"], activebackground=p["btn_active"], activeforeground=p["fg"])
                if cur_fg not in _KEEP_FG:
                    w.configure(fg=p["fg"])
        elif cls in ("Checkbutton", "Radiobutton"):
            w.configure(bg=p["bg"], fg=p["fg"], activebackground=p["bg"], activeforeground=p["fg"],
                        selectcolor=p["entry_bg"] if dark else p["surface"])
        elif cls in ("Entry", "Spinbox"):
            w.configure(bg=p["entry_bg"], fg=p["fg"], insertbackground=p["fg"],
                        selectbackground=p["select_bg"], selectforeground=p["select_fg"],
                        disabledbackground=p["surface_alt"], disabledforeground=p["muted"])
            if cls == "Spinbox":
                w.configure(buttonbackground=p["btn_bg"])
        elif cls == "Text":
            w.configure(bg=p["surface"], fg=p["fg"], insertbackground=p["fg"],
                        selectbackground=p["select_bg"], selectforeground=p["select_fg"])
        elif cls == "Listbox":
            w.configure(bg=p["surface"], fg=p["fg"],
                        selectbackground=p["select_bg"], selectforeground=p["select_fg"])
        elif cls == "Canvas":
            cur_bg = str(w.cget("bg")).lower()
            if cur_bg not in _KEEP_BG and cur_bg != "#ff00ff":
                w.configure(bg=p["surface"])
    except tk.TclError:
        pass
    for child in w.winfo_children():
        _style_widget(child, p, dark)


def apply_window(win, dark):
    """보조 창(Toplevel)에 공통 테마(ttk + 위젯 + 타이틀바)를 일괄 적용."""
    p = palette(dark)
    configure_ttk(win, dark)
    _style_widget(win, p, dark)
    apply_titlebar(win, dark)
    return p
