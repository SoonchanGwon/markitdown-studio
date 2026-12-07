"""변환 워커 — 파일 1개를 실제로 변환하는 별도 프로세스.

부모(GUI)가 이 프로세스를 띄우고, 타임아웃/취소 시 그대로 종료시킨다.
따라서 여기서는 GUI 관련 모듈을 절대 import 하지 않는다.

사용법:
    python -m mdstudio.worker <job.json> <result.json>
또는 (PyInstaller onedir 빌드에서):
    MarkItDownStudio.exe --worker <job.json> <result.json>
"""

from __future__ import annotations

import base64
import io
import json
import os
import sys
import traceback


def _build_markitdown(options: dict):
    from markitdown import MarkItDown

    kwargs: dict = {}

    exiftool = options.get("exiftool_path") or None
    if exiftool:
        kwargs["exiftool_path"] = exiftool

    style_map = options.get("style_map") or None
    if style_map:
        kwargs["style_map"] = style_map

    docintel = options.get("docintel") or {}
    if docintel.get("endpoint"):
        from azure.core.credentials import AzureKeyCredential

        kwargs["docintel_endpoint"] = docintel["endpoint"]
        key = (docintel.get("key") or "").strip()
        if key:
            kwargs["docintel_credential"] = AzureKeyCredential(key)
        types = docintel.get("file_types") or None
        if types:
            from markitdown.converters import DocumentIntelligenceFileType as T

            kwargs["docintel_file_types"] = [T(t) for t in types]

    cu = options.get("cu") or {}
    if cu.get("endpoint"):
        from azure.core.credentials import AzureKeyCredential

        kwargs["cu_endpoint"] = cu["endpoint"]
        key = (cu.get("key") or "").strip()
        if key:
            kwargs["cu_credential"] = AzureKeyCredential(key)
        if cu.get("analyzer"):
            kwargs["cu_analyzer_id"] = cu["analyzer"]
        types = cu.get("file_types") or None
        if types:
            from markitdown.converters import ContentUnderstandingFileType as C

            kwargs["cu_file_types"] = [C(t) for t in types]

    llm = options.get("llm") or {}
    if llm.get("model") and llm.get("api_key"):
        from openai import OpenAI

        client_kwargs = {"api_key": llm["api_key"]}
        if llm.get("base_url"):
            client_kwargs["base_url"] = llm["base_url"]
        kwargs["llm_client"] = OpenAI(**client_kwargs)
        kwargs["llm_model"] = llm["model"]
        if llm.get("prompt"):
            kwargs["llm_prompt"] = llm["prompt"]

    return MarkItDown(enable_plugins=bool(options.get("use_plugins")), **kwargs)


def _stream_info(options: dict):
    from markitdown import StreamInfo

    ext = (options.get("extension") or "").strip().lower() or None
    if ext and not ext.startswith("."):
        ext = "." + ext
    mime = (options.get("mime") or "").strip() or None
    charset = (options.get("charset") or "").strip() or None
    if ext is None and mime is None and charset is None:
        return None
    return StreamInfo(extension=ext, mimetype=mime, charset=charset)


def run(job: dict) -> dict:
    options = job.get("options") or {}
    md = _build_markitdown(options)
    stream_info = _stream_info(options)
    convert_kwargs = {"keep_data_uris": bool(options.get("keep_data_uris"))}

    kind = job.get("kind", "file")
    if kind == "stream":
        data = base64.b64decode(job.get("input_b64") or "")
        result = md.convert_stream(
            io.BytesIO(data), stream_info=stream_info, **convert_kwargs
        )
    else:
        result = md.convert(job["input"], stream_info=stream_info, **convert_kwargs)

    markdown = result.markdown or ""
    out: dict = {"ok": True, "length": len(markdown), "title": result.title}
    if job.get("return_markdown"):
        out["markdown"] = markdown
    target = job.get("output")
    if target:
        parent = os.path.dirname(target)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(markdown)
        out["output"] = target
    return out


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        sys.stderr.write("usage: worker <job.json> <result.json>\n")
        return 2
    job_path, result_path = argv[1], argv[2]
    try:
        with open(job_path, "r", encoding="utf-8") as fh:
            job = json.load(fh)
    except Exception as exc:  # noqa: BLE001
        _write(result_path, {"ok": False, "error": f"작업 파일을 읽을 수 없습니다: {exc}"})
        return 1

    try:
        payload = run(job)
    except Exception as exc:  # noqa: BLE001
        payload = {
            "ok": False,
            "error": _describe(exc),
            "error_type": type(exc).__name__,
            "detail": traceback.format_exc(limit=6),
        }

    _write(result_path, payload)
    return 0 if payload.get("ok") else 1


def _describe(exc: BaseException) -> str:
    name = type(exc).__name__
    text = str(exc).strip().splitlines()
    head = text[0] if text else ""
    if name == "UnsupportedFormatException":
        return "지원하지 않는 파일 형식입니다. (markitdown 이 처리할 변환기를 찾지 못했습니다)"
    if name == "FileConversionException":
        return head or "변환에 실패했습니다. (파일이 손상되었거나 암호가 걸려 있을 수 있습니다)"
    if name == "MissingDependencyException":
        return f"필요한 선택적 의존성이 없습니다: {head}"
    if name in ("FileNotFoundError", "PermissionError", "IsADirectoryError"):
        return f"{name}: {head}"
    return f"{name}: {head}" if head else name


def _write(path: str, payload: dict) -> None:
    try:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
    except OSError:
        pass


if __name__ == "__main__":
    sys.exit(main(sys.argv))
