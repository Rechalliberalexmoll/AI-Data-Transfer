"""ChatGPT 对话导出转换器 — 图形界面（tkinter，无第三方依赖）。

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
from tkinter import filedialog, messagebox, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import planner, source  # noqa: E402

APP_TITLE = "ChatGPT 对话导出转换器"
STATUS_TEXT = {
    planner.STATUS_NEW: "新增",
    planner.STATUS_UPDATED: "已更新",
    planner.STATUS_UNCHANGED: "未变化",
}
STRATEGY_ORDER = [planner.STRATEGY_CHANGED, planner.STRATEGY_OVERWRITE, planner.STRATEGY_NEW_ONLY]


def open_in_explorer(path: Path) -> None:
    try:
        if hasattr(os, "startfile"):
            os.startfile(path)  # noqa: S606
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError as ex:
        messagebox.showerror(APP_TITLE, f"打不开目录：{ex}")


def resource_path(name: str) -> Path:
    """兼容源码运行与 PyInstaller 单文件解包目录。"""
    base = getattr(sys, "_MEIPASS", None)
    return (Path(base) if base else Path(__file__).resolve().parent) / name


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("980x660")
        self.minsize(820, 560)
        self._set_icon()

        self.plan: planner.Plan | None = None
        self.row_items: dict[str, planner.PlanItem] = {}
        self.events: queue.Queue = queue.Queue()
        self.busy = False

        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.strategy_var = tk.StringVar(value=planner.STRATEGY_LABELS[planner.STRATEGY_CHANGED])
        self.status_var = tk.StringVar(value="选择一个 ChatGPT 数据导出 zip 或已解压目录开始。")

        self._build_ui()
        self.after(100, self._drain_events)

    # ---------------- UI ----------------
    def _set_icon(self) -> None:
        icon = resource_path(os.path.join("assets", "icon.ico"))
        try:
            if icon.exists():
                self.iconbitmap(default=str(icon))
        except tk.TclError:
            pass

    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 4}
        root = ttk.Frame(self, padding=12)
        root.pack(fill="both", expand=True)

        io_box = ttk.LabelFrame(root, text="输入与输出", padding=8)
        io_box.pack(fill="x")
        io_box.columnconfigure(1, weight=1)

        ttk.Label(io_box, text="导出数据").grid(row=0, column=0, sticky="w", **pad)
        ttk.Entry(io_box, textvariable=self.input_var).grid(row=0, column=1, sticky="ew", **pad)
        ttk.Button(io_box, text="选 zip…", command=self._pick_zip).grid(row=0, column=2, **pad)
        ttk.Button(io_box, text="选文件夹…", command=self._pick_dir).grid(row=0, column=3, **pad)

        ttk.Label(io_box, text="输出目录").grid(row=1, column=0, sticky="w", **pad)
        ttk.Entry(io_box, textvariable=self.output_var).grid(row=1, column=1, sticky="ew", **pad)
        ttk.Button(io_box, text="浏览…", command=self._pick_output).grid(row=1, column=2, **pad)
        ttk.Button(io_box, text="打开", command=self._open_output).grid(row=1, column=3, **pad)

        action = ttk.Frame(root)
        action.pack(fill="x", pady=(10, 0))
        ttk.Label(action, text="同名文件策略").pack(side="left", padx=(0, 6))
        self.strategy_box = ttk.Combobox(
            action,
            textvariable=self.strategy_var,
            width=16,
            state="readonly",
            values=[planner.STRATEGY_LABELS[s] for s in STRATEGY_ORDER],
        )
        self.strategy_box.pack(side="left")
        self.scan_btn = ttk.Button(action, text="预扫描", command=self._start_scan)
        self.scan_btn.pack(side="left", padx=(12, 4))
        self.export_btn = ttk.Button(action, text="开始导出", command=self._start_export, state="disabled")
        self.export_btn.pack(side="left")
        ttk.Button(action, text="全选", command=lambda: self._select_all(True)).pack(side="left", padx=(16, 2))
        ttk.Button(action, text="全不选", command=lambda: self._select_all(False)).pack(side="left")
        ttk.Button(action, text="清空日志", command=self._clear_log).pack(side="right")

        table_box = ttk.Frame(root)
        table_box.pack(fill="both", expand=True, pady=(10, 0))
        columns = ("sel", "status", "title", "messages", "filename")
        self.tree = ttk.Treeview(table_box, columns=columns, show="headings", height=11, selectmode="browse")
        for name, label, width, anchor in (
            ("sel", "导出", 46, "center"),
            ("status", "状态", 70, "center"),
            ("title", "会话标题", 380, "w"),
            ("messages", "消息", 60, "center"),
            ("filename", "目标文件名", 300, "w"),
        ):
            self.tree.heading(name, text=label)
            self.tree.column(name, width=width, anchor=anchor, stretch=name in ("title", "filename"))
        self.tree.tag_configure(planner.STATUS_NEW, foreground="#1a7f37")
        self.tree.tag_configure(planner.STATUS_UPDATED, foreground="#b35c00")
        self.tree.tag_configure(planner.STATUS_UNCHANGED, foreground="#6a737d")
        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<space>", self._on_space)
        scroll = ttk.Scrollbar(table_box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        log_box = ttk.Frame(root)
        log_box.pack(fill="both", expand=True, pady=(10, 0))
        self.log = tk.Text(log_box, height=7, wrap="word", state="disabled")
        log_scroll = ttk.Scrollbar(log_box, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=log_scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        log_scroll.pack(side="right", fill="y")

        bottom = ttk.Frame(root)
        bottom.pack(fill="x", pady=(8, 0))
        self.progress = ttk.Progressbar(bottom, mode="determinate", maximum=100)
        self.progress.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ttk.Label(bottom, textvariable=self.status_var, anchor="w").pack(side="left")

    # ---------------- 输入选择 ----------------
    def _pick_zip(self) -> None:
        chosen = filedialog.askopenfilename(
            title="选择 ChatGPT 数据导出 zip",
            filetypes=[("ChatGPT 导出包", "*.zip"), ("所有文件", "*.*")],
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
            messagebox.showinfo(APP_TITLE, "还没设置输出目录。")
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

    def _toggle(self, row: str) -> None:
        item = self.row_items.get(row)
        if not item:
            return
        item.selected = not item.selected
        self.tree.set(row, "sel", "✓" if item.selected else "")

    def _select_all(self, value: bool) -> None:
        for row, item in self.row_items.items():
            item.selected = value
            self.tree.set(row, "sel", "✓" if value else "")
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
        busy_state = "disabled" if self.busy else "normal"
        self.scan_btn.configure(state=busy_state)
        self.export_btn.configure(state="normal" if chosen and not self.busy else "disabled")
        if self.row_items:
            self.status_var.set(f"已选 {chosen}/{len(self.row_items)} 个会话")

    # ---------------- 后台任务 ----------------
    def _prepare(self) -> tuple[str, Path] | None:
        raw_input = self.input_var.get().strip()
        raw_output = self.output_var.get().strip()
        if not raw_input:
            messagebox.showinfo(APP_TITLE, "先选择导出的 zip 或文件夹。")
            return None
        if not raw_output:
            raw_output = str(source.default_output_dir(raw_input))
            self.output_var.set(raw_output)
        return raw_input, Path(raw_output)

    def _run(self, func, *args) -> None:
        self.busy = True
        self.scan_btn.configure(state="disabled")
        self.export_btn.configure(state="disabled")
        self.progress.configure(value=0, maximum=100)

        def worker() -> None:
            try:
                func(*args)
            except Exception as ex:  # noqa: BLE001 - 后台任务需要统一回报
                self.events.put(("error", ex))

        threading.Thread(target=worker, daemon=True).start()

    def _start_scan(self) -> None:
        prepared = self._prepare()
        if not prepared:
            return
        self._run(self._scan_job, *prepared)

    def _scan_job(self, raw_input: str, out_dir: Path) -> None:
        self.events.put(("log", f"读取：{raw_input}"))
        warnings: list[str] = []
        conversations = source.load(raw_input, warnings)
        self.events.put(("log", f"读到 {len(conversations)} 个会话，正在比对 {out_dir} …"))
        plan = planner.plan(conversations, out_dir, warnings)
        self.events.put(("plan", plan))

    def _start_export(self) -> None:
        if not self.plan or not self.row_items:
            return
        strategy = next(
            s for s in STRATEGY_ORDER if planner.STRATEGY_LABELS[s] == self.strategy_var.get()
        )
        self._run(self._export_job, strategy)

    def _export_job(self, strategy: str) -> None:
        items = list(self.row_items.values())

        def report(done: int, total: int) -> None:
            self.events.put(("progress", (done, total)))

        self.events.put(("log", f"开始导出（策略：{planner.STRATEGY_LABELS[strategy]}）"))
        stats = planner.write_items(items, strategy, on_progress=report)
        self.events.put(("export_done", stats))

    def _drain_events(self) -> None:
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "log":
                    self._log(payload)
                elif kind == "error":
                    self._log(f"[错误] {payload}")
                    messagebox.showerror(APP_TITLE, str(payload))
                    self._finish_busy()
                elif kind == "plan":
                    self._apply_plan(payload)
                    self._finish_busy()
                elif kind == "progress":
                    done, total = payload
                    self.progress.configure(maximum=total, value=done)
                elif kind == "export_done":
                    self._log(f"完成：写入 {payload['written']}，跳过 {payload['skipped']}")
                    self.status_var.set(
                        f"导出完成：写入 {payload['written']} 个文件，跳过 {payload['skipped']} 个"
                    )
                    self._finish_busy()
                    target = self.output_var.get().strip()
                    if target and messagebox.askyesno(APP_TITLE, "导出完成，打开输出目录？"):
                        open_in_explorer(Path(target))
        except queue.Empty:
            pass
        self.after(100, self._drain_events)

    def _apply_plan(self, plan: planner.Plan) -> None:
        self.plan = plan
        self.row_items.clear()
        self.tree.delete(*self.tree.get_children())
        for item in plan.items:
            row = self.tree.insert(
                "",
                "end",
                values=("✓", STATUS_TEXT[item.status], item.title, item.messages, item.filename),
                tags=(item.status,),
            )
            self.row_items[row] = item
        for warning in plan.warnings:
            self._log(f"[提示] {warning}")
        counts = plan.counts
        self._log(
            f"预扫描完成：新增 {counts[planner.STATUS_NEW]}，"
            f"已更新 {counts[planner.STATUS_UPDATED]}，未变化 {counts[planner.STATUS_UNCHANGED]}"
        )
        self._update_action_state()

    def _finish_busy(self) -> None:
        self.busy = False
        self.scan_btn.configure(state="normal")
        self._update_action_state()


def main() -> int:
    App().mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
