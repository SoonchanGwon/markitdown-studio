"""지원 포맷 목록/그룹 정의.

markitdown 0.1.9 의 실제 컨버터 ACCEPTED_FILE_EXTENSIONS 를 기준으로 작성했다.
"""

from __future__ import annotations

# 표시 이름, 확장자 목록
GROUPS: list[tuple[str, str, list[str]]] = [
    (
        "문서 (Documents)",
        "PDF · Word · EPUB · Outlook 메일 · Jupyter",
        [".pdf", ".docx", ".epub", ".msg", ".ipynb"],
    ),
    (
        "스프레드시트 (Sheets)",
        "Excel · CSV",
        [".xlsx", ".xls", ".csv"],
    ),
    (
        "프레젠테이션 (Slides)",
        "PowerPoint",
        [".pptx"],
    ),
    (
        "웹 · 텍스트 (Web & Text)",
        "HTML · Markdown · JSON · XML · RSS",
        [".html", ".htm", ".txt", ".text", ".md", ".markdown", ".json", ".jsonl", ".xml", ".rss", ".atom"],
    ),
    (
        "압축 (Archives)",
        "ZIP 내부 파일 재귀 변환",
        [".zip"],
    ),
    (
        "미디어 (Media)",
        "이미지 · 오디오 · 비디오",
        [".jpg", ".jpeg", ".png", ".wav", ".mp3", ".m4a", ".mp4"],
    ),
]

ALL_EXTENSIONS: list[str] = [ext for _, _, exts in GROUPS for ext in exts]

# markitdown 이 지원하지 않는, 사용자가 자주 시도하는 확장자
KNOWN_UNSUPPORTED = {
    ".doc": "구형 Word(.doc)은 지원하지 않습니다. .docx 로 저장한 뒤 변환하세요.",
    ".rtf": "RTF 는 기본 지원이 아닙니다. pandoc 이 설치되어 있으면 자동 위임됩니다.",
    ".odt": "ODT 는 기본 지원이 아닙니다. LibreOffice(soffice) 또는 pandoc 이 있으면 자동 위임됩니다.",
    ".hwp": "HWP/HWPX 는 markitdown 에서 지원하지 않습니다. PDF 로 내보낸 뒤 변환하세요.",
    ".hwpx": "HWP/HWPX 는 markitdown 에서 지원하지 않습니다. PDF 로 내보낸 뒤 변환하세요.",
    ".ppt": "구형 PowerPoint(.ppt)는 지원하지 않습니다. .pptx 로 저장하세요.",
    ".xlsm": "매크로 통합문서는 .xlsx 로 저장한 뒤 변환하세요.",
}

# 외부 도구로 위임 가능한 확장자
EXTERNAL_DELEGATE = {".doc", ".rtf", ".odt", ".docm", ".dotx", ".dot", ".ott", ".wps"}


def normalize_ext(ext: str) -> str:
    """'.PDF' / 'PDF' / ' pdf ' → '.pdf'"""
    ext = (ext or "").strip().lower()
    if not ext:
        return ""
    if not ext.startswith("."):
        ext = "." + ext
    return ext


def ext_of(filename: str) -> str:
    import os

    return os.path.splitext(filename)[1].lower()


def is_supported(filename: str) -> bool:
    return ext_of(filename) in ALL_EXTENSIONS


def is_markdown(filename: str) -> bool:
    return ext_of(filename) in (".md", ".markdown")


def human_size(num: int) -> str:
    step = 1024.0
    for unit in ("B", "KB", "MB", "GB"):
        if num < step:
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= step
    return f"{num:.1f} TB"


def filetypes_for_dialog() -> list[tuple[str, str]]:
    all_ext = " ".join(f"*{e}" for e in ALL_EXTENSIONS)
    items = [("지원하는 모든 파일", all_ext)]
    for name, _desc, exts in GROUPS:
        items.append((name, " ".join(f"*{e}" for e in exts)))
    items.append(("모든 파일", "*.*"))
    return items
