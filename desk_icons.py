"""
바탕화면 아이콘 이름과 화면 위치 읽기 (펫이 아이콘 옆에 놀러 갈 때).

탐색기 메모리를 직접 건드리지 않고 Windows 접근성(MSAA, oleacc)으로 물어봄 -> 읽기만 함.
"""
import ctypes
from ctypes import wintypes as wt

from desktop import class_name

user32 = ctypes.windll.user32
oleacc = ctypes.oledll.oleacc
oleaut32 = ctypes.windll.oleaut32
ole32 = ctypes.windll.ole32
user32.FindWindowW.restype = wt.HWND
user32.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowExW.restype = wt.HWND
user32.IsWindowVisible.argtypes = [wt.HWND]
oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]

ole32.CoInitialize.argtypes = [ctypes.c_void_p]
ole32.CoInitialize.restype = ctypes.c_long
ole32.CoUninitialize.argtypes = []
ole32.CoUninitialize.restype = None

OBJID_CLIENT = 0xFFFFFFFC
MAX_ICONS = 200


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]


IID_IAccessible = GUID(0x618736E0, 0x3C3D, 0x11CF, (ctypes.c_ubyte * 8)(0x81, 0x0C, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71))


class VARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("lVal", ctypes.c_long), ("pad", ctypes.c_long), ("pad2", ctypes.c_void_p)]


def child(i):
    v = VARIANT()
    v.vt, v.lVal = 3, i                                   # VT_I4
    return v


_Release = ctypes.WINFUNCTYPE(ctypes.c_ulong)(2, "Release")
_ChildCount = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.POINTER(ctypes.c_long))(8, "get_accChildCount")
_Name = ctypes.WINFUNCTYPE(ctypes.HRESULT, VARIANT, ctypes.POINTER(ctypes.c_void_p))(10, "get_accName")
_Location = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.POINTER(ctypes.c_long), ctypes.POINTER(ctypes.c_long),
                               ctypes.POINTER(ctypes.c_long), ctypes.POINTER(ctypes.c_long), VARIANT)(22, "accLocation")


def desktop_listview():
    """바탕화면 아이콘 목록 창 (SysListView32). 아이콘을 숨겼으면 None."""
    for top_cls in ("Progman", "WorkerW"):
        top = None
        while True:
            top = user32.FindWindowExW(None, top, top_cls, None)
            if not top:
                break
            view = user32.FindWindowExW(top, None, "SHELLDLL_DefView", None)
            if view:
                lv = user32.FindWindowExW(view, None, "SysListView32", None)
                if lv and user32.IsWindowVisible(lv) and class_name(lv) == "SysListView32":
                    return lv
    return None


def icons():
    """[(이름, (왼, 위, 오른, 아래) 화면 좌표)]. 못 읽으면 []."""
    lv = desktop_listview()
    if not lv:
        return []
    hr = ole32.CoInitialize(None)
    need_uninit = hr in (0, 1)                       # S_OK / S_FALSE 일 때만 짝 맞춰 해제
    acc = ctypes.c_void_p()
    try:
        try:
            oleacc.AccessibleObjectFromWindow(wt.HWND(lv), wt.DWORD(OBJID_CLIENT), ctypes.byref(IID_IAccessible),
                                              ctypes.byref(acc))
        except OSError:
            return []
        out = []
        try:
            n = ctypes.c_long()
            _ChildCount(acc, ctypes.byref(n))
            for i in range(1, min(n.value, MAX_ICONS) + 1):
                l, t, w, h = ctypes.c_long(), ctypes.c_long(), ctypes.c_long(), ctypes.c_long()
                try:
                    _Location(acc, ctypes.byref(l), ctypes.byref(t), ctypes.byref(w), ctypes.byref(h), child(i))
                except OSError:
                    continue
                if w.value <= 0 or h.value <= 0:
                    continue
                name = ""
                bstr = ctypes.c_void_p()
                try:
                    _Name(acc, child(i), ctypes.byref(bstr))
                    if bstr.value:
                        name = ctypes.wstring_at(bstr.value)
                except OSError:
                    pass
                finally:
                    if bstr.value:
                        oleaut32.SysFreeString(bstr)
                out.append((name, (l.value, t.value, l.value + w.value, t.value + h.value)))
        finally:
            _Release(acc)
        return out
    finally:
        if need_uninit:
            ole32.CoUninitialize()
