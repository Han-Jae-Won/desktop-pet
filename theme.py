"""
공통 UI 테마 및 출력 폰트 엔진.

- 지원 테마:
  - high_contrast_dark : 고대비 다크 (짙은 배경 + 선명한 시안/골드/화이트 강조, 눈에 가장 잘 띔)
  - high_contrast_light: 고대비 라이트 (순백 배경 + 진한 검정/코발트/두꺼운 테두리)
  - dark / light       : 기본 다크 / 라이트
  - auto               : Windows 앱 테마 자동 감지
- 출력 글자 크기(normal / large / xlarge) 및 선명한 한글 폰트 자동 선택/변경 지원
- apply_window(win, mode_or_dark, font_scale, font_family): ttk + tk 위젯 + Win11 다크 타이틀바 일괄 적용
"""
import ctypes
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
import winreg

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19

THEME_MODES = ("high_contrast_dark", "high_contrast_light", "dark", "light", "auto")
THEME_LABELS = {
    "high_contrast_dark": "고대비 다크 (눈에 띄게)",
    "high_contrast_light": "고대비 라이트 (선명하게)",
    "dark": "다크 모드",
    "light": "라이트 모드",
    "auto": "Windows 설정 따름 (자동)",
}

FONT_SCALES = ("normal", "large", "xlarge")
FONT_SCALE_LABELS = {
    "normal": "보통",
    "large": "크게 (추천)",
    "xlarge": "아주 크게",
}
FONT_SCALE_DELTA = {"normal": 0, "large": 1, "xlarge": 3}

FONT_FAMILIES = ("auto", "Malgun Gothic", "Noto Sans KR")
FONT_FAMILY_LABELS = {
    "auto": "자동 (선명한 고딕)",
    "Malgun Gothic": "맑은 고딕",
    "Noto Sans KR": "Noto Sans KR",
}

_PREFERRED_UI_FONTS = ("Pretendard", "Noto Sans KR Medium", "Noto Sans KR", "Malgun Gothic")
_PREFERRED_MONO_FONTS = ("D2Coding", "Cascadia Mono", "Consolas")
_MONO_HINTS = ("consolas", "cascadia", "d2coding", "courier", "mono", "fixed")

# 글자 크기별 역할 프리셋 (body, small, bold, heading, chat, mono, bubble_px, tag)
FONT_PRESETS = {
    "normal": {
        "body": (10, "normal"),
        "small": (9, "normal"),
        "bold": (10, "bold"),
        "heading": (13, "bold"),
        "chat": (10, "normal"),
        "mono": (10, "normal"),
        "bubble_px": -13,
        "tag": 9,
    },
    "large": {
        "body": (11, "normal"),
        "small": (10, "normal"),
        "bold": (11, "bold"),
        "heading": (14, "bold"),
        "chat": (12, "normal"),
        "mono": (11, "normal"),
        "bubble_px": -15,
        "tag": 10,
    },
    "xlarge": {
        "body": (13, "normal"),
        "small": (11, "normal"),
        "bold": (13, "bold"),
        "heading": (16, "bold"),
        "chat": (14, "normal"),
        "mono": (12, "normal"),
        "bubble_px": -17,
        "tag": 11,
    },
}

