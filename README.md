# YAAR · 回声通行证

[现在能做什么](docs/00-功能总览.md) · [无需实物，先试四台模拟挂件](#直接体验) · [电路与制板资料](hardware/prototype/README.md)

**D1 维持停板。** [旧版停板记录](https://github.com/OrangeMoon-Culture/YAAR/commit/06cb287)中的文件不得混入 D2。D2 已将振动支路独立供电并重分配引脚，详见[设计和测试边界](docs/09-D2振动与裸屏.md)。

**C1 已暂停打样。** 断电时仍有电容带电，原稳压器的反向电流上限尚无保证。若 3V3 低至 3.05 V，最差分压与偏置组合还会使 NTC2 低温停充点降到约 −1.7 °C。弱供电和快速掉电属于单独的验证条件。C1 及更早工艺包仅供历史对照，禁止接实物锂电池。

当前主板为 [C2 正面灯](hardware/README.md)、[D2 加长侧灯](hardware/D2/README.md)和 [E1 逐光](hardware/E1/README.md)。三版已更换稳压器并加入独立欠压联锁。未做实物验证，上电只使用限流台源、电子负载和电池模拟器。

独立实现的离线相遇挂件。AK50 对应约 50 × 100 mm 通行认证，EF47 对应约 47 × 120 mm 白名单凭证。配套程序使用自有协议，不能接入原厂设备或服务。

[PF1 断电校验与观测夹具](hardware/fixture/README.md)提供四组针板、双面校验板及底座。先用 CAL1 检针，取出后才能装主板。[离线检针工单](bench/README.md)支持按针定位、三轮重装及 CSV 回读。[仿真、反例与未决风险](docs/13-台架与探针.md)含探头负载和调试排线对波形的影响。

[回声折票](docs/12-回声折票.md)把“只互换、可领取、发完了、休息中”放在纸夹正面。六张票背能拼夜景。可用首页的折票工坊单面打印，也可直接取 [T6 纸夹试制包](mechanical/prototype/YAAR-T6.zip)。独立于主机，纸夹没电路，也不会自动改变蓝牙话题。

**1.13.0 [落潮 · 走出暗厅](docs/20-落潮与回光.md)** 逐光版的同频灯效在暗处收起上两排，保留下三排。走回展台，短暂熄灯核对外界光再恢复亮度。四机试验台点“落潮”，[切换四款外壳](docs/preview/tide113.png)或[放大低亮段](docs/preview/tide113-dip.png)。[回光反馈仿真](verification/E1/feedback.txt)保留未熄灯的样例，[余压分析](verification/E1/rail-cycle.txt)列出待测过冲与启动电流。

**[S1 侧窗试验](mechanical/s1.md)** 给四套 FE1 增加可选内光阑、日用版导光柱及可退出的定位梳。[装配方向](docs/preview/s1-fit.png) · [断电试件](mechanical/prototype/S1-Optics.zip) · [固件光路对照](verification/E1/s1-loop.txt)。优先保留透明外窗，包内的外贴片用于对照，它会让 1.13.0 在部分暗厅场景误熄。

**[FE1 日用与收藏](mechanical/fe1.md)** 对应两款 E1 原尺寸主板。日用纸样版厚 16.36 mm，5 mm 厚卡试装版厚 21.56 mm。[打开后盖](docs/preview/fe1-open.png)可看见横放电池占位、四线回弯、屏托和振动座。附[断电装配卡](mechanical/assembly-fe1.md)、[受压位移](docs/preview/fe1-pressure.png)与[浅色包内回光](docs/preview/fe1-pocket.png)。

**1.12.0 [逐光 · 从展台到暗厅](docs/19-逐光与遮光.md)** 新增 AK50E 和 EF47E 两款固件。试验台点“逐光”，拖动时间轴比较手动、随光和遮光熄灯。可模拟侧灯漏光、读数卡住或断线。看[演示截图](docs/preview/sun112.png)和[双曝光与功耗模型](verification/E1/ambient.txt)。E1 的电路和程序仍待实物联调。

**[见面码 · 当面互递](docs/18-互递见面码.md)** 人群拥挤时也能选准对方。手机或挂件电子纸出码，双方互扫，可断网暂存。联网后各自确认才出现[名片](docs/preview/meet-both.png)。更新本地站点和网页即可，兼容四款 1.11.0 固件。见[光学模拟](verification/visual-code.csv)。

**1.11.0 [展会留位与按需见面](docs/17-展会留位.md)** 逛展到散场，给最后一次贴贴留一格。可选择优先保留话题相遇、主动贴贴和书签，也可让雷达平时不收发，见面再短按左键。首页点“展会收录”可在[虚拟展馆](docs/preview/venue111.png)比较四种规则。升级后默认沿用顺序收录。

**1.10.0 [同频灯光](docs/16-同频灯光.md)** 四人等开场，一人后来加入，呼吸灯也能逐渐跟上。断开虚拟连接，在“四机试验台”选“同频灯光”，就能[看见追拍过程](docs/preview/rhythm110.png)。可以让领拍者离开、分成两组再围拢。新版保留原始灯效，修正了白灯呼吸被限流压平和低亮全黑的问题。多人请统一版本。[仿真对照](verification/radio/rhythm.csv)尚待实物验证。

**1.9.0 [全员入镜](docs/15-全员入镜.md)** 把手机放稳，倒数八秒、本机连拍三张。打开登录页点“全员入镜”，选择“先排练一次”，可看[四枚通行证在暮港亮灯](docs/preview/portrait190-live.png)，无需账号和相机权限。真拍须先征得同意，可单用手机或联动已连接小队。照片只在当前页面选片和导出。

**1.8.0 [擦肩与双点回执](docs/14-擦肩与双点回执.md)** 在本机贴贴后用原有包回报结果。收到对方的确认时，顶端两个亮点与下方三行紫灯分开。[试验台预览](docs/preview/paired180.png) · [固件双机模拟](verification/radio/paired.csv)。拥挤时仍可能单边成功，未收到回执不表示拒绝。

**1.7.0 [独行与下一声](docs/11-独行与下一声.md)** 可以在退出相遇后保留行程和计时。左键问下一声还有多久，手里感受节奏，灯位核对场次。也可以先打开首页的“独行 · 试试下一声”，不用连接实物。

1.6.1 缩短待机前的灯轨通电时间，修正振动收尾和[负载交接](docs/08-拔线与负载交接.md)，附[整组驱动注错记录](verification/rails.txt)。1.6.0 增加[离线行程](docs/10-离线行程.md)，六款当前固件和混合型号试验台均支持。查看[六份工程包](hardware/prototype/README.md)、[引脚和内存复核](verification/firmware.txt)及[D2 的上电、振动、屏幕与色彩检查](docs/09-D2振动与裸屏.md)。模拟与软件测试不能替代实板或安全认证。

![E1 两种尺寸的日用卡面与电子纸面](docs/preview/fe1-gallery.png)

这是 [FE1 日用版结构模型](mechanical/fe1.md)的渲染。亮灯颜色为示意，卡面来自原创垫纸，电子纸显示本地程序的票根与集合卡。**只供评审和断电试装，未做实物联调**。用下面的型号选取制板文件和固件，不要跨行混用。

| 通行证 | 主板和固件 | PCB 尺寸，mm | 适配壳体和装配包 | A4 纸样 |
|---|---|---|---|---|
| 明日方舟 | [AK50](hardware/AK50/AK50.kicad_pro) | 50 × 100 | [FA2 正面灯](mechanical/prototype/AK50-FA2.zip) | [透光窗](output/pdf/YAAR-C2-inserts.pdf) |
| 终末地 | [EF47](hardware/EF47/EF47.kicad_pro) | 47 × 120 | [FA2 正面灯](mechanical/prototype/EF47-FA2.zip) | [透光窗](output/pdf/YAAR-C2-inserts.pdf) |
| 明日方舟 | [AK50D](hardware/D2/AK50D/AK50D.kicad_pro) | 50 × 114 | [FD2 侧灯](mechanical/prototype/AK50D-FD2.zip) | [侧灯刻度](output/pdf/YAAR-FD2-inserts.pdf) |
| 终末地 | [EF47D](hardware/D2/EF47D/EF47D.kicad_pro) | 47 × 134 | [FD2 侧灯](mechanical/prototype/EF47D-FD2.zip) | [侧灯刻度](output/pdf/YAAR-FD2-inserts.pdf) |
| 明日方舟 | [AK50E](hardware/E1/AK50E/AK50E.kicad_pro) | 50 × 100 | [FE1 日用](mechanical/prototype/AK50E-FE1-Daily.zip) · [厚卡](mechanical/prototype/AK50E-FE1-Vault.zip) | [日用四孔](output/pdf/YAAR-E1-inserts.pdf) |
| 终末地 | [EF47E](hardware/E1/EF47E/EF47E.kicad_pro) | 47 × 120 | [FE1 日用](mechanical/prototype/EF47E-FE1-Daily.zip) · [厚卡](mechanical/prototype/EF47E-FE1-Vault.zip) | [日用四孔](output/pdf/YAAR-E1-inserts.pdf) |

选择 [FA2](mechanical/fa2.md) 可保持 PCB 与卡片同尺寸，模型厚 26.18 mm。选择 [FD2](mechanical/fd2.md) 可让开不透光卡面，模型厚 20.86 mm，主板向下加长 14 mm，保留两种原卡尺寸。E1 保留侧灯与裸屏，将主板缩回两种原卡尺寸，增加环境光传感器和总线阻尼。E1 须用同版固件和 FE1 外壳。厚卡版的衬纸按 ZIP 内的完整 DXF 裁切。

## 直接体验

Windows 已安装 Python 3.11 或更新版本时，双击 [YAAR-Demo.cmd](YAAR-Demo.cmd)。其他平台可在根目录运行下列命令。无需实物或外部账号。

```sh
python -m station serve --demo --port 8724 --open
```

选“以云间的身份体验”，进入“四机试验台”，先断开模拟配置连接，再选择“双向贴贴”、“隔人集合”、“散场保电”、“边充边用”、“灯环掉电”或“离线行程”。[逐步操作与数据边界](docs/04-应用与试验台.md)。真实挂件使用 [YAAR-Station.cmd](YAAR-Station.cmd) 或 `python -m station serve --open`。

![设备中枢演示](docs/preview/desk.png)

## 入口

- [场景、产品调研与通信方案选型](docs/01-产品调研与取舍.md)
- [AK50 与 EF47 的 KiCad 工程](hardware/README.md) 和 [电路核算](docs/02-电路依据与验证边界.md)
- [两种尺寸的打样包、原理图和原尺寸纸样](hardware/prototype/README.md) 与 [光绘连通复核](verification/cam.txt)
- [接线、钢网与物料方向](docs/06-贴装复核与接线.md) 和 [C2 装配复核](verification/assembly.txt)
- [FD2 侧光版和排线工具](mechanical/fd2.md)、[装配卡](mechanical/assembly-fd2.md)、[行程检查](verification/D2/enclosure.txt)和[60 组受力筛查](verification/D2/structure.txt)
- [FA2 减薄版与新线束](mechanical/fa2.md)、[装配卡](mechanical/assembly-fa2.md)、[几何复核](verification/enclosure-fa2.txt)和[受力筛查](mechanical/analysis/README.md)
- [FA1 两套结构与 STEP、STL、DXF](mechanical/README.md)、[装配卡](mechanical/assembly.md)和[运动及间隙复核](verification/enclosure.txt)
- [板上固件、签名和烧录包生成](firmware/README.md) 与 [MCUboot 验证](verification/boot.txt)
- [共用状态机与帧处理](firmware/core/echo.c) 和 [灯效](firmware/core/lights.c)
- [控制协议和电脑端离线备份](docs/03-设备协议与本地备份.md) 与 [传输和重试测试](verification/link.txt)
- [本地相遇站与隐私规则](station/README.md) 以及 [账户、同步和好友测试](verification/service.txt)
- [确定性测试](tests/core.c) 与 [运行记录](verification/core.txt)
- [离线应用](web/app.js)、[四机固件试验台](firmware/simulator/bridge.c)、[协议测试](verification/browser-protocol.txt)和[浏览器回归](verification/browser.txt)
- [交换折票及试装](docs/12-回声折票.md)、[纸夹验证](verification/tickets.txt)和[裁切、折向和画面](verification/ticket-prints.txt)
- [独行提醒练习](docs/11-独行与下一声.md)、[离线与断电检查](verification/solo.txt)、[旧版实读](verification/rollback.txt)和[100 次查询耗电模型](verification/solo-cost.csv)
- [行程的两段提醒、纸卡和进度](docs/10-离线行程.md)、[手写正面灯版](output/pdf/YAAR-C2-agenda-blank.pdf)、[手写侧灯版](output/pdf/YAAR-D2-agenda-blank.pdf)和[闪存断电测试](verification/agenda.txt)
- [现场问题与改版记录](docs/05-场景评审与改版记录.md)、[保电策略](firmware/core/energy.c)和[故障注入](verification/energy.txt)
- [逛展功耗、各档续航假设和实测方案](docs/07-功耗与逛展预算.md) · [蓝牙发现模型](engineering/discovery.py)
- [拔线时的屏幕、马达、灯环与保护门槛](docs/08-拔线与负载交接.md)

在 Linux 或 WSL 中用 `bash tests/native.sh` 运行主机测试，需要 GCC 和 AddressSanitizer。用带 NumPy 的 Python 3 环境执行 `python engineering/discovery.py` 更新无线模型。工具下载、设备专属资料和签名私钥不应跟踪到版本库。
