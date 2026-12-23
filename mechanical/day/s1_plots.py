"""Explanatory figures for the S1 bench study. Coordinate profiles and trial results only."""
from pathlib import Path
from matplotlib.patches import Polygon, FancyBboxPatch, Rectangle
from matplotlib.font_manager import fontManager
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import csv, re
from s1 import STRIP, BRIDGE, APERTURE, BOND, prism
from flux import ROOT, GUIDE, replace

ink = "#152E3A"
teal = "#09695F"
mist = "#B1E2D6"
wine = "#BA4524"
muted = "#496571"
line = "#C7D7D8"
light = "#F6F7F2"
ochre = "#F2BE74"
DEST = ROOT / "docs/preview"
BASE = ROOT / "verification/E1"
plt.rcParams["font.family"] = next(
    s
    for s in ("Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC")
    if any(f.name == s for f in fontManager.ttflist)
)
plt.rcParams["axes.unicode_minus"] = False


def sheet(title, tag, subtitle):
    fig = plt.figure(figsize=(14, 8), facecolor=light)
    fig.text(0.044, 0.90, title, size=24, weight="bold", color=ink)
    fig.text(
        0.953,
        0.91,
        "YAAR   /   E1   +   S1     •     " + tag,
        ha="right",
        color=teal,
        size=12,
        weight="bold",
    )
    fig.text(0.045, 0.841, subtitle, size=12, color=muted)
    return fig


def title(f, x, y, label):
    f.text(x, y, label, color=ink, size=14.3, weight="bold")


def body(f, x, y, label, color=muted):
    f.text(x, y, label, color=color, size=11.4, linespacing=1.65)


def poly(ax, shape, fc, ec=ink, lw=1.4, **kw):
    ax.add_patch(Polygon(shape, closed=True, fc=fc, ec=ec, lw=lw, **kw))


def arrow(ax, x, y, X, Y, c=teal):
    ax.annotate(
        "", (X, Y), (x, y), arrowprops=dict(arrowstyle="-|>", mutation_scale=13, lw=1.55, color=c)
    )


def field(f, box, lo, hi):
    a = f.add_axes(box, aspect="equal")
    a.axis("off")
    a.set(xlim=lo, ylim=hi)
    return a


def view():
    f = sheet("一枚侧窗，三处可以改", "装配参照", "以电子纸侧确定左右。两幅左图沿通行证侧边展开，上方朝电子纸，右端朝 USB。尺寸为毫米，未按原大打印。")
    title(f, 0.046, 0.76, "01    在夹件间悬起内光阑")
    ax = field(f, [0.032, 0.494, 0.52, 0.248], (-6.5, 6.5), (-2.25, 2.22))
    ax.add_patch(Rectangle((-6.25, -2.23), 12.5, 0.28, facecolor="#99B5A8"))
    for s in (-1, 1):
        ax.add_patch(Rectangle((4.95 * s - 0.88, -1.85), 1.76, 2.53, facecolor=muted))
        ax.add_patch(Rectangle((4.02 * s - 0.05, -1.45), 0.1, 2, facecolor=ochre))
    poly(ax, BRIDGE, ink)
    poly(ax, APERTURE, mist, teal)
    ax.text(0, -0.03, "2.64 × 1.96", ha="center", va="center", size=11.5, color=teal)
    ax.text(-2.9, 0.02, "0.40 厚", ha="center", va="center", size=10.8, color="white")
    ax.text(4.97, -0.56, "夹件", ha="center", va="center", size=10.5, color="white")
    ax.text(4.65, 1.35, "切角", color=wine, size=11.2)
    arrow(ax, 4.65, 1.41, 3.88, 1.15, wine)
    ax.text(-5.88, 1.46, "每端胶厚 0.10", color=teal, size=10.8)
    arrow(ax, -4.7, 1.18, -4.02, 0.40)
    body(f, 0.046, 0.461, "开口对准感光轴，底边离 PCB 0.34。切角指向 USB 与电子纸。")
    title(f, 0.046, 0.38, "02    只在对照镜片上加外贴片")
    ax = field(f, [0.038, 0.06, 0.51, 0.298], (-6.6, 6.6), (-4.55, 4.55))
    ax.add_patch(
        FancyBboxPatch(
            (-4.95, -3.95),
            9.9,
            7.9,
            boxstyle="round,pad=0,rounding_size=.75",
            fc="#E1EEEB",
            ec=muted,
            lw=1.2,
        )
    )
    ax.add_patch(
        FancyBboxPatch(
            (-3.95, -3.05),
            7.9,
            6.1,
            boxstyle="round,pad=0,rounding_size=.56",
            fc="none",
            ec=teal,
            lw=1.2,
            ls="--",
        )
    )
    ax.axhline(0, xmin=0.07, xmax=0.93, color=muted, lw=0.8, ls="-.")
    ax.text(0, 0.7, "优先留空", ha="center", size=11.8, color=teal, weight="bold")
    poly(ax, STRIP, ink)
    ax.text(0, -2.77, "9.30 × 2.25", ha="center", size=11.4, color="white")
    ax.annotate("", (5.56, -1.40), (5.56, 0), arrowprops=dict(arrowstyle="<->", color=wine))
    ax.text(5.80, -0.77, "1.40", ha="left", va="center", size=10, color=wine)
    ax.plot([4.42, 5.84], [-1.40, -1.40], color=wine, ls=":", lw=1)
    ax.text(0, -4.5, "通行证侧", ha="center", va="top", size=10.5, color=muted)
    title(f, 0.584, 0.76, "03    日用版导光柱截面")
    ax = field(f, [0.566, 0.285, 0.387, 0.443], (-0.42, 5.12), (-6.6, 0.26))
    old = replace(GUIDE, tip=-5.75)
    new = prism(GUIDE, "Daily")
    poly(ax, old.points, "none", wine, 1.5, ls="--")
    poly(ax, new.points, mist, teal, 1.8, alpha=0.8)
    arrow(ax, -0.39, -1.55, 3, -1.55)
    ax.text(-0.37, -1.32, "入光", size=10, color=teal)
    ax.text(3.55, -1.20, "54°", size=12, color=teal, weight="bold")
    ax.plot([1.64, 4.61], [-6.07, -6.07], color=muted, lw=1.3, ls=":")
    ax.annotate("", (2.89, -6.07), (2.89, -5.25), arrowprops=dict(arrowstyle="<->", color=teal))
    ax.text(3.20, -5.64, "0.82", size=10, color=teal)
    ax.text(0.35, -4.54, "原 43°", size=11.7, color=wine)
    ax.text(3.13, -3.9, "试件", ha="center", size=12, color=ink)
    ax.text(3.12, -6.49, "护栏平面", ha="center", size=10.2, color=muted)
    body(f, 0.584, 0.212, "沿板长方向挤出 4.40，十根成套更换。\n斜面保持空气间隙，禁止灌胶。")
    body(f, 0.584, 0.134, "厚卡版继续使用原导光柱。", teal)
    body(f, 0.584, 0.053, "仅用于无电样件。安装前复尺，装完移除定位梳。", wine)
    f.savefig(DEST / "s1-fit.png", dpi=146)
    plt.close(f)


if __name__ == "__main__":
    view()
