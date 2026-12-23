"""Review plots for FE1. Every coloured point is a computed case or FEM sample."""
import csv
import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.font_manager import fontManager
from matplotlib.patches import Rectangle
from response import ROOT, read, MODELS, np, require

ink = "#132C37"
sub = "#3B5861"
sea = "#16736C"
cream = "#F4F6F3"
warm = "#B74A29"
OUT = ROOT / "docs/preview"


def sheet(title, detail):
    fonts = {f.name for f in fontManager.ttflist}
    plt.rcParams["font.family"] = next(
        n for n in ("Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC") if n in fonts
    )
    fig = plt.figure(figsize=(13.8, 7.7), facecolor=cream)
    fig.text(0.04, 0.916, title, fontsize=23, color=ink, weight="bold")
    fig.text(
        0.96,
        0.927,
        "YAAR    /    E1    +    FE1",
        fontsize=12.5,
        ha="right",
        color=sea,
        weight="bold",
    )
    fig.text(0.041, 0.865, detail, fontsize=12.3, color=sub)
    return fig


def save(fig, label, dpi):
    dest = OUT if dpi > 125 else ROOT / ".work/mcad/FE1"
    fig.savefig(dest / ("fe1-" + label + ".png"), dpi=dpi)
    plt.close(fig)


def strength(dpi):
    fig = sheet("按压时，前框与后盖往哪里弯？", "白框为 10 N 施力区。投影沿电子纸面看向卡片，前框显示纸样支承面，后盖显示外表面。全部取螺钉座约束、细网格。")
    palette = LinearSegmentedColormap.from_list(
        "sink",
        ["#142f43", "#14526E", "#0B817F", "#56BBA4", "#CADF86", "#F7BE68", "#EB704D", "#AC312E"],
    )
    for k, part in enumerate(("Daily", "Vault", "back")):
        for j, m in enumerate(MODELS):
            front = part != "back"
            i = k * 2 + j
            ax = fig.add_axes([0.022 + 0.159 * i, 0.213, 0.16, 0.555])
            q, n, tr, _, d = read(
                m, part, 1.25 if front else 1.18, "bolt", "touch" if front else "cell", True
            )
            z = -4.50 if front else 9.18
            faces = tr[np.max(abs(n[tr, 2] - z), axis=1) < 1e-6]
            if front:
                # The flat bottoms of blind M2 pilots are also at -4.50.
                # A few blind reliefs beyond the insert share that plane.
                x0, y0, _ = n[faces].mean(1).T
                top = 0 if part == "Daily" else 12.50
                faces = faces[
                    (abs(x0) < 26 - 1.5 * j) & (y0 < top + 1) & (y0 > top - (101 + 20 * j))
                ]
            require(len(faces) > 1000, "surface")
            t = faces[:, [[0, 3, 5], [3, 1, 4], [4, 2, 5], [3, 4, 5]]].reshape(-1, 3)
            inward = d[:, 2] * (1 if front else -1)
            ax.tripcolor(
                n[:, 0], n[:, 1], t, inward, cmap=palette, vmin=0, vmax=0.36, shading="gouraud"
            )
            h = 100 + 20 * j
            x, y = (16.5 - (25 - 1.5 * j), 36.8 - h) if front else (0, 45 - h)
            ax.add_patch(
                Rectangle((x - 5, y - 5), 10, 10, ec="white", fill=False, lw=1.1, ls=(0, (3, 1.6)))
            )
            bottom = -h - 6 - 10 * (1 - j)
            top = bottom + 150
            ax.set(xlim=(-35, 35), ylim=(bottom, top), aspect="equal")
            ax.axis("off")
            ax.text(0.5, 1.02, m, fontsize=11.5, color=sub, ha="center", transform=ax.transAxes)
            ax.text(
                0.5,
                -0.03,
                f"{inward.max():.3f} mm",
                fontsize=13.6,
                color=ink,
                weight="bold",
                ha="center",
                transform=ax.transAxes,
            )
        fig.text(
            0.182 + 0.318 * k,
            0.803,
            ("Daily   /   U14", "Vault   /   U14", "后盖   /   电池舱")[k],
            ha="center",
            fontsize=14,
            color=sea,
            weight="bold",
        )
    bar = fig.add_axes([0.05, 0.103, 0.45, 0.018])
    fig.colorbar(
        mpl.cm.ScalarMappable(norm=Normalize(0, 0.36), cmap=palette),
        cax=bar,
        orientation="horizontal",
        ticks=np.arange(7) * 0.06,
    )
    bar.tick_params(axis="x", colors=sub, labelsize=10)
    bar.set_frame_on(False)
    fig.text(0.535, 0.10, "各件全域最大向内位移，单位 mm。未减去装配偏差。", color=ink, fontsize=11.2)
    fig.text(0.535, 0.05, "只对比这三个按压位置，不代表极限承载能力。", color=sub, fontsize=10.8)
    save(fig, "pressure", dpi)


