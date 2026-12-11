# build.py

## 파일 정보
- 파일명: build.py
- 언어: Python
- 원본 파일: build.py

## 소스 코드

````python
"""DesktopPets.exe 빌드: python build.py  ->  dist\\DesktopPets.exe"""
import os
import subprocess
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")
CHARS = os.path.join(HERE, "chars")
os.makedirs(BUILD, exist_ok=True)
sys.path.insert(0, HERE)

# 1) 첫 번째 캐릭터(없으면 도트 고양이)로 .ico 만들기
import art  # noqa: E402
img = art.tray_icon_image(256)
ico = os.path.join(BUILD, "pet.ico")
img.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

# 2) PyInstaller (콘솔 없는 단일 exe, 캐릭터 그림 폴더 포함)
args = [
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
    "--name", "DesktopPets", "--icon", ico,
    "--hidden-import", "pystray._win32",
    "--paths", HERE,
    "--distpath", os.path.join(HERE, "dist"),
    "--workpath", BUILD, "--specpath", BUILD,
]
if os.path.isdir(CHARS):
    args += ["--add-data", f"{CHARS}{os.pathsep}chars"]
args += ["--add-data", f"{os.path.join(HERE, 'NOTICE.md')}{os.pathsep}."]      # 앱의 '저작권 안내'
subprocess.check_call(args + [os.path.join(HERE, "pet.pyw")])
print("\n완료:", os.path.join(HERE, "dist", "DesktopPets.exe"))
````
