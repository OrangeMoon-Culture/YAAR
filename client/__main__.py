"""Command line tool for local devices. No cloud service required."""
import argparse
import asyncio
import getpass
import hashlib
import json
import struct
import re
from datetime import datetime
import sys
from pathlib import Path
from dataclasses import replace
from .archive import save_offline
from .ble import scan, connection
from .models import HARDWARE, IMAGE_TAGS
from .protocol import Op, MODELS, MODES, RULES, DAYLIGHT, Config, DeviceError, ProtocolError


def appointment(text):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-5][0-9]),(?:0|3|5|10|15|20|30|45)", text):
        raise argparse.ArgumentTypeError("格式示例 2026-12-23T12:20+08:00,10")
    instant, lead = text.split(",")
    try:
        when = datetime.fromisoformat(instant.replace("Z", "+00:00"))
        if not 2023 <= when.year <= 2100:
            raise ValueError
        return int(when.timestamp()), int(lead)
    except (ValueError, OverflowError, OSError):
        raise argparse.ArgumentTypeError("请检查日期和时区") from None


def parser():
    p = argparse.ArgumentParser(description="YAAR 回声通行证调试与离线备份")
    p.add_argument("--address", help="仅连接此次扫描中匹配的地址")
    p.add_argument("--unit", type=Path, help="烧录工具输出的私密 owner.json，省略时隐藏输入归属码")
    p.add_argument("--small", action="store_true", help="兼容 23 字节 MTU 的旧适配器")
    sub = p.add_subparsers(dest="cmd", required=True)
    for cmd, desc in [
        ("scan", "扫描"),
        ("info", "电量、故障与设置"),
        ("health", "仪表读数、时钟与保电计划"),
        ("next", "查询下一声提醒的来源与剩余时间，需固件 1.7.0 或更新版本"),
        ("screen", "查看电子纸回执和剩余等待时间"),
        ("bind", "初次绑定"),
        ("locate", "寻物灯"),
        ("lamp-check", "排除灯环故障后，执行一次低亮绿灯检查"),
        ("abort", "终止传输"),
    ]:
        sub.add_parser(cmd, help=desc)
    light = sub.add_parser("daylight", help="读取感光窗，或修改 E1 的自动调光")
    light.add_argument("--mode", choices=DAYLIGHT, help="手动、随光、遮光熄灯")
    journal = sub.add_parser("collection", help="读取或修改收录规则与留位数")
    journal.add_argument("--rule", choices=RULES, help="顺序、展会留位、话题优先、只记主动")
    journal.add_argument("--radar", action="store_true", help="同时切到雷达，搭配 hand 开启按需见面")
    light = sub.add_parser("group-light", help="发送小队合照灯光请求后断开蓝牙，不操作相机")
    light.add_argument("--team", type=int, required=True, metavar="1…9999")
    agenda = sub.add_parser("agenda", help="离线行程，不加参数可查阅挂件中的时间与提醒进度")
    select = agenda.add_mutually_exclusive_group()
    select.add_argument("--at", action="append", type=appointment, metavar="2026-12-23T12:20+08:00,10",
                        help="含时区的整分钟和提前量，按顺序重复 1–5 次会替换整个行程")
    select.add_argument("--clear", action="store_true", help="清除挂件上的行程和进度")
    agenda.add_argument("--motor-only", action="store_true", help="仅振动，须已启用振动")
    goal = sub.add_parser("goal", help="按剩余分钟数制定散场保电计划，填 0 清除")
    goal.add_argument("minutes", type=int, metavar="0 或 5…1440")
    goal.add_argument("--reserve", type=int, default=20, metavar="10…50")
    config = sub.add_parser("config", help="修改指定的设置，断开后生效")
    for field in Config.__dataclass_fields__:
        config.add_argument(
            "--" + field, type=int, help=str(dict(enumerate(MODES))) if field == "mode" else None
        )
    for cmd, values in [
        ("timer", range(181)),
        ("call", range(1, 5)),
        ("panel", [0, 1]),
        ("show", [0, 1]),
        ("test", range(5)),
    ]:
        sub.add_parser(cmd).add_argument(
            "value", type=int, choices=values, metavar=f"{values[0]}…{values[-1]}"
        )
    for cmd in ("read-card", "write-card"):
        card = sub.add_parser(cmd)
        card.add_argument("page", type=int, choices=[0, 1])
        card.add_argument("bitmap", type=Path, help="200 × 200，行优先，最高位在左，1 为白，5000 字节")
    for cmd in ("backup", "sync"):
        s = sub.add_parser(cmd, help="校验后存到本地" + ("，同时确认并清空设备本批次" if cmd == "sync" else "，保留设备原记录"))
        s.add_argument("folder", type=Path)
    release = sub.add_parser("release", help="解除设备绑定并删除行程和电子纸归档，请先清除屏上显示的私密内容")
    release.add_argument("--confirm", choices=["DROP"], required=True)
    ota = sub.add_parser("update", help="写入已签名的单板升级镜像，会重启")
    ota.add_argument("manifest", type=Path)
    return p


