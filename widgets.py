"""仿 Rayburst 的自绘控件：卡片、胶囊按钮、分段控件、进度条、侧栏条目、表格样式。

全部基于 Canvas 手绘，避免 ttk 在 Windows 上的默认灰皮肤。
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import theme


def _measure(text: str, size: int = 10, weight: str = "normal") -> int:
    return tkfont.Font(family=theme.FONT_FAMILY, size=size, weight=weight).measure(text)


class Card(tk.Frame):
    """圆角卡片；body 是放内容的容器。auto_height=True 时随内容高度自适应。"""

    def __init__(self, master, padding: int = 16, radius: int = 12, auto_height: bool = False, **kwargs):
        super().__init__(master, bg=kwargs.pop("bg", theme.BG_MAIN), bd=0, highlightthickness=0, **kwargs)
        self._pad = theme.px(padding)
        self._radius = theme.px(radius)
        self._auto = auto_height
        self._canvas = tk.Canvas(self, bg=self["bg"], highlightthickness=0, bd=0)
        self._canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self._canvas, bg=theme.BG_CARD)
        self._window = self._canvas.create_window(self._pad, self._pad, window=self.body, anchor="nw")
        self._canvas.bind("<Configure>", self._sync)
        if auto_height:
            self.body.bind("<Configure>", self._sync)

    def _sync(self, _event=None) -> None:
        canvas = self._canvas
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if self._auto:
            need = self.body.winfo_reqheight() + 2 * self._pad
            if need > 0 and height != need:
                canvas.configure(height=need)
                return
        canvas.delete("card")
        theme.rounded_rect(
            canvas, 0, 0, width - 1, height - 1, self._radius,
            fill=theme.BG_CARD, outline=theme.BORDER_SOFT, tags="card",
        )
        canvas.tag_lower("card")
        canvas.itemconfigure(
            self._window,
            width=max(1, width - 2 * self._pad),
            height=None if self._auto else max(1, height - 2 * self._pad),
        )


class PillButton(tk.Canvas):
    """胶囊按钮：accent（实心强调）/ ghost（描边）/ quiet（无边框）。"""

    PAD_X = 16

    def __init__(self, master, text: str, command=None, variant: str = "ghost", min_width: int = 0, height: int = 32):
        self._variant = variant
        self._text = text
        self._command = command
        self._enabled = True
        self._hover = False
        self._pressed = False
        self._radius = theme.px(height // 2)
        width = max(min_width, _measure(text) + 2 * theme.px(self.PAD_X))
        super().__init__(
            master, bg=master["bg"], highlightthickness=0, bd=0,
            width=width, height=theme.px(height), cursor="hand2",
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Configure>", lambda _e: self._draw())
        self._draw()

    # -- 外观 --
    def _colors(self) -> tuple[str, str, str | None]:
        if not self._enabled:
            return theme.BG_CARD, theme.TEXT_DIM, theme.BORDER_SOFT
        if self._variant == "accent":
            fill = theme.ACCENT_HOVER if self._hover else theme.ACCENT
            return fill, theme.ON_ACCENT, None
        if self._variant == "quiet":
            return (theme.BG_HOVER if self._hover else theme.BG_CARD), theme.TEXT, None
        fill = theme.BG_HOVER if (self._hover or self._pressed) else theme.BG_CARD
        return fill, theme.TEXT_BRIGHT if self._hover else theme.TEXT, theme.BORDER

    def _draw(self) -> None:
        self.delete("all")
        width = self.winfo_width() or int(self["width"])
        height = self.winfo_height() or int(self["height"])
        fill, fg, border = self._colors()
        theme.rounded_rect(
            self, 0, 0, width - 1, height - 1, self._radius,
            fill=fill, outline=border if border else fill,
        )
        self.create_text(
            width / 2, height / 2 + (1 if self._pressed else 0),
            text=self._text, fill=fg, font=theme.font(10),
        )

    # -- 交互 --
    def _on_enter(self, _event):
        self._hover = True
        self._draw()

    def _on_leave(self, _event):
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _event):
        if self._enabled:
            self._pressed = True
            self._draw()

    def _on_release(self, _event):
        was_pressed, self._pressed = self._pressed, False
        self._draw()
        if was_pressed and self._enabled and self._command:
            self._command()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()

    def set_text(self, text: str) -> None:
        self._text = text
        self._draw()


class Segmented(tk.Canvas):
    """分段选择器（对应 Rayburst 顶部那排圆角选项）。"""

    def __init__(self, master, options: list[tuple[str, str]], value: str, command=None, height: int = 30):
        self._choices = options
        self._value = value
        self._command = command
        self._hover = -1
        self._height = theme.px(height)
        widths = [_measure(label, 9) + 2 * theme.px(14) for _, label in options]
        super().__init__(
            master, bg=master["bg"], highlightthickness=0, bd=0, cursor="hand2",
            width=sum(widths) + theme.px(8), height=self._height,
        )
        self._spans = []
        x = theme.px(4)
        for (key, _label), width in zip(self._choices, widths):
            self._spans.append((x, x + width, key))
            x += width
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        width = self.winfo_width() or int(self["width"])
        height = self._height
        theme.rounded_rect(self, 0, 0, width - 1, height - 1, height // 2, fill=theme.BG_INSET, outline=theme.BORDER_SOFT)
        for index, (x1, x2, key) in enumerate(self._spans):
            active = key == self._value
            if active:
                theme.rounded_rect(self, x1, theme.px(3), x2, height - theme.px(3), (height - theme.px(6)) // 2, fill=theme.BG_ACTIVE)
            elif index == self._hover:
                theme.rounded_rect(self, x1, theme.px(3), x2, height - theme.px(3), (height - theme.px(6)) // 2, fill=theme.BG_HOVER)
            label = next(lbl for k, lbl in self._choices if k == key)
            self.create_text(
                (x1 + x2) / 2, height / 2,
                text=label,
                fill=theme.ACCENT if active else (theme.TEXT_BRIGHT if index == self._hover else theme.TEXT_DIM),
                font=theme.font(9),
            )

    def _index_at(self, x: int) -> int:
        for index, (x1, x2, _key) in enumerate(self._spans):
            if x1 <= x <= x2:
                return index
        return -1

    def _on_motion(self, event):
        index = self._index_at(event.x)
        if index != self._hover:
            self._hover = index
            self._draw()

    def _on_leave(self, _event):
        self._hover = -1
        self._draw()

    def _on_click(self, event):
        index = self._index_at(event.x)
        if index >= 0:
            key = self._spans[index][2]
            if key != self._value:
                self._value = key
                self._draw()
                if self._command:
                    self._command(key)

    def get(self) -> str:
        return self._value


class Progress(tk.Canvas):
    """细圆角进度条；configure(maximum=..., value=...) 兼容 ttk 的用法。"""

    def __init__(self, master, height: int = 6):
        self._max = 100
        self._value = 0
        self._height = theme.px(height)
        super().__init__(master, bg=master["bg"], highlightthickness=0, bd=0, height=self._height)
        self.bind("<Configure>", lambda _e: self._draw())
        self._draw()

    def configure(self, cnf=None, **kwargs):
        if "maximum" in kwargs:
            self._max = kwargs.pop("maximum") or 1
        if "value" in kwargs:
            self._value = kwargs.pop("value")
        self._draw()
        if cnf is not None or kwargs:
            return super().configure(cnf, **kwargs)
        return None

    config = configure

    def _draw(self) -> None:
        self.delete("all")
        width = self.winfo_width() or 1
        height = self._height
        radius = height // 2
        theme.rounded_rect(self, 0, 0, width - 1, height - 1, radius, fill=theme.BG_INSET, outline="")
        if self._max > 0 and self._value > 0:
            span = max(height, width * min(1.0, self._value / self._max))
            theme.rounded_rect(self, 0, 0, span - 1, height - 1, radius, fill=theme.ACCENT, outline="")


class NavItem(tk.Canvas):
    """侧栏条目：图标 + 文字 + 右侧计数，可高亮当前项。"""

    def __init__(self, master, glyph: str, label: str, command=None, height: int = 34):
        self._glyph = glyph
        self._label = label
        self._count = None
        self._command = command
        self._active = False
        self._hover = False
        self._height = theme.px(height)
        super().__init__(master, bg=theme.BG_SIDEBAR, highlightthickness=0, bd=0, height=self._height, cursor="hand2")
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", lambda _e: self._command and self._command())
        self._draw()

    def _set_hover(self, value: bool) -> None:
        self._hover = value
        self._draw()

    def set_hover(self, value: bool) -> None:
        """外部清除残留悬停态（窗口被程序挪动时收不到 <Leave>）。"""
        if self._hover != value:
            self._set_hover(value)

    def set_active(self, active: bool) -> None:
        self._active = active
        self._draw()

    def set_count(self, count: int | None) -> None:
        self._count = count
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        width = self.winfo_width() or 1
        height = self._height
        pad = theme.px(4)
        if self._active:
            theme.rounded_rect(self, 0, 0, width - 1, height - 1, theme.px(9), fill=theme.BG_ACTIVE)
        elif self._hover:
            theme.rounded_rect(self, 0, 0, width - 1, height - 1, theme.px(9), fill=theme.BG_HOVER)
        fg = theme.TEXT_BRIGHT if self._active else theme.TEXT
        self.create_text(theme.px(14), height / 2, text=self._glyph, anchor="w", fill=theme.ACCENT if self._active else theme.TEXT_DIM, font=theme.font(9))
        self.create_text(theme.px(34), height / 2, text=self._label, anchor="w", fill=fg, font=theme.font(10))
        if self._count is not None:
            self.create_text(width - theme.px(16), height / 2, text=str(self._count), anchor="e", fill=theme.TEXT_DIM, font=theme.font(9))
        self.create_rectangle(0, height - 1, 0, height, outline="", fill=theme.BG_SIDEBAR)
        del pad


class MessageDialog(tk.Toplevel):
    """跟随深色主题的模态对话框，替代系统原生 messagebox。"""

    KINDS = {
        "info": (theme.ACCENT, "i", theme.ON_ACCENT),
        "question": (theme.ACCENT, "?", theme.ON_ACCENT),
        "success": (theme.GREEN, "✓", "#10231A"),
        "error": ("#E68C8C", "!", "#2B1414"),
    }

    def __init__(self, parent, title: str, message: str, detail: str = "", kind: str = "info",
                 buttons: list[tuple[str, bool]] | None = None):
        super().__init__(parent)
        self.withdraw()
        self.result: bool | None = None
        self.title(title)
        self.configure(bg=theme.BG_CARD)
        self.resizable(False, False)
        self.transient(parent)
        buttons = buttons or [("好", True)]

        body = tk.Frame(self, bg=theme.BG_CARD, padx=theme.px(22), pady=theme.px(18))
        body.pack(fill="both", expand=True)

        head = tk.Frame(body, bg=theme.BG_CARD)
        head.pack(fill="x")
        color, glyph, on_color = self.KINDS.get(kind, self.KINDS["info"])
        badge = tk.Canvas(head, width=theme.px(34), height=theme.px(34), bg=theme.BG_CARD, highlightthickness=0)
        badge.pack(side="left")
        theme.rounded_rect(badge, 0, 0, theme.px(33), theme.px(33), theme.px(17), fill=color, outline="")
        badge.create_text(theme.px(17), theme.px(17), text=glyph, fill=on_color, font=theme.font(12, "bold"))
        tk.Label(
            head, text=message, bg=theme.BG_CARD, fg=theme.TEXT_BRIGHT, font=theme.font(10),
            justify="left", anchor="w", wraplength=theme.px(380),
        ).pack(side="left", padx=(theme.px(14), 0), fill="x", expand=True)

        if detail:
            tk.Label(
                body, text=detail, bg=theme.BG_CARD, fg=theme.TEXT_DIM, font=theme.font(9),
                justify="left", anchor="w", wraplength=theme.px(470),
            ).pack(fill="x", pady=(theme.px(12), 0))

        row = tk.Frame(body, bg=theme.BG_CARD)
        row.pack(fill="x", pady=(theme.px(18), 0))
        for index, (label, value) in enumerate(buttons):
            variant = "accent" if index == 0 else "ghost"
            widgets_button = PillButton(row, label, command=lambda v=value: self._close(v), variant=variant)
            widgets_button.pack(side="right", padx=(theme.px(8) if index else 0, 0))

        self.bind("<Escape>", lambda _e: self._close(False if len(buttons) > 1 else True))
        self.bind("<Return>", lambda _e: self._close(buttons[0][1]))
        self.update_idletasks()
        self._center(parent)
        try:
            theme.paint_titlebar(self)
        except tk.TclError:
            pass
        self.deiconify()
        self.grab_set()
        self.focus_force()

    def _center(self, parent) -> None:
        self.update_idletasks()
        width, height = self.winfo_reqwidth(), self.winfo_reqheight()
        placed = False
        if parent is not None:
            try:
                px, py = parent.winfo_rootx(), parent.winfo_rooty()
                pw, ph = parent.winfo_width(), parent.winfo_height()
                x = px + max(0, (pw - width) // 2)
                y = py + max(0, (ph - height) // 3)
                placed = True
            except (tk.TclError, AttributeError):
                placed = False
        if not placed:
            x = max(0, (self.winfo_screenwidth() - width) // 2)
            y = max(0, (self.winfo_screenheight() - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _close(self, value: bool) -> None:
        self.result = value
        self.grab_release()
        self.destroy()

    @classmethod
    def ask(cls, parent, message: str, detail: str = "", title: str = "确认",
            yes: str = "是", no: str = "否") -> bool:
        dialog = cls(parent, title, message, detail, "question", [(yes, True), (no, False)])
        parent.wait_window(dialog)
        return bool(dialog.result)

    @classmethod
    def show(cls, parent, message: str, detail: str = "", title: str = "提示", kind: str = "info") -> None:
        dialog = cls(parent, title, message, detail, kind)
        parent.wait_window(dialog)


class ThinScroll(tk.Canvas):
    """细圆角滚动条（替代 ttk.Scrollbar，避免 clam 皮肤的白边）。"""

    def __init__(self, master, target, width: int = 8):
        self._target = target
        self._width = theme.px(width)
        self._first = 0.0
        self._last = 1.0
        self._hover = False
        self._drag = None
        super().__init__(master, bg=theme.BG_CARD, highlightthickness=0, bd=0, width=self._width)
        target.configure(yscrollcommand=self._on_scroll)
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", lambda _e: setattr(self, "_drag", None))
        self.bind("<MouseWheel>", self._on_wheel)

    def _on_scroll(self, first, last) -> None:
        self._first, self._last = float(first), float(last)
        self._draw()

    def _set_hover(self, value: bool) -> None:
        self._hover = value
        self._draw()

    def _on_wheel(self, event):
        self._target.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    def _thumb_box(self) -> tuple[float, float]:
        height = self.winfo_height()
        total = height * (self._last - self._first)
        if total <= 0:
            return (0, 0)
        size = max(theme.px(28), total)
        start = self._first * height
        if start + size > height:
            start = height - size
        return (start, start + size)

    def _on_press(self, event):
        start, end = self._thumb_box()
        if not (start <= event.y <= end):
            fraction = event.y / max(1, self.winfo_height())
            self._target.yview_moveto(max(0.0, min(1.0, fraction - (self._last - self._first) / 2)))
            return
        self._drag = (event.y, self._first)

    def _on_drag(self, event):
        if self._drag is None:
            return
        origin_y, origin_first = self._drag
        delta = (event.y - origin_y) / max(1, self.winfo_height())
        self._target.yview_moveto(max(0.0, min(1.0, origin_first + delta)))

    def _draw(self) -> None:
        self.delete("all")
        if self._last - self._first >= 0.999:
            return
        start, end = self._thumb_box()
        if end <= start:
            return
        color = theme.TEXT_DIM if self._hover else theme.BORDER
        theme.rounded_rect(
            self, theme.px(2), start + theme.px(2), self._width - theme.px(2), end - theme.px(2),
            (self._width - theme.px(4)) // 2, fill=color, outline="",
        )


def style_table(style: ttk.Style) -> None:
    """把 ttk.Treeview 改成无边框深色表格。"""
    style.theme_use("clam")
    style.layout("RB.Treeview", [("RB.Treeview.treearea", {"sticky": "nswe"})])
    style.configure(
        "RB.Treeview",
        background=theme.BG_CARD,
        fieldbackground=theme.BG_CARD,
        foreground=theme.TEXT,
        borderwidth=0,
        relief="flat",
        rowheight=theme.px(34),
        font=theme.font(10),
    )
    style.map(
        "RB.Treeview",
        background=[("selected", theme.BG_SELECT)],
        foreground=[("selected", theme.TEXT_BRIGHT)],
    )
    style.configure(
        "RB.Treeview.Heading",
        background=theme.BG_CARD,
        foreground=theme.TEXT_DIM,
        borderwidth=0,
        relief="flat",
        font=theme.font(9),
        padding=(theme.px(8), theme.px(8)),
    )
    style.map("RB.Treeview.Heading", background=[("active", theme.BG_CARD)])
    style.configure("RB.TSeparator", background=theme.BORDER_SOFT)
