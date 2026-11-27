"""命令行用法（无界面）：

    python cli.py <导出zip或目录> [-o 输出目录] [-s changed|overwrite|new] [-n]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import planner, source  # noqa: E402

STATUS_TEXT = {
    planner.STATUS_NEW: "新增",
    planner.STATUS_UPDATED: "已更新",
    planner.STATUS_UNCHANGED: "未变化",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="把 ChatGPT / DeepSeek 导出的会话数据转换成 Markdown")
    parser.add_argument("input", help="ChatGPT 的 zip / 目录 / conversations*.json，或 DeepSeek 的导出目录")
    parser.add_argument("-o", "--output", help="输出目录（默认：zip 同级 / 目录下的 markdown_output）")
    parser.add_argument(
        "-s",
        "--strategy",
        default=planner.STRATEGY_CHANGED,
        choices=[planner.STRATEGY_CHANGED, planner.STRATEGY_OVERWRITE, planner.STRATEGY_NEW_ONLY],
        help="同名文件处理：changed=只更新有变化的（默认），overwrite=全部覆盖，new=只写新增",
    )
    parser.add_argument("-n", "--dry-run", action="store_true", help="只预扫描，不写文件")
    args = parser.parse_args(argv)

    warnings: list[str] = []
    try:
        conversations = source.load(args.input, warnings)
    except source.SourceError as ex:
        print(f"错误：{ex}", file=sys.stderr)
        return 2

    out_dir = Path(args.output) if args.output else source.default_output_dir(args.input)
    plan = planner.plan(conversations, out_dir, warnings)

    for warning in warnings:
        print(f"提示：{warning}")

    counts = plan.counts
    print(
        f"会话 {len(plan.items)} 个｜新增 {counts[planner.STATUS_NEW]}"
        f"｜已更新 {counts[planner.STATUS_UPDATED]}"
        f"｜未变化 {counts[planner.STATUS_UNCHANGED]}"
    )
    for item in plan.items:
        print(f"  [{STATUS_TEXT[item.status]}] {item.title} → {item.filename}（{item.messages} 条）")

    if args.dry_run:
        print("（--dry-run，未写入任何文件）")
        return 0

    stats = planner.write_items(plan.items, args.strategy)
    print(f"写入 {stats['written']} 个文件，跳过 {stats['skipped']} 个 → {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
