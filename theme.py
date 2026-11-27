"""配色与字体：取自 Rayburst 实际界面（深色主题）。

色值是对 Rayburst 窗口截图逐点采样得到的，改配色先改这里。
"""
from __future__ import annotations

import ctypes
import tkinter as tk

# --- 颜色 ---------------------------------------------------------------
BG_SIDEBAR = "#1D1B1E"   # 侧栏（最深）
BG_MAIN = "#2B292D"      # 内容区底色
BG_CARD = "#211F22"      # 卡片（比内容区更深）
BG_INSET = "#1A181B"     # 输入框/表格内部
BG_HOVER = "#2A272E"     # 悬停
BG_ACTIVE = "#46414C"    # 侧栏选中态
BG_SELECT = "#3A3244"    # 表格选中行

BORDER = "#4A454E"
BORDER_SOFT = "#363438"

TEXT = "#CCC4CF"
TEXT_BRIGHT = "#E6E1E8"
TEXT_DIM = "#958E99"

ACCENT = "#D9B9FF"
ACCENT_HOVER = "#E6CFFF"
ON_ACCENT = "#2B1E3C"

GREEN = "#7FD69A"        # 新增
AMBER = "#E6BE8C"        # 已更新（Rayburst 无此色，按同族亮度配）
DIM = TEXT_DIM           # 未变化

STATUS_COLORS = {
    "new": GREEN,
    "updated": AMBER,
    "unchanged": TEXT_DIM,
}

FONT_FAMILY = "Microsoft YaHei UI"
FONT_FALLBACK = "Segoe UI"


def _dpi_scale() -> float:
    try:
        dpi = ctypes.windll.user32.GetDpiForSystem()
        if dpi:
            return max(1.0, dpi / 96.0)
    except (AttributeError, OSError):
        pass
    return 1.0


SCALE = _dpi_scale()


def px(value: float) -> int:
    """按系统 DPI 把设计稿像素换算成屏幕像素。"""
    return int(round(value * SCALE))


def font(size: int = 10, weight: str = "normal") -> tuple[str, int, str]:
    return (FONT_FAMILY, size, weight)


def apply_scaling(root: tk.Misc) -> None:
    try:
        root.tk.call("tk", "scaling", SCALE * 1.333)
    except tk.TclError:
        pass


def rounded_rect(canvas: tk.Canvas, x1, y1, x2, y2, radius, **kwargs):
    radius = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1,
        x2, y1 + radius, x2, y2 - radius, x2, y2,
        x2 - radius, y2, x1 + radius, y2, x1, y2,
        x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=32, **kwargs)


def paint_titlebar(root: tk.Misc) -> None:
    """把 Windows 标题栏染成深色（Win10 1809+ 的沉浸式深色模式）。"""
    def _bgr(hex_color: str) -> int:
        return int(hex_color[5:7] + hex_color[3:5] + hex_color[1:3], 16)

    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        dwm = ctypes.windll.dwmapi
        one = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(one), ctypes.sizeof(one))  # 深色模式
        for attr, color in ((35, BG_SIDEBAR), (36, TEXT), (34, BORDER_SOFT)):        # 标题栏/文字/边框
            value = ctypes.c_int(_bgr(color))
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), ctypes.sizeof(value))
    except (AttributeError, OSError, tk.TclError):
        pass
