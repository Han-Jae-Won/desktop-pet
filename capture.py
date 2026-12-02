"""
화면 캡처: 영역 선택 -> PNG 저장 -> PDF 로 묶기 / 글자 추출(OCR)

- 캡처는 %LOCALAPPDATA%\\DesktopPets\\captures 에 저장. 인터넷을 쓰지 않음
- OCR 은 윈도우에 들어 있는 글자 인식(Windows.Media.Ocr)을 PowerShell 로 부름 (한국어 우선)
"""
import base64
import ctypes
import io
import os
import re
import subprocess
import tempfile
import time
import tkinter as tk
from ctypes import wintypes as wt
from tkinter import filedialog, messagebox

from PIL import Image, ImageEnhance, ImageGrab, ImageOps, ImageTk

import extras as ex
import productivity as prod
import shell
from net import NetError as CaptureError          # 사용자에게 그대로 보여 줄 문제 (뒤에서 하는 일과 같은 방식)
from productivity import BOLD, FONT, SMALL, Window

DIR = os.path.join(prod.DATA_DIR, "captures")
MIN_SIZE = 5                                     # 이보다 작게 끌면 취소로 봄
MAX_PDF = 200
OCR_TIMEOUT = 60
OCR_MAX = 8000                                   # 윈도우 OCR 은 한 변 10000px 까지


def new_path(ext, stem="capture"):
    os.makedirs(DIR, exist_ok=True)
    base = os.path.join(DIR, f"{stem}-{time.strftime('%Y%m%d-%H%M%S')}")
    path, n = f"{base}.{ext}", 2
    while os.path.exists(path):
        path, n = f"{base}-{n}.{ext}", n + 1
    return path


def captures():
    """저장된 캡처 파일들 (최근 것부터)."""
    try:
        files = [os.path.join(DIR, f) for f in os.listdir(DIR) if re.fullmatch(r"capture-.*\.png", f, re.I)]
        return sorted(files, key=lambda p: (os.path.getmtime(p), p), reverse=True)
    except OSError:
        return []


def save_png(img):
    path = new_path("png")
    img.convert("RGB").save(path)
    return path


def grab_screen():
    """(모든 모니터를 합친 그림, 왼쪽 위 좌표)"""
    sm = ctypes.windll.user32.GetSystemMetrics
    try:
        return ImageGrab.grab(all_screens=True).convert("RGB"), (sm(76), sm(77))
    except OSError:
        raise CaptureError("화면을 캡처하지 못했어요. (잠금 화면이거나 보호된 화면일 수 있어요)")


def make_pdf(paths, out=None):
    """그림들을 한 쪽씩 PDF 로. 반환: PDF 파일 위치."""
    if not paths:
        raise CaptureError("PDF로 만들 캡처가 없어요.")
    if len(paths) > MAX_PDF:
        raise CaptureError(f"한 번에 {MAX_PDF}장까지 묶을 수 있어요.")
    try:
        pages = []
        for p in paths:
            with Image.open(p) as im:
                pages.append(im.convert("RGB"))
        out = out or new_path("pdf", "captures")
        # 96dpi: 화면과 같은 크기, quality 95: 글자가 뭉개지지 않게
        pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=96, quality=95)
    except (OSError, ValueError) as e:
        raise CaptureError(f"PDF를 만들지 못했어요: {getattr(e, 'strerror', None) or e}")
    return out


# ---------------------------------------------------------------- 클립보드 --
def copy_image(img):
    """그림을 클립보드에 (CF_DIB). 성공하면 True."""
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "BMP")
    data = buf.getvalue()[14:]                   # BMP 파일 머리 14바이트를 빼면 DIB
    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    k.GlobalAlloc.restype = k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
    k.GlobalLock.argtypes = k.GlobalUnlock.argtypes = k.GlobalFree.argtypes = [ctypes.c_void_p]
    u.SetClipboardData.argtypes = [wt.UINT, ctypes.c_void_p]
    u.SetClipboardData.restype = ctypes.c_void_p
    for _ in range(10):                          # 다른 프로그램이 잠깐 쓰고 있을 수 있음
        if u.OpenClipboard(None):
            break
        time.sleep(0.02)
    else:
        return False
    try:
        u.EmptyClipboard()
        h = k.GlobalAlloc(0x0002, len(data))
        p = k.GlobalLock(h) if h else None
        if not p:
            return False
        ctypes.memmove(p, data, len(data))
        k.GlobalUnlock(h)
        if not u.SetClipboardData(8, h):         # 8 = CF_DIB. 성공하면 메모리는 시스템 것
            k.GlobalFree(h)
            return False
        return True
    finally:
        u.CloseClipboard()


