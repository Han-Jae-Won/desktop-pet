"""
화면 캡처: 영역 선택 -> PNG 저장 -> 주석 표시 / PDF 로 묶기 / 글자 추출(OCR)

- 캡처는 %LOCALAPPDATA%\\DesktopPets\\captures 에 저장. 인터넷을 쓰지 않음
- OCR 은 RapidOCR(PaddleOCR 한국어 PP-OCRv5 모바일 ONNX, ocr_models/)을 우선 사용 (엔진 한 번 올려 계속 씀)
- RapidOCR 을 쓸 수 없으면 윈도우 내장 OCR(Windows.Media.Ocr)을 PowerShell 워커로 폴백 (5분 미사용 시 자동 종료)
- 같은 그림을 다시 읽으면 해시 캐시에서 결과를 바로 돌려줌
"""
import base64
import ctypes
import hashlib
import io
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import tkinter as tk
from collections import OrderedDict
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

# 띄워 둔 PowerShell: 한 줄(base64 "입력|출력")을 받을 때마다 읽고 "R 코드" 를 씀
OCR_WORKER_PS = r"""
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
} catch { [Console]::Out.WriteLine('R 4'); [Console]::Out.Flush(); exit 4 }
[Console]::Out.WriteLine('READY'); [Console]::Out.Flush()
while ($null -ne ($line = [Console]::In.ReadLine())) {
  $code = 0
  try {
    if (-not $engine) { $code = 3 } else {
      $inOut = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($line.Trim())).Split('|')
      $file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($inOut[0])) ([Windows.Storage.StorageFile])
      $stream = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
      try {
        $dec = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bmp = Wait-Op ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $res = Wait-Op ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
        $text = ($res.Lines | ForEach-Object { $_.Text }) -join "`n"
        [IO.File]::WriteAllText($inOut[1], $text, (New-Object Text.UTF8Encoding $false))
        $bmp.Dispose()
      } finally { $stream.Dispose() }
    }
  } catch { $code = 4 }
  [Console]::Out.WriteLine("R $code"); [Console]::Out.Flush()
}
"""
OCR_IDLE_CLOSE = 300                             # 이만큼(초) 안 쓰면 띄워 둔 PowerShell 을 닫음
OCR_CACHE_SIZE = 32


