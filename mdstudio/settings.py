"""설정 저장/불러오기.

API 키·엔드포인트처럼 민감한 값은 절대 저장하지 않는다.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

APP_DIR_NAME = "markitdown-gui"

# 저장을 허용하는 키만 이 목록에 넣는다. (민감정보 차단용 화이트리스트)
PERSISTED_KEYS = {
    "output_mode",
    "output_dir",
    "conflict_mode",
    "recursive",
    "extensions",
    "keep_data_uris",
    "use_plugins",
    "per_file_timeout",
    "last_input_dir",
    "last_output_dir",
    "recent_files",
    "window_geometry",
    "hint_extension",
    "hint_mime",
    "hint_charset",
    "exiftool_path",
    "audio_language",
    "stream_text",
    "stream_extension",
    "stream_mime",
    "stream_charset",
}

DEFAULTS: dict[str, Any] = {
    "output_mode": "same",          # same | folder
    "output_dir": "",
    "conflict_mode": "skip",        # skip | overwrite | rename
    "recursive": False,
    "extensions": ["*"],            # ["*"] = 전체
    "keep_data_uris": False,
    "use_plugins": False,
    "per_file_timeout": 300,
    "last_input_dir": "",
    "last_output_dir": "",
    "recent_files": [],
    "window_geometry": "1180x820",
    "hint_extension": "",
    "hint_mime": "",
    "hint_charset": "",
    "exiftool_path": "",
    "audio_language": "ko-KR",
    "stream_text": "",
    "stream_extension": "",
    "stream_mime": "",
    "stream_charset": "",
}


def app_dir() -> Path:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return Path(base) / APP_DIR_NAME


def settings_path() -> Path:
    return app_dir() / "settings.json"


def load() -> dict[str, Any]:
    data = dict(DEFAULTS)
    path = settings_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return data
    if not isinstance(raw, dict):
        return data
    for key, value in raw.items():
        if key in PERSISTED_KEYS:
            data[key] = value
    return data


def save(data: dict[str, Any]) -> None:
    safe = {k: v for k, v in data.items() if k in PERSISTED_KEYS}
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(safe, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


def log_path() -> Path:
    return app_dir() / "last-run.log"
