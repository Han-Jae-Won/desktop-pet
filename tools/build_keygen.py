"""판매자 전용 라이선스 발급기 GUI exe 빌드:
python tools/build_keygen.py  ->  dist_seller\\LicenseKeygen.exe

주의: 구매자 배포 폴더(dist/)와 섞이지 않도록 dist_seller/ 에만 생성됩니다.
      개인키(keys/license_private.pem)는 exe 내부에 포함되지 않고 실행 시 외부에서 읽습니다.
"""
import os
import subprocess
import sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS_DIR)
BUILD = os.path.join(ROOT, "build_seller")
DIST = os.path.join(ROOT, "dist_seller")
os.makedirs(BUILD, exist_ok=True)
os.makedirs(DIST, exist_ok=True)
sys.path.insert(0, ROOT)

args = [
    sys.executable, "-m", "PyInstaller",
    "--noconfirm", "--onefile", "--windowed",
    "--name", "LicenseKeygen",
    "--paths", ROOT,
    "--distpath", DIST,
    "--workpath", BUILD,
    "--specpath", BUILD,
]

# 판매자 발급기에 불필요한 대용량 라이브러리 전부 제외 -> 빠르고 가벼운 exe
for mod in (
    "PIL", "pystray", "psutil", "cv2", "numpy", "onnxruntime", "rapidocr", "shapely", "pyclipper",
    "torch", "torchvision", "paddle", "scipy", "pandas", "matplotlib", "pyarrow", "numba",
    "llvmlite", "lxml", "IPython", "sympy", "sklearn", "skimage", "jinja2", "pytest",
):
    args += ["--exclude-module", mod]

subprocess.check_call(args + [os.path.join(TOOLS_DIR, "keygen_gui.py")])
print("\n완료 (판매자 전용):", os.path.join(DIST, "LicenseKeygen.exe"))
