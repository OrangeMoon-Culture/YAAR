# YAAR 主板 Rev C2

**D1 维持停板。** [旧版停板记录](https://github.com/OrangeMoon-Culture/YAAR/commit/06cb287)中的文件不得混入 D2。D2 已将振动支路独立供电并重分配引脚，详见[设计和测试边界](../docs/09-D2振动与裸屏.md)。

**C1 已暂停打样。** 断电时仍有电容带电，原稳压器的反向电流上限尚无保证。若 3V3 低至 3.05 V，最差分压与偏置组合还会使 NTC2 低温停充点降到约 −1.7 °C。弱供电和快速掉电属于单独的验证条件。C1 及更早工艺包仅供历史对照，禁止接实物锂电池。

C2 保持 Rev C 软件接口。U3、U8 换成带反向电流保护的 SGM2210，温控比较器独立接上游 SYS。R25–28 重算，U12 监视 3V3，R51 限制 C23 放电。U13 在电压稳定前拉低 U1 的复位脚。电气模型与[上电检查](../docs/02-电路依据与验证边界.md)须共同执行。[D2 八层版](D2/README.md)改为侧发光、裸屏和线性谐振马达，另有专用文件和接口。

参阅[贴装、线束与钢网复核](../docs/06-贴装复核与接线.md)和[结果](../verification/assembly.txt)。Rev C 改用限启动电流的 U9，在 TP16 和 P1.00 监测 VLED 就绪状态。保留 U10 电量计、U11 温补时钟及 Q4 温控反馈。仅使用同尺寸的 Rev C 签名固件。两版均使用自有协议与相同的电气引脚，板框和走线各自独立。

| 工程 | 名义板框 | 图纸 | 装配资料 |
|---|---|---|---|
| [AK50](AK50/AK50.kicad_pro) | 50 × 100 mm | [原理图](AK50/AK50.kicad_sch) · [PCB](AK50/AK50.kicad_pcb) | [BOM](AK50/BOM.csv) · [原点](AK50/placement.csv) · [贴装](AK50/assembly.csv) · [针脚](AK50/pins.csv) · [盘中孔](AK50/via_fill.csv) |
| [EF47](EF47/EF47.kicad_pro) | 47 × 120 mm | [原理图](EF47/EF47.kicad_sch) · [PCB](EF47/EF47.kicad_pcb) | [BOM](EF47/BOM.csv) · [原点](EF47/placement.csv) · [贴装](EF47/assembly.csv) · [针脚](EF47/pins.csv) · [盘中孔](EF47/via_fill.csv) |

保留 `library/` 和两个工程的相对位置。在 KiCad 10 打开 `.kicad_pro`，所有符号及封装随仓库提供。尺寸来自参考周边标称外廓。装配采用外叠结构，兼容性须用实际卡片、卡套和线束复核。F 为电子元件面，B 朝卡片，按键左右以从 B 看为准。贴装 CSV 原点在 F 面板框左上角，向右、向下为正，B 面焊盘先沿局部 X 轴镜像再逆时针旋转。核对首脚坐标后再转换为贴片机坐标。

[首板工艺包与 PDF 图纸](prototype/README.md)提供两个版本的光绘、钻孔、电测参考、装配图和原尺寸核对页。请在加工时随制板文件交付八孔填孔表。[导出与回读结果](../verification/cam.txt)同时覆盖两份实际压缩包。

## 制造约束

- 六层 1.20 mm，依次为 F、GND、SYS、信号及 3V3 铺铜、GND、B。外铜 35 µm，内铜 18 µm。叠层名义厚度见板内 stackup，工厂需回传实际可制叠层。板顶天线净空区所有层禁走铜，外壳、线束、电池、背夹、挂扣和金属油墨均须避开。
- 最小线宽线距 0.15 mm，孔至异网铜 0.20 mm，孔到孔 0.25 mm，铜到板边 0.30 mm。普通通孔 0.50/0.25 mm，两面盖油。U2、U4 和 U9 散热焊盘分别有 2、4 和 2 个盘中孔，共八个，必须树脂填孔、平整并电镀盖铜，板内逐孔标识。核对钢网分窗、阻焊桥和 USB-C 金属化长槽。四个直径 2.1 mm 孔不镀铜。
- J1 为 5 V 受电接口，无数据。J2 必须使用有保护板的定制 1S 电池组，针脚依次为正极、NTC1、NTC2、负极。两只独立 10 kΩ 负温度系数热敏电阻分别回到负极并与同一电芯热接触。不得以固定电阻代用。首次上电使用限流电源和电池模拟器。J3 接带驱动电路的 3.3 V SPI 黑白屏模块。J4 为振动电机焊线。
- F1 为 16 V 1206L075/16WR，F2 为低阻 6 V 1206L075SLYR。须分开备料，逐一核对标记。见[保护与启动条件](../docs/02-电路依据与验证边界.md)。
- J1 的两个外侧地焊盘靠定位孔一端各收短 0.04 mm，留出孔到铜间距。SMT 装配前按所购物料实测定位，尤其检查 E73 子型号、USB-C、侧键和 JST 线序。指示灯及十颗共阳 RGB 在 B 面。

## 可重复验证

在仓库根目录，用 Python 3.11+、sexpdata 和可执行的 `kicad-cli` 运行 `python hardware/source/verify.py`。也可用 `--kicad` 指定可执行文件路径。检查项目包含原生 ERC、重填区 DRC、原理图一致性、导出网表、所有有编号焊盘位置与方向、跨层通孔和专用散热孔。最近一次结果见 [kicad.txt](../verification/kicad.txt)。

修改电路或布局时先编辑 [parts.py](source/parts.py)。手工关键回路和出线要求在 [route_input.py](source/route_input.py)，其余走线由 [router.cpp](source/router.cpp) 搜索并固化在各板的 routes.txt 中。Linux/WSL 上 `bash hardware/source/reroute.sh` 会覆盖走线清单。用 `python hardware/source/verify.py --generate` 重建临时加工前版本并验证，操作会覆盖原理图、PCB 和装配表，手工编辑前先另存分支。改动后须重新检查回流路径、温升、电压裕量和装配。

文件检查合格只说明在所列规则下通过。上板前仍需物料、工艺、机械、热和电源复审。执行 `python hardware/source/topology.py` 检查同名网络的预布线连接、过孔锚点和六项故障注入，执行 `python hardware/source/conduction.py` 复核成板走线与孔铜压降。本仓库未提供实物测试或认证结论。
