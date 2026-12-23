# D2 · 侧光与裸屏主板

**D1 维持停板。** [旧版停板记录](https://github.com/OrangeMoon-Culture/YAAR/commit/06cb287)中的文件不得混入 D2。D2 已将振动支路独立供电并重分配引脚，详见[设计和测试边界](../../docs/09-D2振动与裸屏.md)。

挂件转身时侧边容易撞到背包。D2 取消独立显示模块、排母与整束屏线，把显示升压电路、侧灯和差分振动驱动直接做在主板上。底部单独留下状态灯和充电口，不用在收藏卡上打孔。更换卡片无需插拔裸屏。

**D2 是工程评审样件。** 制造文件已生成，实际屏批次、接插件公差、升压波形、LRA 振动、温升、射频和电池包均未上台架。量产和佩戴测试尚未放行。全程使用限流台源和电池模拟器，接触 FPC 前断电并确认所有高压节点残压。

| 版本 | 对应卡本体 | PCB | 可编辑 KiCad | 数据 |
|---|---|---|---|---|
| AK50D | 明日方舟 50 × 100 | 50 × 114 | [工程](AK50D/AK50D.kicad_pro) · [原理图](AK50D/AK50D.kicad_sch) · [PCB](AK50D/AK50D.kicad_pcb) | [物料](AK50D/BOM.csv) · [坐标](AK50D/assembly.csv) · [引脚](AK50D/pins.csv) |
| EF47D | 终末地 47 × 120 | 47 × 134 | [工程](EF47D/EF47D.kicad_pro) · [原理图](EF47D/EF47D.kicad_sch) · [PCB](EF47D/EF47D.kicad_pcb) | [物料](EF47D/BOM.csv) · [坐标](EF47D/assembly.csv) · [引脚](EF47D/pins.csv) |

尺寸单位为 mm。因底部状态区和电池净空，D2 板长额外增加 14 mm。两款都有 [FD2 结构包](../../mechanical/fd2.md)、[装配卡](../../mechanical/assembly-fd2.md)和[相应的侧灯垫纸](../../output/pdf/YAAR-FD2-inserts.pdf)。若要求板与卡同尺寸，使用 [C2](../README.md)。[四套制板资料与原大纸样](../prototype/README.md)中的 D2 包需配 D2 的件和固件，不能套用 C2 的 FA1/FA2 壳和按键开孔。

## 主板与首件

- 1.20 mm FR4 八层，F / GND / SYS / 3V3 / GND / 信号与 GND / GND / B。外铜 35 µm、内铜 18 µm，介质目标 77、200、77、294、77、200、77 µm，参考[板厂叠层](https://www.nextpcb.com/tech-center/pcb-layer-stack-up)。制前回签叠层、平整度、成品孔径和公差。最小间距 0.15 mm，阻焊桥 0.10 mm，八个盘中孔要求填平并电镀盖铜。J1 四个金属化槽，六个非金属孔含两个定位孔。
- 对照 [C2 与 D2 的共同充电保护](../../docs/02-电路依据与验证边界.md)和[监控器方向](../../docs/06-贴装复核与接线.md)。U12 顶标 330A，U13 顶标 326A。TP1–5 位于 F 面右缘，依次 V、SWDIO、GND、SWDCLK、RESET_N，孔距 2.00、焊盘直径 1.10。TP1 作为夹具参考，禁止两路电源相互驱动。装屏前完成检查。模块天线所在板顶 26 × 3.6 区域保持无铜、无金属、无电池。
- J2 针 1–4 为正、TS、NTC2、负。定制带保护板、两路独立热敏头、回线压降合格的 1S 电池包。在役最大包络含绝缘、保护件和膨胀余量为 27 × 45 × 6.20，F 视图中心 (板宽/2+5, 板长−50.3)。线材另核，禁止用现成四线模组代替。严禁给鼓胀、破损或来源不明的电池上电。
- 普通贴装 148 位，不含 J4 引线和 17 个测试点。B 面含 U4 和 U8，要确认双面回流、底部散热焊盘以及屏下零件高度。钢网初值 0.10 mm，528 个开口，面积比最小 0.733。工艺结论限[当前文件](../../verification/D2/assembly.txt)，特别留意 FPC 触点的锡量和共面性。

## 光学与振动

F 视图，Y 从天线往 USB 增大。B 面 [Kingbright APFA2507LQBDSEEZGKC](https://www.kingbrightusa.com/images/catalog/SPEC/APFA2507LQBDSEEZGKC.pdf) 的 1 脚蓝、2 脚共阳、3 脚红、4 脚绿，透镜朝板外。D1–5 在左侧从下向上，D6–10 在右侧从上向下。R14 = 37.4 kΩ，LP5030 标称每色约 1.97 mA，30 路全开约 59 mA。电流、混色、边缘漏光和透过不同卡面的可见性都要实测。四颗 [APHD 状态灯](../../docs/06-贴装复核与接线.md#四颗状态灯-eco-1) 放在 USB 端，保留独立光路。

[DRV2605L](https://www.ti.com/lit/ds/symlink/drv2605l.pdf#page=6) 的 EN、SDA 和 SCL 受 VDD+0.3 V 限制，U8 的 VDD、EN 和专用总线上拉均接 HAP_V。U14 采用正使能 TPS22917DBVR，CT 经 180 pF 接 VIN。TP17 可测开关输出，R17 下拉 U14 的 ON。U8 地址 0x5A。[触觉驱动、屏幕方向与色彩复核](../../docs/09-D2振动与裸屏.md)。J4.1 红线 HPLUS，J4.2 黑线 HMINUS。两线均为驱动输出，禁止任一端接地，测量使用差分探头。与 C2 的单端 ERM 驱动不兼容。

选 [Precision Microdrives C08-00A 数据页](https://www.precisionmicrodrives.com/datasheets/C08-00A%20-%20datasheet%20-%20002.pdf#page=3) 的直径 8 mm 线性谐振马达，标称正弦 1.2 Vrms、工作上限 1.25 Vrms、240 Hz，谐振 237±8 Hz，电流典型 28、额定工作最大 41 mA。该料[供应状态](https://www.precisionmicrodrives.com/products/76203c6d-e150-41cd-9a11-58da89caf06e/c08-00a-8mm-coin-lra)须在采购前确认。数据基于规定负载，整机要复测启动、刹车、夹持和可感知性。禁止把 1.25 Vrms 当作任意波形的许可。电源通路按 100 mA 驱动另加 40 mA 逻辑测算。

## 裸屏与软排线

只装 [GDEY0154D67](https://www.good-display.com/product/388.html) 200 × 200 黑白裸屏。依据[屏图第 7、33 页](https://static-cdn.m5stack.com/resource/docs/products/core/AirQ/GDEY0154D67%281%29.pdf#page=7)与 [SSD1681 控制器](https://cdn-learn.adafruit.com/assets/assets/000/099/573/original/SSD1681.pdf)。面向 F 面将原图逆时针转 90°，排线朝右，J3 从右插入，底接触，1 脚靠 USB。玻璃名义范围 37.32 × 31.80，FD2 名义中心 (板宽/2−2.70, 23.00)，有效区中心 (板宽/2−5.46, 23.00)。J3 中心 Y=22.95，屏图的 9.60 是安装后玻璃上缘到 24 脚一侧的排线边，务必按[排线定位检查](../../mechanical/side/flex.py)和实物尺寸调整。插入排线时锁扣要打开，避免带电插拔、挤压玻璃边、折弯补强区或在金手指处锐折。

[Hirose FH12-24S-0.5SH(55) 图样](https://s3.amazonaws.com/snapeda/datasheet/FH12-24S-05SH-55-_Hirose_Electric_Co_Ltd.pdf#page=3)与屏排线的公差不能直接等同。连接器宽度 12.50±0.07，屏排线标注 ±0.10。裸露段 3.70±0.50 也可能短于所需 3.50。来料全检 12.43–12.57 宽、外露至少 3.50、补强至少 4.50、前端厚 0.30±0.05，核对 PIN1、插入深度、抗拉和镀层。触点钢网开口 0.25 × 1.30，0.10 厚与厂商参考 0.15 厚的转移量不同，要先做试印、拉力和断面。上述筛查不能代替供应商书面匹配。

| J3 | 连接 |
|---|---|
| 1、4、6、7、19 | 悬空，含外部温度总线和 VPP |
| 2、3、5 | GDR、RESE、VSH2 |
| 8–14 | 地选四线 SPI、BUSY、RES_N、D/C、CS_N、CLK、DIN |
| 15–18 | EPD_V、EPD_V、地、EPD_CORE |
| 20–24 | VSH1、VGH、VSL、VGL、VCOM |
| MP1、MP2 | 焊脚接地 |

## 屏高压电路的边界

上一层电源交接见[拔线与负载互斥](../../docs/08-拔线与负载交接.md)。260 mA 屏负载和 40 mA 逻辑已占满 U3 持续输出预算。程序应先停灯、停振，再次测量，达到离线 3.75 V 或接线 3.90 V 才能启动。

1. U7 打开后给 EPD_V 上电。驱动器控制 [Si1308EDL](https://www.vishay.com/docs/63399/si1308edl.pdf)、[47 µH L2](https://www.bourns.com/data/global/pdfs/SRN5040TA.pdf) 和三只 [STPS1H100AF](https://www.st.com/resource/en/datasheet/stps1h100.pdf)。D21、D22、D23 阴极依次为 PUMP、地、VGH。R47 将栅极下拉。C33 跨 EPD_SW 和 PUMP，两个端点都不能接地。R48 为 [2.2 Ω 脉冲型 CRCW0805-HP](https://www.vishay.com/docs/20115/crcwhp.pdf#page=5)，不能按稳态功率随意更换。R49、R50 为 2.2 MΩ 泄放。断电后 C33 及其他输出仍可能有电，必须实测端子电压，不能单凭等待时间判断。
2. [电容预算](../../verification/D2/capacitance.csv)用三星 [4.7 µF/50 V](https://product.samsungsem.com/mlcc/CL31B475KBHNNN.do)、[1 µF/50 V](https://product.samsungsem.com/mlcc/CL21B105KBFNNN.do)、[100 nF/50 V](https://product.samsungsem.com/mlcc/CL10B104KB8NNN.do) 典型偏压曲线并计入容差。25 V 下 C33 低端约 1.38 µF，C35 或 C37 约 0.376 µF，C42 或 C43 约 45 nF。这些值不能当作保证最小值。
3. [ngspice 结果](../../verification/D2/paper.txt)为 288 个软启动斜坡与 576 组四脉冲激励。改变输入、飞跨、输出电容和器件参数，另复测 15 个峰值工况，步长 1 ns 降至 0.25 ns，最大差异约 0.069%。预充输入峰值 162.46 mA，脉冲包供电峰值 242.54 mA，最低 VCI 2.837 V。Q5 最大 VDS 22.169 V，R48 峰值约 1.011 A、2.228 W，包内平均上限约 80.3 mW。负压回路两处局部脉冲路径、线阻与过孔见[走线核算](../../verification/D2/conduction.txt)和[联合平面结果](../../verification/D2/pdn.txt)。
4. **高压与启动仍须实测。** 以 [MBR0530T1](https://www.onsemi.com/download/data-sheet/pdf/mbr0530t1-d.pdf#page=2) 的压降量级作单因素比较，改变二极管模型后，19.8 V 预偏置下负压末值可相差 114–252 mV。未证实 VGL 建立时间和低温刷新一致性。20.5 V 初始正轨上强制多发脉冲可达 20.661 V，超过本设计工作界限。该对照没有控制器的反馈，禁止在实板复现强制激励。固件使用屏厂波形，禁止向 OTP 写入或自行驱动 GDR。首件用差分探头观察所有高压端、RESE、GDR 和电感电流，到达工作上限前停测并复审。不能依据无失效的理想元件模型宣称通过整屏测试。

## 复算

在仓库根目录，用 Bash 选择版号。PowerShell 用 `$env:YAAR_HARDWARE_REV='D2'`。同一版两个尺寸由同一脚本验证。

```sh
export YAAR_HARDWARE_REV=D2
python hardware/source/verify.py
python hardware/source/assembly.py
python hardware/source/spacing.py
python hardware/source/topology.py
python hardware/source/conduction.py
python hardware/source/copper.py
python hardware/source/pdn.py
python hardware/source/plot.py --check --faults
python engineering/electrical.py
python engineering/capacitance.py
python3 engineering/inhibit.py
python3 engineering/reset.py
python3 engineering/paper.py
python3 engineering/hap_supply.py
python3 engineering/transfer.py
```

电路源见 [slim.py](../source/slim.py)，关键布线见 [slim_routes.py](../source/slim_routes.py)。如需从源码重建，先备份手工修改，再执行 `bash hardware/source/reroute_d2.sh`、`python hardware/source/verify.py --generate` 和 `python hardware/source/plot.py --faults`。检查 [KiCad](../../verification/D2/kicad.txt)、[成品包](../../verification/D2/cam.txt) 和 [电气边界](../../verification/D2/electrical.txt)。脚本的能力边界参阅[共同复现实验](../../docs/02-电路依据与验证边界.md#复现实验)。
