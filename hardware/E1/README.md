# E1 逐光 · 原尺寸侧灯与电子纸

从明亮的签售区走进放映厅，挂件还能用振动提示，但背包上的灯太亮会影响旁边的人。E1 把侧向环境光传感器、十枚 RGB 侧灯、四枚指示灯、200 × 200 裸屏、独立振动驱动和双温度联锁装进原卡投影。将电池转成横放后，两款 PCB 都比 D2 短了 14 mm。

**工程评审状态。** 以下数据来自设计文件、模型与自动检查。还没有实板、配套保护包、锂电或穿戴验证。仅限断电核对和受控台架评审。禁止混用旧版物料、壳体、夹具或固件。卡片尺寸依据见[资料索引](../../docs/01-产品调研与取舍.md)，实物、凸起和卡套仍需复尺。PCB 尺寸不含挂扣、外框、屏幕和电池。

| 通行证 | PCB，mm | 编辑 | 用料及接线 | 工厂复核 | 装配 |
|---|---|---|---|---|---|
| 明日方舟 AK50E | 50 × 100 | [工程](AK50E/AK50E.kicad_pro) · [原理图](AK50E/AK50E.kicad_sch) · [PCB](AK50E/AK50E.kicad_pcb) | [BOM](AK50E/BOM.csv) · [位置](AK50E/assembly.csv) · [引脚](AK50E/pins.csv) | [全套 ZIP](../prototype/AK50E-E1.zip) | [A1](../../output/pdf/AK50E-E1-schematic.pdf) · [A3/A4](../../output/pdf/AK50E-E1-assembly.pdf) |
| 终末地 EF47E | 47 × 120 | [工程](EF47E/EF47E.kicad_pro) · [原理图](EF47E/EF47E.kicad_sch) · [PCB](EF47E/EF47E.kicad_pcb) | [BOM](EF47E/BOM.csv) · [位置](EF47E/assembly.csv) · [引脚](EF47E/pins.csv) | [全套 ZIP](../prototype/EF47E-E1.zip) | [A1](../../output/pdf/EF47E-E1-schematic.pdf) · [A3/A4](../../output/pdf/EF47E-E1-assembly.pdf) |

[FE1 日用与收藏两套前框](../../mechanical/fe1.md)各有两种尺寸。按[断电装配卡](../../mechanical/assembly-fe1.md)用惰性量块核对 J2 退让、键帽、感光窗和屏托，先看[侧窗分解](../../docs/preview/fe1-port.png)及[回光试算](../../verification/E1/pocket.txt)。

## 从上到下核对首件

坐标均按 F 面观察，天线在上，USB-C 在下。下面的尺寸单位为 mm。B 面插图已翻转，贴装 CSV 始终使用 F 投影。

