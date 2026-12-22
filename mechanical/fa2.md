# FA2　减薄版与首件验证

[明日方舟 AK50](prototype/AK50-FA2.zip)　[终末地 EF47](prototype/EF47-FA2.zip)　[装配卡](assembly-fa2.md)　[干涉与文件验证](../verification/enclosure-fa2.txt)　[静载计算](../verification/structure.txt)　[原型主板 C1](../hardware/prototype/README.md)

![两种卡的正反面工程渲染](../docs/preview/fa2.png)

挂一整天，最先影响使用感的是厚度、晃动和换卡时是否要拆电池。FA2 保留整块 C1、微雪 1.54 英寸黑白 V2 模块和电池仓，用沉入式旋扣、薄片、分段护边和有加强筋的后盖减轻负担。盖子仍由底槽和两个旋扣保持。装配用假卡、假电池和等高件先试，样品尚未实物验证。

## 怎么选

| 款式 | 名义卡宽 × 高 | 外廓宽 × 高 × 厚，含按键和螺帽 | PA12 加 PC 估算 | 相同材料减重 |
|---|---|---|---|---|
| AK50 FA1 | 50 × 100 | 62.32 × 117.80 × 32.46 | 69.77 g | 基准 |
| AK50 FA2 | 50 × 100 | 62.32 × 115.55 × 26.18 | 50.11 g | 19.66 g |
| EF47 FA1 | 47 × 120 | 59.32 × 137.80 × 32.46 | 75.81 g | 基准 |
| EF47 FA2 | 47 × 120 | 61.50 × 135.55 × 26.18 | 53.58 g | 22.23 g |

单位 mm。按未攻牙尼龙打印件和三件 PC 片材的解析体积，取 [Formlabs PA12](https://formlabs.com/global/materials/tds/nylon-12-powder/) 0.99 g/cm³ 和 [Covestro PC](https://solutions.covestro.com/en/products/makrofol/makrofol-de-1-1-060048_000000000000327075) 1.20 g/cm³。密度用作估算基准。**未计通行证、垫纸、垫框、TPU 键、紧固件、胶、电子件、挂带和电池**。两款厚度均减少 6.28 mm，约 19.3%。EF47 为让开电池角部和螺座，最宽处增加 2.18 mm。

![同一视角的侧面比较](../docs/preview/fa2-profiles.png)

从左至右是 AK50 FA1、AK50 FA2、EF47 FA1、EF47 FA2。两代的主体、盖片、螺钉与垫框分别配套，勿混装。扩散片上方可用深度从 6.40 降到 5.80。带膜卡最厚处为 5.00，配 0.15 垫纸与 厚 0.40 的垫框时，厚度余量为 0.25。按 0.15 垫纸和至少 0.20 余量计算，**FA2 去掉垫框后理论上限 5.45**，还要扣掉尺寸链误差。厚卡、凸起明显或终末地收纳袋很窄时先核对 [FA1](README.md)。PA12 样件需按实物二次精修，盖片保持力、亮度均匀性和 RF 需实测。

![AK50 的前盖、样卡、灯板、线束、支架与背盖](../docs/preview/ak50-fa2.png)

## 八根线为什么不等长

![从元件面查看两款屏线，左 AK50，右 EF47，隐藏后盖与屏](../docs/preview/fa2-wires.png)

图中颜色只区分路径。J3 端间距 1，P1 端假设间距 2，两个端子面朝同一方向。屏线要从右边绕到中间。最左边的线比最右边多走约 17～18 mm，统一剪成等长会在右边堆出余线。两端分别直出 1.20 和 0.90 后转弯。每根的中心线长度见 ZIP 的 parts.csv 和[复核记录](../verification/enclosure-fa2.txt)。**长度不包括压接、插头内埋深和装配余量**，进入转弯前所需的自由段须由端子厂确认。

1. [黑白 V2 实拍](https://www.waveshare.com/1.54inch-e-Paper-Module.htm)的器件面朝人且插座向左时，自上而下是 BUSY 到 VCC。将插座朝 USB，再翻到电子纸面，左侧为 VCC。按[微雪原理图 P1](https://www.waveshare.net/w/upload/5/5b/1.54inch_e-Paper_Schematic.pdf)与 [J3 定义](../docs/06-贴装复核与接线.md)逐号校通。模块厂、版本、插头锁止和贴装朝向都要以实物复核。
2. [SH 压接端子](https://www.jst-mfg.com/product/pdf/eng/eSH.pdf)与 [PH 小线径端子 SPH-004T-P0.5S](https://www.jst.com/wp-content/uploads/2021/08/ePH-new.pdf#page=2)有 30 AWG 的交集。按 [TE 55/9952-30-7](https://www.te.com/en/product-CD59083001.html)标称外径 0.61、19 股作选线参考。模型要求实际绝缘直径不超过 0.65。材质、压接刀模、拔出力与弯折需厂商认可。PH 为配合包络，不能用间距判断兼容，优先核对微雪配套线和壳。
3. [线形计算](source/strands.py)从一根居中、七根环绕的截面出发，允许松排线在过渡区分开。联合调整曲率、芯间距和两端位置。用每个三次样条区间内加速度、跃度的界限计算半步弧长与曲率界限，两线各扣除线半径及采样余量。静态模型保留八个独立扫掠实体。插接动作以五块包络覆盖，并验证各姿态下每根线在区域内。
4. 终末地屏幕在插接时需要抬高 1.50 避开 L1，每 0.25 检查一次，七个姿态同一根线的计算长度差最大约 0.0013。线间最小保守余量只有 0.014，描述的是理想布置。**不能当作量产公差**。无套管、无捆扎，实物仍需用端子样条确认绝缘磨损、线刚度、余线容积、压痕和实际最小弯曲半径。严禁照图对压接出口急折或拉紧。[JST 操作注意事项](https://www.jst-mfg.com/precaution/eP-Handling.pdf#page=2)

## 受力、验收与复现

见[静载边界和无电试验](analysis/README.md)。两种对照工况分别向背面显示窗和电池仓施压。螺钉座由六个改为八个，后盖用台阶承受镜片压力。新布局避开电池和玻璃的直接承载区，所有零件应按同一代图纸加工。

使用 [CAD 环境](requirements.txt)，从仓库根运行以下命令。第一条只读检查已提交的两个包，第二条重建两包和渲染输入。正常复现直接读取 [AK50](paths/AK50.json) 和 [EF47](paths/EF47.json) 的控制点。需要调整选线或路径时才运行第三条，更新后重建并再次检查。源文件和控制点哈希在 manifest.json 中校验。

~~~sh
python mechanical/source/package.py --design FA2 --check
python mechanical/source/package.py --design FA2 --scene
python mechanical/source/strands.py --solve
~~~

沿用 FA1 的应用贴纸和导出步骤。Blender 命令在脚本参数中加 --design FA2。--view 可选 gallery、profiles、layers 或 wires。profiles 会同时读两代模型。