class OcrWorker:
    """띄워 둔 PowerShell 에 글자 인식을 맡김. 한 번에 하나씩."""

    def __init__(self):
        self.proc = None
        self.lines = None
        self.lock = threading.Lock()
        self.timer = None

    def start(self):
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
        self.proc = shell.popen([exe, "-NoProfile", "-NonInteractive", "-EncodedCommand",
                                 base64.b64encode(OCR_WORKER_PS.encode("utf-16-le")).decode()],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        self.lines = queue.Queue()
        proc, lines = self.proc, self.lines

        def pump():                                  # stdout 을 줄 단위로 큐에 (기다릴 때 시간 제한을 걸 수 있게)
            try:
                for raw in proc.stdout:
                    lines.put(raw.decode("ascii", "replace").strip())
            except (OSError, ValueError):
                pass
            lines.put(None)
        threading.Thread(target=pump, daemon=True).start()
        if self.read(OCR_TIMEOUT) != "READY":
            self.close()
            raise CaptureError("글자 인식을 시작하지 못했어요.")

    def read(self, timeout):
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            try:
                line = self.lines.get(timeout=left)
            except queue.Empty:
                return None
            if line is None or line == "READY" or line.startswith("R "):
                return line

    def run(self, src, out):
        """src 를 읽어 out 에 씀. 돌려줌: 0 성공 / 3 언어 없음 / 4 실패."""
        with self.lock:
            if self.timer:
                self.timer.cancel()
            if not self.proc or self.proc.poll() is not None:
                try:
                    self.start()
                except OSError:
                    self.close()
                    raise CaptureError("글자 인식을 시작하지 못했어요.")
            req = base64.b64encode(f"{src}|{out}".encode("utf-8")) + b"\n"
            try:
                self.proc.stdin.write(req)
                self.proc.stdin.flush()
            except OSError:
                self.close()
                raise CaptureError("글자 인식을 시작하지 못했어요.")
            line = self.read(OCR_TIMEOUT)
            if line is None:
                self.close()
                raise CaptureError("글자 인식이 너무 오래 걸려서 멈췄어요.")
            self.timer = threading.Timer(OCR_IDLE_CLOSE, self.close_idle)
            self.timer.daemon = True
            self.timer.start()
            return int(line[2:] or 4)

    def close_idle(self):
        if self.lock.acquire(blocking=False):
            try:
                self.close()
            finally:
                self.lock.release()

    def close(self):
        proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            try:
                proc.stdin.close()
                proc.wait(2)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()


WORKER = OcrWorker()
_ocr_cache = OrderedDict()                       # 그림 내용 해시 -> 뽑은 글자


def prepare(img):
    """작은 글자를 잘 읽게 키우고 가장자리에 여백을 줌."""
    img = img.convert("RGB")
    big = max(img.size)
    k = 3 if big <= 700 else 2 if big <= 2200 else min(1, OCR_MAX / big)
    if k != 1:
        img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    return ImageOps.expand(img, border=40, fill=img.getpixel((0, 0)))


def ocr(path):
    """그림 파일에서 글자를 뽑음 (한 줄씩). 같은 그림은 저장해 둔 결과를 바로 돌려줌."""
    try:
        with open(path, "rb") as f:
            key = hashlib.sha1(f.read()).hexdigest()
    except OSError:
        raise CaptureError("캡처 파일을 열지 못했어요.")
    if key in _ocr_cache:
        _ocr_cache.move_to_end(key)
        return _ocr_cache[key]
    text = ocr_fresh(path)
    _ocr_cache[key] = text
    while len(_ocr_cache) > OCR_CACHE_SIZE:
        _ocr_cache.popitem(last=False)
    return text


# ---------------------------------------------------------------- RapidOCR --
# 한글 인식은 RapidOCR(github.com/RapidAI/RapidOCR, Apache-2.0: PaddleOCR 모델을 onnxruntime 으로)로.
# 글자 위치 찾기는 패키지에 든 PP-OCRv6 small, 글자 읽기는 한국어 전용 PP-OCRv5 모델(ocr_models/, exe 에 같이 넣음).
# 모델을 처음 쓸 때 한 번만 올려 두고 계속 씀. RapidOCR 이 없거나 실패하면 예전 Windows OCR 로.
RAPID_REC = "korean_PP-OCRv5_rec_mobile.onnx"
RAPID_MAX = 2560                                  # 이보다 큰 그림만 줄여서 읽음
_rapid = None
_rapid_failed = False
_rapid_lock = threading.Lock()                    # 한 번에 하나만 (엔진 만들기와 읽기)


def model_dir():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "ocr_models")


def rapid_engine():
    """RapidOCR 엔진 (처음 한 번만 만듦). 쓸 수 없으면 None."""
    global _rapid, _rapid_failed
    if _rapid is not None or _rapid_failed:
        return _rapid
    with _rapid_lock:
        if _rapid is None and not _rapid_failed:
            _make_rapid()
    return _rapid


def warm_ocr():
    """캡처를 시작할 때 뒤에서 엔진을 미리 올려 둠 (처음 한 번 2초쯤 걸려서)."""
    if _rapid is None and not _rapid_failed:
        threading.Thread(target=rapid_engine, daemon=True).start()


def _make_rapid():
    global _rapid, _rapid_failed
    rec = os.path.join(model_dir(), RAPID_REC)
    try:
        if not os.path.isfile(rec):
            raise FileNotFoundError(rec)
        from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR
        _rapid = RapidOCR(params={
            "Rec.model_path": rec, "Rec.lang_type": LangRec.KOREAN,
            "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE,
            "Global.use_cls": False,                  # 화면 캡처는 거꾸로 된 글자가 거의 없음 (빠르게)
            # 기본값(짧은 변을 736px 까지 늘림)은 작은 캡처를 크게 키워서 느림. 그대로 읽고 큰 것만 줄임
            # (1280 까지 줄이면 4K 전체 화면의 글자를 거의 놓침: 2560 은 4K 한 화면 14초쯤)
            "Det.limit_type": "max", "Det.limit_side_len": RAPID_MAX, "Global.max_side_len": RAPID_MAX,
            "Global.log_level": "error"})
    except Exception:
        _rapid_failed = True
        _rapid = None
        traceback.print_exc()                         # exe 에서는 error.log 로 (Windows OCR 로 넘어감)