# ---------------------------------------------------------------- 글자 추출 --
OCR_PS = r"""
$ErrorActionPreference = 'Stop'
try {
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics,ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Globalization.Language,Windows.Foundation,ContentType=WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and
  $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); [void]$t.Wait(-1); $t.Result }
$engine = $null
$ko = New-Object Windows.Globalization.Language 'ko'
if ([Windows.Media.Ocr.OcrEngine]::IsLanguageSupported($ko)) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($ko) }
if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (-not $engine) { exit 3 }
$file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync('@IN@')) ([Windows.Storage.StorageFile])
$stream = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$dec = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bmp = Wait-Op ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$res = Wait-Op ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
$text = ($res.Lines | ForEach-Object { $_.Text }) -join "`n"
[IO.File]::WriteAllText('@OUT@', $text, (New-Object Text.UTF8Encoding $false))
$stream.Dispose()
} catch { exit 4 }
"""


def prepare(img):
    """작은 글자를 잘 읽게 키우고 가장자리에 여백을 줌."""
    img = img.convert("RGB")
    big = max(img.size)
    k = 3 if big <= 700 else 2 if big <= 2200 else min(1, OCR_MAX / big)
    if k != 1:
        img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    return ImageOps.expand(img, border=40, fill=img.getpixel((0, 0)))


