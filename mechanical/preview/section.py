"""Draw two 1:1 aspect sections from source coordinates and six static fields."""
import sys, math
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "side"))
from static_results import read, ROOT, np, require
from layout import Side, GUIDE
from fold import bend
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon, FancyBboxPatch
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.font_manager import fontManager
from shapely.geometry import LineString

OUT = ROOT / "docs/preview"
ink = "#102c35"
sub = "#415e62"
sea = "#197d7c"
hot = "#cd4b17"
cream = "#f3f6f4"
light = "#dce9e6"


def start(title, subheading):
    fonts = {f.name for f in fontManager.ttflist}
    family = next(f for f in ("Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC") if f in fonts)
    plt.rcParams["font.family"] = family
    fig = plt.figure(figsize=(13.9, 7.8), facecolor=cream)
    fig.text(0.04, 0.915, title, fontsize=23, color=ink, weight="bold")
    fig.text(
        0.959,
        0.924,
        "YAAR     /     D2     +     FD2",
        ha="right",
        fontsize=13,
        color=sea,
        weight="bold",
    )
    fig.text(0.041, 0.865, subheading, fontsize=12.5, color=sub)
    return fig


def pressure():
    fig = start("按压位置与后盖变形", "螺钉座支承，白色虚线标出 10 N 施力处。六张图采用相同色标，下方数值为各自最大向内位移。")
    palette = LinearSegmentedColormap.from_list(
        "shrink",
        ["#152e45", "#12556c", "#068887", "#63bea5", "#c3d583", "#f8c169", "#ec7140", "#a62c2b"],
    )
    for k, case in enumerate(("lens", "cell", "side")):
        for j, m in enumerate(("AK50D", "EF47D")):
            num = 2 * k + j
            ax = fig.add_axes([0.021 + 0.16 * num, 0.214, 0.16, 0.554])
            result, n, tr, d, _ = read(m, "back", 1.18, "bolt", case, True)
            pts = n[tr]
            normals = np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0])
            visible = tr[(normals[:, 2] > 1e-6) & (np.ptp(pts[:, :, 2], axis=1) < 1e-6)]
            require(n[visible, 2].min() > 7.60, "surface")
            tris = visible[:, [[0, 3, 5], [3, 1, 4], [4, 2, 5], [3, 4, 5]]].reshape(-1, 3)
            ax.tripcolor(
                n[:, 0], n[:, 1], tris, d, cmap=palette, vmin=0.0, vmax=0.34, shading="gouraud"
            )
            H = 114 + 20 * j
            a = 25 - 1.5 * j
            X, Y, r, rounding = {
                "lens": (-5.46, -23.0, 16.17, 1.3),
                "cell": (5.0, 50.3 - H, 5.0, 0.5),
                "side": (5.55 - a, -61.2, 5.0, 0.5),
            }[case]
            ax.add_patch(
                FancyBboxPatch(
                    (X - r, Y - r),
                    2 * r,
                    2 * r,
                    boxstyle=f"round,pad=0,rounding_size={rounding}",
                    ec="white",
                    fill=False,
                    lw=1.0,
                    ls=(0, (3, 2)),
                )
            )
            ax.set_xlim(-36, 36)
            ax.set_ylim(-140 if j else -130, 10 if j else 20)
            ax.set_aspect("equal")
            ax.axis("off")
            ax.text(0.5, 1.00, m, fontsize=11.5, color=sub, ha="center", transform=ax.transAxes)
            ax.text(
                0.5,
                -0.04,
                "%.3f mm" % result["max_mm"],
                fontsize=14.2,
                color=ink,
                weight="bold",
                ha="center",
                transform=ax.transAxes,
            )
        fig.text(
            0.181 + 0.32 * k,
            0.795,
            ("镜片座", "电池中央", "振动座")[k],
            ha="center",
            fontsize=14.5,
            color=sea,
            weight="bold",
        )
    bar = fig.add_axes([0.121, 0.102, 0.525, 0.018])
    import matplotlib as mpl

    fig.colorbar(
        mpl.cm.ScalarMappable(norm=Normalize(0.0, 0.34), cmap=palette),
        cax=bar,
        orientation="horizontal",
        ticks=[0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.34],
    )
    bar.tick_params(axis="x", colors=sub, labelsize=10)
    bar.set_frame_on(False)
    fig.text(0.042, 0.101, "位移  mm", color=sub, fontsize=11)
    fig.text(0.69, 0.117, "线弹性模型   /   PA12   /   细网格 1.18 mm", color=ink, fontsize=11.1)
    fig.text(0.69, 0.072, "单项比较载荷，未计冲击、翘曲、接触与蠕变。", color=sub, fontsize=10.4)
    fig.savefig(OUT / "fd2-pressure.png", dpi=160)
    plt.close(fig)


