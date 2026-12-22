# FA1　独立换卡结构与后舱

[AK50 评审包](prototype/AK50-FA1.zip) · [EF47 评审包](prototype/EF47-FA1.zip) · [中文装配卡](assembly.md) · [验证记录](../verification/enclosure.txt) · [C1 电子工程](../hardware/prototype/README.md)

| 版本 | 适配亚克力名义尺寸 | 装配外包最大值 | 未攻牙尼龙实体积 | 屏幕相对基准 Y 的偏移 |
|---|---|---|---|---|
| AK50・明日方舟 | 50 × 100 mm | 62.32 × 117.80 × 32.46 mm | 58.03 cm³ | −0.65 mm |
| EF47・终末地 | 47 × 120 mm | 59.32 × 137.80 × 32.46 mm | 62.72 cm³ | +5.00 mm |

两包各含一份彩色总装 STEP、七个分件 STL、五张 DXF、物料清单、中文装配卡和 SHA-256 校验表。STEP 可在 CAD 中逐件隐藏。PCB 与器件按 C1 设计生成，未包含铜箔微结构、锡膏厚度和螺纹牙型。金属壳、按钮、线束和整屏按占位实体核对。打印请用底孔版 STL 并做后加工。电子装配、线序和首板检查还要对照 [C1 接线图](../docs/06-贴装复核与接线.md)。

## 从样品到可制造件，仍需核对什么

1. [原安装视频](https://www.bilibili.com/video/BV1hvd1BHE7A/?t=93)和[硬件知识库](https://tongdiaojihua.com/knowledge-base/01-hardware.md)支持采用从底槽装盖板的动作。卡标称宽高有[商品资料](../docs/01-产品调研与取舍.md)。[第三方模型页面](https://3dgo.app/models/makerworld/2498688)只能为 5 mm 厚度提供参考。本项目用 5 mm 做行程样件，不能视为两类产品全部批次的厚度。6.40 mm 可调空间从扩散片上表面算起。换卡时先测最厚处再算边框。
2. [微雪尺寸页](https://docs.waveshare.net/1.54inch_e-Paper_Module/)给出 48 × 33 mm 模块和 27.6 的显示边长。[黑白屏图纸第 5 页](https://files.waveshare.com/upload/e/e5/1.54inch_e-paper_V2_Datasheet.pdf#page=5)中的玻璃为 31.8 × 37.32，视区边长 27.0。开窗按 27.6 覆盖并用 28.8 通规检查。孔距按[经销商的模块尺寸图](https://thepihut.com/cdn/shop/files/e-ink-display-module-spi-1-54-200x200-waveshare-wav-12955-40933691228355_700x.jpg?v=1695289090)每边内缩 2.5，孔径 2.84、PCB 厚 1.60、粘接和折弯空间均须按来料测量。请和实物核对[产品 12955](https://www.waveshare.com/1.54inch-e-Paper-Module.htm)的版本、[端子朝向](https://thepihut.com/products/eink-display-module-spi-1-54-200x200)和配套线。壳体参考 [JST PH 尺寸](https://www.jst-mfg.com/product/pdf/eng/ePH.pdf#page=2)，不能仅凭 2 mm 间距互插。
3. [310-103 图纸](https://precisionmicrodrives.com/cdn/catalog_product/89437681-576e-46e1-97cf-5ae185adeb1c/310-103-datasheet.pdf#page=3)的引线总长为 41 ± 2。装配中心线到马达外圆的主干约 31.4～31.6，余量留给分叉、焊端和松弛。马达与后盖名义间距 0.61。按 [EVQ-P7 开关资料](https://api.pim.na.industrial.panasonic.com/file_stream/main/fileversion/245500#page=3)做键帽，0.22 空程和 0.61 止挡是名义坐标，量产前需对贴装位置、材料回弹和过载寿命取样。按 [USB4105 图纸](https://prod-parts-data.s3.amazonaws.com/USB4105-GF-A/datasheet/1_USB4105-GF-A-GCT-datasheet-166929323.pdf)校准开口中心。只验证宽 14.2、高 7.30 的线头塑壳试规，不能覆盖所有数据线。
4. 不能按电芯的六位尺寸码采购成品电池。[403040 的一例](https://www.honcell.com/Public/Uploads/uploadfile/files/20240328/DATASHEETHCP4030403.7V420mAhCELL2024.pdf#page=1)仅 420 mAh。[502540 的一例](https://p.globalsources.com/IMAGES/PDT/SPEC/365/K1195709365.pdf#page=3)可作容量和电流可行性参考，裸电芯不满足接入要求。**本版定制受保护成品包尚待供应商确认。** 要求保护电路、绝缘和两个[独立探头](https://www.semitec-global.com/uploads/2022/01/P12-13-AT-Thermistor.pdf)在最大轮廓内，避开硬点受压。核对[膨胀和装配建议](https://www.renata.com/en/downloadfile/designers-guide-2026/?fileid=d3b56b06ac44be5f5234865809#page=54)、供方允许的固定方式和[电源核算](../docs/02-电路依据与验证边界.md)。假包厚度另加 1.00 且每边加 0.50 做几何检验，实际余量以供应商寿命末期尺寸为准。
5. [PA12 工艺](https://now.formlabs.com/resources/nylon-12-sls)和[公制攻牙表](https://www.accu.co.uk/p/449-tapping-drill-size-chart-clearance-holes)是试制参考。本版采用独立打印与后加工，0.80 mm 为项目的首轮相对壁厚筛选值。抽样无法证明全部斜壁、薄尖角、承力点和攻牙后强度。旋扣仅靠摩擦保持，必须做防松、勾挂、拉脱与开合寿命验证。

## 复核方法

用 CPython 3.13 独立虚拟环境在仓库根目录执行。源文件在 [source](source)。默认并行处理两个型号，内存有限可加 `-j 1`。

```sh
python -m pip install -r mechanical/requirements.txt
python mechanical/source/package.py --check
python mechanical/source/package.py --check --scene
```

- `--check` 保持包和报告原样。省略它会重新生成两包与验证记录。STEP 文件头和压缩包有时间信息，因此每次新导出可有不同摘要。`--scene` 额外写入本地渲染用的三角网格。
- 从已保存的主板提取孔位、焊盘与位号，结合元件本体尺寸做三维布尔相交。每个型号筛查 14,028 对组合，装配次序另按 ≤0.25 mm 步距抽查，含旋扣、挂带、抽盖、按键、马达暂放、主板、屏、接线口和螺丝刀路径。间隙和最小弯曲半径均按名义尺寸。升降过程的自由软线、端子根部弯折、手指和实际工具手柄须试装。
- 线束以相切样条和圆弧扫掠。曲面间最短距离算法在 EF47 屏线与支架间曾返回不稳定的零值，改用布尔交集并逐段独立采样中心点到实体的距离。按弧长间距不超过 0.20，再减半步距和线束半径，线束间距两边都扣。最小剩余量 0.18 mm 在 J3 端靠板处，需要抽检线径与变形。屏线分叉区为外包盒。弯曲半径是样点值。
- 重新读取每包的 STEP，对照每个命名件的有效性、实体数、解析边界和体积。复读 DXF 的单位、闭环数和长宽。STL 须定向一致、单体、闭合、正体积，再沿面法向抽查近似平行壁。验证还包含过厚卡、超大电池、放错按钮、松带挡盖和屏幕平推碰电感等负对照。
- 开放式按键、USB 孔和通光孔均未作防水认证。本模型不能用于推断实际亮度、温升、佩戴续航、振动噪声或天线效率。