def ocr(path):
    """그림 파일에서 글자를 뽑음 (한 줄씩)."""
    work = tempfile.mkdtemp(prefix="petocr-")
    src, out = os.path.join(work, "in.png"), os.path.join(work, "out.txt")
    try:
        try:
            with Image.open(path) as im:
                prepare(im).save(src)
        except OSError:
            raise CaptureError("캡처 파일을 열지 못했어요.")
        q = lambda p: p.replace("'", "''")
        script = OCR_PS.replace("@IN@", q(src)).replace("@OUT@", q(out))
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
        try:
            proc = shell.popen([exe, "-NoProfile", "-NonInteractive", "-EncodedCommand",
                                base64.b64encode(script.encode("utf-16-le")).decode()],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError:
            raise CaptureError("글자 인식을 시작하지 못했어요.")
        try:
            code = proc.wait(OCR_TIMEOUT)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise CaptureError("글자 인식이 너무 오래 걸려서 멈췄어요.")
        if code == 3:
            raise CaptureError("윈도우에 글자 인식 언어가 없어요. '설정 > 시간 및 언어 > 언어'에서 한국어의 광학 문자 인식을 설치해 주세요.")
        if code or not os.path.isfile(out):
            raise CaptureError("글자를 인식하지 못했어요.")
        with open(out, encoding="utf-8") as f:
            return f.read().strip()
    finally:
        for p in (src, out):
            if os.path.exists(p):
                os.remove(p)
        os.rmdir(work)


# ---------------------------------------------------------------- 영역 선택 --
class RegionPicker:
    """멈춘 화면 위에서 끌어 영역을 고름. done(그림 또는 None=취소)"""

    def __init__(self, root, shot, origin, done):
        self.shot, self.done, self.start, self.box, self.job = shot, done, None, None, None
        w = self.win = tk.Toplevel(root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.geometry(f"{shot.width}x{shot.height}+{origin[0]}+{origin[1]}")
        c = self.canvas = tk.Canvas(w, highlightthickness=0, cursor="crosshair", width=shot.width, height=shot.height)
        c.pack(fill="both", expand=True)
        self.dim = ImageTk.PhotoImage(ImageEnhance.Brightness(shot).enhance(0.5), master=w)
        c.create_image(0, 0, anchor="nw", image=self.dim)
        self.bright = c.create_image(0, 0, anchor="nw")
        self.rect = c.create_rectangle(0, 0, 0, 0, outline="#4fc3f7", width=2, state="hidden")
        self.bright_img = None
        self.label = c.create_text(-origin[0] + 30, -origin[1] + 30, anchor="nw", fill="white",
                                   font=("Malgun Gothic", 13, "bold"), text="끌어서 캡처할 영역을 고르세요 (Esc 취소)")
        c.bind("<ButtonPress-1>", self.press)
        c.bind("<B1-Motion>", self.motion)
        c.bind("<ButtonRelease-1>", self.release)
        c.bind("<Button-3>", lambda e: self.finish(None))
        w.bind("<Escape>", lambda e: self.finish(None))
        w.update_idletasks()
        w.focus_force()
        try:
            w.grab_set()
        except tk.TclError:
            pass

    def clamp(self, e):
        return min(max(e.x, 0), self.shot.width), min(max(e.y, 0), self.shot.height)

    def press(self, e):
        self.start = self.clamp(e)

    def motion(self, e):
        if not self.start:
            return
        x, y = self.clamp(e)
        self.box = (min(self.start[0], x), min(self.start[1], y), max(self.start[0], x), max(self.start[1], y))
        if not self.job:
            self.job = self.win.after(15, self.draw)

    def draw(self):
        self.job = None
        if not self.box or not self.done:        # 그 사이 놓았거나(클릭만) 끝났으면
            return
        l, t, r, b = self.box
        c = self.canvas
        c.coords(self.rect, l, t, r, b)
        c.itemconfigure(self.rect, state="normal")
        c.itemconfigure(self.label, text=f"{r - l} × {b - t}")
        c.coords(self.label, max(l, 4), t - 28 if t > 32 else b + 6)
        if r > l and b > t:
            self.bright_img = ImageTk.PhotoImage(self.shot.crop(self.box), master=self.win)
            c.itemconfigure(self.bright, image=self.bright_img)
            c.coords(self.bright, l, t)

    def release(self, e):
        if not self.start:
            return
        self.motion(e)
        l, t, r, b = self.box or (0, 0, 0, 0)
        if r - l < MIN_SIZE or b - t < MIN_SIZE:     # 그냥 누른 것: 다시 고르게
            self.start = self.box = None
            return
        self.finish(self.shot.crop(self.box))

    def finish(self, img):
        if not self.done:
            return
        done, self.done = self.done, None
        if self.job:
            self.win.after_cancel(self.job)
        self.win.destroy()
        done(img)


# ---------------------------------------------------------------- 캡처 창 --
class CaptureWindow(Window):
    title = "캡처 · PDF · 글자 추출"

    def build(self):
        w = self.win
        w.minsize(680, 520)
        self.paths, self.photo, self.ocr_path = [], None, None
        top = tk.Frame(w, padx=12, pady=10)
        top.pack(fill="x")
        for text, cmd in (("영역 캡처", self.app.start_capture), ("전체 화면", lambda: self.app.start_capture(full=True)),
                          ("PDF로 저장...", self.pdf), ("텍스트 추출", self.read), ("복사", self.copy)):
            tk.Button(top, text=text, font=BOLD if text == "영역 캡처" else FONT, command=cmd).pack(side="left", padx=(0, 6))
        tk.Button(top, text="지우기", font=FONT, fg="#999999", command=self.remove).pack(side="right")
        tk.Button(top, text="폴더", font=FONT, command=self.app.open_capture_folder).pack(side="right", padx=6)
        bottom = tk.Frame(w, padx=12)
        bottom.pack(side="bottom", fill="x", pady=(0, 12))
        bar = tk.Frame(bottom)
        bar.pack(fill="x")
        self.info = tk.Label(bar, font=SMALL, fg="#777777", anchor="w")
        self.info.pack(side="left", fill="x", expand=True)
        for text, cmd in (("메모로", self.to_memo), ("글자 복사", self.copy_text)):
            tk.Button(bar, text=text, font=SMALL, command=cmd).pack(side="right", padx=(6, 0))
        self.text = tk.Text(bottom, font=FONT, height=8, wrap="word")
        self.text.pack(fill="x", pady=(4, 0))
        mid = tk.Frame(w, padx=12)
        mid.pack(fill="both", expand=True, pady=(0, 6))
        self.box = tk.Listbox(mid, font=SMALL, width=26, selectmode="extended", exportselection=False)
        self.box.pack(side="left", fill="y")
        self.box.bind("<<ListboxSelect>>", lambda e: self.preview())
        self.box.bind("<Double-Button-1>", lambda e: self.open())
        self.pic = tk.Canvas(mid, bg="#eeeeee", highlightthickness=0, width=420, height=230)
        self.pic.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.pic.bind("<Configure>", lambda e: self.preview())
        self.refresh()

    def selected(self):
        return [self.paths[i] for i in self.box.curselection()]

    def refresh(self, select=None):
        if not self.alive():
            return
        keep = [select] if select else self.selected()
        self.paths = captures()
        self.box.delete(0, "end")
        for p in self.paths:
            self.box.insert("end", os.path.splitext(os.path.basename(p))[0][8:])
        for i, p in enumerate(self.paths):
            if p in keep:
                self.box.selection_set(i)
        if self.paths and not self.box.curselection():
            self.box.selection_set(0)
        self.preview()

    def preview(self):
        self.pic.delete("all")
        sel = self.selected()
        self.say(f"캡처 {len(self.paths)}장 · {len(sel)}장 선택 (Ctrl·Shift 로 여러 장)")
        if not sel:
            return
        try:
            with Image.open(sel[0]) as im:
                im = im.convert("RGB")
        except OSError:
            return
        im.thumbnail((max(50, self.pic.winfo_width() - 8), max(50, self.pic.winfo_height() - 8)))
        self.photo = ImageTk.PhotoImage(im, master=self.win)
        self.pic.create_image(self.pic.winfo_width() // 2, self.pic.winfo_height() // 2, image=self.photo)

    def say(self, text):
        self.info.config(text=text)

    def need(self):
        sel = self.selected()
        if not sel:
            self.say("먼저 캡처를 골라 주세요.")
        return sel

    def open(self):
        if self.need():
            ex.launch(self.selected()[0])

    def pdf(self):
        sel = self.need()
        if not sel:
            return
        out = filedialog.asksaveasfilename(parent=self.win, title="PDF로 저장", defaultextension=".pdf",
                                           initialfile=f"captures-{time.strftime('%Y%m%d-%H%M%S')}.pdf",
                                           filetypes=[("PDF", "*.pdf")])
        if out:
            try:
                make_pdf(sel[::-1], out)             # 먼저 찍은 것부터
                self.say(f"PDF {len(sel)}쪽을 저장했어요: {out}")
            except CaptureError as e:
                messagebox.showinfo(self.title, str(e), parent=self.win)

    def read(self):
        sel = self.need()
        if sel:
            self.say(self.app.start_ocr(sel[0], lambda text, why: self.show_text(text, why, sel[0])))

    def show_text(self, text, why, path):
        if not self.alive():
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text or "")
        self.ocr_path = path
        self.say(why or (f"글자 {len(text)}자를 뽑았어요. 틀린 곳이 있을 수 있어요." if text else "글자를 찾지 못했어요."))

    def copy(self):
        sel = self.need()
        if sel:
            try:
                with Image.open(sel[0]) as im:
                    ok = copy_image(im)
            except OSError:
                ok = False
            self.say("그림을 복사했어요." if ok else "복사하지 못했어요.")

    def copy_text(self):
        text = self.text.get("1.0", "end").strip()
        if text:
            self.win.clipboard_clear()
            self.win.clipboard_append(text)
            self.say("글자를 복사했어요.")

    def to_memo(self):
        text = self.text.get("1.0", "end").strip()
        if not text:
            return
        limit = self.app.memos.MAX_LEN
        if len(text) > limit:
            self.say(f"메모는 {limit}자까지예요. (지금 {len(text)}자)")
            return
        self.app.memo_add(text)
        self.say("메모에 저장했어요.")

    def remove(self):
        sel = self.need()
        if sel and messagebox.askyesno(self.title, f"캡처 {len(sel)}장을 휴지통으로 보낼까요?", parent=self.win):
            ex.to_recycle_bin(sel)
            self.refresh()