_BASE_PALETTES = {
    "light": {
        "bg": "#f7f8fa",
        "surface": "#ffffff",
        "surface_alt": "#eef1f6",
        "fg": "#1e2329",
        "muted": "#596375",
        "border": "#cfd6e0",
        "accent": "#2b62d9",
        "accent_bg": "#e6f0ff",
        "accent_fg": "#14438a",
        "btn_bg": "#ffffff",
        "btn_active": "#e5ecf7",
        "entry_bg": "#ffffff",
        "select_bg": "#2b62d9",
        "select_fg": "#ffffff",
        "chat_me": "#124694",
        "chat_me_bg": "#eaf2ff",
        "chat_pet": "#1c2128",
        "chat_name": "#5d47a8",
        "chat_head": "#14438a",
        "chat_code_bg": "#eef2f8",
        "chat_url": "#1256b0",
        "chat_cmd": "#1e7a34",
        "sugg_bg": "#fff3d6",
        "sugg_fg": "#824500",
        "warn": "#c62828",
        "ok": "#1e7a34",
        "bubble_bg": "#ffffff",
        "bubble_border": "#2c241d",
        "bubble_fg": "#1e1a16",
        "sign_border": "#2c241d",
        "sign_fg": "#ffffff",
        "tag_outline": "#ffffff",
        "term_bg": "#151922",
        "term_fg": "#eef3fb",
        "term_cmd": "#7cc7ff",
        "term_ok": "#74e88a",
        "term_fail": "#ff8580",
    },
    "dark": {
        "bg": "#1c1f26",
        "surface": "#252933",
        "surface_alt": "#2f3442",
        "fg": "#eef2f7",
        "muted": "#a3aec0",
        "border": "#424a5c",
        "accent": "#6aa8ff",
        "accent_bg": "#293a59",
        "accent_fg": "#a9ccff",
        "btn_bg": "#2d323f",
        "btn_active": "#3a4052",
        "entry_bg": "#181b22",
        "select_bg": "#3c72de",
        "select_fg": "#ffffff",
        "chat_me": "#7ec0ff",
        "chat_me_bg": "#23324a",
        "chat_pet": "#eef2f7",
        "chat_name": "#c3b0ff",
        "chat_head": "#9bc8ff",
        "chat_code_bg": "#1a1e28",
        "chat_url": "#7ac4ff",
        "chat_cmd": "#7ee88a",
        "sugg_bg": "#3d3320",
        "sugg_fg": "#ffd480",
        "warn": "#ff7b7b",
        "ok": "#7ee88a",
        "bubble_bg": "#1f2532",
        "bubble_border": "#7aaeff",
        "bubble_fg": "#f4f7fc",
        "sign_border": "#f4f7fc",
        "sign_fg": "#ffffff",
        "tag_outline": "#dbeafe",
        "term_bg": "#12151c",
        "term_fg": "#f1f5fb",
        "term_cmd": "#7cc7ff",
        "term_ok": "#74e88a",
        "term_fail": "#ff8580",
    },
    "high_contrast_dark": {
        "bg": "#0c1018",
        "surface": "#131a27",
        "surface_alt": "#1d273b",
        "fg": "#ffffff",
        "muted": "#b8c7e0",
        "border": "#5872a3",
        "accent": "#29d8ff",
        "accent_bg": "#12344d",
        "accent_fg": "#82ecff",
        "btn_bg": "#1b2538",
        "btn_active": "#283956",
        "entry_bg": "#090d14",
        "select_bg": "#0088cc",
        "select_fg": "#ffffff",
        "chat_me": "#66ecff",
        "chat_me_bg": "#102d42",
        "chat_pet": "#ffffff",
        "chat_name": "#ffd84d",
        "chat_head": "#ffd84d",
        "chat_code_bg": "#0a0f18",
        "chat_url": "#73d7ff",
        "chat_cmd": "#5effa1",
        "sugg_bg": "#3a2c00",
        "sugg_fg": "#ffe270",
        "warn": "#ff6b6b",
        "ok": "#5effa1",
        "bubble_bg": "#0f1726",
        "bubble_border": "#38e8ff",
        "bubble_fg": "#ffffff",
        "sign_border": "#ffe270",
        "sign_fg": "#ffffff",
        "tag_outline": "#ffe270",
        "term_bg": "#070a10",
        "term_fg": "#f7fbff",
        "term_cmd": "#5ce6ff",
        "term_ok": "#5effa1",
        "term_fail": "#ff6b6b",
    },
    "high_contrast_light": {
        "bg": "#f2f5fa",
        "surface": "#ffffff",
        "surface_alt": "#e1e8f5",
        "fg": "#000000",
        "muted": "#2d3748",
        "border": "#1e293b",
        "accent": "#0044cc",
        "accent_bg": "#dbeafe",
        "accent_fg": "#002b80",
        "btn_bg": "#ffffff",
        "btn_active": "#cfe0ff",
        "entry_bg": "#ffffff",
        "select_bg": "#0044cc",
        "select_fg": "#ffffff",
        "chat_me": "#0033a0",
        "chat_me_bg": "#dcebff",
        "chat_pet": "#000000",
        "chat_name": "#6b1fa2",
        "chat_head": "#0033a0",
        "chat_code_bg": "#e8eef8",
        "chat_url": "#0044cc",
        "chat_cmd": "#006b2e",
        "sugg_bg": "#fff0a6",
        "sugg_fg": "#5c3400",
        "warn": "#b91c1c",
        "ok": "#006b2e",
        "bubble_bg": "#fffef2",
        "bubble_border": "#0f172a",
        "bubble_fg": "#000000",
        "sign_border": "#000000",
        "sign_fg": "#ffffff",
        "tag_outline": "#000000",
        "term_bg": "#0d1321",
        "term_fg": "#ffffff",
        "term_cmd": "#66e0ff",
        "term_ok": "#69f0ae",
        "term_fail": "#ff8080",
    },
}

