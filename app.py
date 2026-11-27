"""ChatGPT 对话导出转换器 — 图形界面（tkinter，无第三方依赖）。

视觉参照 Rayburst：深紫灰底、淡紫强调色、圆角卡片、胶囊按钮、左侧计数字典导航。
选导出 zip 或已解压目录 → 预扫描 → 选策略 → 导出 Markdown。
"""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))

import theme  # noqa: E402
import widgets  # noqa: E402
from core import planner, source  # noqa: E402

APP_TITLE = "AI 对话导出转换器"
STATUS_TEXT = {
    planner.STATUS_NEW: "新增",
    planner.STATUS_UPDATED: "已更新",
    planner.STATUS_UNCHANGED: "未变化",
}
STRATEGY_ORDER = [planner.STRATEGY_CHANGED, planner.STRATEGY_OVERWRITE, planner.STRATEGY_NEW_ONLY]
FILTER_ALL = "all"
FILTER_LABELS = {FILTER_ALL: "全部会话", **{k: f"{v}的会话" for k, v in STATUS_TEXT.items()}}
NAV_ITEMS = [
    (FILTER_ALL, "≡", "全部"),
    (planner.STATUS_NEW, "＋", "新增"),
    (planner.STATUS_UPDATED, "↻", "已更新"),
    (planner.STATUS_UNCHANGED, "✓", "未变化"),
]


def open_in_explorer(path: Path) -> None:
    try:
        if hasattr(os, "startfile"):
            os.startfile(path)  # noqa: S606
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError as ex:
        widgets.MessageDialog.show(None, "打不开目录", str(ex), APP_TITLE, "error")