def join_lines(boxes, texts):
    """글자 상자들을 위 -> 아래 줄로 묶고, 줄 안에서는 왼쪽 -> 오른쪽으로 이어 붙임."""
    items = []
    for box, t in zip(boxes, texts):
        t = (t or "").strip()
        if not t:
            continue
        ys, xs = [p[1] for p in box], [p[0] for p in box]
        items.append((min(ys), max(ys), min(xs), t))
    items.sort(key=lambda it: (it[0] + it[1]) / 2)
    lines = []                                        # [위, 아래, [(x, 글자)]]
    for top, bot, x, t in items:
        mid = (top + bot) / 2
        if lines and lines[-1][0] <= mid <= lines[-1][1]:
            ln = lines[-1]
            ln[0], ln[1] = min(ln[0], top), max(ln[1], bot)
            ln[2].append((x, t))
        else:
            lines.append([top, bot, [(x, t)]])
    return "\n".join(" ".join(t for _, t in sorted(ln[2])) for ln in lines)


def ocr_rapid(path):
    """RapidOCR 로 읽은 글자. 엔진을 쓸 수 없으면 None (그러면 Windows OCR)."""
    eng = rapid_engine()
    if eng is None:
        return None
    try:
        with Image.open(path) as im:
            img = im.convert("RGB")
    except OSError:
        raise CaptureError("캡처 파일을 열지 못했어요.")
    if min(img.size) < 8:
        return ""
    img = ImageOps.expand(img, border=16, fill=img.getpixel((0, 0)))   # 가장자리에 붙은 글자도 찾게
    import numpy as np
    try:
        with _rapid_lock:
            res = eng(np.asarray(img)[:, :, ::-1].copy())             # RapidOCR 은 BGR
    except Exception:
        traceback.print_exc()
        return None
    if res is None or res.boxes is None or res.txts is None:
        return ""
    return join_lines(res.boxes.tolist(), res.txts).strip()


def ocr_fresh(path):
    text = ocr_rapid(path)
    if text is not None:
        return text
    return ocr_windows(path)


def ocr_windows(path):
    """Windows 내장 OCR (RapidOCR 을 쓸 수 없을 때)."""
    work = tempfile.mkdtemp(prefix="petocr-")
    src, out = os.path.join(work, "in.png"), os.path.join(work, "out.txt")
    try:
        try:
            with Image.open(path) as im:
                prepare(im).save(src)
        except OSError:
            raise CaptureError("캡처 파일을 열지 못했어요.")
        try:
            code = WORKER.run(src, out)
        except CaptureError:
            code = ocr_once(src, out)                # 띄워 둔 PowerShell 이 안 되면 예전처럼 한 번만 띄움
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


