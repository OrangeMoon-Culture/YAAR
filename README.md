# YAAR · 回声通行证

**D1 维持停板。** [旧版停板记录](https://github.com/OrangeMoon-Culture/YAAR/commit/06cb287)中的文件不得混入 D2。D2 已将振动支路独立供电并重分配引脚，详见[设计和测试边界](docs/09-D2振动与裸屏.md)。

**C1 已暂停打样。** 断电时仍有电容带电，原稳压器的反向电流上限尚无保证。若 3V3 低至 3.05 V，最差分压与偏置组合还会使 NTC2 低温停充点降到约 −1.7 °C。弱供电和快速掉电属于单独的验证条件。C1 及更早工艺包仅供历史对照，禁止接实物锂电池。

当前主板为 [C2 原尺寸评审版](hardware/README.md)和 [D2 裸屏评审版](hardware/D2/README.md)。两版已更换稳压器并加入独立欠压联锁。未做实物验证，上电只使用限流台源、电子负载和电池模拟器。

独立实现的离线相遇挂件。AK50 对应约 50 × 100 mm 通行认证，EF47 对应约 47 × 120 mm 白名单凭证。配套程序使用自有协议，不能接入原厂设备或服务。

1.5.0 支持四个独立固件目标和混合型号的离线试验台。查看[四份工程包](hardware/prototype/README.md)、[引脚和内存复核](verification/firmware.txt)及[D2 的上电、振动、屏幕与色彩检查](docs/09-D2振动与裸屏.md)。模拟与软件测试不能替代实板或安全认证。

![AK50、EF47 正反面工程预览](docs/preview/fa2.png)

FA2 装配模型渲染。正面为原创灯位样卡，背面使用本地应用的电子纸票根和集合卡。两款名义厚度从 32.46 降到 26.18 mm。[比较外形、选卡厚和查看样机包](mechanical/fa2.md)。[下载 A4 垫纸与操作贴](output/pdf/YAAR-FA1-inserts.pdf)。

## 直接体验

Windows 已安装 Python 3.11 或更新版本时，双击 [YAAR-Demo.cmd](YAAR-Demo.cmd)。其他平台可在根目录运行下列命令。无需实物或外部账号。

```sh
python -m station serve --demo --port 8724 --open
```

选“以云间的身份体验”，进入“四机试验台”，先断开模拟配置连接，再选择“双向贴贴”、“隔人集合”、“散场保电”、“边充边用”或“灯环掉电”。[逐步操作与数据边界](docs/04-应用与试验台.md)。真实挂件使用 [YAAR-Station.cmd](YAAR-Station.cmd) 或 `python -m station serve --open`。

![设备中枢演示](docs/preview/desk.png)

## 入口

- [场景、产品调研与通信方案选型](docs/01-产品调研与取舍.md)
- [AK50 与 EF47 的 KiCad 工程](hardware/README.md) 和 [电路核算](docs/02-电路依据与验证边界.md)
- [两种尺寸的打样包、原理图和原尺寸纸样](hardware/prototype/README.md) 与 [光绘连通复核](verification/cam.txt)
- [接线、钢网与物料方向](docs/06-贴装复核与接线.md) 和 [C2 装配复核](verification/assembly.txt)
- [FA2 减薄版与新线束](mechanical/fa2.md)、[装配卡](mechanical/assembly-fa2.md)、[几何复核](verification/enclosure-fa2.txt)和[受力筛查](mechanical/analysis/README.md)
- [FA1 两套结构与 STEP、STL、DXF](mechanical/README.md)、[装配卡](mechanical/assembly.md)和[运动及间隙复核](verification/enclosure.txt)
- [板上固件、签名和烧录包生成](firmware/README.md) 与 [MCUboot 验证](verification/boot.txt)
- [共用状态机与帧处理](firmware/core/echo.c) 和 [灯效](firmware/core/lights.c)
- [控制协议和电脑端离线备份](docs/03-设备协议与本地备份.md) 与 [传输和重试测试](verification/link.txt)
- [本地相遇站与隐私规则](station/README.md) 以及 [账户、同步和好友测试](verification/service.txt)
- [确定性测试](tests/core.c) 与 [运行记录](verification/core.txt)
- [离线应用](web/app.js)、[四机固件试验台](firmware/simulator/bridge.c)、[协议测试](verification/browser-protocol.txt)和[浏览器回归](verification/browser.txt)
- [现场问题与改版记录](docs/05-场景评审与改版记录.md)、[保电策略](firmware/core/energy.c)和[故障注入](verification/energy.txt)
- [逛展功耗、各档续航假设和实测方案](docs/07-功耗与逛展预算.md) · [蓝牙发现模型](engineering/discovery.py)
- [拔线时的屏幕、马达、灯环与保护门槛](docs/08-拔线与负载交接.md)

在 Linux 或 WSL 中用 `bash tests/native.sh` 运行主机测试，需要 GCC 和 AddressSanitizer。用带 NumPy 的 Python 3 环境执行 `python engineering/discovery.py` 更新无线模型。工具下载、设备专属资料和签名私钥不应跟踪到版本库。
