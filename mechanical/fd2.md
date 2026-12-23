# FD2　把灯挪到卡的两边

[明日方舟 AK50D 试装包](prototype/AK50D-FD2.zip) · [终末地 EF47D 试装包](prototype/EF47D-FD2.zip) · [断电装配卡](assembly-fd2.md) · [原大纸样](../output/pdf/YAAR-FD2-inserts.pdf) · [D2 主板](../hardware/D2/README.md)

![两款通行证的正面和电子纸面](../docs/preview/fd2-gallery.png)

卡上的金属箔、深色图案或双层印刷容易遮住正面灯。这里把十个独立的小窗放到卡外，即使卡片本身不透光，也能从左右两列看到提示。射频天线区仍不能有金属。四个状态灯留在 USB 旁，换画面不用拆电子舱。图来自实际 CAD，灯色、反光与背贴是效果示意。电子纸使用本地应用输出的单色图。

**目前只用于无电样件和工艺验证。** 显示玻璃、排线叠层、压接、线束、螺纹、涂层、公差与电池均未实测。首轮要用惰性替代物，特别检查 AK50D 的屏托下缘、EF47D 的马达黑线。后盖两侧有结构缝隙，不防汗、不防水。真机上电还受[电路与电池限制](../docs/02-电路依据与验证边界.md)约束。

## 选型

| 型号 | 卡片 | 主板 | 含按键和螺钉的标称外廓 | PA12、PC、PMMA 小计 |
|---|---|---|---|---|
| AK50D | 50 × 100 | 50 × 114 | 62.32 × 127.25 × 20.86 | 48.73 g |
| EF47D | 47 × 120 | 47 × 134 | 59.32 × 147.25 × 20.86 | 52.65 g |