# 하위 호환: PALETTES[False], PALETTES[True] 및 문자열 키 모두 지원
PALETTES = {
    False: _BASE_PALETTES["light"],
    True: _BASE_PALETTES["dark"],
    **_BASE_PALETTES,
}

# 위젯에 명시적으로 지정한 강조 배경/전경색은 테마 일괄 덮어쓰기에서 보존
_KEEP_BG = {"#eef4ff", "#fff4e0", "#fffdf6", "#e0533f", "#2e9d5b", "#2b7bbf", "#d9822b"}
_KEEP_FG = {"#c62828", "#8a4b00", "#b03a2e", "#2e7d32", "#1a5fb4", "#6d5ba8", "#e0533f", "#ffffff", "white"}
_MUTED_FG = {"#777777", "#666666", "#555555", "#888888", "gray", "grey"}

_FONT_CACHE = {}


def system_dark():
    """Windows 앱 테마가 다크 모드이면 True."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return int(val) == 0
    except OSError:
        return False


def resolve_theme(mode="auto"):
    """테마 설정 문자열 또는 bool -> 실제 적용할 테마 키."""
    if isinstance(mode, bool):
        return "dark" if mode else "light"
    if mode in _BASE_PALETTES:
        return mode
    return "dark" if system_dark() else "light"


def is_dark_mode(mode="auto"):
    """'auto' / 'dark' / 'light' / 'high_contrast_dark' / 'high_contrast_light' -> bool."""
    return resolve_theme(mode) in ("dark", "high_contrast_dark")


def is_high_contrast(mode="auto"):
    """고대비 테마 여부."""
    return resolve_theme(mode) in ("high_contrast_dark", "high_contrast_light")


def palette(mode_or_dark=False):
    """bool 또는 테마 이름 -> 색상 팔레트 사전."""
    return _BASE_PALETTES[resolve_theme(mode_or_dark)]


def normalize_font_scale(scale):
    return scale if scale in FONT_SCALES else "large"


def normalize_font_family(family):
    return family if family in FONT_FAMILIES else "auto"


def _installed_families(root=None):
    key = id(root) if root is not None else 0
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        fams = set(tkfont.families(root))
    except Exception:
        fams = set()
    if fams:
        _FONT_CACHE[key] = fams
    return fams


def resolve_font_family(pref="auto", root=None):
    """선호 설정과 설치된 폰트를 기준으로 가장 선명한 한글 UI 폰트 반환."""
    fams = _installed_families(root)
    pref = normalize_font_family(pref)
    if pref != "auto":
        if not fams or pref in fams:
            return pref
        return "Malgun Gothic"
    if fams:
        for cand in _PREFERRED_UI_FONTS:
            if cand in fams:
                return cand
    return "Malgun Gothic"


def resolve_mono_family(root=None):
    """설치된 고정폭 폰트 중 가독성이 좋은 폰트 반환."""
    fams = _installed_families(root)
    if fams:
        for cand in _PREFERRED_MONO_FONTS:
            if cand in fams:
                return cand
    return "Consolas"


def font_spec(role="body", scale="large", family="auto", root=None):
    """역할별 Tk font 튜플 반환 (body/small/bold/heading/chat/mono)."""
    preset = FONT_PRESETS[normalize_font_scale(scale)]
    size, weight = preset.get(role, preset["body"])
    fam = resolve_mono_family(root) if role == "mono" else resolve_font_family(family, root)
    return (fam, size, weight) if weight != "normal" else (fam, size)


def bubble_font_opts(scale="large", family="auto", root=None):
    """펫 말풍선용 tkfont.Font 설정 사전."""
    preset = FONT_PRESETS[normalize_font_scale(scale)]
    return {"family": resolve_font_family(family, root), "size": preset["bubble_px"], "weight": "bold"}


def tag_font_opts(scale="large", family="auto", root=None):
    """펫 발밑 이름표용 tkfont.Font 설정 사전."""
    preset = FONT_PRESETS[normalize_font_scale(scale)]
    return {"family": resolve_font_family(family, root), "size": preset["tag"], "weight": "bold"}


def _parse_tk_font(widget):
    """위젯의 현재 Tk 폰트를 (family, size, weight, slant, overstrike, underline) 으로 분석."""
    try:
        raw = widget.cget("font")
        if not raw:
            return None
        f = tkfont.Font(root=widget, font=raw)
        actual = f.actual()
        size = int(actual.get("size", 10))
        if size < 0:
            size = max(8, round(-size * 0.75))
        return (
            str(actual.get("family", "Malgun Gothic")),
            size,
            str(actual.get("weight", "normal")),
            str(actual.get("slant", "roman")),
            bool(actual.get("overstrike", 0)),
            bool(actual.get("underline", 0)),
        )
    except Exception:
        return None


def _scaled_widget_font(widget, scale, ui_fam, mono_fam):
    """위젯의 최초 기준 폰트를 기억해 두고 글자 크기·폰트 패밀리를 누적 없이 재계산."""
    orig = getattr(widget, "_orig_font", None)
    if orig is None:
        orig = _parse_tk_font(widget)
        if orig is None:
            return None
        widget._orig_font = orig
    fam, base_size, weight, slant, overstrike, underline = orig
    is_mono = any(h in fam.lower() for h in _MONO_HINTS) or getattr(widget, "_terminal", False)
    new_fam = mono_fam if is_mono else ui_fam
    delta = FONT_SCALE_DELTA[normalize_font_scale(scale)]
    new_size = max(8, base_size + delta)
    parts = [new_fam, new_size]
    if weight == "bold":
        parts.append("bold")
    if slant == "italic":
        parts.append("italic")
    if overstrike:
        parts.append("overstrike")
    if underline:
        parts.append("underline")
    return tuple(parts)


def apply_titlebar(win, mode_or_dark):
    """Windows 10/11 창 제목 표시줄 다크 모드 반영."""
    dark = is_dark_mode(mode_or_dark)
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        val = ctypes.c_int(1 if dark else 0)
        dwm = ctypes.windll.dwmapi
        if dwm.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(val), ctypes.sizeof(val)) != 0:
            dwm.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE_OLD, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


def configure_ttk(root, mode_or_dark, font_scale="large", font_family="auto"):
    """ttk 위젯(Notebook, Scale, Combobox, Button 등) 공통 스타일 설정."""
    p = palette(mode_or_dark)
    hc = is_high_contrast(mode_or_dark)
    body_f = font_spec("body", font_scale, font_family, root)
    small_f = font_spec("small", font_scale, font_family, root)
    tab_f = font_spec("bold" if hc else "body", font_scale, font_family, root)
    try:
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["entry_bg"],
                        bordercolor=p["border"], troughcolor=p["surface_alt"], font=body_f)
        style.configure("TFrame", background=p["bg"])
        style.configure("Surface.TFrame", background=p["surface"])
        style.configure("TLabel", background=p["bg"], foreground=p["fg"], font=body_f)
        style.configure("Muted.TLabel", background=p["bg"], foreground=p["muted"], font=small_f)
        style.configure("TNotebook", background=p["bg"], borderwidth=1 if hc else 0, tabmargins=(4, 6, 4, 0))
        style.configure("TNotebook.Tab", background=p["surface_alt"], foreground=p["muted"],
                        padding=(14, 7), borderwidth=1 if hc else 0, font=tab_f)
        style.map("TNotebook.Tab",
                  background=[("selected", p["accent_bg"] if hc else p["surface"]), ("active", p["btn_active"])],
                  foreground=[("selected", p["accent_fg"] if hc else p["fg"]), ("active", p["fg"])])
        style.configure("TButton", background=p["btn_bg"], foreground=p["fg"], padding=(10, 5),
                        bordercolor=p["border"], relief="solid" if hc else "flat", font=body_f)
        style.map("TButton", background=[("active", p["btn_active"])])
        style.configure("Accent.TButton", background=p["accent"], foreground="#000000" if resolve_theme(mode_or_dark) == "high_contrast_dark" else "#ffffff",
                        padding=(12, 5), font=font_spec("bold", font_scale, font_family, root))
        style.map("Accent.TButton", background=[("active", p["select_bg"])])
        style.configure("TScale", background=p["bg"], troughcolor=p["surface_alt"])
        style.configure("TCheckbutton", background=p["bg"], foreground=p["fg"], font=body_f)
        style.map("TCheckbutton", background=[("active", p["bg"])])
    except Exception:
        pass


def _style_widget(w, p, dark, hc, scale, ui_fam, mono_fam):
    cls = w.winfo_class()
    try:
        if cls in ("Label", "Button", "Menubutton", "Checkbutton", "Radiobutton",
                   "Entry", "Spinbox", "Text", "Listbox", "Labelframe"):
            new_font = _scaled_widget_font(w, scale, ui_fam, mono_fam)
            if new_font:
                w.configure(font=new_font)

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
            if hc and cls == "Button" and str(w.cget("relief")) not in ("flat",):
                w.configure(highlightthickness=1, highlightbackground=p["border"])
        elif cls in ("Checkbutton", "Radiobutton"):
            w.configure(bg=p["bg"], fg=p["fg"], activebackground=p["bg"], activeforeground=p["fg"],
                        selectcolor=p["entry_bg"] if dark else p["surface"])
        elif cls in ("Entry", "Spinbox"):
            w.configure(bg=p["entry_bg"], fg=p["fg"], insertbackground=p["accent"] if hc else p["fg"],
                        selectbackground=p["select_bg"], selectforeground=p["select_fg"],
                        disabledbackground=p["surface_alt"], disabledforeground=p["muted"])
            if hc:
                w.configure(highlightthickness=1, highlightbackground=p["border"], highlightcolor=p["accent"])
            if cls == "Spinbox":
                w.configure(buttonbackground=p["btn_bg"])
        elif cls == "Text":
            if getattr(w, "_terminal", False):
                w.configure(bg=p["term_bg"], fg=p["term_fg"], insertbackground=p["term_fg"],
                            selectbackground=p["select_bg"], selectforeground=p["select_fg"])
            else:
                w.configure(bg=p["surface"], fg=p["fg"], insertbackground=p["accent"] if hc else p["fg"],
                            selectbackground=p["select_bg"], selectforeground=p["select_fg"])
                if hc:
                    w.configure(highlightthickness=1, highlightbackground=p["border"], highlightcolor=p["accent"])
        elif cls == "Listbox":
            w.configure(bg=p["surface"], fg=p["fg"],
                        selectbackground=p["select_bg"], selectforeground=p["select_fg"])
            if hc:
                w.configure(highlightthickness=1, highlightbackground=p["border"], highlightcolor=p["accent"])
        elif cls == "Canvas":
            cur_bg = str(w.cget("bg")).lower()
            if cur_bg not in _KEEP_BG and cur_bg != "#ff00ff":
                w.configure(bg=p["surface"])
    except tk.TclError:
        pass
    for child in w.winfo_children():
        _style_widget(child, p, dark, hc, scale, ui_fam, mono_fam)


def apply_window(win, mode_or_dark, font_scale="large", font_family="auto"):
    """보조 창(Toplevel)에 공통 테마(ttk + 위젯 + 글자 크기/폰트 + 타이틀바)를 일괄 적용."""
    mode = resolve_theme(mode_or_dark)
    p = palette(mode)
    dark = is_dark_mode(mode)
    hc = is_high_contrast(mode)
    scale = normalize_font_scale(font_scale)
    ui_fam = resolve_font_family(font_family, win)
    mono_fam = resolve_mono_family(win)
    configure_ttk(win, mode, font_scale=scale, font_family=font_family)
    _style_widget(win, p, dark, hc, scale, ui_fam, mono_fam)
    apply_titlebar(win, mode)
    return p
