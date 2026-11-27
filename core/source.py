"""从 ChatGPT 导出产物（zip / 已解压目录 / 单个 json）读取会话数据。"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

CONVERSATION_FILE_RE = "conversations*.json"


class SourceError(Exception):
    """输入无法识别或不可读。"""


def _parse_file(raw: bytes, label: str, warnings: list[str]) -> list[dict]:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as ex:
        warnings.append(f"{label}：不是有效的 UTF-8 JSON（{ex}）")
        return []
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        warnings.append(f"{label}：顶层不是会话数组，已跳过")
        return []
    convs = [c for c in data if isinstance(c, dict)]
    if len(convs) != len(data):
        warnings.append(f"{label}：有 {len(data) - len(convs)} 条不是对象，已跳过")
    return convs


def _matches(name: str) -> bool:
    base = name.rsplit("/", 1)[-1].lower()
    return base.startswith("conversations") and base.endswith(".json")


def load(source: str | Path, warnings: list[str] | None = None) -> list[dict]:
    """读取所有 conversations*.json，返回会话对象列表。"""
    warnings = warnings if warnings is not None else []
    path = Path(source)

    if not path.exists():
        raise SourceError(f"路径不存在：{path}")

    if path.is_file() and zipfile.is_zipfile(path):
        convs: list[dict] = []
        with zipfile.ZipFile(path) as zf:
            names = sorted(n for n in zf.namelist() if _matches(n))
            if not names:
                raise SourceError("zip 里没有找到 conversations*.json，确认选的是 ChatGPT 数据导出包")
            for name in names:
                convs.extend(_parse_file(zf.read(name), name, warnings))
        return convs

    if path.is_file():
        if not _matches(path.name):
            raise SourceError(f"不认识的文件：{path.name}（需要 conversations*.json 或导出 zip）")
        return _parse_file(path.read_bytes(), path.name, warnings)

    files = sorted(path.rglob(CONVERSATION_FILE_RE))
    if not files:
        raise SourceError(f"目录里没有找到 {CONVERSATION_FILE_RE}：{path}")
    convs = []
    for f in files:
        convs.extend(_parse_file(f.read_bytes(), str(f.relative_to(path)), warnings))
    return convs


def default_output_dir(source: str | Path) -> Path:
    """输出目录默认值：zip 同级；目录输入则在其下建 markdown_output。"""
    path = Path(source)
    if path.is_file():
        return path.parent / "markdown_output"
    return path / "markdown_output"