def ocr_once(src, out):
    """PowerShell 을 한 번 띄워 src 를 읽음 (띄워 둔 것이 안 될 때)."""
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
        return proc.wait(OCR_TIMEOUT)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise CaptureError("글자 인식이 너무 오래 걸려서 멈췄어요.")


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
                                   font=("Malgun Gothic", 13, "bold"),
                                   text="끌어서 영역 선택 · Space/Enter 전체 화면 · 우클릭/Esc 취소")
        self.hline = c.create_line(0, 0, shot.width, 0, fill="#80d8ff", dash=(3, 3), state="hidden")
        self.vline = c.create_line(0, 0, 0, shot.height, fill="#80d8ff", dash=(3, 3), state="hidden")
        c.bind("<Motion>", self.hover)
        c.bind("<ButtonPress-1>", self.press)
        c.bind("<B1-Motion>", self.motion)
        c.bind("<ButtonRelease-1>", self.release)
        c.bind("<Button-3>", lambda e: self.finish(None))
        w.bind("<Escape>", lambda e: self.finish(None))
        w.bind("<Return>", lambda e: self.finish(self.shot.copy()))
        w.bind("<space>", lambda e: self.finish(self.shot.copy()))
        w.update_idletasks()
        w.focus_force()
        try:
            w.grab_set()
        except tk.TclError:
            pass

    def clamp(self, e):
        return min(max(e.x, 0), self.shot.width), min(max(e.y, 0), self.shot.height)

    def hover(self, e):
        if self.start or not self.done:
            return
        x, y = self.clamp(e)
        self.canvas.coords(self.hline, 0, y, self.shot.width, y)
        self.canvas.coords(self.vline, x, 0, x, self.shot.height)
        self.canvas.itemconfigure(self.hline, state="normal")
        self.canvas.itemconfigure(self.vline, state="normal")

    def press(self, e):
        self.canvas.itemconfigure(self.hline, state="hidden")
        self.canvas.itemconfigure(self.vline, state="hidden")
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
                          ("표시하기", self.markup), ("PDF로 저장...", self.pdf), ("텍스트 추출", self.read),
                          ("그림 복사", self.copy)):
            tk.Button(top, text=text, font=BOLD if text == "영역 캡처" else FONT, cursor="hand2",
                      command=cmd).pack(side="left", padx=(0, 6))
        tk.Button(top, text="지우기", font=FONT, fg="#999999", cursor="hand2", command=self.remove).pack(side="right")
        tk.Button(top, text="폴더", font=FONT, cursor="hand2", command=self.app.open_capture_folder).pack(side="right", padx=6)
        bottom = tk.Frame(w, padx=12)
        bottom.pack(side="bottom", fill="x", pady=(0, 12))
        bar = tk.Frame(bottom)
        bar.pack(fill="x")
        self.info = tk.Label(bar, font=SMALL, fg="#777777", anchor="w")
        self.info.pack(side="left", fill="x", expand=True)
        for text, cmd in (("📌 포스트잇으로", self.to_sticky), ("메모로", self.to_memo), ("글자 복사", self.copy_text)):
            tk.Button(bar, text=text, font=SMALL, cursor="hand2", command=cmd).pack(side="right", padx=(6, 0))
        self.auto_copy = tk.BooleanVar(master=w, value=self.app.settings.get("ocr_copy", True))
        tk.Checkbutton(bar, text="뽑으면 바로 복사", font=SMALL, variable=self.auto_copy, cursor="hand2",
                       command=self.set_auto_copy).pack(side="right", padx=(6, 0))
        self.text = tk.Text(bottom, font=FONT, height=8, wrap="word")
        self.text.pack(fill="x", pady=(4, 0))
        mid = tk.Frame(w, padx=12)
        mid.pack(fill="both", expand=True, pady=(0, 6))
        list_box = tk.Frame(mid)
        list_box.pack(side="left", fill="y")
        list_sb = tk.Scrollbar(list_box, orient="vertical")
        list_sb.pack(side="right", fill="y")
        self.box = tk.Listbox(list_box, font=SMALL, width=26, selectmode="extended", exportselection=False,
                              yscrollcommand=list_sb.set)
        self.box.pack(side="left", fill="y")
        list_sb.config(command=self.box.yview)
        self.box.bind("<<ListboxSelect>>", lambda e: self.preview())
        self.box.bind("<Double-Button-1>", lambda e: self.open())
        self.box.bind("<Return>", lambda e: (self.read(), "break")[1])
        self.box.bind("<Delete>", lambda e: (self.remove(), "break")[1])
        self.box.bind("<Control-a>", lambda e: (self.box.select_set(0, "end"), self.preview(), "break")[2])
        self.box.bind("<Control-A>", lambda e: (self.box.select_set(0, "end"), self.preview(), "break")[2])
        self.box.bind("<Control-c>", lambda e: (self.copy(), "break")[1])
        self.box.bind("<Control-C>", lambda e: (self.copy(), "break")[1])
        self.box.bind("<Button-3>", self._popup_menu)
        self.pic = tk.Canvas(mid, bg="#eeeeee", highlightthickness=0, width=420, height=230)
        self.pic.pack(side="left", fill="both", expand=True, padx=(8, 0))
        self.pic.bind("<Configure>", lambda e: self.preview())
        self.pic.bind("<Double-Button-1>", lambda e: self.markup())
        self.pic.bind("<Button-3>", self._popup_menu)
        w.bind("<Control-m>", lambda e: (self.markup(), "break")[1])
        w.bind("<Control-M>", lambda e: (self.markup(), "break")[1])
        w.bind("<Control-p>", lambda e: (self.pdf(), "break")[1])
        w.bind("<Control-P>", lambda e: (self.pdf(), "break")[1])
        self.refresh()
        self.box.focus_set()

    def apply_theme(self):
        super().apply_theme()
        import theme
        pal = theme.palette(self.theme_mode())
        if hasattr(self, "pic"):
            self.pic.configure(bg=pal["surface_alt"])

    def _popup_menu(self, e):
        m = tk.Menu(self.win, tearoff=0)
        m.add_command(label="🔎 텍스트 추출 (Enter)", command=self.read)
        m.add_command(label="✏ 표시하기 (Ctrl+M / 미리보기 더블클릭)", command=self.markup)
        m.add_command(label="📋 그림 복사 (Ctrl+C)", command=self.copy)
        m.add_command(label="📄 PDF로 저장... (Ctrl+P)", command=self.pdf)
        m.add_command(label="🖼 원본 열기 (목록 더블클릭)", command=self.open)
        m.add_separator()
        m.add_command(label="🗑 휴지통으로 보내기 (Del)", command=self.remove)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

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
                iw, ih = im.size
                im = im.convert("RGB")
        except OSError:
            return
        self.say(f"캡처 {len(self.paths)}장 · {len(sel)}장 선택 ({iw}×{ih}) · Enter=OCR · 미리보기 더블클릭=표시하기")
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

    def set_auto_copy(self):
        self.app.settings["ocr_copy"] = bool(self.auto_copy.get())
        self.app.save_settings()

    def markup(self):
        sel = self.need()
        if sel:
            try:
                MarkupWindow(self.app, sel[0], saved=lambda p: (self.refresh(select=p),
                                                                 self.say("표시한 그림을 새 캡처로 저장했어요 (원본은 그대로).")))
            except OSError:
                self.say("그림을 열지 못했어요.")

    def show_text(self, text, why, path):
        if not self.alive():
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text or "")
        self.ocr_path = path
        copied = bool(text) and self.auto_copy.get()
        if copied:
            self.win.clipboard_clear()
            self.win.clipboard_append(text)
        self.say(why or (f"글자 {len(text)}자를 뽑았어요" + (" (복사했어요)" if copied else "") + ". 틀린 곳이 있을 수 있어요."
                         if text else "글자를 찾지 못했어요."))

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
            self.say("저장할 추출 글자가 없어요.")
            return
        limit = self.app.memos.MAX_LEN
        if len(text) > limit:
            self.say(f"메모는 {limit}자까지예요. (지금 {len(text)}자)")
            return
        self.app.memo_add(text)
        self.say("✓ 메모에 저장했어요.")

    def to_sticky(self):
        text = self.text.get("1.0", "end").strip()
        if not text:
            self.say("포스트잇에 붙일 추출 글자가 없어요.")
            return
        limit = self.app.memos.MAX_LEN
        if hasattr(self.app, "sticky_new_memo"):
            self.app.sticky_new_memo(text=text[:limit])
            self.say("✓ 바탕화면 새 포스트잇으로 붙였어요!")
        else:
            self.to_memo()

    def remove(self):
        sel = self.need()
        if sel and messagebox.askyesno(self.title, f"캡처 {len(sel)}장을 휴지통으로 보낼까요?", parent=self.win):
            ex.to_recycle_bin(sel)
            self.refresh()


