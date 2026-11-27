"""GUI 冒烟测试（需要桌面环境，无显示时自动跳过）：python tests/test_gui.py"""
from __future__ import annotations

import queue
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_core  # noqa: E402
from core import planner  # noqa: E402

try:
    import app as gui  # noqa: E402
except ImportError as ex:  # pragma: no cover
    print(f"[SKIP] 无法导入界面模块：{ex}")
    sys.exit(0)


def drain(window, expected: str) -> dict:
    """处理事件队列里的消息，直到收到 expected 类型。"""
    payload = {}
    while not window.events.empty():
        kind, data = window.events.get_nowait()
        if kind == "log":
            window._log(data)
        elif kind == "plan":
            window._apply_plan(data)
            payload["plan"] = data
        elif kind == "export_done":
            payload["export"] = data
        elif kind == "progress":
            window.progress.configure(maximum=data[1], value=data[0])
        elif kind == "error":
            raise AssertionError(f"后台任务报错：{data}")
        if kind == expected:
            return payload
    return payload


def main() -> int:
    try:
        window = gui.App()
    except Exception as ex:  # tkinter.TclError 等
        print(f"[SKIP] 没有可用显示环境：{ex}")
        return 0

    failed = 0
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            archive = tmp_path / "export.zip"
            test_core.build_chatgpt_export(archive)
            out = tmp_path / "out"
            out.mkdir()
            test_core.legacy_file(out, "已更新的对话", [("user", "第一轮"), ("assistant", "回一")])

            window.input_var.set(str(archive))
            window.output_var.set(str(out))
            window._scan_job(str(archive), out)
            drain(window, "plan")

            rows = window.tree.get_children()
            assert len(rows) == 5, len(rows)
            statuses = [window.tree.set(r, "status") for r in rows]
            assert statuses.count("新增") == 4, statuses
            assert statuses.count("已更新") == 1, statuses
            assert window.strategy_var.get() == "只更新有变化的"
            assert sum(1 for i in window.row_items.values() if i.selected) == 5
            assert "已选 5/5" in window.status_var.get(), window.status_var.get()

            # 收窄筛选：只看新增
            window._set_filter(planner.STATUS_NEW)
            assert len(window.tree.get_children()) == 4, len(window.tree.get_children())
            assert window.export_btn._enabled, "有勾选项时导出按钮应可用"
            window._set_filter(planner.STATUS_UNCHANGED)
            assert len(window.tree.get_children()) == 0
            assert window.empty_hint.winfo_manager() == "grid", "空状态下应显示提示"
            window._set_filter(gui.FILTER_ALL)
            assert len(window.tree.get_children()) == 5

            # 行悬停会挂 hover 标记（配色靠 tag 叠在状态色之上）
            window.update_idletasks()
            first_row = window.tree.get_children()[0]
            bbox = window.tree.bbox(first_row)
            assert bbox, "表格行还没渲染出来"

            class _Motion:
                y = bbox[1] + bbox[3] // 2

            window._on_tree_motion(_Motion())
            window.update_idletasks()
            hovered = window._hover_row
            assert hovered == first_row, f"悬停行识别错误：{hovered}"
            assert "hover" in window.tree.item(hovered, "tags"), window.tree.item(hovered, "tags")
            window._on_tree_leave(None)
            assert "hover" not in window.tree.item(hovered, "tags")

            # 取消勾选第一行（已更新的那条）后导出：其余 4 个写入，旧文件保持原样
            rows = window.tree.get_children()  # 筛选重排过行，id 已刷新
            first = rows[0]
            window._toggle(first)
            assert window.tree.set(first, "sel") == "", "取消勾选未生效"
            selection = {i.conv_id: i.selected for i in window.row_items.values()}
            window._export_job(str(archive), out, planner.STRATEGY_OVERWRITE, selection, window.plan.out_dir)
            stats = drain(window, "export_done")["export"]
            assert stats["written"] == 4 and stats["skipped"] == 1, stats
            assert stats["bytes"] > 0 and stats["dir"] == str(out), stats
            written_names = {p.name for p in out.glob("*.md")}
            assert len(written_names) == 5, written_names
            assert not (out / "已更新的对话.md").read_text(encoding="utf-8").startswith("<!--")

            # 重新预扫描：写过的 4 个变成未变化，未处理的仍是已更新
            window._scan_job(str(archive), out)
            drain(window, "plan")
            statuses = [window.tree.set(r, "status") for r in window.tree.get_children()]
            assert statuses.count("未变化") == 4, statuses
            assert statuses.count("已更新") == 1, statuses

            # 预扫描之后改了输出目录：导出必须落到新目录，而不是扫描时的旧目录
            stale_dir = window.plan.out_dir
            new_out = tmp_path / "out_moved"
            selection = {i.conv_id: i.selected for i in window.row_items.values()}
            window._export_job(str(archive), new_out, planner.STRATEGY_OVERWRITE, selection, stale_dir)
            stats = drain(window, "export_done")["export"]
            assert stats["dir"] == str(new_out), stats
            assert stats["written"] == 5, stats
            assert len(list(new_out.glob("*.md"))) == 5, [p.name for p in new_out.glob("*.md")]
    except AssertionError as ex:
        failed = 1
        print(f"[FAIL] {ex}")
    finally:
        window.destroy()

    print("[ OK ] GUI 扫描 / 勾选 / 导出 / 复扫" if not failed else "")
    return failed


if __name__ == "__main__":
    sys.exit(main())