def pocket(dpi):
    fig = sheet(
        "白色内衬离灯多远，回光最强？", "格内为侧窗估算增量，单位 lx。两片垂直的理想漫反射面，反射率取 85%。十灯白色，以 2 mA 典型光强乘 12 / 255 作比较。"
    )
    with (ROOT / "verification/E1/pocket.csv").open(encoding="utf8", newline="") as f:
        cells = {
            (v["board"], v["profile"], float(v["clear_front"]), float(v["clear_side"])): float(
                v["lx_at_12"]
            )
            for v in csv.DictReader(f)
            if float(v["reflectance"]) == 0.85
        }
    require(len(cells) == 96, "pocket data")
    for k, profile in enumerate(("Daily", "Vault")):
        for j, m in enumerate(MODELS):
            x0, y0 = 0.106 + 0.474 * j, 0.537 - 0.359 * k
            ax = fig.add_axes([x0, y0, 0.374, 0.217])
            ax.set(xlim=(0, 6), ylim=(4, 0))
            ax.axis("off")
            ax.text(
                0,
                -0.76,
                m + "   /   " + profile,
                ha="left",
                va="center",
                fontsize=13.6,
                color=ink,
                weight="bold",
            )
            for i, f in enumerate([2, 5, 12, 25]):
                ax.text(-0.17, i + 0.5, str(f), ha="right", va="center", color=sub, fontsize=11.8)
                for a, s in enumerate([0.5, 2, 5, 10, 20, 40]):
                    if not i:
                        ax.text(
                            a + 0.5,
                            -0.26,
                            str(s),
                            ha="center",
                            va="center",
                            color=sub,
                            fontsize=11.8,
                        )
                    w = cells[m, profile, f, s]
                    c = (
                        warm
                        if w > 0.35
                        else (sea if w >= 0.18 else ("#B7DBD2" if w >= 0.06 else "#DDEBE6"))
                    )
                    ax.add_patch(Rectangle((a + 0.014, i + 0.026), 0.972, 0.948, fc=c, lw=0))
                    ax.text(
                        a + 0.5,
                        i + 0.50,
                        "<0.001" if w < 0.001 else f"{w:.3f}",
                        ha="center",
                        va="center",
                        fontsize=11.2,
                        color="white" if w >= 0.18 else ink,
                        weight="bold" if w > 0.35 else "normal",
                    )
            ax.text(6, -0.76, "侧面间距  /  mm", ha="right", va="center", fontsize=11, color=sub)
            ax.text(
                -0.89,
                2,
                "正面间距  /  mm",
                ha="center",
                va="center",
                fontsize=11,
                color=sub,
                rotation=90,
            )
    for i, (label, c) in enumerate(
        (("< 0.06", "#DDEBE6"), ("0.06 起", "#B7DBD2"), ("0.18 起", sea), ("超过 0.35 lx 试算目标", warm))
    ):
        x = [0.046, 0.164, 0.283, 0.398][i]
        fig.add_artist(Rectangle((x, 0.087), 0.022, 0.028, transform=fig.transFigure, fc=c, lw=0))
        fig.text(x + 0.03, 0.089, label, color=ink, fontsize=10.7)
    fig.text(0.959, 0.089, "只计外部反射。实际灯效、材料与光谱待测。", ha="right", color=sub, fontsize=11.2)
    save(fig, "pocket", dpi)


if __name__ == "__main__":
    import sys

    dpi = 90 if "--draft" in sys.argv else 153
    pocket(dpi)
    strength(dpi)