# ---------------------------------------------------------------- 표시하기 --
class MarkupWindow:
    """캡처 위에 펜·네모·화살표·형광펜으로 표시하고 새 캡처로 저장 (원본은 그대로)."""
    TOOLS = (("pen", "펜"), ("box", "네모"), ("arrow", "화살표"), ("mark", "형광펜"))
    COLORS = (("#e53935", "빨강"), ("#1e88e5", "파랑"), ("#43a047", "초록"), ("#fdd835", "노랑"), ("#000000", "검정"))

    def __init__(self, app, path, saved=None):
        self.app, self.path, self.saved = app, path, saved
        with Image.open(path) as im:
            self.orig = im.convert("RGB")
        self.ops, self.redo_ops, self.cur = [], [], None    # [(도구, 색, 굵기배수, [(x, y) 원본 좌표])]
        self.tool, self.color, self.thick_mult = "pen", self.COLORS[0][0], 1.0
        w = self.win = tk.Toplevel(app.root)
        w.title("캡처에 표시하기 (1~4 도구 · Ctrl+Z/Y 실행 취소/복구 · Ctrl+S 저장)")
        w.protocol("WM_DELETE_WINDOW", self.close_if_safe)
        bar = tk.Frame(w, padx=8, pady=6)
        bar.pack(fill="x")
        self.tool_btns = {}
        for idx, (key, label) in enumerate(self.TOOLS, 1):
            b = tk.Button(bar, text=f"{idx}.{label}", font=FONT, width=7, cursor="hand2",
                          command=lambda k=key: self.set_tool(k))
            b.pack(side="left", padx=(0, 4))
            self.tool_btns[key] = b
        tk.Frame(bar, width=8).pack(side="left")
        self.color_btns = {}
        for c, label in self.COLORS:
            b = tk.Button(bar, bg=c, width=2, relief="raised", cursor="hand2", command=lambda c=c: self.set_color(c))
            b.pack(side="left", padx=1)
            self.color_btns[c] = b
        tk.Frame(bar, width=8).pack(side="left")
        self.thick_btns = {}
        for mult, lb in ((0.7, "가늘게"), (1.0, "보통"), (1.8, "굵게")):
            tb = tk.Button(bar, text=lb, font=SMALL, cursor="hand2",
                           command=lambda m=mult: self.set_thickness(m))
            tb.pack(side="left", padx=1)
            self.thick_btns[mult] = tb
        tk.Button(bar, text="저장 (Ctrl+S)", font=BOLD, cursor="hand2", command=self.save).pack(side="right")
        tk.Button(bar, text="복사 (Ctrl+C)", font=FONT, cursor="hand2", command=self.copy).pack(side="right", padx=4)
        tk.Button(bar, text="모두 지우기", font=SMALL, cursor="hand2", command=self.clear_ops).pack(side="right", padx=2)
        tk.Button(bar, text="↪ 다시", font=SMALL, cursor="hand2", command=self.redo).pack(side="right", padx=2)
        tk.Button(bar, text="↩ 되돌리기", font=SMALL, cursor="hand2", command=self.undo).pack(side="right", padx=2)
        # 화면에 맞게 줄여서 보여 줌
        sw, sh = w.winfo_screenwidth() - 120, w.winfo_screenheight() - 200
        self.scale = min(1.0, sw / self.orig.width, sh / self.orig.height)
        self.vw, self.vh = max(1, int(self.orig.width * self.scale)), max(1, int(self.orig.height * self.scale))
        self.canvas = tk.Canvas(w, width=self.vw, height=self.vh, highlightthickness=0, cursor="crosshair")
        self.canvas.pack(padx=8, pady=(0, 8))
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        for idx, (key, _) in enumerate(self.TOOLS, 1):
            w.bind(str(idx), lambda e, k=key: self.set_tool(k))
        w.bind("<Control-z>", lambda e: self.undo())
        w.bind("<Control-Z>", lambda e: self.undo())
        w.bind("<Control-y>", lambda e: self.redo())
        w.bind("<Control-Y>", lambda e: self.redo())
        w.bind("<Control-Shift-Z>", lambda e: self.redo())
        w.bind("<Control-Shift-z>", lambda e: self.redo())
        w.bind("<Control-s>", lambda e: self.save())
        w.bind("<Control-S>", lambda e: self.save())
        w.bind("<Control-c>", lambda e: self.copy())
        w.bind("<Control-C>", lambda e: self.copy())
        w.bind("<Escape>", lambda e: self.close_if_safe())
        import theme
        mode = app.theme_mode() if hasattr(app, "theme_mode") else "high_contrast_dark"
        sc = app.font_scale() if hasattr(app, "font_scale") else "large"
        fam = app.font_family() if hasattr(app, "font_family") else "auto"
        theme.apply_window(w, mode, sc, fam)
        for c, b in self.color_btns.items():
            b.configure(bg=c, activebackground=c)
        self.set_tool("pen")
        self.set_color(self.color)
        self.set_thickness(1.0)
        self.render()
        prod.center_on_cursor(w)
        w.focus_force()

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close_if_safe(self):
        if self.ops and not messagebox.askyesno("표시하기", "그린 표시를 저장하지 않고 닫을까요?", parent=self.win):
            return
        self.close()

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass

    def set_thickness(self, mult):
        self.thick_mult = mult
        for key, b in self.thick_btns.items():
            b.config(relief="sunken" if key == mult else "raised")

    def set_tool(self, k):
        self.tool = k
        for key, b in self.tool_btns.items():
            b.config(relief="sunken" if key == k else "raised")

    def set_color(self, c):
        self.color = c
        for key, b in self.color_btns.items():
            b.config(relief="sunken" if key == c else "raised", bd=3 if key == c else 1)

    def to_img(self, e):
        return (max(0, min(self.orig.width - 1, e.x / self.scale)),
                max(0, min(self.orig.height - 1, e.y / self.scale)))

    def press(self, e):
        self.cur = (self.tool, self.color, self.thick_mult, [self.to_img(e)])

    def drag(self, e):
        if not self.cur:
            return
        pts = self.cur[3]
        p = self.to_img(e)
        if self.cur[0] in ("pen", "mark"):
            pts.append(p)
        else:
            pts[1:] = [p]
        self.render(preview=True)

    def release(self, e):
        if not self.cur:
            return
        self.drag(e)
        tool, color, mult, pts = self.cur
        self.cur = None
        if len(pts) >= 2 and (abs(pts[-1][0] - pts[0][0]) + abs(pts[-1][1] - pts[0][1]) > 3 or tool in ("pen", "mark")):
            self.ops.append((tool, color, mult, pts))
            self.redo_ops.clear()
        self.render()

    def undo(self):
        if self.ops:
            self.redo_ops.append(self.ops.pop())
            self.render()

    def redo(self):
        if self.redo_ops:
            self.ops.append(self.redo_ops.pop())
            self.render()

    def clear_ops(self):
        if self.ops:
            self.redo_ops.extend(reversed(self.ops))
            self.ops.clear()
            self.render()

    def width(self, mult=1.0):
        return max(2, round(min(self.orig.size) / 220 * mult))

    def draw_ops(self, img):
        from PIL import ImageDraw
        base = img.convert("RGBA")
        over = Image.new("RGBA", base.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(over)
        for item in self.ops + ([self.cur] if self.cur else []):
            if len(item) == 4:
                tool, color, mult, pts = item
            else:
                tool, color, pts = item
                mult = 1.0
            lw = self.width(mult)
            rgb = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
            if tool == "pen":
                d.line(pts, fill=rgb + (255,), width=lw, joint="curve")
            elif tool == "mark":
                d.line(pts, fill=rgb + (90,), width=lw * 6, joint="curve")
            elif tool == "box" and len(pts) >= 2:
                (x0, y0), (x1, y1) = pts[0], pts[-1]
                d.rectangle((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)), outline=rgb + (255,), width=lw)
            elif tool == "arrow" and len(pts) >= 2:
                import math
                (x0, y0), (x1, y1) = pts[0], pts[-1]
                d.line((x0, y0, x1, y1), fill=rgb + (255,), width=lw)
                ang = math.atan2(y1 - y0, x1 - x0)
                head = lw * 5
                for da in (2.6, -2.6):
                    d.line((x1, y1, x1 + head * math.cos(ang + da), y1 + head * math.sin(ang + da)),
                           fill=rgb + (255,), width=lw)
        return Image.alpha_composite(base, over).convert("RGB")

    def render(self, preview=False):
        img = self.draw_ops(self.orig)
        view = img.resize((self.vw, self.vh), Image.LANCZOS if not preview else Image.BILINEAR)
        self.photo = ImageTk.PhotoImage(view, master=self.win)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")

    def save(self):
        if not self.ops:
            self.close()
            return
        path = save_png(self.draw_ops(self.orig))
        self.close()
        if self.saved:
            self.saved(path)

    def copy(self):
        ok = copy_image(self.draw_ops(self.orig))
        self.win.title("캡처에 표시하기 — " + ("복사했어요" if ok else "복사하지 못했어요"))
