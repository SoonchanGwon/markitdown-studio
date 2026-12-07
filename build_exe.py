"""PyInstaller onedir 빌드 스크립트.

사용:
    python build_exe.py

산출물:
    dist/MarkItDownStudio/MarkItDownStudio.exe
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIST = HERE / "dist"
BUILD = HERE / "build"


def main() -> int:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller 가 필요합니다: python -m pip install pyinstaller")
        return 1

    icon = HERE / "assets" / "icon.ico"
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        "MarkItDownStudio",
        "--distpath",
        str(DIST),
        "--workpath",
        str(BUILD),
        "--specpath",
        str(BUILD),        # markitdown 및 변환기 의존성의 데이터 파일 포함
        "--collect-all",
        "markitdown",
        "--collect-all",
        "magika",
        "--exclude-module",
        "torch",
        "--exclude-module",
        "torchvision",
        "--exclude-module",
        "torchaudio",
        "--exclude-module",
        "tensorflow",
        "--exclude-module",
        "scipy",
        "--exclude-module",
        "matplotlib",
        "--exclude-module",
        "IPython",
        "--exclude-module",
        "ipykernel",
        "--exclude-module",
        "jedi",
        "--exclude-module",
        "notebook",
        "--exclude-module",
        "sympy",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "sphinx",
        "--exclude-module",
        "setuptools",
        "--exclude-module",
        "tkinter.test",
        "--exclude-module",
        "cv2",
        "--exclude-module",
        "easyocr",
        "--exclude-module",
        "whisper",
        "--collect-submodules",
        "markitdown.converters",
        "--collect-submodules",
        "mammoth",
        "--collect-submodules",
        "pptx",
        "--collect-submodules",
        "docx",
        "--collect-submodules",
        "openpyxl",
        "--collect-submodules",
        "xlrd",
        "--collect-submodules",
        "pdfminer",
        "--collect-submodules",
        "pdfplumber",
        "--collect-submodules",
        "bs4",
        "--collect-submodules",
        "markdownify",
        "--hidden-import",
        "mdstudio.worker",
        "--hidden-import",
        "mdstudio.app",
        "--hidden-import",
        "mdstudio.engine",
        "--hidden-import",
        "mdstudio.formats",
        "--hidden-import",
        "mdstudio.settings",
        "--hidden-import",
        "mdstudio.diagnostics",
        "--hidden-import",
        "pandas",
        "--hidden-import",
        "openpyxl",
        "--hidden-import",
        "xlrd",
        "--hidden-import",
        "pydub",
        "--hidden-import",
        "speech_recognition",
        "--hidden-import",
        "olefile",
        str(HERE / "main.py"),
    ]
    if icon.exists():
        args[6:6] = ["--icon", str(icon)]

    print("running:", " ".join(args))
    code = subprocess.call(args)
    if code != 0:
        print("\n빌드 실패.")
        return code

    # README 복사
    for name in ("README.md",):
        src = HERE / name
        if src.exists():
            shutil.copy2(src, DIST / "MarkItDownStudio" / name)

    print(f"\n완료: {DIST / 'MarkItDownStudio' / 'MarkItDownStudio.exe'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