def progress(n, total):
    print(
        f"\r{n:6d} / {total:6d} 字节  {100*n/total:5.1f}%", end="\n" if n == total else "", flush=True
    )


def image_from(path, expected, current=None):
    manifest = json.loads(path.read_text("utf8"))
    if (
        manifest.get("schema") != 1
        or manifest["model"] != expected
        or manifest.get("hardware") != HARDWARE.get(expected)
        or expected not in MODELS.values()
    ):
        raise ValueError("升级包与板型或硬件修订号不符")
    blob = (path.parent / "update.bin").read_bytes()
    if (
        len(blob) != manifest["application_bytes"]
        or not 532 <= len(blob) <= 0x61000
        or struct.unpack_from("<IIHH", blob) != (0x96F3B83D, 0, 512, 16)
    ):
        raise ValueError("升级包长度或格式错误")
    offset = 512 + struct.unpack_from("<I", blob, 12)[0]
    tag = struct.pack("<HHHH8s", 0x6908, 16, 0xA0, 8, IMAGE_TAGS[expected].encode())
    version = struct.unpack_from("<BBH", blob, 20)
    if blob[offset : offset + 16] != tag or ".".join(map(str, version)) != manifest["version"]:
        raise ValueError("固件硬件标记或版本不一致")
    if current and version <= tuple(map(int, current.split("."))):
        raise ValueError("需要比设备当前版本更新的签名包")
    if hashlib.sha256(blob).hexdigest() != manifest["update_sha256"]:
        raise ValueError("升级包与清单不符")
    return blob


