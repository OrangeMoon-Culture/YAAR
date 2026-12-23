# 两种尺寸、六款主板固件

控制器为 E73-2G4M08S1C / nRF52840。基于 [Zephyr 4.4.3](https://github.com/zephyrproject-rtos/zephyr/tree/v4.4.3)、[对应清单](https://github.com/zephyrproject-rtos/zephyr/blob/v4.4.3/west.yml)及其 [MCUboot 固定版本](https://github.com/zephyrproject-rtos/mcuboot/tree/6d3b3d2c38ab20c242e5b9abb04d050086383eb2)。六款板分别编译、签名，板型写入签名覆盖的自定义 TLV 0xa0。工程样机保留 SWD 维修能力。签名保护升级路径，不能阻止能操作调试口的人读取或重刷整片芯片。

## Windows 构建

在仓库根目录用 PowerShell 和 Python 3.13。脚本只向本地缓存和独立临时目录写文件。已在包含中文的路径上构建。首次下载约 460 MB，校验 [SHA-256 清单](../tools/deps.lock.json)，解包和构建需额外磁盘空间。GitHub 生成归档有可能重新压缩，摘要变化时请核实来源。不要跳过校验。

```powershell
py -3.13 -m venv .work/venv
$py = (Resolve-Path .work/venv/Scripts/python.exe).Path
& $py -m pip install -r tools/requirements.txt -r client/requirements.txt
& $py tools/fetch_sdk.py --arm-windows
./tools/build_windows.ps1 -Dev
& $py tools/check_boards.py
& $py -m unittest tests.test_factory
```

- `-Dev` 首次为选中的型号各生成一枚 P-256 开发签名私钥，保存在受忽略的 `.work/signing-dev`。后续升级必须保留原私钥。`-Keys` 可改用 ASCII 路径下由维护者保管的 `AK50-revC.pem`、`EF47-revC.pem`、`AK50D-revD.pem`、`EF47D-revD.pem`、`AK50E-revE.pem` 与 `EF47E-revE.pem`。正式签名体系还需受控生成、备份、授权和泄露恢复流程。请勿公开私钥、设备归属码和含密钥的烧录文件。
- 在相同的工具链和密钥下可加 `-Incremental`。默认 `-Board All`，可选 `C2`、`D2`、`E1` 或单独指定 `AK50`、`EF47`、`AK50D`、`EF47D`、`AK50E`、`EF47E`。为兼容旧调用，`Both` 仍只编译两款 C2。`-FirmwareVersion 1.12.0` 同时控制状态版本、应用版本与 MCUboot 版本。升级必须比设备当前版本新。默认版本来自 [release.txt](release.txt)，对外提供的版本号对应唯一源码修订。
- 临时 ASCII 构建目录位置记录在 `.work/stageroot`。Zephyr 依赖为物理副本，依赖更新后使用 `-RefreshDependencies`。其中 `.work/venv`、`.work/tools` 和开发签名目录是指向仓库缓存的联接。清理时先确认联接目标，勿跟随联接删除源目录。
- Linux 可使用 `python tools/fetch_sdk.py`、GNU Arm Embedded 14.3.rel1 的 arm-none-eabi 工具链目录环境变量 `GNUARMEMB_TOOLCHAIN_PATH`、系统 dtc、同一 Python 环境及 `python tools/build_firmware.py --dev`。未在 Linux 交叉编译整套镜像。Linux 主机 C 测试在 Ubuntu WSL 运行。
- 已有 west 工程可指向 `ZEPHYR_BASE`，所需模块和目录以清单为准。使用缓存时支持 `--offline`、`--verify-only`。Windows 脚本默认从 `.work/z` 读源码。它不需要写用户全局 Python 或系统 PATH。

## 分配一块板

每套未配发的包在 `.work/images/1.12.0/板型/`。`factory.hex` 包含 MCUboot、已签名应用和一对 nRESET 配置字，尚无设备归属码。`update.bin` 仅用于升级已配发设备。`public.der` 是引导验签公钥。`manifest.json` 含型号、硬件修订号和文件摘要。受签名保护的 0xA0 自定义字段为 `AK50REVC`、`EF47REVC`、`AK50REVD`、`EF47REVD`、`AK50REVE` 或 `EF47REVE`。Rev D 只允许配 D2，D1 从未配发固件。Rev E 只允许配 E1。六款与 Rev B 的版本互斥。不要跨硬件沿用同一把签名私钥。应从可信渠道获取整套文件。用同目录公钥验签只能保证内部一致性。

```powershell
& $py tools/provision.py .work/images/1.12.0/AK50 --verify
& $py tools/provision.py .work/images/1.12.0/AK50
```

**C2、D2 和 E1 的上电复位。** 依据 [Nordic UICR](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/uicr.html?section=register.PSELRESET-0) 和 [Zephyr nRF UICR](https://docs.zephyrproject.org/latest/build/dts/api/bindings/arm/nordic%2Cnrf-uicr.html)，PSELRESET[0]、[1] 都必须指向 P0.18。工厂 HEX 只在 0x10001200、0x10001204 各放一个 32 位的 0x00000012。禁止改写其他 UICR 配置。片上引导和应用同时要求 gpio-as-nreset。烧录工装要支持 UICR，多地址段不能直接摊平成单一 BIN。给空白模块编程后断电重启，读回这两个字并示波检查 TP5。第一次编程必须使用稳定夹具供电，编程前不能假定管脚复位已经启用。若发现已有其他配置，不得自动擦除。OTA 只更新应用，不能补写 UICR。

第二条命令在 `.work/units/唯一编号/` 创建私密的 `unit.hex`、`owner.json` 与 `owner.png`。每板执行一次。归属二维码不含网址。两份凭据文件只交给该板持有人，保存在有访问控制的磁盘，勿把二维码贴在可被拍摄的位置。写入需使用正确接线的 SWD 和本机专用的 `unit.hex`。工具不自动擦除、不自动烧板。全片擦除会丢失记录和原归属，请先备份。USB-C 没有数据通路。首次上电和 SWD 的硬件前提见[电路说明](../docs/02-电路依据与验证边界.md)。

| 地址，结束地址不含在内 | 容量 | 用途 |
|---|---|---|
| 0x00000～0x10000 | 64 KiB | MCUboot |
| 0x10000～0x72000 | 392 KiB | 主应用，头部 512 B，末页留给交换尾标 |
| 0x72000～0xD5000 | 396 KiB | 备份与升级，第一扇区作为交换空间，升级从 0x73000 开始 |
| 0xD5000～0xFF000 | 168 KiB | 64 KiB × 2 日志、两页各双副本图像、两页设置 |
| 0xFF000～0x100000 | 4 KiB | 应用只读。前 16 B 归属码、YAAR、格式、型号、两个零字节、CRC32，共 28 B |

## 板上行为

- [主循环](app/src/main.c)独占业务状态、Flash 和待办任务。[蓝牙](app/src/ble.c)仅在回调里收短消息、切换连接标志和返回已完成的结果。被动扫描队列 80 条，超过 500 ms 的积压丢弃并统计。右短按开放连接 90 秒，独行和从独行暂停时改为右长按，未完成认证时限 30 秒，已认证空闲 180 秒后断开。断开后应用待生效设置。见[协议](../docs/03-设备协议与本地备份.md)。
- [按键](core/controls.c)采用外部上拉，24 ms 去抖，320 ms 双击窗口，180 ms 双键窗口，2 秒长按，开机时已按下的键需先释放。长按右键切换雷达，长按左键切换同频，组队时任一长按退出。双键长按暂停或恢复。雷达左短按进入 15 秒自愿贴贴。组队时左短按集合、左双击已到、双键短按合照、右双击等我。信标、雷达、同频和灯塔下双键短按记书签、右双击开关提醒，左双击请求翻页。
- 省电雷达利用 LIS2DW12 的运动中断，静置 120 秒后把扫描窗口占比从 6.25% 降到 2%，活动或按键后恢复。普通雷达固定 25%，贴贴期间临时提高。没有记录运动轨迹。使用校准的片内低频 RC。模组[内部原理图第 7 页](https://xonstorage.z8.web.core.windows.net/pdf/ebyte_e732g4m08s1c_sup12manufacturerlinknew.pdf#page=7)中 DCC 已配 L1 与 L2，对应 REG1 DC/DC。外引的 DCCH 不使用。
- [电源采样](app/src/power.c)使用 12 位 SAADC，增益 1/6，采集时间 40 µs，4 次过采样。启动先等待 270 ms。不高于 3.52 V 时禁用灯环和振动，低电后达到 3.65 V 恢复。未接 USB 时三次不高于 3.38 V 或一次低于 3.16 V 暂停，接入 USB 可唤醒查状态。电池包自身的保护电路仍必需。
- [板上仪表](core/instruments.c)使用 I²C 轮询 U10 和 U11，不修改电量计模型和时钟非易失参数。U11 每分钟与运行时间核对一次。有效日期与当前时间差超过 3 秒时保留已知运行时间，等控制端重新校时。整机掉电后无法离线推回绝对时间。倒计时由单调时钟执行，跨重启仅恢复当前绑定下尚未到期的有效记录。详见[内存与协议](../docs/03-设备协议与本地备份.md)。
- [保电算法](core/energy.c)须主动设置散场目标才会干预。10 分钟趋势、两档策略、重启恢复与失效条件见[场景复盘](../docs/05-场景评审与改版记录.md)。[驱动测试](../verification/instruments.txt)把日历与系统 UTC 对照，并检查传输中断、故障标记和全部有符号速率。[行为测试](../verification/energy.txt)覆盖计划、重启、换绑、掉电、采样退化与功耗动作。
- 1.3.0 起，在默认 USB 输入档，以及本次接线已观察到持续掉电时，所有灯环帧总亮度码限制为 300。拔线或重启会清除掉电标记。充电芯片控制、温控和电流上限独立执行。见[协议](../docs/03-设备协议与本地备份.md)和[试验台](../docs/04-应用与试验台.md)。
- [灯环驱动](core/ring.c)冷启动前重新读电池，常规读数和附加采样都须合格。1.4.1 起，离线门槛 3.65 V，接线 3.80 V，上限均为 4.28 V。PG 变动后 300 ms 内不启动，马达另需 3.55 / 3.70 V。详见[拔线和负载交接](../docs/08-拔线与负载交接.md)。确认关断状态下 P1.00 为低，拉起使能后每 1 ms 采一次，最多六次，须连续两次高才配置 LP5030。写前后和帧相同时检查电源，异常下降沿中断请求直接关断。关断成功才允许振动和刷屏。异常后至少 3 s 才能重试。1.2.1 起两次故障之间每次小于 60 s，累计三次就暂停自动启动。低电限制不累计。排查硬件后通过已认证控制端请求一次试亮，连续反馈正常 600 ms 后恢复。诊断区分电源与总线，见[故障注入](../verification/ring.txt)。实际关断延迟和 EN、PG 交叉时序须用示波器检查。
- Rev B 增设温控反馈。插入 USB 后要求 Q4 放行、三次有效采样且连续观察 800 ms 才允许高电流档请求和大负载。NTC2 开短路、拔线、样本年龄超 1.5 s 或电压异常均重置判定。温控输入是独立的硬件许可指示，无法证明电池插头所有触点完好。USB 输入降档与电芯充电保护仍独立运行。
- CC 判定用 10 ms 目标间隔，持续 60 ms 才放行。TIMER3 比较事件通过 PPI 直连 GPIOTE CLR，34 ms 未续期退回低档，超过 4 ms 的陈旧采样不能续期。[硬件定时](app/src/guard.c)独立于主循环，TIMER4 为马达设置 110 ms 截止。保留 BLE 已用通道。资源申请失败不放行。依据 [USB Type-C 2.4 的 tSinkAdj](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/196/USB-Type_2D00_C-Spec-R2.4-_2D00_-October-2024.pdf#page=227)预留软件余量。需测实板从 CC 变化到实际输入电流回落的总延迟，时钟失效、器件故障与 MCU 引脚卡高不在此保证内。
- [电子纸](app/src/display.c)在 C2 上驱动完整 V2 模块，在 D2、E1 上驱动 GDEY0154D67 裸屏。D2 与 E1 的[振动驱动](core/haptics.c)和[专用总线](app/src/haptic_bus.c)随每次振动断电。时序、朝向、引脚和电气限制见 [D2 说明](../docs/09-D2振动与裸屏.md)。三个版本的逻辑点阵每行从左到右，先高位，1 表示白色。写卡、显示是两次独立操作。首次使用可立即完整刷新，两次刷新至少相隔 180 秒，重启发现设置或卡片也先等待。离线低于 3.75 V 或 1.4.1 起接线低于 3.90 V 暂缓。1.4.0 起[回执](core/screen.c)必须与当前页及其存档版本匹配，才会按日维护。未观察到 BUSY 高低过程不报成功。绘制结束后深睡、挂起 SPI、释放输出并断电。面板断电保持图像。马达和全刷不与灯环同时启动。
- [升级](core/image.c)先核对地址、头、板型、版本、被信任密钥标识，再发起 MCUboot 测试启动。MCUboot 在启动时执行签名验证。下载和应用时要求纯电池至少 3.75 V，接 USB 至少 3.65 V，且已解除供电限制。启动通过 12 秒观察窗、允许大负载且无关键故障再确认。看门狗在交换期间由 MCUboot 喂入。回滚只覆盖试运行窗口内未确认的固件，不能救回损坏的引导区或不兼容的持久数据迁移。

- [逐光](../docs/19-逐光与遮光.md)从 1.12.0 起支持。E1 用 [VEML7700-TR 双曝光](core/daylight.c)，设备树声明 U15，项目驱动独占。`CONFIG_VEML7700=n` 阻止 Zephyr 通过设备树再装入一份驱动。C2、D2 不探测 0x10。三种版次统一使用 `firmware/release.txt` 中的版本号。
- [展会留位](../docs/17-展会留位.md)从 1.11.0 起支持。选用只记主动并切到雷达后，短按左键邀请，左键再按一次或右键短按撤回，长按右键两秒配置。非默认规则在旧版下读成锁定暂停。见[存储故障注入](../verification/journal.txt)和[历史读取测试](../verification/rollback.txt)。
- [同频灯光](../docs/16-同频灯光.md)从 1.10.0 起在进入动态效果时短暂提高接收占空比，按最新节拍平滑校正。最多转达四次，断开时旧参考会过期。保持 160 ms 最短广播间隔。白灯先算峰值预算，最低亮度在对称灯位间分配通道码。主机回归见[节拍、电流码与启动次数](../verification/rhythm.txt)。
- [全员入镜](../docs/15-全员入镜.md)从 1.9.0 起支持。控制端在前台拍照，挂件只接收灯光预约。接收端从空中剩余时间扣掉队列延迟和一个代传时间格。合照时本地亮灯加回已消耗的格数。预约在断开时完成，超过 1.25 秒即作废。
- [双点回执](../docs/14-擦肩与双点回执.md)从 1.8.0 起支持，普通雷达维持 25% 接收窗口。回执只改变广播间隔和灯位。确认窗口结束、身份轮换、进入配置或切换模式后均清掉本次回执。
- [独行和下一声](../docs/11-独行与下一声.md)从 1.7.0 起支持。暂停后长按左键进入。独行短按左键查询，双击右键计时，双击左键翻页。核对配置的两份私密副本和[旧固件回退](../tests/rollback.sh)需要完整 Git 历史。运行 `bash tests/rollback.sh` 实读旧版本。
- [离线行程](../docs/10-离线行程.md)使用两个已有的设置扇区，最多五场，每场可提前提醒。1.6.0 起通过认证后整份写入，确认后再断开。使用 [RTC 与常规保护](core/agenda.c)和[十个单次进度字](core/nvm.c)，不增加选择引脚或广播字段。

## 复核

主机测试需 GCC。Windows 通过 WSL 执行下列步骤。Rev C 自 1.2.0 支持，Rev D 自 1.5.0 支持。Rev E 自 1.12.0 支持。C2、D2 以本机留存的 1.11.0 开发签名包为基线。E1 首次支持，用相同源码和专用开发密钥构建实验编号 0.0.1 作为交换基线。不得发布或向实际设备配发模拟基线。缺少旧包时可在独立测试目录用下方注释命令模拟，不应覆盖留存包。两个版本必须使用相同板型的同一枚签名密钥。

```powershell
wsl -d Ubuntu -- bash tests/native.sh
# ./tools/build_windows.ps1 -Dev -Board C2 -FirmwareVersion 1.11.0
# ./tools/build_windows.ps1 -Dev -Board D2 -FirmwareVersion 1.11.0
./tools/build_windows.ps1 -Dev -Board E1 -FirmwareVersion 0.0.1
./tools/build_windows.ps1 -Dev -FirmwareVersion 1.12.0
& $py tools/check_boards.py
& $py -m unittest tests.test_factory
wsl -d Ubuntu -- bash tests/boot.sh
```

[交叉检查](../verification/firmware.txt)解析真实生成的设备树、Kconfig 和 ELF，并对照硬件实际连接表。[MCUboot 测试](../verification/boot.txt)把未经改写的 bootutil、TinyCrypt 和 ASN.1 源码编进 Linux 主机程序，使用模拟 NOR 和真实签名包，验证试启动、确认、回滚、拒绝错误镜像和每次擦写完成后的掉电点。它模拟分区状态，不能代替 nRF52840 上的指令执行、擦写中途掉压、抖动、BLE 配对、持续功耗、温升和 RF 实测。签名含随机量，文件哈希和长度会因重新构建而变化。