def sections():
    fig = start("一块卡片，两条需要留空的路径", "X 向右，Z 向上。左图从主板右缘量起，右图从板宽中心量起。各截面保持等比例，单位为 mm。")
    u = Side("AK50D")
    t, p = u.tail, u.path

    def canvas(x, w, xlim, ylim):
        ax = fig.add_axes([x, 0.152, w, 0.62])
        ax.set_facecolor("#fff")
        ax.set_xlim(*xlim)
        ax.set_ylim(*ylim)
        ax.set_aspect("equal")
        for s in ax.spines.values():
            s.set_color("#dae3e2")
        ax.grid(alpha=0.16)
        ax.tick_params(colors=sub, labelsize=9, length=0, pad=6)
        ax.set_axisbelow(True)
        return ax

    def rect(x, y, w, h, col):
        ax.add_patch(Rectangle((x, y), w, h, fc=col, ec="none"))

    def label(x, y, s, color=sub, align="left", sz=11):
        ax.text(x, y, s, color=color, ha=align, va="center", fontsize=sz)

    def pointer(a, b, c=hot):
        ax.annotate(
            "",
            xy=b,
            xytext=a,
            arrowprops=dict(arrowstyle="-|>", lw=1.7, color=c, shrinkA=0, shrinkB=0),
        )

    fig.text(0.071, 0.796, "01    单个侧灯的导光柱", fontsize=14.3, weight="bold", color=sea)
    fig.text(0.463, 0.796, "02    GDEY0154D67 与 FH12 连接器", fontsize=14.3, weight="bold", color=sea)
    ax = canvas(0.04, 0.372, (-4.86, 7.40), (-11.16, 0.91))
    rect(-5, -1.2, 5.0, 1.2, ink)
    label(-4.48, -0.60, "主板  1.20", "#ffffff")
    rect(-1.5, -1.90, 1.0, 0.70, "#f9ae47")
    label(-1.75, -1.70, "侧灯", ink, "right")
    rect(4.61, -10.57, 1.04, 10.57, "#a7b7b7")
    rect(0.72, -9.6, 0.92, 6.93, "#a7b7b7")
    rect(-4.86, -3.80, 5.59, 0.90, "#a7b7b7")
    rect(-2.0, -4.20, 2.26, 0.40, "#f6cc84")
    rect(-4.86, -4.35, 4.81, 0.15, "#8f989a")
    rect(-4.86, -9.35, 4.86, 5.0, "#d9e4e4")
    rect(-4.86, -10.35, 6.18, 0.75, "#b5d4da")
    label(-4.48, -6.58, "卡片   5.00", ink)
    label(-4.48, -9.97, "PC 盖片", ink)
    rect(0.8, -2.67, 0.79, 0.15, hot)
    ax.add_patch(Polygon(GUIDE.points, closed=True, ec=sea, fc="#aae6dd", lw=1.4))
    label(-4.48, -2.53, "只贴短舌底面", hot)
    pointer((-0.42, -2.53), (1.06, -2.62))
    pointer((-0.50, -1.55), (2.70, -1.55))
    z = math.radians(2 * GUIDE.angle)
    pointer((2.70, -1.55), (2.70 + (10.16 - 1.55) / math.tan(z), -10.16))
    label(3.92, -0.03, "43°  斜面", ink)
    pointer((4.68, -0.38), (3.69, -2.14), ink)
    label(3.24, -10.75, "向外出光", hot, "center")
    ax = canvas(0.445, 0.52, (8.35, 21.5), (-1.25, 7.60))
    rect(8.35, -1.2, 13.17, 1.20, ink)
    label(8.72, -0.60, "主板  /  F 面", "#fff")
    rect(8.44, 0, 6.46, 2.0, "#cad9dd")
    rect(10.50, 0.52, 4.40, 0.38, "white")
    label(8.78, 1.42, "J3   底接触", ink)
    rect(t.tip_x, t.tip_z + t.film / 2, t.stiff, t.tip_thickness - t.film, "#c67728")
    label(12.19, 0.19, "补强 6.00", hot, "center", 10)
    rect(8.35, 4.7, p.edge - 8.35, 1.1, "#253b43")
    label(8.78, 5.24, "电子纸玻璃    1.10", "white")
    mid = t.tip_x + p.base
    arc = np.linspace(0, math.pi / 2, 201)
    x = mid + t.r * np.sin(arc)
    z = t.r * (1 - np.cos(arc))
    upper = list(zip(x, t.edge_z - z))
    lower = list(zip(x, t.tip_z + z))
    track = [(t.tip_x, t.tip_z), *lower, *upper[::-1], (p.edge, t.edge_z)]
    film = LineString(track).buffer(t.film / 2, cap_style="flat")
    ax.add_patch(Polygon(np.array(film.exterior.coords), closed=True, fc=hot, ec=hot, lw=0.25))
    for top in (True, False):
        radius = t.r - t.film / 2
        xx = mid + radius * np.sin(arc)
        yy = t.edge_z - t.r + radius * np.cos(arc) if top else t.tip_z + t.r - radius * np.cos(arc)
        split = (t.edge_z + t.tip_z) / 2 + (0.22 if top else -0.22)
        poly = [(mid, split), *zip(xx, yy), (xx[-1], split)]
        ax.add_patch(Polygon(poly, closed=True, fc="#84cfc6", ec=sea, lw=0.8))
    label(8.8, 6.73, "玻璃边直段 1.210", ink)
    pointer((13.40, 6.71), (16.46, 5.39), ink)
    label(8.8, 3.68, "两段 90°   /   R 1.55", sea)
    label(8.8, 2.90, "两把工具分开抽出", sea)
    pointer((14.55, 3.65), (17.73, 4.01), sea)
    pointer((14.55, 2.9), (17.73, 2.07), sea)
    label(19.02, 6.59, "过渡区", hot, "center")
    pointer((19.36, 6.15), (18.86, 3.16))
    label(20.02, 0.52, "插入", hot, "center")
    pointer((20.87, 0.95), (19.29, 0.95))
    fig.text(0.041, 0.045, "光线只画轴线。斜面和长臂保持空气，避免包胶。", fontsize=10.8, color=sub)
    fig.text(0.457, 0.045, "膜厚假设 0.12。先测来料，在等厚假排线上确认半径和工具路径。", fontsize=10.8, color=sub)
    fig.savefig(OUT / "fd2-section.png", dpi=158)
    plt.close(fig)


if __name__ == "__main__":
    sections()
    pressure()
