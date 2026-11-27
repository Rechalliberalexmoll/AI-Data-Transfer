"""core 层回归测试：python tests/test_core.py

覆盖 ChatGPT / DeepSeek 两种导出的读取、渲染、重名分配、旧文件接管、三种策略。
四种场景都走真实 JSON 形状（先写文件再读），不直接构造内部对象。
"""
from __future__ import annotations

import json
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import chatgpt, converter, planner, source  # noqa: E402

BASE_TS = 1764000000


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


# ---------------------------------------------------------------- ChatGPT

def chatgpt_conv(cid: str, title, turns: list[tuple[str, str]], created: float = BASE_TS) -> dict:
    mapping = {"root": {"id": "root", "message": None, "parent": None}}
    parent = "root"
    for index, (role, text) in enumerate(turns):
        node_id = f"n{index}"
        mapping[node_id] = {
            "id": node_id,
            "parent": parent,
            "message": {
                "author": {"role": role},
                "content": {"parts": [text]},
                "create_time": created + index * 10,
            },
        }
        parent = node_id
    return {
        "id": cid,
        "title": title,
        "create_time": created,
        "update_time": created + len(turns) * 10,
        "mapping": mapping,
    }


def build_chatgpt_export(path: Path) -> None:
    conversations = [
        chatgpt_conv("c1", "新聊天", [("user", "第一个"), ("assistant", "好的")]),
        chatgpt_conv("c2", "新聊天", [("user", "第二个"), ("assistant", "收到")], created=BASE_TS + 100),
        chatgpt_conv("c3", 'A/B:c "测试"', [("user", "带非法字符的标题"), ("assistant", "ok")]),
        chatgpt_conv("c4", "编辑过的对话", [("user", "原问题"), ("assistant", "回答"), ("user", "改问法")]),
        chatgpt_conv("c5", "空会话", []),
        chatgpt_conv("c6", "已更新的对话", [("user", "第一轮"), ("assistant", "回一"), ("user", "第二轮"), ("assistant", "回二")]),
    ]
    payload = json.dumps(conversations, ensure_ascii=False).encode("utf-8")
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("conversations-000.json", payload)
        zf.writestr("user.json", "{}")
        zf.writestr("chat.html", "<html></html>")