def resource_path(name: str) -> Path:
    """兼容源码运行与 PyInstaller 单文件解包目录。"""
    base = getattr(sys, "_MEIPASS", None)
    return (Path(base) if base else Path(__file__).resolve().parent) / name


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.configure(bg=theme.BG_MAIN)
        theme.apply_scaling(self)
        self.minsize(theme.px(880), theme.px(600))
        self.geometry(f"{theme.px(1060)}x{theme.px(700)}")
        self._center()
        self._set_icon()

        self.plan: planner.Plan | None = None
        self.row_items: dict[str, planner.PlanItem] = {}
        self.events: queue.Queue = queue.Queue()
        self.busy = False
        self._filter = FILTER_ALL
        self._nav: dict[str, widgets.NavItem] = {}

        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.strategy_var = tk.StringVar(value=planner.STRATEGY_LABELS[planner.STRATEGY_CHANGED])
        self.status_var = tk.StringVar(value="选择一个 ChatGPT / DeepSeek 的导出 zip 或文件夹开始。")

        self._build()
        theme.paint_titlebar(self)
        self.bind("<Configure>", self._clear_stale_hover, add="+")
        self.after(100, self._drain_events)

    # ---------------- 窗口 ----------------
    def _set_icon(self) -> None:
        icon = resource_path(os.path.join("assets", "icon.ico"))
        try:
            if icon.exists():
                self.iconbitmap(default=str(icon))
        except tk.TclError:
            pass

    def _center(self) -> None:
        self.update_idletasks()
        width, height = theme.px(1060), theme.px(700)
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 2 - theme.px(20))
        self.geometry(f"{width}x{height}+{x}+{y}")

    # ---------------- 布局 ----------------
    def _build(self) -> None:
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main()

    def _build_sidebar(self) -> None:
        bar = tk.Frame(self, bg=theme.BG_SIDEBAR, width=theme.px(216))
        bar.grid(row=0, column=0, sticky="nsw")
        bar.grid_propagate(False)
        bar.columnconfigure(0, weight=1)
        bar.rowconfigure(2, weight=1)

        brand = tk.Frame(bar, bg=theme.BG_SIDEBAR)
        brand.grid(row=0, column=0, sticky="ew", padx=theme.px(16), pady=(theme.px(20), theme.px(18)))
        mark = tk.Canvas(brand, width=theme.px(28), height=theme.px(28), bg=theme.BG_SIDEBAR, highlightthickness=0)
        mark.pack(side="left")
        theme.rounded_rect(mark, 0, 0, theme.px(27), theme.px(27), theme.px(9), fill=theme.ACCENT, outline="")
        stem = theme.px(4)
        mark.create_rectangle(
            theme.px(12), theme.px(7), theme.px(12) + stem, theme.px(15),
            fill=theme.ON_ACCENT, outline="",
        )
        mark.create_polygon(
            theme.px(8), theme.px(14), theme.px(16) + stem, theme.px(14), theme.px(12) + stem // 2, theme.px(21),
            fill=theme.ON_ACCENT, outline="",
        )
        titles = tk.Frame(brand, bg=theme.BG_SIDEBAR)
        titles.pack(side="left", padx=(theme.px(10), 0))
        tk.Label(titles, text="对话导出", bg=theme.BG_SIDEBAR, fg=theme.TEXT_BRIGHT, font=theme.font(11, "bold"), anchor="w").pack(anchor="w")
        tk.Label(titles, text="ChatGPT / DeepSeek", bg=theme.BG_SIDEBAR, fg=theme.TEXT_DIM, font=theme.font(8), anchor="w").pack(anchor="w")

        nav = tk.Frame(bar, bg=theme.BG_SIDEBAR)
        nav.grid(row=1, column=0, sticky="ew", padx=theme.px(10))
        nav.columnconfigure(0, weight=1)
        for index, (key, glyph, label) in enumerate(NAV_ITEMS):
            item = widgets.NavItem(nav, glyph, label, command=lambda k=key: self._set_filter(k))
            item.grid(row=index, column=0, sticky="ew", pady=theme.px(1))
            self._nav[key] = item
        self._nav[FILTER_ALL].set_active(True)

        bottom = tk.Frame(bar, bg=theme.BG_SIDEBAR)
        bottom.grid(row=3, column=0, sticky="ew", padx=theme.px(10), pady=(0, theme.px(12)))
        bottom.columnconfigure(0, weight=1)
        widgets.NavItem(bottom, "▤", "打开输出目录", command=self._open_output).grid(row=0, column=0, sticky="ew", pady=theme.px(1))
        widgets.NavItem(bottom, "⌫", "清空日志", command=self._clear_log).grid(row=1, column=0, sticky="ew", pady=theme.px(1))
        tk.Label(
            bottom, text=f"v{gui_version()}", bg=theme.BG_SIDEBAR, fg=theme.TEXT_DIM,
            font=theme.font(8), anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=theme.px(14), pady=(theme.px(8), 0))

    def _build_main(self) -> None:
        main = tk.Frame(self, bg=theme.BG_MAIN)
        main.grid(row=0, column=1, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(3, weight=1)

        header = tk.Frame(main, bg=theme.BG_MAIN)
        header.grid(row=0, column=0, sticky="ew", padx=theme.px(24), pady=(theme.px(20), theme.px(4)))
        header.columnconfigure(0, weight=1)
        self._title = tk.Label(
            header, text=FILTER_LABELS[FILTER_ALL], bg=theme.BG_MAIN, fg=theme.TEXT_BRIGHT,
            font=theme.font(15, "bold"), anchor="w",
        )
        self._title.grid(row=0, column=0, sticky="w")

        actions = tk.Frame(header, bg=theme.BG_MAIN)
        actions.grid(row=0, column=1, sticky="e")
        self.scan_btn = widgets.PillButton(actions, "预扫描", command=self._start_scan, variant="ghost")
        self.scan_btn.pack(side="left", padx=theme.px(6))
        self.export_btn = widgets.PillButton(actions, "开始导出", command=self._start_export, variant="accent")
        self.export_btn.pack(side="left")
        self.export_btn.set_enabled(False)

        self.subtitle = tk.Label(
            main, text="选导出 zip → 预扫描 → 选策略 → 导出", bg=theme.BG_MAIN,
            fg=theme.TEXT_DIM, font=theme.font(9), anchor="w",
        )
        self.subtitle.grid(row=1, column=0, sticky="ew", padx=theme.px(24), pady=(0, theme.px(14)))

        self._build_input_card(main)
        self._build_table_card(main)
        self._build_footer(main)

    def _build_input_card(self, parent) -> None:
        card = widgets.Card(parent, padding=18, auto_height=True)
        card.grid(row=2, column=0, sticky="ew", padx=theme.px(24))
        body = card.body
        body.columnconfigure(1, weight=1)

        rows = [
            ("导出数据", self.input_var, "选 zip…", self._pick_zip, "选文件夹…", self._pick_dir),
            ("输出目录", self.output_var, "浏览…", self._pick_output, "打开", self._open_output),
        ]
        for index, (label, var, btn1, cmd1, btn2, cmd2) in enumerate(rows):
            tk.Label(body, text=label, bg=theme.BG_CARD, fg=theme.TEXT_DIM, font=theme.font(9), anchor="w").grid(
                row=index, column=0, sticky="w", padx=(0, theme.px(14)), pady=theme.px(6)
            )
            entry = tk.Entry(
                body, textvariable=var, bg=theme.BG_INSET, fg=theme.TEXT, font=theme.font(10),
                relief="flat", bd=0, insertbackground=theme.ACCENT, highlightthickness=1,
                highlightbackground=theme.BORDER_SOFT, highlightcolor=theme.ACCENT,
            )
            entry.grid(row=index, column=1, sticky="ew", ipady=theme.px(6), padx=(0, theme.px(10)), pady=theme.px(6))
            buttons = tk.Frame(body, bg=theme.BG_CARD)
            buttons.grid(row=index, column=2, sticky="e", pady=theme.px(6))
            widgets.PillButton(buttons, btn1, command=cmd1, variant="ghost", height=30).pack(side="left", padx=(0, theme.px(6)))
            widgets.PillButton(buttons, btn2, command=cmd2, variant="ghost", height=30).pack(side="left")

    def _build_table_card(self, parent) -> None:
        card = widgets.Card(parent, padding=16)
        card.grid(row=3, column=0, sticky="nsew", padx=theme.px(24), pady=theme.px(14))
        body = card.body
        body.columnconfigure(0, weight=1)
        body.rowconfigure(2, weight=1)

        bar = tk.Frame(body, bg=theme.BG_CARD)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, theme.px(10)))
        bar.columnconfigure(1, weight=1)
        self.strategy_seg = widgets.Segmented(
            bar,
            [(s, planner.STRATEGY_LABELS[s]) for s in STRATEGY_ORDER],
            planner.STRATEGY_CHANGED,
            command=self._on_strategy,
        )
        self.strategy_seg.grid(row=0, column=0, sticky="w")

        self.chips = tk.Frame(bar, bg=theme.BG_CARD)
        self.chips.grid(row=0, column=2, sticky="e")
        self._chip_labels: dict[str, tk.Label] = {}
        for key in (planner.STATUS_NEW, planner.STATUS_UPDATED, planner.STATUS_UNCHANGED):
            holder = tk.Frame(self.chips, bg=theme.BG_CARD)
            holder.pack(side="left", padx=(theme.px(12), 0))
            tk.Label(holder, text="●", bg=theme.BG_CARD, fg=theme.STATUS_COLORS[key], font=theme.font(8)).pack(side="left")
            label = tk.Label(holder, text=f"0 {STATUS_TEXT[key]}", bg=theme.BG_CARD, fg=theme.TEXT_DIM, font=theme.font(9))
            label.pack(side="left", padx=(theme.px(4), 0))
            self._chip_labels[key] = label

        table = tk.Frame(body, bg=theme.BG_CARD)
        table.grid(row=2, column=0, sticky="nsew")
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)

        tk.Frame(body, bg=theme.BORDER_SOFT, height=1).grid(row=1, column=0, sticky="ew", pady=(0, theme.px(8)))

        style = ttk.Style(self)
        widgets.style_table(style)
        columns = ("sel", "status", "title", "messages", "filename")
        self.tree = ttk.Treeview(table, columns=columns, show="headings", selectmode="browse", style="RB.Treeview")
        for name, label, width, anchor in (
            ("sel", "导出", 50, "center"),
            ("status", "状态", 76, "center"),
            ("title", "会话标题", 340, "w"),
            ("messages", "消息", 64, "center"),
            ("filename", "目标文件名", 260, "w"),
        ):
            self.tree.heading(name, text=label, anchor=anchor)
            self.tree.column(name, width=theme.px(width), anchor=anchor, stretch=name in ("title", "filename"))
        for key in (planner.STATUS_NEW, planner.STATUS_UPDATED, planner.STATUS_UNCHANGED):
            self.tree.tag_configure(key, foreground=theme.STATUS_COLORS[key])
        self.tree.tag_configure("hover", background=theme.BG_HOVER)
        self._hover_row = None
        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<space>", self._on_space)
        self.tree.bind("<Motion>", self._on_tree_motion)
        self.tree.bind("<Leave>", self._on_tree_leave)
        self.tree.grid(row=0, column=0, sticky="nsew")

        self._scroll = widgets.ThinScroll(table, self.tree)
        self._scroll.grid(row=0, column=1, sticky="ns", padx=(theme.px(6), 0))

        self.empty_hint = tk.Label(
            table, text="还没有会话\n选好导出 zip 或文件夹后点右上角「预扫描」", bg=theme.BG_CARD,
            fg=theme.TEXT_DIM, font=theme.font(10), justify="center",
        )
        self.empty_hint.grid(row=0, column=0, sticky="nsew")

    def _build_footer(self, parent) -> None:
        footer = tk.Frame(parent, bg=theme.BG_MAIN)
        footer.grid(row=4, column=0, sticky="ew", padx=theme.px(24), pady=(0, theme.px(18)))
        footer.columnconfigure(0, weight=1)
        self.progress = widgets.Progress(footer, height=6)
        self.progress.grid(row=0, column=0, sticky="ew", padx=(0, theme.px(14)), pady=(theme.px(4), 0))
        tk.Label(
            footer, textvariable=self.status_var, bg=theme.BG_MAIN, fg=theme.TEXT_DIM,
            font=theme.font(9), anchor="e",
        ).grid(row=0, column=1, sticky="e")

        self.log = tk.Text(
            footer, height=4, wrap="word", bg=theme.BG_CARD, fg=theme.TEXT_DIM,
            insertbackground=theme.ACCENT, relief="flat", bd=0, highlightthickness=1,
            highlightbackground=theme.BORDER_SOFT, highlightcolor=theme.BORDER_SOFT,
            font=theme.font(9), padx=theme.px(10), pady=theme.px(8), state="disabled",
        )
        self.log.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(theme.px(10), 0))

    # ---------------- 侧栏 / 策略 ----------------
    def _clear_stale_hover(self, _event=None) -> None:
        """窗口被挪动/缩放时，指针可能已经不在原处，清掉残留的悬停高亮。"""
        for item in self._nav.values():
            item.set_hover(False)
        if self._hover_row and self._hover_row in self.row_items:
            self._retag(self._hover_row, False)
            self._hover_row = None

    def _set_filter(self, key: str) -> None:
        self._filter = key
        for nav_key, item in self._nav.items():
            item.set_active(nav_key == key)
        self._title.configure(text=FILTER_LABELS[key])
        self._render_rows()

    def _on_strategy(self, key: str) -> None:
        self.strategy_var.set(planner.STRATEGY_LABELS[key])

    def _current_strategy(self) -> str:
        label = self.strategy_var.get()
        return next(s for s in STRATEGY_ORDER if planner.STRATEGY_LABELS[s] == label)

    # ---------------- 输入选择 ----------------
    def _pick_zip(self) -> None:
        chosen = filedialog.askopenfilename(
            title="选择数据导出 zip",
            filetypes=[("导出包", "*.zip"), ("所有文件", "*.*")],
        )
        if chosen:
            self.input_var.set(chosen)
            if not self.output_var.get().strip():
                self.output_var.set(str(source.default_output_dir(chosen)))

    def _pick_dir(self) -> None:
        chosen = filedialog.askdirectory(title="选择已解压的导出目录")
        if chosen:
            self.input_var.set(chosen)
            if not self.output_var.get().strip():
                self.output_var.set(str(source.default_output_dir(chosen)))

    def _pick_output(self) -> None:
        chosen = filedialog.askdirectory(title="选择 Markdown 输出目录")
        if chosen:
            self.output_var.set(chosen)

    def _open_output(self) -> None:
        target = self.output_var.get().strip()
        if not target:
            widgets.MessageDialog.show(self, "还没设置输出目录", "先选一个输出目录，或者先做一次预扫描。", APP_TITLE, "info")
            return
        path = Path(target)
        path.mkdir(parents=True, exist_ok=True)
        open_in_explorer(path)

    # ---------------- 表格交互 ----------------
    def _on_tree_click(self, event) -> str | None:
        if self.tree.identify("region", event.x, event.y) != "cell":
            return None
        if self.tree.identify_column(event.x) != "#1":
            return None
        row = self.tree.identify_row(event.y)
        if row:
            self._toggle(row)
            return "break"
        return None

    def _on_space(self, _event) -> str:
        for row in self.tree.selection():
            self._toggle(row)
        return "break"

    def _retag(self, row: str, hovered: bool) -> None:
        item = self.row_items.get(row)
        tags = ((item.status,) if item else ())
        if hovered:
            tags = tags + ("hover",)
        self.tree.item(row, tags=tags)

    def _on_tree_motion(self, event) -> None:
        row = self.tree.identify_row(event.y) or None
        if row == self._hover_row:
            return
        if self._hover_row and self._hover_row in self.row_items:
            self._retag(self._hover_row, False)
        self._hover_row = row
        if row and row in self.row_items:
            self._retag(row, True)

    def _on_tree_leave(self, _event) -> None:
        if self._hover_row and self._hover_row in self.row_items:
            self._retag(self._hover_row, False)
        self._hover_row = None

    def _toggle(self, row: str) -> None:
        item = self.row_items.get(row)
        if not item:
            return
        item.selected = not item.selected
        self.tree.set(row, "sel", "✓" if item.selected else "")
        self._update_action_state()

    def _clear_log(self) -> None:
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _log(self, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", message + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _update_action_state(self) -> None:
        chosen = sum(1 for item in self.row_items.values() if item.selected)
        self.scan_btn.set_enabled(not self.busy)
        self.export_btn.set_enabled(bool(chosen) and not self.busy)
        if self.row_items:
            self.status_var.set(f"已选 {chosen}/{len(self.row_items)} 个会话")

    # ---------------- 后台任务 ----------------
    def _prepare(self) -> tuple[str, Path] | None:
        raw_input = self.input_var.get().strip()
        raw_output = self.output_var.get().strip()
        if not raw_input:
            widgets.MessageDialog.show(self, "先选择导出的 zip 或文件夹", "点「选 zip…」或「选文件夹…」指定数据来源。", APP_TITLE, "info")
            return None
        if not raw_output:
            raw_output = str(source.default_output_dir(raw_input))
            self.output_var.set(raw_output)
        return raw_input, Path(raw_output)

    def _run(self, func, *args) -> None:
        self.busy = True
        self.scan_btn.set_enabled(False)
        self.export_btn.set_enabled(False)
        self.progress.configure(value=0, maximum=100)

        def worker() -> None:
            try:
                func(*args)
            except Exception as ex:  # noqa: BLE001 - 后台任务需要统一回报
                self.events.put(("error", ex))

        threading.Thread(target=worker, daemon=True).start()

    def _start_scan(self) -> None:
        prepared = self._prepare()
        if prepared:
            self._run(self._scan_job, *prepared)

    def _scan_job(self, raw_input: str, out_dir: Path) -> None:
        self.events.put(("log", f"读取 {Path(raw_input).name}"))
        warnings: list[str] = []
        conversations = source.load(raw_input, warnings)
        counts: dict[str, int] = {}
        for conversation in conversations:
            counts[conversation.source_label] = counts.get(conversation.source_label, 0) + 1
        detail = "，".join(f"{name} {count}" for name, count in counts.items())
        self.events.put(("log", f"读到 {len(conversations)} 个会话（{detail}），正在比对 {out_dir} …"))
        plan = planner.plan(conversations, out_dir, warnings)
        self.events.put(("plan", plan))

    def _start_export(self) -> None:
        if not self.plan or not self.row_items:
            return
        prepared = self._prepare()
        if not prepared:
            return
        raw_input, out_dir = prepared
        selection = {item.conv_id: item.selected for item in self.row_items.values()}
        self._run(self._export_job, raw_input, out_dir, self._current_strategy(), selection, self.plan.out_dir)

    def _export_job(self, raw_input: str, out_dir: Path, strategy: str, selection: dict, scanned_dir) -> None:
        """导出前核对输出目录：预扫描之后改过目录就按新目录重新规划，避免写完落到旧路径。"""
        items: list[planner.PlanItem]
        if scanned_dir is None or Path(scanned_dir) != Path(out_dir):
            self.events.put(("log", f"输出目录已变更，按 {out_dir} 重新规划 …"))
            warnings: list[str] = []
            plan = planner.plan(source.load(raw_input, warnings), out_dir, warnings)
            for item in plan.items:
                if item.conv_id in selection:
                    item.selected = selection[item.conv_id]
            for warning in warnings[:8]:
                self.events.put(("log", f"[提示] {warning}"))
            self.events.put(("plan", plan))
            items = plan.items
        else:
            items = list(self.row_items.values())

        def report(done: int, total: int) -> None:
            self.events.put(("progress", (done, total)))

        statuses = {}
        for item in items:
            if item.selected:
                statuses[item.status] = statuses.get(item.status, 0) + 1

        self.events.put(("log", f"开始导出（{planner.STRATEGY_LABELS[strategy]}）→ {out_dir}"))
        stats = planner.write_items(items, strategy, on_progress=report)
        stats["dir"] = str(out_dir)
        stats["counts"] = statuses
        self.events.put(("export_done", stats))

    def _drain_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "log":
                    self._log(payload)
                elif kind == "error":
                    self._log(f"[错误] {payload}")
                    widgets.MessageDialog.show(self, "处理失败", str(payload), APP_TITLE, "error")
                    self._finish_busy()
                elif kind == "plan":
                    self._apply_plan(payload)
                    self._finish_busy()
                elif kind == "progress":
                    done, total = payload
                    self.progress.configure(maximum=total, value=done)
                elif kind == "export_done":
                    self._finish_busy()
                    self._show_export_result(payload)
        except queue.Empty:
            pass
        self.after(100, self._drain_events)

    def _apply_plan(self, plan: planner.Plan) -> None:
        self.plan = plan
        self.row_items.clear()
        for warning in plan.warnings[:8]:
            self._log(f"[提示] {warning}")
        rest = len(plan.warnings) - 8
        if rest > 0:
            self._log(f"[提示] …另有 {rest} 条类似提示（放弃的分支 / 空会话），不再逐条列出")
        counts = plan.counts
        for key, label in self._chip_labels.items():
            label.configure(text=f"{counts[key]} {STATUS_TEXT[key]}")
        for key, item in self._nav.items():
            if key != FILTER_ALL:
                item.set_count(counts[key])
        self._nav[FILTER_ALL].set_count(len(plan.items))
        self._log(
            f"预扫描完成：新增 {counts[planner.STATUS_NEW]}，"
            f"已更新 {counts[planner.STATUS_UPDATED]}，未变化 {counts[planner.STATUS_UNCHANGED]}"
        )
        self._render_rows()

    def _render_rows(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self.row_items.clear()
        self._hover_row = None
        if not self.plan:
            return
        for item in self.plan.items:
            if self._filter != FILTER_ALL and item.status != self._filter:
                continue
            row = self.tree.insert(
                "",
                "end",
                values=("✓" if item.selected else "", STATUS_TEXT[item.status], item.title, item.messages, item.filename),
                tags=(item.status,),
            )
            self.row_items[row] = item
        has_rows = bool(self.row_items)
        if has_rows:
            self.empty_hint.grid_remove()
        else:
            self.empty_hint.grid()
        self._update_action_state()

    def _show_export_result(self, stats: dict) -> None:
        out_dir = stats.get("dir") or self.output_var.get().strip()
        counts = stats.get("counts") or {}
        written, skipped = stats["written"], stats["skipped"]
        size_kb = stats.get("bytes", 0) / 1024
        parts = []
        for key in (planner.STATUS_NEW, planner.STATUS_UPDATED, planner.STATUS_UNCHANGED):
            if counts.get(key):
                parts.append(f"{STATUS_TEXT[key]} {counts[key]}")
        breakdown = "、".join(parts) if parts else "无"
        self.output_var.set(out_dir)
        self.status_var.set(f"导出完成：写入 {written} 个，跳过 {skipped} 个")
        self._log(f"完成：写入 {written} 个（{breakdown}），跳过 {skipped} 个，合计 {size_kb:.1f} KB → {out_dir}")

        detail = f"写入 {written} 个文件（{breakdown}），跳过 {skipped} 个，合计 {size_kb:.1f} KB\n输出目录：{out_dir}"
        if written == 0:
            widgets.MessageDialog.show(
                self, "这次没有写入任何文件",
                detail + "\n\n当前策略跳过了全部文件。想覆盖已有文件请选「全部覆盖」，或检查勾选状态。",
                APP_TITLE, "info",
            )
            return
        if widgets.MessageDialog.ask(self, "导出完成，要打开输出目录吗？", detail, APP_TITLE, "打开", "关闭"):
            open_in_explorer(Path(out_dir))

    def _finish_busy(self) -> None:
        self.busy = False
        self.scan_btn.set_enabled(True)
        self._update_action_state()


def gui_version() -> str:
    from core import __version__

    return __version__


def main() -> int:
    App().mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
