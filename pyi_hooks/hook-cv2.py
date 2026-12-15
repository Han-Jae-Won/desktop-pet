"""PyInstaller 기본 cv2 hook 을 그대로 쓰되 동영상용 ffmpeg DLL(수십 MB)은 뺌. 글자 인식에는 필요 없음."""
import os

import _pyinstaller_hooks_contrib

_p = os.path.join(os.path.dirname(_pyinstaller_hooks_contrib.__file__), "stdhooks", "hook-cv2.py")
with open(_p, encoding="utf-8") as _f:
    exec(compile(_f.read(), _p, "exec"))
binaries = [b for b in binaries if "ffmpeg" not in os.path.basename(b[0]).lower()]  # noqa: F821