- 板顶 26 × 3.60 范围保留天线净空。U1 为 E73-2G4M08S1C。TP1 至 TP5 仍是目标电压参考、SWDIO、地、SWDCLK、复位。不得在 TP1 供电。
- **U15 用 VEML7700-TR 侧视型。** 感光面朝左边缘，1 脚朝天线。中心坐标 (1.80, 20.55)，感光轴高约 1.95。`-TT` 顶视型不适用。C48 为 100 nF。见 [Vishay 封装及电气规格](https://www.vishay.com/docs/84286/veml7700.pdf#page=10)。遮光隔断应分开侧灯与感光窗。不得将喷涂、黑墨、胶带覆到有效窗。
- J3 用 FH12-24S-0.5SH(55) 下接触座。GDEY0154D67 的排线从右插入，1 脚在下。来料验收、差分振动和高压测量按[前代裸屏用料说明](../D2/README.md#裸屏与软排线)执行。先断电并确认所有高压端已放电，再碰排线或打开锁扣。
- F 面预留横置保护包的 45 × 27 × 6.20 在役外廓，中心 (板宽/2, 板长−45)。这里已经计入在役尺寸限值。供应商仍需保证含封边、保护板、温感、容差与膨胀的包络，另行审核引线出口。没有可直接用的通用电芯型号。
- **J2 从右插入，从下往上依次为 1 PACK+、2 TS、3 NTC2、4 PACK−。** 与 D2 方向不同。仅接受经审核的单节 4.20 V 保护包和两枚相互独立的 10 kΩ、B3435 温度探头，各自回 4 脚。主板无反接容错保证。电路 DFM 核对空板上 6 mm 插拔行程。[FE1 装配复核](../../verification/E1/enclosure.txt)另查量块、插座与四根独立引线，还要用实物核对。断电、防止触碰带电端子并用假包排练。两路温度保护均不得旁路。
- **TP17 在 B 面。** J4 两焊点都为 C08-00A 线性振子差分输出，F 面看左 HPLUS、右 HMINUS。避免任何一端接地。U14 为高有效 TPS22917DBVR。TP17 没有额外防护，应用高阻探头观察使能与放电。

## 逐光需要解决什么

背包挂件可能被衣物遮住、转向强光，或被自己的侧灯照亮。把一帧照度直接映射到亮度，很容易反复变亮和变暗。设计按三个现场约束评审。

1. 本地手动亮度作为上限。光感只能降低自动输出。关灯、安静模式和保护事件有更高优先级。充电红灯由硬件驱动。
2. 环境判断要区分熄灯和发光时刻。传感器断线、饱和或遮挡都不能造成突然增亮。不得用照度推断人在何处或有没有佩戴。
3. 整机装壳后用外部照度计、固定光源及重复姿态测试。侧孔对方向敏感，不能宣称绝对照度计精度。[应用笔记第 17–19 页](https://www.vishay.com/docs/84323/designingveml7700.pdf#page=17)给出半灵敏度角约 ±55°。若光轴距离外窗为 d，名义净宽按 0.5 + 2d tan(55°) 估计，另加偏心和装配公差。小窗必须重新标定。

### 为什么加了十颗阻尼电阻

共享总线使用 3V3、100 kbit/s、外部上拉和高驱动开漏。[VEML7700 电气表](https://www.vishay.com/docs/84286/veml7700.pdf#page=2)给出的 I²C 输入低上限 0.4 V，恰与 [nRF52840 高驱动输出低电平规格](https://docs-be.nordicsemi.com/bundle/nRF52-Series-PS/raw/resource/enus/nRF52840_PS_v1.7.pdf#page=159)的上限相同。没有正的静态规格差额。不能把电阻模型外推为所有温度、批次和欠压下均有保证。

| 位置 | 取值 | 目的 |
|---|---|---|
| R2、R3 | 1.69 kΩ | 控制主总线下拉电流。在 3.38 V 和 0.4 V 下，最小电阻对应约 1.78 mA |
| R54、R58 至 R62 | 各 33 Ω | 主控、感光、时钟、运动、RGB、电量计六个 SDA 发送端分别串联 |
| R55 | 47 Ω | 控制器时钟端 |
| R56、R57、R63 | 各 68 Ω | 另一条总线仅连接 MCU 和 DRV2605L，保持 R52、R53 上拉到切换后的 HAP_V |

[提取器](../source/day_bus.py)从保存的 PCB 读取布线，按焊盘、过孔、支路和每约 6 mm 分段，保留各发送端的串联电阻和每个 IC 的负载。导出八个带 PCB 摘要的 `.inc`。每根主线使用 60 pF 电量计、4 × 12 pF 其他器件、20 pF 感光器余量，布线 0.2 pF/mm，另加过孔及最多 20 pF 探头等负载。U15 的引脚电容还没有厂商保证上限。每条线都需要复测。

为主总线选用了 [1.69 kΩ 上拉](https://www.yageogroup.com/component-documentation/download/specsheet/RC0603FR-071K69L)及 [33 Ω 数据阻尼](https://www.digikey.com/en/products/detail/yageo/RC0402FR-0733RL/726593)。在主板上控制器使用开漏高驱动，模拟一个 100 kbit/s 位。检查[全部数据](../../verification/E1/day_bus.csv)和[汇总](../../verification/E1/day_bus.txt)。两种板共 20 种发端与线的组合，720 组目标通过，14 组极值改细步长复验。60 组故障对照分别短接阻尼、附加 600 pF、把下拉等效电阻改成 330 Ω，都出现相应异常。

| 项目 | 目标工况所得极值 | 台架判定 |
|---|---|---|
| 稳态低电平 | 0.314 V | 每个端点须 ≤0.34 V，高电平 ≥0.70 × 逻辑电源 |
| 30–70% 边沿 | 上升 274.09 ns，下降 38.56 ns | 上升与下降均须 ≤300 ns，记录探头电容 |
| 全信号摆幅 | −0.075 至 3.403 V | 暂按 −0.25 至 min(供电+0.25, 3.6) V 筛查，各芯片更严限值优先 |
| 主时钟 | 按对称 5 µs 驱动窗口测量 | 核实低 ≥4.7 µs、高 ≥4.0 µs、数据建立及保持、重启、STOP 和间隔 |

这些波形来自分段 RLC 和电阻型下拉开关。抽样参数包括 12–133.4 Ω、3–75 ns、地偏移 ±5 mV 和漏电 ±8 µA。模型省略封装非线性、钳位、互感和串扰。短接时的负峰用于识别风险，实际幅度未定。按 [Vishay 第 3 页](https://www.vishay.com/docs/84286/veml7700.pdf#page=3)和总线上每个器件的限值验收。还要在每个从机应答、带线和拔线、LED 升压启动、电子纸刷新、振动启停时实测。实板判据未通过即停测，不通过更改判据来接受失败样机。

## 电源与台架边界

- [电源容差](../../verification/E1/electrical.txt)中普通 USB 入口按 90–100 mA，CC 满足条件后按 277.2–365.8 mA。充电设定约 201 mA，预充约 20 mA。[BQ24074](https://www.ti.com/lit/ds/symlink/bq24074.pdf#page=13)的 125 °C 芯片结温调节不能用于判定用户接触面安全。压力估算 0.636 W，若等效热阻 90 K/W，结温升约 57 K。JEDEC 热阻不代表装壳情况。先用电池模拟器、温阻箱、假负载和热电偶测量 U2、F1、F2、模拟包表面、USB 端及壳体接触面。需另行评定充电、整机温升和适用标准。禁止边佩戴边做试验。
- 保留[充电联锁](../../docs/02-电路依据与验证边界.md)与 U12、U13 的分工。NTC2 容差模型低温停充 3.63–12.75 °C，高温停充 32.63–42.23 °C。验证接错、开短路、掉电、热滞回和过渡态时直接测 CE、TS 和 T_OK。未验证传感器粘接、热滞后、包保护和温升。PG 仅表输入状态。
- [铜线](../../verification/E1/conduction.txt)按 60 °C、30/15 µm 铜厚、18 µm 孔壁、线宽再减 30 µm 计算。700 mA 电池馈线与回流支路估计 29.68 mV，未含平面。U14 到 U8 在 150 mA 下的铜线为 4.857 mV，未含开关。另读[三个地层的独立求解](../../verification/E1/copper.csv)及[走线与平面联合计算](../../verification/E1/pdn.txt)。两种算法中的共同路径不能重复加算。
- [切换负载](../../verification/E1/transfer.txt)和[振动上电](../../verification/E1/hap_supply.txt)覆盖 324 个目标交接工况、20 个故障对照及 216 组驱动上电参数。不能以电压未掉出阈值推断过流安全。屏 260 mA 加逻辑 40 mA 的假设已用尽 300 mA 输出预算。逻辑电流含传感器，灯、振动、刷屏须仲裁。
- [屏电路](../../verification/E1/paper.txt)为外部电路的独立应力激励。在 20.5 V 正轨上强加脉冲可越过设计上限。**禁止实板强制驱动 GDR**。仅用屏厂波形，先确认控制器闭环截止、所有高压端和断电放电。用差分探头，避免接地夹短路。
- LED 升压 VLED 估算 4.695–5.119 V。单色电流名义约 1.97 mA。光电二极管检查漏光、调光及 PWM 视频条纹。相机抗条纹、色温、频闪、射频、ESD、防汗和跌落均待实测。

## 图纸核验和复现

按[制板说明](../prototype/README.md)检查 1.20 mm 八层板、八个盘中填平盖孔、阻焊桥 0.10 mm、0.10 mm 钢网与 0.15 mm 线宽线距。每板 178 个电气封装，含 17 个测试点和一组 J4 线端。另有四个安装孔。机器贴装 160 位，F 与 B 面合计 554 个开口。H1–H4 非金属安装孔不得合并进贴装表。结果见 [KiCad](../../verification/E1/kicad.txt)、[拓扑](../../verification/E1/topology.txt)、[装配](../../verification/E1/assembly.txt)、[CAM](../../verification/E1/cam.txt)。

以下 Bash 命令以仓库根目录为起点。生成工具使用 Python 3、KiCad 10.0.9、ngspice 36、NumPy、SciPy、pyamg、sexpdata、Shapely、pypdf、ReportLab 和中文 TrueType 字体。`KICAD_CLI`、`SPICE` 与 `YAAR_CJK` 可指定各自的路径。重建、导出命令会替换对应版次文件，单纯核查不需要先重建。

```bash
export YAAR_HARDWARE_REV=E1
python hardware/source/check.py
python hardware/source/spacing.py
python hardware/source/topology.py
python hardware/source/verify.py
python hardware/source/assembly.py
python hardware/source/plot.py --check --faults
python hardware/source/day_bus.py --check
python engineering/capacitance.py
python engineering/electrical.py
python hardware/source/conduction.py
python hardware/source/copper.py
python hardware/source/pdn.py
python engineering/day_integrity.py
python engineering/paper.py
python engineering/hap_supply.py
python engineering/transfer.py
```

从布局源重建时先运行 `bash hardware/source/reroute_e1.sh` 和 `python hardware/source/verify.py --generate`，再生成装配表并执行 `python hardware/source/day_bus.py` 和 `python hardware/source/plot.py`。之后重跑上面全部检查。CAM 包时间戳、工具版本和浮点求解器可能引起哈希或小数末位变化。
