"""预扫描：决定每个会话写到哪个文件、和磁盘上已有导出比是新增/未变/已更新。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import converter
from .model import Conversation

STATUS_NEW = "new"
STATUS_UNCHANGED = "unchanged"
STATUS_UPDATED = "updated"

STRATEGY_CHANGED = "changed"
STRATEGY_OVERWRITE = "overwrite"
STRATEGY_NEW_ONLY = "new"

STRATEGY_LABELS = {
    STRATEGY_CHANGED: "只更新有变化的",
    STRATEGY_OVERWRITE: "全部覆盖",
    STRATEGY_NEW_ONLY: "只写新增的",
}


@dataclass
class PlanItem:
    title: str
    conv_id: str
    messages: int
    filename: str
    status: str
    text: str
    target: Path
    selected: bool = True
    note: str = ""


@dataclass
class Plan:
    items: list[PlanItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    out_dir: Path | None = None

    @property
    def counts(self) -> dict[str, int]:
        out = {STATUS_NEW: 0, STATUS_UPDATED: 0, STATUS_UNCHANGED: 0}
        for item in self.items:
            out[item.status] += 1
        return out


def _norm(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").split("\n")).strip()


def _read_fingerprint(path: Path) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            first = f.readline().strip()
    except OSError:
        return ""
    if not first.startswith(converter.FINGERPRINT_MARK) or not first.endswith("-->"):
        return ""
    try:
        payload = first[len(converter.FINGERPRINT_MARK):].rstrip("-").strip()
        return json.loads(payload).get("id") or ""
    except (json.JSONDecodeError, AttributeError):
        return ""


def plan(conversations: list[Conversation], out_dir: str | Path, warnings: list[str] | None = None) -> Plan:
    result = Plan(warnings=warnings if warnings is not None else [])
    out_dir = Path(out_dir)
    result.out_dir = out_dir
    existing_files = sorted(out_dir.glob("*.md")) if out_dir.exists() else []

    bodies: dict[Path, str] = {}
    fp_ids: dict[Path, str] = {}
    for path in existing_files:
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        bodies[path] = _norm(converter.strip_fingerprint(raw))
        conv_id = _read_fingerprint(path)
        if conv_id:
            fp_ids[path] = conv_id

    by_id = {conv_id: path for path, conv_id in fp_ids.items()}
    by_body: dict[str, Path] = {}
    for path, body in bodies.items():
        by_body.setdefault(body, path)

    taken = set(existing_files)
    claimed: set[Path] = set()
    ordered = sorted(
        conversations,
        key=lambda c: (c.title or "", c.created, c.id),
    )

    for conv in ordered:
        title = conv.title or "Untitled"
        conv_id = conv.id
        if not conv.messages:
            result.warnings.append(f"「{title}」没有可导出的消息，已跳过")
            continue
        text = converter.render(conv)
        body = _norm(converter.strip_fingerprint(text))

        target = None
        note = ""
        if conv_id and conv_id in by_id and by_id[conv_id] not in claimed:
            target = by_id[conv_id]
        elif body in by_body and by_body[body] not in claimed:
            target = by_body[body]
            note = "内容与已有文件一致"
        if target is None:
            base = converter.safe_filename(title)
            candidate = out_dir / f"{base}.md"
            if candidate in bodies and candidate not in claimed and candidate not in fp_ids:
                target = candidate
                note = "接管无指纹的旧导出"
            else:
                index = 0
                candidate = out_dir / f"{base}.md"
                while candidate in taken or candidate in claimed:
                    index += 1
                    candidate = out_dir / f"{base}_{index}.md"
                target = candidate

        if target in claimed:
            index = 0
            base = target.stem
            candidate = out_dir / f"{base}.md"
            while candidate in taken or candidate in claimed:
                index += 1
                candidate = out_dir / f"{base}_{index}.md"
            target = candidate

        claimed.add(target)
        taken.add(target)

        if target in bodies:
            status = STATUS_UNCHANGED if bodies[target] == body else STATUS_UPDATED
        else:
            status = STATUS_NEW

        result.items.append(
            PlanItem(
                title=title,
                conv_id=conv_id,
                messages=len(conv.messages),
                filename=target.name,
                status=status,
                text=text,
                target=target,
                note=note,
            )
        )

    result.items.sort(key=lambda i: (i.status != STATUS_UPDATED, i.status != STATUS_NEW, i.title.lower()))
    return result


def write_items(items: list[PlanItem], strategy: str, on_progress=None) -> dict[str, int]:
    """按策略写入，返回 写入/跳过 数量。"""
    written = skipped = total_bytes = 0
    total = len(items)
    for index, item in enumerate(items, start=1):
        if not item.selected:
            skipped += 1
            if on_progress:
                on_progress(index, total)
            continue
        if strategy == STRATEGY_NEW_ONLY and item.status != STATUS_NEW:
            skipped += 1
            if on_progress:
                on_progress(index, total)
            continue
        if strategy == STRATEGY_CHANGED and item.status == STATUS_UNCHANGED:
            skipped += 1
            if on_progress:
                on_progress(index, total)
            continue
        item.target.parent.mkdir(parents=True, exist_ok=True)
        payload = item.text.encode("utf-8")
        item.target.write_bytes(payload)
        total_bytes += len(payload)
        written += 1
        if on_progress:
            on_progress(index, total)
    return {"written": written, "skipped": skipped, "bytes": total_bytes}
