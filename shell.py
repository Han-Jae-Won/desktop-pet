"""
bash 명령과 .sh 스크립트 실행 (Git for Windows 의 bash)

- Job: 대화 창에서 시킨 명령 하나. 창 없이 뒤에서 돌리고 출력을 모아 돌려줌 (시간·크기 제한, 중지 가능)
- run_script: 등록한 .sh 를 새 콘솔 창에서 실행 (끝나도 결과를 볼 수 있게 창이 남음)
"""
import codecs
import ctypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import winreg

TIMEOUT = 60                 # 초. 넘으면 멈춤
KEEP_BYTES = 20000           # 출력은 마지막 이만큼만 보관
SHOW_CHARS = 3000            # 대화 창에 보여 주는 길이
NO_BASH = "bash를 찾지 못했어요. Git for Windows(git-scm.com)를 설치하면 쓸 수 있어요."

# 되돌리기 어렵거나 밖으로 나가는 명령이면 먼저 물어봄 (실수 방지용: 보안 장치는 아님)
RISKY = re.compile(
    r"(?<![\w.-])(?:rm|rmdir|unlink|shred|dd|mkfs\S*|format|del|mv|truncate|chmod|chown|kill|pkill|taskkill|"
    r"shutdown|reboot|reg|diskpart|curl|wget|ssh|scp|sudo|eval|exec|source|xargs|powershell|pwsh|cmd)"
    r"(?:\.exe)?(?![\w.-])|-delete\b|-exec\b|\bsed\s+-\S*i|\btee\b"
    r"|\bgit\s+(?:-\S+\s+)*(?:reset|clean|push|checkout|restore|rebase|branch\s+-[dD]|stash)\b"
    r"|\b(?:npm|pip|winget|choco)\s+\S*(?:install|publish|uninstall)"
    r"|>(?!\s*/dev/null|&\d)|[|]\s*(?:ba|z)?sh\b|\.sh\b", re.I)


def find_bash():
    """Git for Windows 의 bash.exe. System32 의 bash(WSL)는 경로·동작이 달라서 쓰지 않음."""
    roots = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, r"SOFTWARE\GitForWindows") as k:
                roots.append(winreg.QueryValueEx(k, "InstallPath")[0])
        except OSError:
            pass
    git = shutil.which("git")
    if git:
        roots.append(os.path.dirname(os.path.dirname(git)))
    for var in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        if os.environ.get(var):
            roots.append(os.path.join(os.environ[var], "Git"))
    for root in roots:
        exe = os.path.join(root, "bin", "bash.exe")
        if os.path.isfile(exe):
            return exe
    return None


_env_lock = threading.Lock()     # exe 환경변수·DLL 디렉터리 일시 변경 보호


def popen(args, **kw):
    """exe(PyInstaller)로 묶였을 때 우리 DLL 폴더·변수가 자식 프로그램에 섞이지 않게 실행."""
    src_env = kw.pop("env", None)
    base_env = os.environ if src_env is None else src_env
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        env = {k: v for k, v in base_env.items() if not k.startswith(("_PYI", "_MEI"))}
        return subprocess.Popen(args, env=env, **kw)
    k32 = ctypes.windll.kernel32
    with _env_lock:
        env = {k: v for k, v in base_env.items() if not k.startswith(("_PYI", "_MEI"))}
        env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep) if not p.startswith(base))
        k32.SetDllDirectoryW(None)
        try:
            return subprocess.Popen(args, env=env, **kw)
        finally:
            k32.SetDllDirectoryW(ctypes.c_wchar_p(base))


def startfile(*args):
    """os.startfile 과 같지만, exe 로 묶였을 때 우리 DLL 폴더·변수가 켜 준 프로그램에 넘어가지 않게.
    (넘어가면 그 프로그램이 우리 임시 폴더의 DLL 을 물고 있어서, 앱을 끌 때 임시 폴더를 못 지움)"""
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        return os.startfile(*args)
    k32 = ctypes.windll.kernel32
    with _env_lock:
        saved = {k: os.environ[k] for k in list(os.environ) if k.startswith(("_PYI", "_MEI"))}
        old_path = os.environ.get("PATH", "")
        for k in saved:
            del os.environ[k]
        os.environ["PATH"] = os.pathsep.join(p for p in old_path.split(os.pathsep) if not p.startswith(base))
        k32.SetDllDirectoryW(None)
        try:
            return os.startfile(*args)
        finally:
            os.environ["PATH"] = old_path
            os.environ.update(saved)
            k32.SetDllDirectoryW(ctypes.c_wchar_p(base))