def legacy_file(out_dir: Path, title: str, turns: list[tuple[str, str]], created: float = BASE_TS) -> None:
    """按旧版格式（无指纹）写一份，模拟升级前导出的文件。"""
    conversation = chatgpt.parse_document([chatgpt_conv("old", title, turns, created)], "legacy", [])[0]
    body = converter.strip_fingerprint(converter.render(conversation))
    (out_dir / f"{converter.safe_filename(title)}.md").write_text(body.lstrip("\n"), encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- DeepSeek

def deepseek_conv(
    cid: str,
    title,
    turns: list[tuple[str, str]],
    *,
    created: float = BASE_TS,
    thinking: str = "",
    refs: int = 0,
    files: tuple[str, ...] = (),
    extra_branch: int = 0,
) -> dict:
    messages = []
    parent = None
    for index, (role, text) in enumerate(turns):
        msg_id = index + 1
        fragments = []
        if role == "user":
            fragments.append({"type": "REQUEST", "content": text})
        else:
            if thinking and index == 1:
                fragments.append({"type": "THINK", "content": thinking, "elapsed_secs": "5.7"})
            fragments.append({"type": "RESPONSE", "content": text})
            fragments.append({"type": "CONTENT_RISK", "content": "This response is AI-generated.", "style": "WARNING"})
            for n in range(refs):
                fragments.append(
                    {
                        "type": "TOOL_SEARCH",
                        "queries": [f"检索词{n}"],
                        "results": [
                            {
                                "url": f"https://example.com/{n}",
                                "title": f"来源标题 {n}",
                                "site_name": "示例站",
                            }
                        ],
                    }
                )
            if files and index == 1:
                fragments.append(
                    {"type": "FILE", "files": [{"id": f"f{n}", "file_name": name} for n, name in enumerate(files)]}
                )
        messages.append(
            {
                "id": msg_id,
                "parent_id": parent,
                "role": "USER" if role == "user" else "ASSISTANT",
                "status": "FINISHED",
                "thinking_enabled": bool(thinking),
                "search_enabled": False,
                "accumulated_token_usage": 10,
                "inserted_at": iso(created + index * 10),
                "fragments": fragments,
            }
        )
        parent = msg_id

    for n in range(extra_branch):
        msg_id = len(messages) + 1
        messages.append(
            {
                "id": msg_id,
                "parent_id": 1,
                "role": "ASSISTANT",
                "status": "FINISHED",
                "thinking_enabled": False,
                "search_enabled": False,
                "accumulated_token_usage": 10,
                "inserted_at": iso(created + 500 + n),
                "fragments": [{"type": "RESPONSE", "content": f"被放弃的改写 {n}"}],
            }
        )

    return {
        "id": cid,
        "title": title,
        "pinned": False,
        "current_message_id": max(m["id"] for m in messages) - extra_branch,
        "inserted_at": iso(created),
        "updated_at": iso(created + 999),
        "messages": messages,
    }


def write_deepseek_dir(root: Path, conversations: list[dict]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for conversation in conversations:
        (root / f"{conversation['id']}.json").write_text(
            json.dumps(conversation, ensure_ascii=False), encoding="utf-8"
        )
    return root


# ---------------------------------------------------------------- 用例

def test_chatgpt_zip_and_dir() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        archive = tmp_path / "export.zip"
        build_chatgpt_export(archive)
        warnings: list[str] = []
        conversations = source.load(archive, warnings)
        assert len(conversations) == 6, len(conversations)
        assert all(c.source == "chatgpt" for c in conversations)
        assert not warnings, warnings

        unpacked = tmp_path / "unpacked"
        unpacked.mkdir()
        with zipfile.ZipFile(archive) as zf:
            zf.extract("conversations-000.json", unpacked)
        assert len(source.load(unpacked)) == 6

        assert source.default_output_dir(archive) == tmp_path / "markdown_output"
        assert source.default_output_dir(unpacked) == unpacked / "markdown_output"


def test_chatgpt_render_format() -> None:
    conversation = chatgpt.parse_document(
        [chatgpt_conv("c1", "标题", [("user", "问"), ("assistant", "答")])], "t", []
    )[0]
    text = converter.render(conversation)
    assert text.startswith(converter.FINGERPRINT_MARK), text[:80]
    assert '"source": "chatgpt"' in text.splitlines()[0]
    assert "# 标题" in text
    assert "### User" in text and "### Assistant" in text
    assert text.rstrip().endswith("---")


def test_deepseek_load_dir() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "deepseek_data"
        write_deepseek_dir(
            root,
            [
                deepseek_conv("d1", "会话一", [("user", "问一"), ("assistant", "答一")]),
                deepseek_conv("d2", None, [("user", "问二"), ("assistant", "答二")]),
                deepseek_conv("d3", "会话三", [("user", "问三"), ("assistant", "答三")], thinking="先想一想"),
            ],
        )
        # 附件目录里的 json 与 ChatGPT 的附属文件都不该被当成会话
        (root / "d1_files").mkdir()
        (root / "d1_files" / "attachment.json").write_text("{}", encoding="utf-8")
        (root / "user.json").write_text("{}", encoding="utf-8")

        warnings: list[str] = []
        conversations = source.load(root, warnings)
        assert len(conversations) == 3, [c.title for c in conversations]
        assert all(c.source == "deepseek" for c in conversations)
        assert {c.title for c in conversations} == {"会话一", "Untitled", "会话三"}


def test_deepseek_active_branch_only() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "ds"
        write_deepseek_dir(
            root,
            [deepseek_conv("d1", "有分支", [("user", "问"), ("assistant", "答")], extra_branch=2)],
        )
        warnings: list[str] = []
        conversations = source.load(root, warnings)
        assert len(conversations[0].messages) == 2, [m.text for m in conversations[0].messages]
        assert any("2 条已放弃的分支消息" in w for w in warnings), warnings
        assert all("被放弃的改写" not in m.text for m in conversations[0].messages)


def test_deepseek_fragments_render() -> None:
    conversation = deepseek_conv(
        "d1",
        "带思考与检索",
        [("user", "问"), ("assistant", "答")],
        thinking="这是思考过程",
        refs=2,
        files=("说明.md",),
    )
    parsed = __import__("core.deepseek", fromlist=["deepseek"]).parse_document(conversation, "t", [])[0]
    text = converter.render(parsed)
    assert "<summary>思考过程（5.7 秒）</summary>" in text
    assert "这是思考过程" in text
    assert "<summary>参考资料（2） · 检索 2 次</summary>" in text
    assert "https://example.com/0" in text and "示例站" in text
    assert "- 说明.md" in text
    assert "检索词：检索词0 / 检索词1" in text
    assert "AI-generated" not in text, "平台水印不该进 Markdown"


def test_render_and_skip() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        archive = tmp_path / "export.zip"
        build_chatgpt_export(archive)
        conversations = source.load(archive)
        result = planner.plan(conversations, tmp_path / "out")
        assert len(result.items) == 5, [i.title for i in result.items]
        assert any("空会话" in w for w in result.warnings), result.warnings
        assert all(i.status == planner.STATUS_NEW for i in result.items)
        names = [i.filename for i in result.items]
        assert len(names) == len(set(names)), names
        assert "新聊天.md" in names and "新聊天_1.md" in names, names
        assert "A_B_c _测试_.md" in names, names
        edited = next(i for i in result.items if i.title == "编辑过的对话")
        assert edited.messages == 3


def test_legacy_takeover_and_changed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        out = tmp_path / "out"
        out.mkdir()
        legacy_file(out, "新聊天", [("user", "第一个"), ("assistant", "好的")])
        legacy_file(out, "已更新的对话", [("user", "第一轮"), ("assistant", "回一")])

        archive = tmp_path / "export.zip"
        build_chatgpt_export(archive)
        result = planner.plan(source.load(archive), out)
        first = next(i for i in result.items if i.conv_id == "c1")
        assert first.filename == "新聊天.md", first.filename
        assert first.status == planner.STATUS_UNCHANGED, first.status
        stale = next(i for i in result.items if i.conv_id == "c6")
        assert stale.filename == "已更新的对话.md", stale.filename
        assert stale.status == planner.STATUS_UPDATED, stale.status
        second = next(i for i in result.items if i.conv_id == "c2")
        assert second.filename == "新聊天_1.md", second.filename


def test_deepseek_matches_its_own_previous_export() -> None:
    """DeepSeek 会话第二次导出应命中指纹，而不是新开一份。"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        root = write_deepseek_dir(
            tmp_path / "ds", [deepseek_conv("d1", "复用测试", [("user", "问"), ("assistant", "答")])]
        )
        out = tmp_path / "out"
        first = planner.plan(source.load(root), out)
        planner.write_items(first.items, planner.STRATEGY_OVERWRITE)
        second = planner.plan(source.load(root), out)
        assert [i.status for i in second.items] == [planner.STATUS_UNCHANGED]
        assert [i.filename for i in second.items] == [i.filename for i in first.items]


def test_idempotent_rerun() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        archive = tmp_path / "export.zip"
        build_chatgpt_export(archive)
        out = tmp_path / "out"
        conversations = source.load(archive)

        first_plan = planner.plan(conversations, out)
        planner.write_items(first_plan.items, planner.STRATEGY_OVERWRITE)
        assert len(list(out.glob("*.md"))) == 5

        second_plan = planner.plan(conversations, out)
        assert {i.status for i in second_plan.items} == {planner.STATUS_UNCHANGED}, [
            (i.title, i.status) for i in second_plan.items
        ]
        assert [i.filename for i in second_plan.items] == [i.filename for i in first_plan.items]


def _mixed_scenario(tmp_path: Path) -> planner.Plan:
    out = tmp_path / "out"
    out.mkdir()
    legacy_file(out, "新聊天", [("user", "第一个"), ("assistant", "好的")])
    legacy_file(out, "已更新的对话", [("user", "第一轮"), ("assistant", "回一")])
    archive = tmp_path / "export.zip"
    build_chatgpt_export(archive)
    return planner.plan(source.load(archive), out)


def test_strategies() -> None:
    expected = {
        planner.STRATEGY_NEW_ONLY: {"written": 3, "skipped": 2},
        planner.STRATEGY_CHANGED: {"written": 4, "skipped": 1},
        planner.STRATEGY_OVERWRITE: {"written": 5, "skipped": 0},
    }
    for strategy, want in expected.items():
        with tempfile.TemporaryDirectory() as tmp:
            result = _mixed_scenario(Path(tmp))
            stats = planner.write_items(result.items, strategy)
            counts = {k: v for k, v in stats.items() if k != "bytes"}
            assert counts == want, (strategy, counts)
            assert stats["bytes"] > 0 or want["written"] == 0


def test_overwrite_adds_fingerprint_to_legacy_file() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        result = _mixed_scenario(tmp_path)
        untouched = tmp_path / "out" / "新聊天.md"
        assert not untouched.read_text(encoding="utf-8").startswith(converter.FINGERPRINT_MARK)

        planner.write_items(result.items, planner.STRATEGY_CHANGED)
        assert not untouched.read_text(encoding="utf-8").startswith(converter.FINGERPRINT_MARK)

        planner.write_items(result.items, planner.STRATEGY_OVERWRITE)
        assert untouched.read_text(encoding="utf-8").startswith(converter.FINGERPRINT_MARK)


def test_deselected_items_are_untouched() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        archive = tmp_path / "export.zip"
        build_chatgpt_export(archive)
        out = tmp_path / "out"
        result = planner.plan(source.load(archive), out)
        for item in result.items:
            item.selected = item.title == "编辑过的对话"
        stats = planner.write_items(result.items, planner.STRATEGY_OVERWRITE)
        assert (stats["written"], stats["skipped"]) == (1, 4), stats
        assert stats["bytes"] > 0
        assert [p.name for p in out.glob("*.md")] == ["编辑过的对话.md"]


def test_unknown_input_raises() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        empty = Path(tmp) / "empty"
        empty.mkdir()
        (empty / "user.json").write_text("{}", encoding="utf-8")
        try:
            source.load(empty)
        except source.SourceError as ex:
            assert "没找到可识别的会话数据" in str(ex), str(ex)
        else:
            raise AssertionError("空目录应该报错")


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for test in tests:
        try:
            test()
        except AssertionError as ex:
            failed += 1
            print(f"[FAIL] {test.__name__}: {ex}")
        except Exception as ex:  # noqa: BLE001
            failed += 1
            print(f"[ERR ] {test.__name__}: {type(ex).__name__}: {ex}")
        else:
            print(f"[ OK ] {test.__name__}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
