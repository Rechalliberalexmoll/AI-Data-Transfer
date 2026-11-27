"""core 层回归测试：python tests/test_core.py

不依赖第三方库，覆盖 zip/目录读取、重名分配、旧文件接管、三种策略。
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import converter, planner, source  # noqa: E402


def conv(cid: str, title: str, turns: list[tuple[str, str]], created: float = 1764000000) -> dict:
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


def build_export(path: Path) -> None:
    conversations = [
        conv("c1", "新聊天", [("user", "第一个"), ("assistant", "好的")]),
        conv("c2", "新聊天", [("user", "第二个"), ("assistant", "收到")], created=1764000100),
        conv("c3", 'A/B:c "测试"', [("user", "带非法字符的标题"), ("assistant", "ok")]),
        # 编辑过的会话：同一节点下多出一条 user 消息（分支）
        conv("c4", "编辑过的对话", [("user", "原问题"), ("assistant", "回答"), ("user", "改问法")]),
        conv("c5", "空会话", []),
        conv("c6", "已更新的对话", [("user", "第一轮"), ("assistant", "回一"), ("user", "第二轮"), ("assistant", "回二")]),
    ]
    payload = json.dumps(conversations, ensure_ascii=False).encode("utf-8")
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("conversations-000.json", payload)
        zf.writestr("user.json", "{}")
        zf.writestr("chat.html", "<html></html>")


def legacy_file(out_dir: Path, title: str, turns: list[tuple[str, str]], created: float = 1764000000) -> None:
    """按旧版脚本格式（无指纹）写一份，模拟历史导出。"""
    conv_data = conv("old", title, turns, created)
    messages = converter.conversation_messages(conv_data)
    body = converter.strip_fingerprint(converter.render(conv_data, messages))
    (out_dir / f"{converter.safe_filename(title)}.md").write_text(
        body.lstrip("\n"), encoding="utf-8", newline="\n"
    )


def test_source_zip_and_dir() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        archive = tmp_path / "export.zip"
        build_export(archive)
        warnings: list[str] = []
        convs = source.load(archive, warnings)
        assert len(convs) == 6, convs
        assert not warnings, warnings

        unpacked = tmp_path / "unpacked"
        unpacked.mkdir()
        with zipfile.ZipFile(archive) as zf:
            zf.extract("conversations-000.json", unpacked)
        assert len(source.load(unpacked)) == 6

        assert source.default_output_dir(archive) == tmp_path / "markdown_output"
        assert source.default_output_dir(unpacked) == unpacked / "markdown_output"


def test_render_and_skip() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        archive = tmp_path / "export.zip"
        build_export(archive)
        convs = source.load(archive)
        result = planner.plan(convs, tmp_path / "out")
        assert len(result.items) == 5, [i.title for i in result.items]
        assert any("空会话" in w for w in result.warnings), result.warnings
        assert all(i.status == planner.STATUS_NEW for i in result.items)
        names = [i.filename for i in result.items]
        assert len(names) == len(set(names)), names
        assert "新聊天.md" in names and "新聊天_1.md" in names, names
        assert 'A_B_c _测试_.md' in names, names
        edited = next(i for i in result.items if i.title == "编辑过的对话")
        assert edited.messages == 3


def test_legacy_takeover_and_changed() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        out = tmp_path / "out"
        out.mkdir()
        # 旧导出：内容完全一致的「新聊天」（c1）与内容已过时的「已更新的对话」
        legacy_file(out, "新聊天", [("user", "第一个"), ("assistant", "好的")])
        legacy_file(out, "已更新的对话", [("user", "第一轮"), ("assistant", "回一")])

        archive = tmp_path / "export.zip"
        build_export(archive)
        result = planner.plan(source.load(archive), out)
        first = next(i for i in result.items if i.conv_id == "c1")
        assert first.filename == "新聊天.md", first.filename
        assert first.status == planner.STATUS_UNCHANGED, first.status
        stale = next(i for i in result.items if i.conv_id == "c6")
        assert stale.filename == "已更新的对话.md", stale.filename
        assert stale.status == planner.STATUS_UPDATED, stale.status
        # 同标题的 c2 不能抢 c1 已经占住的文件
        second = next(i for i in result.items if i.conv_id == "c2")
        assert second.filename == "新聊天_1.md", second.filename


def test_idempotent_rerun() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        archive = tmp_path / "export.zip"
        build_export(archive)
        out = tmp_path / "out"
        convs = source.load(archive)

        first_plan = planner.plan(convs, out)
        planner.write_items(first_plan.items, planner.STRATEGY_OVERWRITE)
        assert len(list(out.glob("*.md"))) == 5

        second_plan = planner.plan(convs, out)
        assert {i.status for i in second_plan.items} == {planner.STATUS_UNCHANGED}, [
            (i.title, i.status) for i in second_plan.items
        ]
        assert [i.filename for i in second_plan.items] == [i.filename for i in first_plan.items]


def _mixed_scenario(tmp_path: Path) -> planner.Plan:
    """已有一份内容相同的旧导出 + 一份内容过时的旧导出。"""
    out = tmp_path / "out"
    out.mkdir()
    legacy_file(out, "新聊天", [("user", "第一个"), ("assistant", "好的")])
    legacy_file(out, "已更新的对话", [("user", "第一轮"), ("assistant", "回一")])
    archive = tmp_path / "export.zip"
    build_export(archive)
    return planner.plan(source.load(archive), out)


def test_strategies() -> None:
    # 新增 3 / 已更新 1 / 未变 1
    expected = {
        planner.STRATEGY_NEW_ONLY: {"written": 3, "skipped": 2},
        planner.STRATEGY_CHANGED: {"written": 4, "skipped": 1},
        planner.STRATEGY_OVERWRITE: {"written": 5, "skipped": 0},
    }
    for strategy, want in expected.items():
        with tempfile.TemporaryDirectory() as tmp:
            result = _mixed_scenario(Path(tmp))
            stats = planner.write_items(result.items, strategy)
            assert stats == want, (strategy, stats)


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
        build_export(archive)
        out = tmp_path / "out"
        result = planner.plan(source.load(archive), out)
        for item in result.items:
            item.selected = item.title == "编辑过的对话"
        stats = planner.write_items(result.items, planner.STRATEGY_OVERWRITE)
        assert stats == {"written": 1, "skipped": 4}, stats
        assert [p.name for p in out.glob("*.md")] == ["编辑过的对话.md"]


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for test in tests:
        try:
            test()
        except AssertionError as ex:
            failed += 1
            print(f"[FAIL] {test.__name__}: {ex}")
        else:
            print(f"[ OK ] {test.__name__}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
