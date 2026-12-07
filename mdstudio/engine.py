"""변환 작업 실행 계층 — 워커 프로세스 spawn, 타임아웃, 취소, 출력 경로 계산."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import formats

FROZEN = getattr(sys, "frozen", False)


def worker_command(job_path: str, result_path: str) -> list[str]:
    """워커를 실행할 명령줄을 만든다."""
    if FROZEN:
        return [sys.executable, "--worker", job_path, result_path]
    env_python = os.environ.get("MDSTUDIO_PYTHON") or sys.executable
    worker_script = Path(__file__).resolve().parent / "worker.py"
    return [env_python, str(worker_script), job_path, result_path]


def worker_env() -> dict:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    # 콘솔 창이 깜빡이지 않도록 (Windows 전용)
    env.setdefault("PYTHONUNBUFFERED", "1")
    return env


@dataclass
class ConvertOptions:
    """CLI 옵션과 1:1 대응하는 변환 옵션 묶음."""

    extension: str = ""
    mime: str = ""
    charset: str = ""
    keep_data_uris: bool = False
    use_plugins: bool = False
    exiftool_path: str = ""
    style_map: str = ""
    audio_language: str = "ko-KR"
    docintel_endpoint: str = ""
    docintel_key: str = ""
    docintel_types: list[str] = field(default_factory=list)
    cu_endpoint: str = ""
    cu_key: str = ""
    cu_analyzer: str = ""
    cu_types: list[str] = field(default_factory=list)
    llm_model: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_prompt: str = ""

    @property
    def online_enabled(self) -> bool:
        return bool(self.docintel_endpoint or self.cu_endpoint or self.llm_model)

    def to_payload(self) -> dict:
        data: dict = {
            "keep_data_uris": self.keep_data_uris,
            "use_plugins": self.use_plugins,
            "extension": self.extension.strip(),
            "mime": self.mime.strip(),
            "charset": self.charset.strip(),
        }
        if self.exiftool_path.strip():
            data["exiftool_path"] = self.exiftool_path.strip()
        if self.style_map.strip():
            data["style_map"] = self.style_map.strip()
        if self.docintel_endpoint.strip():
            data["docintel"] = {
                "endpoint": self.docintel_endpoint.strip(),
                "key": self.docintel_key.strip(),
                "file_types": list(self.docintel_types),
            }
        if self.cu_endpoint.strip():
            data["cu"] = {
                "endpoint": self.cu_endpoint.strip(),
                "key": self.cu_key.strip(),
                "analyzer": self.cu_analyzer.strip(),
                "file_types": list(self.cu_types),
            }
        if self.llm_model.strip() and self.llm_api_key.strip():
            data["llm"] = {
                "model": self.llm_model.strip(),
                "api_key": self.llm_api_key.strip(),
                "base_url": self.llm_base_url.strip(),
                "prompt": self.llm_prompt,
            }
        return data

    def cli_preview(self, source: str | None, output: str | None = None) -> str:
        """사람이 읽을 수 있는 markitdown CLI 명령 문자열."""
        parts = ["markitdown", source or "-"]
        if output:
            parts += ["-o", output]
        if self.extension.strip():
            parts += ["-x", self.extension.strip()]
        if self.mime.strip():
            parts += ["-m", self.mime.strip()]
        if self.charset.strip():
            parts += ["-c", self.charset.strip()]
        if self.docintel_endpoint.strip():
            parts += ["-d", "-e", self.docintel_endpoint.strip()]
        elif self.cu_endpoint.strip():
            parts += ["--use-cu", "--cu-endpoint", self.cu_endpoint.strip()]
            if self.cu_analyzer.strip():
                parts += ["--cu-analyzer", self.cu_analyzer.strip()]
            if self.cu_types:
                parts += ["--cu-file-types", ",".join(self.cu_types)]
        if self.use_plugins:
            parts.append("-p")
        if self.keep_data_uris:
            parts.append("--keep-data-uris")
        return " ".join(_q(p) for p in parts)


def _q(token: str) -> str:
    if not token:
        return '""'
    if any(ch in token for ch in ' \t"'):
        return '"' + token.replace('"', '\\"') + '"'
    return token


# --------------------------------------------------------------------------
# 출력 경로
# --------------------------------------------------------------------------

def default_output_name(source: str) -> str:
    base = os.path.splitext(os.path.basename(source))[0]
    return base + ".md"


def resolve_output(
    source: str,
    output_mode: str,
    output_dir: str,
    root_dir: str | None,
    conflict: str,
) -> str:
    """출력 경로를 계산한다.

    output_mode: "same" (원본 옆) | "folder" (지정 폴더, 하위 구조 유지)
    conflict:    "skip" | "overwrite" | "rename"
    """
    name = default_output_name(source)
    if output_mode == "folder" and output_dir:
        if root_dir:
            try:
                rel = os.path.relpath(os.path.dirname(os.path.abspath(source)), os.path.abspath(root_dir))
            except ValueError:
                rel = "."
            if rel.startswith(".."):
                rel = "."
        else:
            rel = "."
        target_dir = os.path.join(output_dir, rel) if rel not in (".", "") else output_dir
    else:
        target_dir = os.path.dirname(os.path.abspath(source))

    target = os.path.join(target_dir, name)

    # 입력과 출력 경로가 같으면 원본을 덮어쓰게 되므로 항상 이름을 바꾼다.
    if os.path.abspath(target) == os.path.abspath(source):
        stem = os.path.splitext(name)[0]
        idx = 1
        while True:
            candidate = os.path.join(target_dir, f"{stem}-converted.md")
            if not os.path.exists(candidate):
                return candidate
            idx += 1
            stem = os.path.splitext(name)[0] + f"-{idx}"

    if conflict == "skip":
        return target
    if conflict == "overwrite":
        return target
    # rename: 비어 있는 번호를 찾는다
    if not os.path.exists(target):
        return target
    stem = os.path.splitext(name)[0]
    idx = 1
    while True:
        candidate = os.path.join(target_dir, f"{stem}-{idx}.md")
        if not os.path.exists(candidate):
            return candidate
        idx += 1


# --------------------------------------------------------------------------
# 단일 변환 실행
# --------------------------------------------------------------------------

@dataclass
class JobResult:
    ok: bool
    source: str
    output: str | None = None
    error: str = ""
    duration: float = 0.0
    markdown: str | None = None
    cancelled: bool = False
    timed_out: bool = False


class Cancelled(Exception):
    pass


def _no_window() -> dict:
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


def convert_one(
    source: str,
    output: str | None,
    options: ConvertOptions,
    timeout: float = 300.0,
    cancel_check=None,
    return_markdown: bool = False,
) -> JobResult:
    """파일 하나를 변환한다. 실패해도 예외를 던지지 않고 JobResult 로 반환."""
    started = time.monotonic()
    job = {
        "kind": "file",
        "input": os.path.abspath(source),
        "output": output,
        "return_markdown": return_markdown,
        "options": options.to_payload(),
    }
    return _run_job(job, source, output, timeout, cancel_check, started, return_markdown)


def convert_stream(
    data: bytes,
    options: ConvertOptions,
    timeout: float = 300.0,
    cancel_check=None,
) -> JobResult:
    """CLI 의 stdin 변환 (`cat x | markitdown`) 대응."""
    started = time.monotonic()
    job = {
        "kind": "stream",
        "input_b64": base64.b64encode(data).decode("ascii"),
        "return_markdown": True,
        "options": options.to_payload(),
    }
    return _run_job(job, "<stream>", None, timeout, cancel_check, started, True)


def _run_job(job, source, output, timeout, cancel_check, started, return_markdown) -> JobResult:
    tmpdir = tempfile.mkdtemp(prefix="mdstudio-")
    job_path = os.path.join(tmpdir, "job.json")
    result_path = os.path.join(tmpdir, "result.json")
    try:
        with open(job_path, "w", encoding="utf-8") as fh:
            json.dump(job, fh, ensure_ascii=False)

        proc = subprocess.Popen(
            worker_command(job_path, result_path),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=worker_env(),
            **_no_window(),
        )

        deadline = started + timeout if timeout and timeout > 0 else None
        while True:
            if proc.poll() is not None:
                break
            if cancel_check is not None and cancel_check():
                _kill(proc)
                return JobResult(False, source, None, "사용자가 취소했습니다.", time.monotonic() - started, cancelled=True)
            if deadline is not None and time.monotonic() > deadline:
                _kill(proc)
                shown = f"{timeout:g}" if timeout >= 1 else f"{timeout:.1f}"
                return JobResult(
                    False,
                    source,
                    None,
                    f"시간 초과({shown}초). 파일이 너무 크거나 손상되었을 수 있습니다.",
                    time.monotonic() - started,
                    timed_out=True,
                )
            time.sleep(0.05)

        stderr = b""
        try:
            _, stderr = proc.communicate(timeout=5)
        except Exception:  # noqa: BLE001
            pass

        payload = None
        try:
            with open(result_path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, ValueError):
            payload = None

        duration = time.monotonic() - started

        if payload is None:
            msg = "변환 프로세스가 결과를 남기지 않고 종료되었습니다."
            tail = (stderr or b"").decode("utf-8", "replace").strip().splitlines()
            if tail:
                msg += "\n" + "\n".join(tail[-4:])
            return JobResult(False, source, None, msg, duration)

        if not payload.get("ok"):
            return JobResult(False, source, None, payload.get("error") or "알 수 없는 오류", duration)

        return JobResult(
            True,
            source,
            payload.get("output") or output,
            "",
            duration,
            markdown=payload.get("markdown") if return_markdown else None,
        )
    finally:
        for path in (job_path, result_path):
            try:
                os.remove(path)
            except OSError:
                pass
        try:
            os.rmdir(tmpdir)
        except OSError:
            pass


def _kill(proc: subprocess.Popen) -> None:
    try:
        proc.kill()
    except Exception:  # noqa: BLE001
        pass
    try:
        proc.wait(timeout=5)
    except Exception:  # noqa: BLE001
        pass


# --------------------------------------------------------------------------
# 배치
# --------------------------------------------------------------------------

def collect_files(
    folder: str,
    extensions: list[str],
    recursive: bool,
) -> list[str]:
    """폴더에서 변환 대상 파일을 수집한다."""
    exts = {formats.normalize_ext(e) for e in extensions if e and e != "*"}
    want_all = not exts
    found: list[str] = []
    if recursive:
        for root, dirs, files in os.walk(folder):
            dirs.sort()
            for name in sorted(files):
                if want_all or formats.normalize_ext(os.path.splitext(name)[1]) in exts:
                    found.append(os.path.join(root, name))
    else:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            return []
        for name in names:
            full = os.path.join(folder, name)
            if not os.path.isfile(full):
                continue
            if want_all or formats.normalize_ext(os.path.splitext(name)[1]) in exts:
                found.append(full)
    return found


def plan_batch(files: list[str], output_mode: str, output_dir: str, root_dir: str | None, conflict: str):
    """(source, target, action) 목록. action 은 'convert' | 'skip'.

    이미 Markdown 인 파일은 자기 자신을 덮어쓰게 되므로 건너뛴다.
    """
    plan = []
    for src in files:
        # Markdown → Markdown 은 의미가 없고 원본을 덮어쓸 위험만 있다.
        if formats.is_markdown(src):
            plan.append((src, src, "skip"))
            continue
        target = resolve_output(src, output_mode, output_dir, root_dir, conflict)
        if conflict == "skip" and os.path.exists(target):
            plan.append((src, target, "skip"))
        else:
            plan.append((src, target, "convert"))
    return plan
