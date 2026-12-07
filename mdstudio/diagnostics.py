"""환경 점검 — markitdown/의존성/외부 도구/플러그인 상태."""

from __future__ import annotations

import importlib.util
import shutil
import sys
from dataclasses import dataclass


@dataclass
class Item:
    name: str
    status: str          # "ok" | "missing" | "optional"
    detail: str = ""


def _has(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def python_info() -> str:
    return f"Python {sys.version.split()[0]} ({sys.executable})"


def markitdown_version() -> str:
    try:
        from markitdown.__about__ import __version__

        return __version__
    except Exception:  # noqa: BLE001
        try:
            import importlib.metadata as md

            return md.version("markitdown")
        except Exception:  # noqa: BLE001
            return "unknown"


def dependencies() -> list[Item]:
    items = [Item("markitdown", "ok" if _has("markitdown") else "missing", markitdown_version())]

    required = [
        ("pdfminer.six", "pdfminer", "PDF 텍스트 추출"),
        ("pdfplumber", "pdfplumber", "PDF 표 추출"),
        ("python-docx", "docx", "DOCX"),
        ("openpyxl", "openpyxl", "XLSX"),
        ("xlrd", "xlrd", "XLS"),
        ("python-pptx", "pptx", "PPTX"),
        ("pandas", "pandas", "스프레드시트"),
        ("mammoth", "mammoth", "DOCX 고급 변환"),
        ("olefile", "olefile", "Outlook MSG / XLS"),
        ("defusedxml", "defusedxml", "XML/RSS 안전 파싱"),
        ("beautifulsoup4", "bs4", "HTML 변환"),
        ("markdownify", "markdownify", "HTML → Markdown"),
        ("lxml", "lxml", "XML 가속"),
    ]
    for label, module, why in required:
        ok = _has(module)
        items.append(Item(label, "ok" if ok else "missing", why if not ok else why))

    optional = [
        ("pydub", "pydub", "오디오 변환 보조"),
        ("SpeechRecognition", "speech_recognition", "오디오 음성인식"),
        ("youtube-transcript-api", "youtube_transcript_api", "YouTube(온라인)"),
        ("azure-ai-documentintelligence", "azure.ai.documentintelligence", "Doc Intelligence(온라인)"),
        ("azure-ai-contentunderstanding", "azure.ai.contentunderstanding", "Content Understanding(온라인)"),
        ("azure-identity", "azure.identity", "Azure 기본 자격증명"),
        ("openai", "openai", "이미지 LLM 캡션(온라인)"),
    ]
    for label, module, why in optional:
        ok = _has(module)
        items.append(Item(label, "ok" if ok else "optional", why))

    return items


def external_tools() -> list[Item]:
    tools = [
        ("exiftool", "이미지/오디오 메타데이터"),
        ("ffmpeg", "오디오 포맷 디코딩"),
        ("tesseract", "OCR (markitdown 미지원)"),
        ("soffice", "구형 오피스 문서 변환"),
        ("pandoc", "문서 형식 상호 변환"),
    ]
    items = []
    for name, why in tools:
        path = shutil.which(name)
        if path:
            items.append(Item(name, "ok", path))
        else:
            items.append(Item(name, "missing", why))
    return items


def plugins() -> list[tuple[str, str]]:
    """설치된 markitdown 3rd-party 플러그인 (entry point)."""
    try:
        from importlib.metadata import entry_points

        return [(ep.name, ep.value) for ep in entry_points(group="markitdown.plugin")]
    except Exception:  # noqa: BLE001
        return []


def converters() -> list[str]:
    """MarkItDown 이 실제로 등록한 컨버터 이름."""
    try:
        from markitdown import MarkItDown

        md = MarkItDown(enable_plugins=False)
        return [type(reg.converter).__name__ for reg in md._converters]
    except Exception:  # noqa: BLE001
        return []


def summary_lines() -> list[str]:
    lines = ["[환경]", python_info(), f"markitdown {markitdown_version()}", ""]
    lines.append("[의존성]")
    for item in dependencies():
        mark = {"ok": "✓", "missing": "✗", "optional": "-"}[item.status]
        lines.append(f" {mark} {item.name}: {item.detail}")
    lines.append("")
    lines.append("[외부 도구]")
    for item in external_tools():
        mark = "✓" if item.status == "ok" else "✗"
        lines.append(f" {mark} {item.name}: {item.detail}")
    lines.append("")
    lines.append("[플러그인]")
    found = plugins()
    if found:
        for name, value in found:
            lines.append(f" ✓ {name} ({value})")
    else:
        lines.append(" (없음)")
    lines.append("")
    lines.append("[등록된 컨버터]")
    lines.append(" " + ", ".join(converters()))
    return lines
