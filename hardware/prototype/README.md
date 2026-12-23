# C2、D2、E1 首板工艺评审包

**D1 维持停板。** [旧版停板记录](https://github.com/OrangeMoon-Culture/YAAR/commit/06cb287)中的文件不得混入 D2。D2 已将振动支路独立供电并重分配引脚，详见[设计和测试边界](../../docs/09-D2振动与裸屏.md)。

**C1 已暂停打样。** 断电时仍有电容带电，原稳压器的反向电流上限尚无保证。若 3V3 低至 3.05 V，最差分压与偏置组合还会使 NTC2 低温停充点降到约 −1.7 °C。弱供电和快速掉电属于单独的验证条件。C1 及更早工艺包仅供历史对照，禁止接实物锂电池。

六份独立工艺包，先选实物卡尺寸，再选结构。C2 为六层、板框与卡同尺寸，配整屏模块。D2 为八层，保留原卡槽尺寸，板框沿长边多 14 mm，配裸屏和侧灯。E1 为八层原尺寸板，配裸屏、侧灯、横向保护包和侧视光感。三版均有充电联锁，不能混用早期板、钢网和坐标。状态灯用 [APHD1608 系列](../../docs/06-贴装复核与接线.md#四颗状态灯-eco-1)。

| 机型与名义板框 | 工艺包 | 可打印装配图 | 原理图 |
|---|---|---|---|
| AK50，50 × 100 mm | [AK50-C2.zip](AK50-C2.zip) | [正反面与原尺寸纸样](../../output/pdf/AK50-C2-assembly.pdf) | [A2 电路图](../../output/pdf/AK50-C2-schematic.pdf) |
| EF47，47 × 120 mm | [EF47-C2.zip](EF47-C2.zip) | [正反面与原尺寸纸样](../../output/pdf/EF47-C2-assembly.pdf) | [A2 电路图](../../output/pdf/EF47-C2-schematic.pdf) |
| AK50D，50 × 114 mm | [AK50D-D2.zip](AK50D-D2.zip) | [正反面与原尺寸纸样](../../output/pdf/AK50D-D2-assembly.pdf) | [A1 电路图](../../output/pdf/AK50D-D2-schematic.pdf) |
| EF47D，47 × 134 mm | [EF47D-D2.zip](EF47D-D2.zip) | [正反面与原尺寸纸样](../../output/pdf/EF47D-D2-assembly.pdf) | [A1 电路图](../../output/pdf/EF47D-D2-schematic.pdf) |
| AK50E，50 × 100 mm | [AK50E-E1.zip](AK50E-E1.zip) | [正反面与原尺寸纸样](../../output/pdf/AK50E-E1-assembly.pdf) | [A1 电路图](../../output/pdf/AK50E-E1-schematic.pdf) |
| EF47E，47 × 120 mm | [EF47E-E1.zip](EF47E-E1.zip) | [正反面与原尺寸纸样](../../output/pdf/EF47E-E1-assembly.pdf) | [A1 电路图](../../output/pdf/EF47E-E1-schematic.pdf) |

**用途为首板工艺和装配评审。** 未做实物、电池安全、射频或可靠性验证。版次须与项目源文件及[C2 校验记录](../../verification/cam.txt)、[D2 校验记录](../../verification/D2/cam.txt)、[E1 校验记录](../../verification/E1/cam.txt)一致。

## 拿到资料后

1. 先看装配图第 3 页，选 A4 纵向、实际大小，打印后实测 50 mm 横尺。D2 要区分卡的投影和主板外形。将实物和裸板放在图上核对，另测透明片厚度、凸起与挂扣。第 1、2 页为 A3 放大图，分别从元件面 F、发光面 B 观察。
2. 解开外层压缩包。文件名含 VIPPO 的内层包供制板评审，包含 X2 光绘、叠层任务、两份公制 G85 钻孔、盘中孔坐标、双语加工说明。外层另含 IPC-D-356 电测参考、原理图、贴装图、引脚表、贴装与全板坐标、物料表和文件校验清单。电测表坐标量化为 0.00254 mm，孔径与槽形以钻孔文件为准。
3. 工厂确认能承接 **8 个树脂填平、磨平并电镀盖铜的盘中孔**，以及 0.10 mm 阻焊桥和 USB-C 四个金属化槽后，再决定投板。核对 via_fill.csv 中 U2 两个、U4 四个、U9 两个位置。坐标以 F 面板框左上角为原点，Board Y 向下为正，Plot Y 向上为正。B 面光绘不再镜像。板框中心线决定成品尺寸，任务文件的外包框宽高各多 0.05 mm 绘线宽。
4. 装配按 [C2 接线与钢网](../../docs/06-贴装复核与接线.md)、[D2 装配说明](../D2/README.md)及 [E1 装配说明](../E1/README.md)执行。assembly.csv 分别给出 125、148、160 个贴装候选的封装原点、壳体中心、首脚和方向，需按在手料带校准。placement.csv 还含 C2 的 16 个或 D2/E1 的 17 个测试点及 J4 焊线，不能直接送贴片机。电池包、屏、压接线束与外壳另备。先用限流电源和电池模拟器做首板验证。

## 证据与复算

[plot.py](../source/plot.py) 先运行 KiCad ERC、重铺铜 DRC、原理图一致性及装配复核。从两个实包读取固定文件名并验证 SHA-256、源文件版本和两级压缩包内容。[cam.py](../source/cam.py) 只解析本项目实际导出的 KiCad 10 X2、G85 和电测格式。对六层或八层铜做布尔并集，减去成品名义孔，再按金属化孔壁合并跨层的铜区。完成连接计算后才将 469、541 或 567 个焊盘与预期网络相比较。单独检查每个空脚、游离铜块、层序、极性、阻焊、钢网和丝印。每种板分别注入错网、漏槽、填孔坐标反号、漏钢网孔、断路和短路。

这次光绘检查找到了 R27 附近同名地铜两尖端相距约 9.5 µm 的狭缝。已在两种板上缩回局部铺铜。修改后分离铜区之间的最小间隙均为 0.150 mm。该值不描述同一铜区内的凹口。孔壁连通假定金属化连续。几何结果不包含蚀刻偏差、对位误差、焊剂流动、孔铜缺陷、实际信号质量或热测试。

使用 KiCad 10.0.9、Python 3.13、sexpdata、Shapely 2.x 和 pypdf。在仓库根目录运行，或用 `--kicad` 指定可执行文件。

```sh
YAAR_HARDWARE_REV=C2 python hardware/source/plot.py --check --faults
YAAR_HARDWARE_REV=D2 python hardware/source/plot.py --check --faults
YAAR_HARDWARE_REV=E1 python hardware/source/plot.py --check --faults
```

上面的命令使用 Bash。在 PowerShell 设 `$env:YAAR_HARDWARE_REV='D2'` 后执行相同的 Python 命令，检查逐光版设为 `E1`，检查正面灯设为 `C2`。每次调用只处理同一版的两块板。

重新导出还需要 ReportLab 和支持中文的 TrueType 字体。默认寻找 Windows 微软雅黑，可用环境变量 `YAAR_CJK` 指定 TTF 或 TTC。先重建并验收源工程和装配表，然后执行 `python hardware/source/plot.py`。这会替换两份工艺包、四份 PDF 和校验报告。KiCad 输出包含生成时间，重新导出的包哈希会变化。
