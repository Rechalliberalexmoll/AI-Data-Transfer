"""生成应用图标 assets/icon.ico（仅打包/发版时需要，运行程序不依赖）。

    python assets/make_icon.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 256
BG = (59, 130, 246, 255)
WHITE = (255, 255, 255, 255)
ACCENT = (22, 163, 74, 255)


def draw() -> Image.Image:
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    pen = ImageDraw.Draw(canvas)
    pen.rounded_rectangle((8, 8, SIZE - 8, SIZE - 8), radius=56, fill=BG)

    # 对话框
    pen.rounded_rectangle((44, 40, 212, 168), radius=30, fill=WHITE)
    pen.polygon([(78, 160), (128, 160), (78, 208)], fill=WHITE)

    # 向下的箭头（导出）
    pen.rounded_rectangle((116, 66, 140, 116), radius=10, fill=ACCENT)
    pen.polygon([(94, 108), (162, 108), (128, 150)], fill=ACCENT)
    return canvas


def main() -> int:
    out = Path(__file__).resolve().parent / "icon.ico"
    base = draw()
    base.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    base.save(out.with_suffix(".png"))
    print(f"wrote {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
