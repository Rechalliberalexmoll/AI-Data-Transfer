"""读取官方导出：ChatGPT（conversations*.json）与 DeepSeek（<uuid>.json）。

输入可以是 zip、已解压目录，或单个 json 文件；格式按内容自动识别。
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

from . import chatgpt, deepseek
from .model import Conversation

IGNORED_NAMES = {"user.json", "message_feedback.json", "shared_conversations.json"}


class SourceError(Exception):
    """输入无法识别或不可读。"""


def _candidates(names: list[str]) -> list[str]:
    """挑出可能是会话数据的 json：跳过附件目录、聊天记录 html、导出附属文件。"""
    picked = []
    for name in names:
        if name.endswith("/"):
            continue
        parts = name.replace("\\", "/").split("/")
        if any(part.endswith("_files") for part in parts[:-1]):
            continue
        base = parts[-1]
        if not base.lower().endswith(".json") or base.lower() in IGNORED_NAMES:
            continue
        picked.append(name)
    return picked


def _load_blobs(blobs, warnings: list[str], origin: Path) -> list[Conversation]:
    conversations: list[Conversation] = []
    sources: dict[str, int] = {}
    for label, raw in blobs:
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as ex:
            warnings.append(f"{label}：不是有效的 UTF-8 JSON，已跳过（{ex}）")
            continue
        if chatgpt.looks_like(data):
            parsed = chatgpt.parse_document(data, label, warnings)
        elif deepseek.looks_like(data):
            parsed = deepseek.parse_document(data, label, warnings)
        else:
            continue
        for conversation in parsed:
            sources[conversation.source] = sources.get(conversation.source, 0) + 1
        conversations.extend(parsed)

    if not conversations:
        raise SourceError(
            f"在 {origin.name} 里没找到可识别的会话数据。\n"
            "支持：ChatGPT 导出的 conversations*.json（zip 或目录）、"
            "DeepSeek 导出的 <会话id>.json（目录）。"
        )
    return conversations


def load(source: str | Path, warnings: list[str] | None = None) -> list[Conversation]:
    warnings = warnings if warnings is not None else []
    path = Path(source)

    if not path.exists():
        raise SourceError(f"路径不存在：{path}")

    if path.is_file() and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as zf:
            names = _candidates(zf.namelist())
            if not names:
                raise SourceError(f"{path.name} 里没有找到 conversations*.json 或会话 json")
            blobs = [(name, zf.read(name)) for name in names]
        return _load_blobs(blobs, warnings, path)

    if path.is_file():
        return _load_blobs([(path.name, path.read_bytes())], warnings, path)

    if path.is_dir():
        files = [
            f for f in sorted(path.rglob("*.json"))
            if not any(part.endswith("_files") for part in f.relative_to(path).parts[:-1])
        ]
        if not files:
            raise SourceError(f"目录里没有 json 文件：{path}")
        blobs = [(str(f.relative_to(path)), f.read_bytes()) for f in files]
        return _load_blobs(blobs, warnings, path)

    raise SourceError(f"不支持的文件类型：{path}")


def default_output_dir(source: str | Path) -> Path:
    """输出目录默认值：zip 同级；目录输入则在其下建 markdown_output。"""
    path = Path(source)
    if path.is_file():
        return path.parent / "markdown_output"
    return path / "markdown_output"
