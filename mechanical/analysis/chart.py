"""False-colour deflections exported from the fine CalculiX jobs."""
import argparse
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import FancyBboxPatch
from matplotlib.font_manager import fontManager
import numpy as np
from review import WORK, ROOT, read_case, require


def field(ax, q, raw, palette):
    nodes, t, disp, el, vm = raw
    p = nodes[t]
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    # Use the upper skin and the bearing ledge. No deformation exaggeration.
    visible = t[(n[:, 2] > 1e-6) & (np.ptp(p[:, :, 2], axis=1) < 1e-6)]
    require(np.min(nodes[visible, 2]) > 12.3, "surface orientation")
    tri = visible[:, [[0, 3, 5], [3, 1, 4], [4, 2, 5], [3, 4, 5]]].reshape(-1, 3)
    x, y, z = nodes.T
    ax.tripcolor(x, y, tri, np.r_[0, disp], cmap=palette, vmin=0.0, vmax=0.60, shading="gouraud")
    model = q["model"]
    ak = model == "AK50"
    mid = 36.80 + (-0.65 if ak else 5.0)
    H = 100.0 if ak else 120.0
    if q["case"] == "lens":
        rect = (-16.98, -mid - 17.60, 33.96, 35.2)
        tip = "镜片支承环"
    else:
        rect = (-5, -H + 17 - 5, 10, 10)
        tip = "电池仓中央"
    ax.add_patch(
        FancyBboxPatch(
            rect[:2],
            *rect[2:],
            boxstyle="round,pad=0,rounding_size=1",
            fill=False,
            lw=1.2,
            ls=(0, (3, 2)),
            edgecolor="white",
            alpha=0.93,
        )
    )
    ax.set_aspect("equal")
    ax.set_xlim(-36, 36)
    ax.set_ylim(-H - 10, 12)
    ax.axis("off")
    ax.set_title(f"{model}   /   {tip}", fontsize=13.4, color="#26484B", pad=2)
    ax.text(
        0.5,
        -0.024,
        "%.3f mm" % q["max_mm"],
        ha="center",
        va="top",
        transform=ax.transAxes,
        fontsize=17,
        weight="bold",
        color="#143539",
    )


def chart(output, dpi):
    family = ["Microsoft YaHei", "Noto Sans CJK SC", "WenQuanYi Zen Hei", "PingFang SC"]
    selected = next((f for f in family if f in {t.name for t in fontManager.ttflist}), None)
    require(selected, "Chinese font required")
    plt.rcParams["font.family"] = selected
    fig = plt.figure(figsize=(13.6, 7.74), facecolor="#F2F5F3")
    fig.text(0.042, 0.928, "FA2 后盖受压位移", fontsize=23, color="#143539", weight="bold")
    fig.text(0.043, 0.872, "白色虚线标出 10 N 加载区域。四图共用色标，图下为最大向内位移。", fontsize=13, color="#406062")
    fig.text(
        0.956,
        0.929,
        "YAAR    /    C1     +     FA2",
        ha="right",
        fontsize=13,
        color="#215F60",
        weight="bold",
    )
    colors = LinearSegmentedColormap.from_list(
        "displacement",
        ["#163146", "#135B6C", "#148D90", "#66BEB0", "#C9D58D", "#FAC46D", "#DF6B42", "#AC3830"],
    )
    for i, (m, k) in enumerate(
        [("AK50", "lens"), ("EF47", "lens"), ("AK50", "bag"), ("EF47", "bag")]
    ):
        row, raw = read_case(f"{m}_back_115", m, "back", "bolt", k, 1.15)
        ax = fig.add_axes((0.028 + i * 0.237, 0.216, 0.218, 0.596))
        field(ax, row, raw, colors)
    legend = fig.add_axes((0.245, 0.108, 0.51, 0.015))
    cb = fig.colorbar(
        mpl.cm.ScalarMappable(norm=Normalize(0, 0.60), cmap=colors),
        cax=legend,
        orientation="horizontal",
    )
    cb.ax.tick_params(labelsize=10, colors="#26484B", length=2)
    cb.outline.set_visible(False)
    fig.text(
        0.5,
        0.023,
        "单位 mm     ·     仅螺钉座支撑     ·     线弹性静载模型，未计装配预紧、跌落与长期变形",
        ha="center",
        color="#406062",
        fontsize=11,
    )
    fig.savefig(output, dpi=dpi, facecolor=fig.get_facecolor())
    plt.close(fig)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish", action="store_true")
    publish = ap.parse_args().publish
    chart(
        ROOT / "docs/preview/fa2-pressure.png" if publish else WORK / "chart.png",
        176 if publish else 90,
    )