单位 mm。质量由未攻牙打印体积、片材和十个棱镜估算，绝缘贴片按等效 PC 计。取 [PA12](https://formlabs.com/global/materials/tds/nylon-12-powder/) 0.99、[PC](https://solutions.covestro.com/en/products/makrofol/makrofol-de-1-1-060048_000000000000327075) 1.20、[PMMA](https://www.plexiglas.de/files/plexiglas-content/pdf/technische-informationen/211-1-PLEXIGLAS-GS-XT-EN.pdf#page=6) 1.19 g/cm³。未计入亚克力、衬纸、垫框、胶、键帽、紧固件、电子件、电池或挂绳。主框和后盖侧柱开有盲槽，相比开发中未减料的 FD2 试算分别去掉约 3.8 和 5.5 g 尼龙。

![每组从左到右为 FA2 与 FD2，左组明日方舟，右组终末地](../docs/preview/fd2-compare.png)

从左到右为 AK50 FA2、AK50D FD2、EF47 FA2、EF47D FD2。比 [FA2](fa2.md) 薄 5.32，约 20.3%。代价是两款外廓各长 11.70，组装裸屏也更精细。板长必须和卡片相同时选 C2。5.80 深的卡舱用 5.00 假卡、0.40 PET 边框与 0.15 衬纸做设计样件，装入后余量 0.25。实际卡厚、尖角、覆膜与挂件孔要先测。

## 包里有什么

各包有 50 个文件。一份彩色总装 STEP、八个单件 STEP 及对应 STL、两把排线成形工具 STEP、28 份 DXF、物料表、装配卡与摘要清单。导光柱共用一张 XZ 截面，沿 Y 方向 4.40。总装里的螺纹为配合外径，加工主框时取 `print` 文件夹的底孔版。工具用假膜试配，核对表面质量和退刀间隙后再决定材料与加工方式。

![从电子纸侧打开，两款屏托、振动座、回弯线束和电池占位，右为 AK50D 卡侧](../docs/preview/fd2-open.png)

[AK50D 分解图](../docs/preview/fd2-layers.png) · [EF47D 分解图](../docs/preview/fd2-guide.png) · [零件、干涉、行程及包内容回读](../verification/D2/enclosure.txt)

- 读入保存的 KiCad 板。AK50D 版 229 个物理包络，EF47D 版 231 个，各含 148 个表贴件、J4 引线和插接件。26,106 和 26,565 对组合先按外包盒剔除，再对 379 和 373 对求实体相交体积。检查不包含阻焊、锡角、热变形或实际走线松弛。
- 由卡侧安装状态窗，从板侧放入棱镜。主板、电子纸、马达支架和两枚键帽整体进入，屏托留出两个螺钉通道。用退开的电池插头和无电样块合盖。可能碰撞的窄相检查分别 8,450 和 8,662 次，最大步距 0.25。另测 99 个换卡姿态、两侧键各 13 个位置及 14.20 × 7.30 USB 包胶量规。不能代表任意端子、工具或实际装配力。
- 每包重新读回 STEP 的实体名称、数量、包络与体积。DXF 校验毫米单位、闭环数量与重新拉伸的体积。STL 逐件查水密、法向、单体及对向壁厚，抽样最低约 0.85。薄尖角、螺纹及曲面仍要实测。反例包括厚卡、偏插插头、超高电池、偏置棱镜、松垂挂带、过大批头、旧工具和受阻的退刀方向。

## 斜面与折弯

![左侧为单个侧灯的光路，右侧为两把工具支撑的排线与补强](../docs/preview/fd2-section.png)

### 光路

以 [APFA2507 数据页](https://www.kingbrightusa.com/images/catalog/SPEC/APFA2507LQBDSEEZGKC.pdf)和 [PMMA 折射率](https://www.plexiglas.de/files/plexiglas-content/pdf/technische-informationen/211-1-PLEXIGLAS-GS-XT-EN.pdf#page=6)为起点，按 65° 半强角余弦幂点源、非偏振 Fresnel 反射、抛光界面、每次反射 1% 损失、体衰减 0.001/mm 建模。PCB 遮挡以及出口前 0.32 的护栏均按吸光面筛掉部分射线。入口接到的光还会从侧壁逃逸。

[计算记录](../verification/D2/lightguide.txt)和 [逐组数据](../verification/D2/lightguide.csv)比较 54 组几何及三个发光点，再以 384 个参数角点、参考与失败工况共约 1540 万条射线复核。分母均为模型向外半球的总功率。

| 情况 | 入口耦合 | 正面出口 | 正面 30° 内 |
|---|---|---|---|
| 43° 干燥斜面 | 55.93% | 28.54% | 12.54% |
| 45° 干燥斜面 | 55.93% | 28.33% | 13.41% |
| 43° 斜面外为水 | 55.93% | 3.99% | 0.41% |
| 43° 斜面外为折射率 1.46 的胶 | 55.93% | 0.028% | 0.007% |

实际采用 43°。计入折射率低到 1.48 和斜面正偏 1°，轴线超过全反射临界角的余量约 3.49°，较偏向正视亮度的最高评分方案让出约 2.30% 综合分。384 个角点在 30° 内的输出为 8.72%–14.85%。增加到四倍采样时，指定参考和弱光组的四项功率分数最大变化 0.000272。绝对亮度、颜色、邻窗串光、手摸、污渍、成形应力和加工粗糙度需实测。**只允许在短舌下粘接，避免胶进入斜面。**

### 显示器

- 对照 [GDEY0154D67 第 7 页](https://static-cdn.m5stack.com/resource/docs/products/core/AirQ/GDEY0154D67%281%29.pdf#page=7)和 [FH12 图纸](https://s3.amazonaws.com/snapeda/datasheet/FH12-24S-05SH-55-_Hirose_Electric_Co_Ltd.pdf#page=3)。从 F 面看，屏图逆时针旋转 90°，金手指 1 脚靠 USB。9.6 从装好后的玻璃上边量至 24 脚侧。0.14 是像素间距，膜厚暂按 0.12。以装好后板宽中心为 X=0。原玻璃中心 X=−2.00 时，玻璃出口直段只有 0.860。按[屏厂折弯建议](https://www.good-display.com/news/80.html)留 1.0–1.5，将中心移到 (−2.70, 23.00)，有效区中心移到 (−5.46, 23.00)。
- 长 14.30 的排线分为底直段 6.670、两段中性线 R1.55 的 90° 弧、垂直直段 1.550 和玻璃边直段 1.210。宽度变化落在中间直段。补强后还剩约 0.670。参考 [Würth 柔板设计表](https://www.we-online.com/files/pdf1/design-rules-pureflex-cbt-en.pdf)用 10 倍膜厚做初筛。供应商要确认实际铜层、胶、单次装配、弯曲方向和半径。此处不能外推到动态弯折。
- [定位试算](../verification/D2/flex.txt)取 11 个参数的两端值。宽范围 2,048 组只有 588 组能调整到窗口内。缩小收料范围后，固定中心可接受 1,904 组，逐件定位可接受 2,048 组。**参数角点不代表生产良率**。对每片运行 [flex.py](side/flex.py) 提供的全量尺寸选项。实际宽度、补强、触点厚度、外露长度和锁紧还要满足[连接器收料条件](../hardware/D2/README.md#裸屏与软排线)。
- 从平面插入，玻璃边的拉片包络会碰 SW1。取 55° 预成形、4.80 水平行程，闭锁后继续成形。夹具留有两把分离工具。1,251 个角度姿态中旧下工具柄最靠近拉片时仅剩 0.005，退让 0.36 后，扣除角步长误差约剩 0.349。上工具必须先退，EF47D 的下工具要先上抬，直接抽出会压到 R6 和 C4。演练步骤见[装配卡](assembly-fd2.md)。

## 两束独立的线

1. [SH 系列](https://www.jst-mfg.com/product/pdf/eng/eSH.pdf)按无凸耳 SHR-04V-S 和 SSH-003T-P0.2-H 预留。选线以 [DESCAFLEX ETFE UL 1558](https://www.desca.ch/assets/content/documents/products/en/Products/ENG/DESCAFLEX_ETFE_UL-1558_e.pdf) 30 AWG 多股线的外径为参考，入选上限 0.50。用四条独立恒长路径、半径 3.36 的回弯消化 4.00 插拔。两款最长路径分别约 35.15、33.65，不含端子、剥线与保护板内部长度。按各弧和直线间距不超过 0.014、251 个行程姿态采样，扣除采样间隙后导线表面间最少 0.147。必须另验耐弯、温升、拔出力与接点压降，不能按此把线扎死。
2. [C08-00A](https://www.precisionmicrodrives.com/datasheets/C08-00A%20-%20datasheet%20-%20002.pdf#page=3)独立固定在左侧小支架，拆后盖不会带动马达。按[安装指导](https://www.precisionmicrodrives.com/ab-007)避开导线和活动区。原厂引线根部出线尺寸不全，暂假定 Ø0.45，红黑两线最小曲率半径抽样约 1.83 和 3.09，EF47D 黑线距电池仅 0.365。换线或马达替代需重新检查。不满足应力释放和绝缘时必须停装。

## 用假件确认后盖形变

![两版后盖共六种按压力点及细网格位移](../docs/preview/fd2-pressure.png)

[网格与载荷](side/static_mesh.py) · [复核程序](side/static_results.py) · [结果摘要](../verification/D2/structure.txt) · [60 组工况](../verification/D2/structure.csv)

按[同系列静载方法与材料来源](analysis/README.md)，从 STEP 构造 Gmsh 二阶直边四面体，CalculiX 逐工况单线程求解。PA12 试算 E=1500 MPa、泊松比 0.36。后盖取 2.10、1.55、1.18 三档网格，分别以边沿或螺帽座约束 Z，10 N 分别施加于镜片环和两处约 10 × 10 面积。镜片单独按厚 1.20、边长 34.02、四边简支的 PC 薄板估算，在 8 × 8 中心区加载 10 N。挂点截面在 Y=16.50 固定，20 N 拉带居中或偏右。马达座以两个帽座夹紧，向内 1 N 或在偏侧向外 1 N。各载荷均为项目内的比较量。

60 组反力最大不平衡 1.41 × 10⁻¹¹ N，网格与 CAD 体积差最大 0.670%。末两档位移变化小于 1.6%。下表扣除相应区域最大变形和假定的 0.24 装配误差。显示镜片另扣厚端 0.05，马达顶部叠加支架位移。

| 剩余净空，mm | AK50D | EF47D |
|---|---|---|
| 电池顶部 | 0.339 | 0.398 |
| 电池线束顶部 | 0.614 | 0.669 |
| 振动座上方 | 0.219 | 0.250 |
| 振动座固定脚侧边 | 0.186 | 0.193 |
| 玻璃到后盖内边 | 0.413 | 0.443 |
| 显示面到镜片 | 1.148 | 1.178 |

静态推算不覆盖螺纹拔出、吸水、疲劳、共振、线缆翘起、残余应力、跌落、人体安全或真实电池载荷。先给空壳与惰性块做压力接触记录，测间隙、残余挠度和搭接痕。不可把这组数当作额定抗压或挂绳承重。

## 从源码复核

采用 [CAD 依赖](requirements.txt)。网格与图表另装 gmsh 5.0.0、matplotlib 3.11.2。光学计算用 C++17，静力使用 [CalculiX](https://www.dhondt.de/ccx_2.17.pdf) 的 ccx。下例从仓库根执行，网格与成图可在 Windows 完成，光学与求解可在 WSL 完成。设置 CCX 环境变量可选择二进制文件。

```sh
python mechanical/side/flex.py
python3 mechanical/side/rays.py
python mechanical/side/archive.py --check
python mechanical/side/static_mesh.py
python3 mechanical/analysis/run.py -j 3 .work/fd2-fem/*_*.inp
python mechanical/side/static_results.py --publish
python mechanical/preview/section.py
```

不加 `--check` 会重新生成两包与报告，另加 `--preview` 生成 Blender 输入。安装浏览器试验台依赖后运行 `python mechanical/preview/export.py` 取得应用图案，再用 Blender 4.3 执行 `blender --background --factory-startup --python mechanical/preview/fd2_view.py -- --view gallery open layers guide --width 2180 --samples 64 --publish`。`compare` 还需要先生成 FA2 预览几何。色彩与亮度实测另做。