def decode(data):
    """Git Bash 출력은 UTF-8, 윈도우 프로그램 출력은 CP949 일 수 있음."""
    for enc in ("utf-8", "cp949"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode("utf-8", "replace")


def clean(text):
    """색·커서 제어 문자를 빼고, 너무 길면 끝부분만."""
    text = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").rstrip()
    return text if len(text) <= SHOW_CHARS else "…(앞부분 생략)\n" + text[-SHOW_CHARS:]


SHELLS = {"bash": "Git Bash", "powershell": "PowerShell", "cmd": "명령 프롬프트(cmd)"}
# bash -c 는 ~/.bashrc 를 읽지 않아 alias(예: hstart)를 모름. 먼저 읽고 alias 를 켬.
# alias 는 다음 줄부터 적용되므로 명령은 줄을 바꿔 붙임. .bashrc 의 출력·오류는 숨김.
BASHRC = 'shopt -s expand_aliases; [ -f ~/.bashrc ] && . ~/.bashrc >/dev/null 2>&1 </dev/null\n'


def shell_argv(kind, command):
    """명령을 출력 받으며 실행할 인자. PowerShell·cmd 는 UTF-8 로 내보내게 함."""
    if kind == "powershell":
        return ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + command]
    if kind == "cmd":
        return ["cmd.exe", "/d", "/s", "/c", "chcp 65001>nul & " + command]
    bash = find_bash()
    if not bash:
        raise FileNotFoundError(NO_BASH)
    return [bash, "-c", BASHRC + command]


def run_console(kind, command, cwd=None):
    """새 콘솔 창에서 실행하고 끝나도 창을 남겨 둠. 반환: 문제(문자열) 또는 None."""
    if kind == "powershell":
        args = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-NoExit", "-Command", command]
    elif kind == "cmd":
        args = ["cmd.exe", "/d", "/k", command]
    else:
        bash = find_bash()
        if not bash:
            return NO_BASH
        args = [bash, "-c", BASHRC + command + '\ncode=$?; echo; read -rsn1 -p "[exit code $code] press any key to close "']
    try:
        popen(args, cwd=cwd or os.path.expanduser("~"), creationflags=subprocess.CREATE_NEW_CONSOLE)
    except OSError as e:
        return f"{SHELLS.get(kind, kind)}를 실행하지 못했어요: {e.strerror or e}"
    return None


class Job:
    """셸 명령 하나 (기본 bash). 끝나면 done(job) 을 작업 스레드에서 부름."""

    def __init__(self, command, done, cwd=None, timeout=TIMEOUT, progress=None, kind="bash"):
        """progress(글): 출력이 나올 때마다 작업 스레드에서 부름 (실시간 출력 창용).
        kind: bash / powershell / cmd"""
        self.command, self.done, self.progress, self.kind = command, done, progress, kind
        self.started = time.time()
        self.code, self.output, self.why = None, "", None       # why: "timeout" / "stop"
        self.proc = popen(shell_argv(kind, command), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, cwd=cwd or os.path.expanduser("~"),
                          creationflags=subprocess.CREATE_NO_WINDOW)
        self.timer = threading.Timer(timeout, lambda: self.kill("timeout"))
        self.timer.daemon = True
        self.timer.start()
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        data = b""
        self._dec = codecs.getincrementaldecoder("utf-8")(errors="replace")
        try:
            while True:
                chunk = self.proc.stdout.read1(4096)
                if not chunk:
                    break
                data = (data + chunk)[-KEEP_BYTES:]
                if self.progress:
                    try:
                        self.progress(self._dec.decode(chunk))
                    except Exception:
                        traceback.print_exc()
            self.code = self.proc.wait()
        finally:
            self.timer.cancel()
            if len(data) == KEEP_BYTES:             # 잘린 첫 글자·줄은 버림
                data = data[data.find(b"\n") + 1:]
            self.output = clean(decode(data))
            self.done(self)

    def kill(self, why="stop"):
        """명령과 그 명령이 띄운 것까지 모두 멈춤."""
        if self.proc.poll() is None:
            self.why = why
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)

    def report(self):
        head = {"timeout": f"{TIMEOUT}초가 넘어서 멈췄어요.", "stop": "멈췄어요."}.get(
            self.why, "실행했어요." if self.code == 0 else f"실패했어요. (종료 코드 {self.code})")
        prompt = {"powershell": "PS>", "cmd": ">"}.get(self.kind, "$")
        return f"{prompt} {self.command}\n{head}" + (f"\n{self.output}" if self.output else "\n(출력 없음)")


def split_args(args):
    """실행 옵션을 나눔 (따옴표로 묶은 것은 하나로, 역슬래시는 그대로)."""
    return [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', args)]


def run_ps1(path, args=""):
    """.ps1 을 새 PowerShell 창에서 실행 (끝나도 창을 남김)."""
    try:
        popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-NoExit", "-File", path] + split_args(args),
              cwd=os.path.dirname(path), creationflags=subprocess.CREATE_NEW_CONSOLE)
    except OSError as e:
        return f"PowerShell을 실행하지 못했어요: {e.strerror or e}"
    return None


def run_script(path, args=""):
    """.sh 를 새 콘솔 창에서 실행. 반환: 문제(문자열) 또는 None."""
    bash = find_bash()
    if not bash:
        return NO_BASH
    wrap = 'bash "$@"; code=$?; echo; read -rsn1 -p "[exit code $code] press any key to close "'
    try:
        popen([bash, "-c", wrap, "run", path.replace("\\", "/")] + split_args(args),
              cwd=os.path.dirname(path), creationflags=subprocess.CREATE_NEW_CONSOLE)
    except OSError as e:
        return f"bash를 실행하지 못했어요: {e.strerror or e}"
    return None
