"""Printable first-article maps. Coordinates are millimetres from the top left.

Call render() from plot.py after verifying board data. F projection is used in
the CSVs. The optical B view on paper is reflected about the vertical axis.
"""
from pathlib import Path
import os
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from shapely import box
from cad import component_map
from assembly import ReadBoard, require

INK = "#122B3A"
MUTED = "#3C5B68"
TEAL = "#006D6A"
SEA = "#E5F3F0"
COPPER = "#DEAF59"
ACCENT = "#C74418"
PALE = "#FFF0E3"
GHOST = "#D2E0E5"
WHITE = "#FFFFFF"
SMOKE = "#F2F6F7"
VIOLET = "#604198"
BOLD = "Helvetica-Bold"
REG = "Helvetica"
CN = "YaCJK"


def font_file():
    path = Path(os.environ.get("YAAR_CJK", "C:/Windows/Fonts/msyh.ttc"))
    require(path.is_file(), "Set YAAR_CJK to a readable Chinese TrueType font (TTF or TTC).")
    pdfmetrics.registerFont(TTFont(CN, str(path), subfontIndex=0))


class Sheet:
    def __init__(self, b, path):
        self.b = b
        self.parts = component_map(b.model)
        self.paper = Canvas(
            str(path), pagesize=(297 * mm, 420 * mm), invariant=1, pageCompression=1
        )
        self.paper.setTitle(f"YAAR {b.model}  /  {b.rev}  /  首件装配核对图")
        self.paper.setAuthor("YAAR")
        self.page = 0
        self.blocks = []

    def text(self, x, y, msg, size=9, ink=INK, face=None, align="left", rot=0, limit=None):
        # The anchor is the centre of the cap height.
        msg = str(msg)
        if face is None:
            face = REG if msg.isascii() else CN
        width = pdfmetrics.stringWidth(msg, face, size) / mm
        if limit is not None:
            require(width < limit, ("text width", msg, width, limit))
        p = self.paper
        p.saveState()
        p.translate(x * mm, (self.h - y) * mm)
        if rot:
            p.rotate(rot)
        p.setFillColor(HexColor(ink))
        p.setFont(face, size)
        draw = {"left": p.drawString, "center": p.drawCentredString, "right": p.drawRightString}[
            align
        ]
        draw(0, -size * (0.365 if face != CN else 0.335), msg)
        p.restoreState()
        return width

    def rule(self, x, y, u, v, ink=GHOST, stroke=0.22):
        p = self.paper
        p.setStrokeColor(HexColor(ink))
        p.setLineWidth(stroke * mm)
        p.line(x * mm, (self.h - y) * mm, u * mm, (self.h - v) * mm)

    def rect(self, x, y, w, h, bg=WHITE, stroke="", r=0, pen=0.22):
        p = self.paper
        if stroke:
            p.setStrokeColor(HexColor(stroke))
        if bg:
            p.setFillColor(HexColor(bg))
        p.setLineWidth(pen * mm)
        p.roundRect(
            x * mm,
            (self.h - y - h) * mm,
            w * mm,
            h * mm,
            r * mm,
            stroke=int(bool(stroke)),
            fill=int(bool(bg)),
        )

    def disc(self, x, y, r, fill, stroke="", pen=0.2):
        self.rect(x - r, y - r, 2 * r, 2 * r, fill, stroke, r, pen)

    def start(self, title, en, small=False):
        self.page += 1
        b = self.b
        self.w, self.h = (210, 297) if small else (297, 420)
        self.paper.setPageSize((self.w * mm, self.h * mm))
        x = 12
        self.rect(x, 11, 3, 8, ACCENT)
        self.text(x + 6, 15, "YAAR", 17, INK, BOLD)
        self.text(x + 27, 15, b.model, 17, TEAL, BOLD)
        self.text(x + (55 if b.rev in ("D2", "E1") else 49), 15, title, 15, INK)
        self.text(self.w - 12, 15, en, 9, TEAL, BOLD, "right")
        self.rule(x, 23, self.w - x, 23, INK, 0.45)
        self.rule(x, self.h - 18, self.w - x, self.h - 18, MUTED, 0.3)
        self.text(x, self.h - 11, "YAAR   /   " + b.model + "    REV " + b.rev, 9, INK, BOLD)
        self.text(x + 47, self.h - 11, "首板工程样件    /    名义尺寸 mm    /    实物待验证", 8.5, MUTED)
        self.text(self.w - x, self.h - 11, "0%d    /    03" % self.page, 9, TEAL, BOLD, "right")

    def title(self, y, n, name):
        self.text(180, y, n, 11, ACCENT, BOLD)
        self.text(189, y, name, 13, INK)
        self.rule(180, y + 5, 285, y + 5, INK, 0.32)

    def para(self, y, lines, x=180, gap=6.2, size=10, ink=MUTED):
        for i, line in enumerate(lines):
            self.text(x, y + gap * i, line, size, ink, limit=self.w - 12 - x)

    def block(self, x, y, w, h, ref):
        for r, g in self.blocks:
            require(
                not box(x - w * 0.5, y - h * 0.5, x + w * 0.5, y + h * 0.5).intersects(g),
                (r, ref, "label collision"),
            )
        self.blocks.append((ref, box(x - w * 0.5, y - h * 0.5, x + w * 0.5, y + h * 0.5)))

    def board(self, side, mid, cy, k=3, labels=True):
        b = self.b
        slim = b.rev in ("D2", "E1")
        scale = "2.5:1" if slim and b.h > 120 else "3:1"
        if labels and scale == "2.5:1":
            k = 2.5
        w, h = b.w * k, b.h * k
        ox, oy = mid - w / 2, cy - h / 2
        tx = lambda x: ox + (x if side == "F" else b.w - x) * k
        ty = lambda y: oy + y * k
        self.rect(ox, oy, w, h, SMOKE, INK, 3 * k, 0.33 if labels else 0.14)
        self.rect(mid - 13 * k, oy + 0.2, 26 * k, 3.6 * k - 0.2, PALE)
        defs = {r: p for r, p in self.parts.items() if "FB"[p.side] == side}
        # Lands and solder tails are located from the final PCB.
        for p in b.lands.values():
            if p.side != side and not p.dr:
                continue
            x, y = tx(p.x), ty(p.y)
            ww, hh = p.w * k, p.h * k
            r = min(ww, hh) / 2 if p.shape != "rect" else 0
            self.rect(x - ww / 2, y - hh / 2, ww, hh, COPPER, "", r)
        for p in b.holes:
            x, y = tx(p.x), ty(p.y)
            ww, hh = p.dr[0] * k, p.dr[1] * k
            self.rect(
                x - ww / 2,
                y - hh / 2,
                ww,
                hh,
                WHITE,
                MUTED,
                min(ww, hh) / 2,
                0.15 if labels else 0.08,
            )
        self.blocks = []
        for ref, c in defs.items():
            x, y, rot, _ = b.pos[ref]
            turned = b.rev == "E1" and ref == "J2"
            x = tx(x + (0.45 if turned else 0))
            y = ty(y + {"J2": 0 if turned else -0.45, "J3": 0 if slim else 0.45}.get(ref, 0))
            ww, hh = c.body[:2]
            if rot % 180:
                ww, hh = hh, ww
            ww *= k
            hh *= k
            pin = b.lands[ref + ".1"]
            px, py = tx(pin.x), ty(pin.y)
            is_tp = ref.startswith("TP")
            if is_tp:
                self.disc(x, y, ww / 2, WHITE, TEAL, 0.22 if labels else 0.12)
                self.disc(x, y, ww * 0.32, COPPER)
            elif ref == "J4":
                self.rect(x - ww / 2, y - hh / 2, ww, hh, "", VIOLET, 0.8, 0.2)
            else:
                body = (
                    TEAL
                    if ref.startswith(("U", "Q"))
                    else VIOLET
                    if ref.startswith(("J", "SW"))
                    else INK
                )
                if ref in ("F1", "F2", "D13", "L1", "L2", "D21", "D22", "D23"):
                    body = ACCENT
                if side == "B":
                    body = {
                        "D17": "#B3322B",
                        "D18": "#1856AD",
                        "D19": "#08754B",
                        "D20": "#A35B03",
                    }.get(ref, body if slim else INK)
                self.rect(x - ww / 2, y - hh / 2, ww, hh, body, "", min(ww, hh) * 0.09)
                if ref == "U1":
                    self.rect(x - ww / 2, y - hh / 2, ww, 3.3 * k, PALE)
                if slim and (turned or ref in ("U15", "J3") or c.pkg == "APFA2507"):
                    edge = x + ww * 0.50 * (1 if turned or ref == "J3" or x > mid else -1)
                    self.rule(
                        edge, y - hh * 0.38, edge, y + hh * 0.38, ACCENT, 0.55 if labels else 0.22
                    )
                elif ref in ("J1", "J2", "J3"):
                    edge = y - hh / 2 if ref == "J2" else y + hh / 2
                    self.rule(
                        x - ww * 0.34, edge, x + ww * 0.34, edge, ACCENT, 0.48 if labels else 0.18
                    )
                if ref == "L1":
                    self.rule(
                        x - ww * 0.32,
                        y + hh * 0.33,
                        x + ww * 0.32,
                        y + hh * 0.33,
                        WHITE,
                        0.65 if labels else 0.24,
                    )
            # Dot indicates electrical land 1; no artificial polarity on passives.
            if (
                ref.startswith(("U", "Q", "J"))
                or ref in ("D13", "D21", "D22", "D23")
                or (side == "B" and (not slim or ref.startswith("D")))
            ):
                self.disc(px, py, 0.21 * k, ACCENT, WHITE, 0.15 if labels else 0.08)
            if not labels:
                continue
            face = BOLD
            fontsize = 7.0
            lx, ly = x, y
            ink = WHITE
            ang = 0
            if is_tp:
                n = int(ref[2:])
                dx, dy = {
                    6: (-5.9, 0),
                    7: (0, 4),
                    8: (0, 4),
                    9: (0, 4),
                    10: (0, 4),
                    11: (0, 4),
                    12: (-6, 0),
                    13: (0, 4),
                    14: (0, 4),
                    15: (0, 4),
                    16: (-4.3, 5.2) if slim else (0, 4),
                }.get(n, (5.8, 0))
                if b.rev == "E1" and n in (14, 15):
                    dx, dy = (-5.9, 0) if n == 14 else (0, -3.8)
                if slim and n <= 5:
                    dx = -5.8
                lx += dx
                ly += dy
                ink = TEAL
            elif ref == "J4":
                ly -= 6
                ink = VIOLET
            elif side == "B" and ref.startswith("D"):
                if c.pkg == "APFA2507":
                    lx += 6.7 if x < mid else -6.7
                    fontsize = 7.4
                    self.disc(px, py, 0.19 * k, ACCENT, WHITE, 0.14)
                elif int(ref[1:]) <= 10:
                    lx += 11 if x < mid else -11
                    fontsize = 9.0
                    self.disc(x, y, 2.7, WHITE)
                    self.disc(x, y, 2.0, "#C7DFE1")
                    self.disc(px, py, 0.21 * k, ACCENT, WHITE, 0.15)
                else:
                    ly -= 7.3
                ink = INK
            elif ref in ("D11", "D12", "D14", "D15", "D16"):
                fontsize = 5.7
            elif ref.startswith(("R", "C")):
                ang = 90 if hh > ww else 0
                fontsize = 6.5 if len(ref) > 2 else 7.0
            elif ref in ("U11", "D13", "U15"):
                ang = 90
            elif ref in ("U1", "U4", "J1", "J2", "J3", "L1"):
                fontsize = 10.0
            elif ref in ("U6", "U7", "U9", "U10"):
                fontsize = 6.6
            if slim and k < 3 and not is_tp:
                fontsize *= 0.89
            if slim and ref == "D22":
                ang = 90
            size = pdfmetrics.stringWidth(ref, face, fontsize) / mm
            if ink == WHITE and size + 0.25 > (hh if ang else ww):
                # Extend dark background only across the component's own land span.
                tw, th = (ww, size + 0.37) if ang else (size + 0.37, hh)
                self.rect(x - tw / 2, y - th / 2, tw, th, body, "", 0.13)
            self.text(lx, ly, ref, fontsize, ink, face, "center", ang)
            a = size + 0.22
            z = 0.82 * fontsize / mm
            self.block(lx, ly, z if ang else a, a if ang else z, ref)
        if labels:
            self.text(mid, oy + 1.8 * k, "ANT    /    NO METAL", 8, ACCENT, BOLD, "center")
            for x in (ox, ox + w):
                for u in range(10, int(b.h), 10):
                    direction = 1 if x == ox else -1
                    self.rule(x, ty(u), x + direction * 1.55, ty(u), MUTED, 0.21)
            for u in range(10, int(b.h), 10):
                self.text(ox - 1.6, ty(u), u, 6.8, MUTED, REG, "right")
            self.text(
                mid,
                oy + h + 6,
                f"{b.w:g} x {b.h:g} mm    /    R3    /    {scale}",
                9,
                MUTED,
                BOLD,
                "center",
            )
        return tx, ty

    def scale_text(self):
        return "2.5:1" if self.b.rev in ("D2", "E1") and self.b.h > 120 else "3:1"

    def component_side(self):
        self.start("元件面装配图", "F    /    COMPONENT SIDE     +     " + self.scale_text())
        b = self.b
        self.board("F", 91, 210)
        self.title(32, "01", "从电子元件面观察")
        self.para(44, ["天线向上，USB-C 向下。贴装表按此面投影，", "左上角为原点。下方测试点表单位为毫米。"])
        self.disc(181.6, 60, 1.3, ACCENT)
        self.text(186, 60, "1 脚中心", 9)
        self.rect(213, 58.75, 4, 2.5, VIOLET)
        self.text(219, 60, "连接器与按键", 9)
        self.disc(253, 60, 1.3, COPPER, TEAL)
        self.text(257, 60, "测试点", 9)
        self.title(75, "02", "首件方向")
        for i, (key, text) in enumerate(
            [
                ("U1", "陶瓷天线端朝上，底面有内排焊点"),
                ("SW1 / 2", "从发光面看，左为 SW1，右为 SW2"),
                ("L1", "短划标记向下，接 2 脚 SW"),
                ("D21–23", "横放的色带向右，竖放的色带向下")
                if b.rev in ("D2", "E1")
                else ("D13", "色环向下，1 脚接 VMOT"),
                ("F1", "USB 侧，16 V，1206L075/16WR"),
                ("F2", "电池侧，6 V，1206L075SLYR"),
                ("J4", "左 HPLUS，右 HMINUS，两线都不能接地")
                if b.rev in ("D2", "E1")
                else ("J4", "左红右黑，黑线接 MOTOR_N"),
                ("U11", "首脚接 VBACKUP，检查方向"),
            ]
        ):
            y = 87 + i * 8
            self.text(180, y, key, 9, TEAL, BOLD)
            self.text(200, y, text, 9.5, INK, limit=85)
        if b.rev == "E1":
            self.text(180, 151, "U15", 9, TEAL, BOLD)
            self.text(200, 151, "感光面朝左，1 脚靠天线。保留遮光隔断。", 9.5, INK, limit=85)
        self.title(158 if b.rev == "E1" else 157, "03", "测点与烧录")
        xs = (181, 202, 263, 283)
        self.rect(180, 165, 105, 8, INK)
        for x, s, a in zip(xs, ["ID", "NET", "X", "Y"], ["left", "left", "right", "right"]):
            self.text(x, 169, s, 8.4, WHITE, BOLD, a)
        for i in range(1, 17):
            y = 169 + i * 8
            if i % 2 == 0:
                self.rect(180, y - 4, 105, 8, SMOKE)
            t = b.lands[f"TP{i}.1"]
            self.text(181, y, t.ref, 9, TEAL, BOLD)
            self.text(202, y, t.net, 9, INK, BOLD if i <= 5 else REG)
            self.text(263, y, f"{t.x:.2f}", 9, INK, REG, "right")
            self.text(283, y, f"{t.y:.2f}", 9, INK, REG, "right")
        if b.rev == "E1":
            t = b.lands["TP17.1"]
            require(t.side == "B", "TP17 side")
            self.text(181, 305, "TP17", 9, TEAL, BOLD)
            self.text(202, 305, t.net + "   (B)", 9, INK, REG)
            self.text(263, 305, f"{t.x:.2f}", 9, INK, REG, "right")
            self.text(283, 305, f"{t.y:.2f}", 9, INK, REG, "right")
        self.rule(180, 309 if b.rev == "E1" else 301, 285, 309 if b.rev == "E1" else 301, MUTED)
        self.para(
            315 if b.rev == "E1" else 310,
            [
                "TP1 只作目标电压参考，TP3 是地。",
                "TP2 / TP4 分别为 SWD 数据和时钟，TP5 复位。",
                "同时测 TP14 和 TP16，核实灯轨是否升压。",
            ],
        )
        self.title(337, "04", "上电前")
        self.rect(180, 346, 105, 38, PALE)
        self.para(
            353,
            [
                "先断电核对 J2 正负极和双温度探头。",
                "用电池模拟器和限流电源执行首板测试。",
                "不得短接温度保护、接入裸电芯或向测试点供电。",
                "贴装前核对器件批号、零角和料带方向。",
            ],
            184,
            7.5,
            9.4,
            INK,
        )
        self.paper.showPage()

    def optical_side(self):
        self.start("发光面装配图", "B    /    OPTICAL SIDE     +     " + self.scale_text())
        b = self.b
        tx, ty = self.board("B", 91, 210)
        self.title(32, "01", "从透明片方向观察")
        self.para(44, ["USB-C 仍在下方。图已左右翻转，坐标表按本图", "左上角读取。装配 CSV 仍以元件面为准。"])
        if b.rev in ("D2", "E1"):
            from slim_drawing import optical

            optical(self)
        else:
            self.c1_optics(tx)
        self.light_table()

    def c1_optics(self, tx):
        b = self.b
        self.title(67, "02", "D1 至 D10 共阳灯")
        # Pin labels are derived from the real B-side land positions.
        x, y = 233, 99
        self.rect(x - 18, y - 16, 36, 32, INK, "", 1)
        self.disc(x, y, 10, WHITE)
        self.disc(x, y, 7, "#BADADD")
        for i, (fn, t) in enumerate(
            [("K_RED", "R"), ("A", "VLED"), ("K_BLUE", "B"), ("K_GREEN", "G")], 1
        ):
            p = b.lands["D1." + str(i)]
            require(p.function == fn, (p.name(), p.function))
            dx = 1 if tx(p.x) > tx(b.pos["D1"][0]) else -1
            dy = 1 if p.y > b.pos["D1"][1] else -1
            bx, by = x + 13 * dx, y + 9 * dy
            self.rect(bx - 4, by - 4, 8, 8, ACCENT if i == 1 else COPPER, "", 0.8)
            self.text(bx, by, i, 11, WHITE if i == 1 else INK, BOLD, "center")
            self.rule(bx + dx * 5, by, bx + dx * 10, by, MUTED)
            self.text(
                bx + dx * 12,
                by,
                t,
                10,
                ACCENT if i == 1 else INK,
                BOLD,
                "left" if dx == 1 else "right",
            )
        self.rule(x + 13, y + 16, x + 18, y + 11, WHITE, 0.75)
        self.para(124, ["缺角在右下，1 脚为红色阴极。2 脚共阳。", "橙点标出 1 脚位置。点亮前先核对料带方向，", "随后用低亮度逐颗测红、绿、蓝。"])

    def light_table(self):
        b = self.b
        self.title(151, "03", "灯体中心坐标" if b.rev in ("D2", "E1") else "发光中心坐标")
        self.rect(180, 159, 105, 8, INK)
        xs = [181, 203, 245, 264, 283]
        for x, s, a in zip(
            xs,
            ["ID", "FUNCTION", "X (B)", "Y", "X (F)"],
            ["left", "left", "right", "right", "right"],
        ):
            self.text(x, 163, s, 8.4, WHITE, BOLD, a)
        for i, n in enumerate([*range(1, 11), 17, 18, 19, 20]):
            y = 163 + (i + 1) * 8.8
            key = "D" + str(n)
            x0, y0, _, s = b.pos[key]
            require(s == "B", key)
            label = f"RGB   {n-1:02d}" if n <= 10 else b.lands[key + ".1"].net
            if i % 2:
                self.rect(180, y - 4.4, 105, 8.8, SMOKE)
            self.text(181, y, key, 9, TEAL, BOLD)
            self.text(203, y, label, 9, INK, REG)
            for x, v in zip(xs[2:], [b.w - x0, y0, x0]):
                self.text(x, y, f"{v:.2f}", 9, INK, REG, "right")
        self.rule(180, 291, 285, 291, MUTED)
        self.para(
            300,
            [
                "按图右下起，先向上，再从左上向下依次编号。" if b.rev in ("D2", "E1") else "按图右上起，先向下，再从左下向上依次编号。",
                "设计导光窗时，使用 X (B) 和 Y。X (F) 供交叉核对。",
            ],
        )
        self.title(322, "04", "底部四颗指示灯")
        cols = ["#B3322B", "#1856AD", "#08754B", "#A35B03"]
        for i, t in enumerate(["红", "蓝", "绿", "琥珀"]):
            x = 191 + 27 * i
            self.rect(x - 2.2, 334, 4.4, 8, cols[i], "", 0.5)
            self.disc(x, 341.5, 1, ACCENT, WHITE)
            self.text(x, 349, "D" + str(17 + i), 9, INK, BOLD, "center")
            self.text(x, 356, t, 9, MUTED, CN, "center")
        self.para(369, ["四颗灯的阴极都朝下。D17 由充电芯片驱动。", "保留独立光窗，确认遮光后相邻颜色不串光。"])
        self.paper.showPage()

    def gauge(self):
        self.start("外形与线束核对", "1:1    /    FIT CHECK", True)
        b = self.b
        if b.rev in ("D2", "E1"):
            from slim_drawing import gauge

            gauge(self)
            return
        self.text(12, 31, "A4 纵向纸张。打印时选择实际大小，关闭缩放。先测下方标尺，再将裸板与孔位对齐。", 9.5)
        for s, m, t in [("F", 57, "F   /   元件面"), ("B", 153, "B   /   发光面")]:
            self.text(m, 41, t, 10, TEAL, CN, "center")
            self.board(s, m, 107, 1, False)
        self.rule(12, 174, 62, 174, INK, 0.28)
        for j in range(11):
            x = 12 + j * 5
            self.rule(x, 174, x, 171 if j % 2 == 0 else 172.5, INK, 0.24)
        self.text(66, 172.6, "50 mm", 9, INK, BOLD)
        self.text(
            198,
            172.6,
            f"{b.w:g} x {b.h:g}   /   R3   /   4 x NPTH 2.10   /   t 1.20",
            9,
            INK,
            BOLD,
            "right",
        )
        self.rule(12, 180, 198, 180, INK, 0.32)
        self.text(12, 187, "线束插座", 12, INK)
        self.text(198, 187, "按 F 面观察，先对照插壳的 1 脚记号，再用断电导通法查线。", 9, MUTED, CN, "right")
        self.rect(12, 194, 186, 8, INK)
        self.text(15, 198, "J2    /    电池包    4P    开口向上", 9, WHITE)
        self.text(108, 198, "J3    /    完整屏模块    8P    开口向下", 9, WHITE)
        info = [
            ["PACK+   保护包正极", "NTC1   充电温度探头", "NTC2   独立温度联锁", "PACK-   保护包负极"],
            [
                "3V3   受控屏电源",
                "GND   地",
                "DIN   数据输入",
                "CLK   时钟",
                "CS   片选",
                "DC   命令选择",
                "RST   复位",
                "BUSY   屏返回主板",
            ],
        ]
        for group, x in enumerate((12, 105)):
            for j, s in enumerate(info[group]):
                y = 206 + j * 7.4
                if not j % 2:
                    self.rect(x, y - 3.7, 93, 7.4, SMOKE)
                self.text(x + 3, y, j + 1, 9.4, ACCENT if j == 0 else TEAL, BOLD)
                self.text(x + 13, y, s, 9.5, INK)
        self.rect(12, 233, 90, 28, PALE)
        self.para(
            239,
            ["J2 的 1 脚在右，J3 的 1 脚在左。", "J2 限定制双探头保护包，严禁反接。", "J3 禁接裸屏。J4 黑线禁止接地。"],
            15,
            8,
            9.4,
            INK,
        )
        self.text(12, 270, "元件轮廓仅供定位。另核对连接器插拔、线束弯曲、电池膨胀余量和装壳后的天线性能。", 8.7, MUTED)
        self.paper.showPage()


def render(model, path):
    font_file()
    s = Sheet(ReadBoard(model), path)
    s.component_side()
    s.optical_side()
    s.gauge()
    s.paper.save()
