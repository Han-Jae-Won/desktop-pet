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
OCR_MODELS = os.path.join(HERE, "ocr_models")            # 한국어 글자 읽기 모델 (RapidOCR)
if os.path.isdir(OCR_MODELS):
    import rapidocr  # noqa: E402
    rp = os.path.dirname(rapidocr.__file__)
    args += ["--add-data", f"{OCR_MODELS}{os.pathsep}ocr_models",
             # RapidOCR 설정 파일과 글자 위치 찾기 모델만 (패키지에 든 다른 모델은 안 씀)
             "--add-data", f"{os.path.join(rp, 'config.yaml')}{os.pathsep}rapidocr",
             "--add-data", f"{os.path.join(rp, 'default_models.yaml')}{os.pathsep}rapidocr",
             "--add-data", f"{os.path.join(rp, 'models', 'PP-OCRv6_det_small.onnx')}{os.pathsep}rapidocr/models",
             "--hidden-import", "rapidocr.inference_engine.onnxruntime.main",
             "--additional-hooks-dir", os.path.join(HERE, "pyi_hooks")]     # cv2 에서 ffmpeg DLL 빼기
    # 안 쓰는 추론 엔진(onnxruntime 만 씀)과 다른 패키지를 따라 딸려 오는 큰 라이브러리
    for mod in ("torch", "torchvision", "paddle", "tensorrt", "MNN", "openvino", "tensorflow",
                "rapidocr.inference_engine.pytorch", "rapidocr.inference_engine.paddle",
                "rapidocr.inference_engine.tensorrt", "rapidocr.inference_engine.mnn",
                "rapidocr.inference_engine.openvino",
                "scipy", "pandas", "matplotlib", "pyarrow", "numba", "llvmlite", "lxml", "IPython",
                "sympy", "sklearn", "skimage", "jinja2", "pytest"):
        args += ["--exclude-module", mod]
# 실행 중인 DesktopPets.exe 가 있으면 삭제 대신 .old 로 이름만 비켜 두어 빌드 실패 방지
DIST_DIR = os.path.join(HERE, "dist")
TARGET_EXE = os.path.join(DIST_DIR, "DesktopPets.exe")
OLD_EXE = TARGET_EXE + ".old"
if os.path.exists(OLD_EXE):
    try:
        os.remove(OLD_EXE)
    except OSError:
        pass
if os.path.exists(TARGET_EXE):
    try:
        os.remove(TARGET_EXE)
    except PermissionError:
        try:
            os.replace(TARGET_EXE, OLD_EXE)
        except OSError:
            pass

subprocess.check_call(args + [os.path.join(HERE, "pet.pyw")])
print("\n완료:", os.path.join(HERE, "dist", "DesktopPets.exe"))