async def execute(args):
    if args.cmd == "scan":
        devices = await scan()
        for dev, adv in devices:
            print(dev.address, adv.local_name or dev.name or "YAAR", adv.rssi, "dBm")
        if not devices:
            print("未发现设备，请短按右键后重试。独行、按需见面及其暂停状态须长按右键两秒")
        return
    unit = json.loads(args.unit.read_text("utf8")) if args.unit else None
    key = bytes.fromhex(unit["owner"] if unit else getpass.getpass("归属码（输入隐藏） "))
    async with connection(key, args.address, args.small) as s:
        if unit and unit["model"] != MODELS[s.model]:
            raise ValueError("归属码文件与板型不匹配")
        state = await s.login()
        cmd = args.cmd
        if cmd == "daylight":
            if state.model not in (5, 6) or not state.bound or tuple(map(int, state.version.split("."))) < (1, 12, 0):
                raise ValueError("请绑定 E1 并使用 1.12.0 或更新的固件")
            chosen = DAYLIGHT.index(args.mode) if args.mode else None
            report = await s.daylight(chosen)
            for _ in range(5):
                if report["mode"] == "manual" or report["age_ms"] is not None or report["fault"]:
                    break
                await asyncio.sleep(0.25)
                report = await s.daylight()
            if chosen is not None and DAYLIGHT[chosen] != report["mode"]:
                raise ProtocolError("感光模式未保存，请核对")
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return
        if cmd == "collection":
            if tuple(map(int, state.version.split("."))) < (1, 11, 0) or not state.bound:
                raise ValueError("请先绑定并使用 1.11.0 或更新的固件")
            rule = RULES.index(args.rule) if args.rule else None
            report = await s.journal(rule, radar=args.radar)
            state = await s.info()
            if state.count + report.remaining[3] != 1536 or (args.radar and state.config.mode != 2):
                raise ProtocolError("记录数量或模式不一致，请断开重连并检查")
            result = report.public()
            result["mode"] = MODES[state.config.mode]
            result["hold_right_to_connect"] = (await s.next_alert())["hold_right_to_connect"]
            if report.rule == 3:
                result["radio"] = {
                    0: "当前暂停",
                    2: "按需见面。短按左键邀请最多 15 秒，确认后最多再回执 5.7 秒。再按一次可取消",
                    6: "独行关闭相遇收发",
                }.get(state.config.mode, "当前模式仍有广播。切到雷达才会按需见面")
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return
        if cmd == "group-light":
            if tuple(map(int, state.version.split("."))) < (1, 9, 0):
                raise ValueError("合照灯光联动需要 1.9.0 或更新固件")
            if not state.bound or state.config.mode != 4 or state.config.team != args.team:
                raise ValueError("请先绑定并核实挂件已经设置为指定小队")
            await s.group_light(args.team)
            return
        if cmd == "next":
            if tuple(map(int, state.version.split("."))) < (1, 7, 0):
                raise ValueError("下一声需要 1.7.0 或更新固件")
            print(json.dumps(await s.next_alert(), ensure_ascii=False, indent=2))
            return
        if cmd == "agenda":
            if args.motor_only and not args.at:
                raise ValueError("仅在设置行程时使用 --motor-only")
            if tuple(map(int, state.version.split("."))) < (1, 6, 0):
                raise ValueError("离线行程需要 1.6.0 或更新固件")
            if args.at or args.clear:
                result = await s.set_agenda(args.at or [], args.motor_only)
            else:
                result = await s.agenda()
            for row in result["rows"]:
                row["local"] = datetime.fromtimestamp(row["start"]).astimezone().isoformat(timespec="minutes")
            print(json.dumps(result, ensure_ascii=False, indent=2))
            if result["rows"]:
                print("断开后生效。已发起只表示固件提交了提醒，不能确认佩戴者已感知。")
            return
        if cmd == "screen":
            print(json.dumps(await s.screen_info(), ensure_ascii=False, indent=2))
            print("回执只说明驱动流程，实际画面和残影须目视核对。")
            return
        if cmd in ("health", "goal"):
            if cmd == "health":
                result = await s.health()
            elif not args.minutes:
                result = await s.goal()
            elif 5 <= args.minutes <= 1440:
                result = await s.goal(
                    (await s.info()).epoch + max(301, args.minutes * 60), args.reserve
                )
            else:
                raise ValueError("请填写 5–1440 分钟，或用 0 清除")
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return
        if cmd in ("bind", "locate", "abort"):
            await s.call(Op[cmd.upper()])
        elif cmd == "lamp-check":
            await s.call(Op.LAMP_CHECK)
            await asyncio.sleep(1.8)
            if (await s.info()).cards & 32:
                print("未通过检查，仍暂停灯环。请检查硬件。")
            else:
                print("反馈通过，仍须目视确认绿灯和亮度。")
        elif cmd == "config":
            values = {
                k: v
                for k, v in vars(args).items()
                if k in Config.__dataclass_fields__ and v is not None
            }
            cfg = replace(state.config, **values)
            if cfg.mode == 6 and tuple(map(int, state.version.split("."))) < (1, 7, 0):
                raise ValueError("独行需要 1.7.0 或更新固件")
            await s.call(Op.CONFIG, cfg.pack())
            if (await s.info()).config != cfg:
                raise ProtocolError("设置回读不一致，请重连检查")
            if cfg.mode == 6:
                print("断开后独行。按左键查下一声提醒，重新连接须长按右键两秒。")
        elif cmd in ("timer", "call", "panel", "show", "test"):
            await s.call(Op[cmd.upper()], bytes([args.value]))
        elif cmd == "release":
            await s.call(Op.RELEASE, b"DROP")
        elif cmd in ("sync", "backup"):

            async def save(batch):
                receipt = await asyncio.to_thread(save_offline, batch, args.folder)
                print("已回读验证", receipt["count"], "条记录，批次摘要", receipt["sha256"])
                return receipt

            if not await s.sync(save, clear=(cmd == "sync")):
                print("设备暂无新记录")
            elif cmd == "backup":
                print("原记录已保留")
        elif cmd == "write-card":
            await s.put_card(args.page, args.bitmap.read_bytes(), progress)
        elif cmd == "read-card":
            data = await s.get_card(args.page)
            with args.bitmap.open("xb") as out:
                out.write(data)
        elif cmd == "update":
            model = MODELS[s.model]
            await s.update(model, image_from(args.manifest, model, state.version), progress)
            print("已暂存镜像，重启后请再次连接核对版本和自检结果")
            return
        print(json.dumps((await s.info()).public(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        asyncio.run(execute(parser().parse_args()))
    except (ValueError, KeyError, OSError, DeviceError, ProtocolError, ImportError) as exc:
        sys.exit(str(exc))
