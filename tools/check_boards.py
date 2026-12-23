"""Cross-check pin tables exported from KiCad with the compiled Zephyr app/device tree."""
from pathlib import Path
import csv
import os
import sys
import argparse
from elftools.elf.elffile import ELFFile

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from client.models import HARDWARE

WORK = BASE / ".work"
Z = Path(os.environ.get("ZEPHYR_BASE", WORK / "z/zephyr"))
sys.path.insert(0, str(Z / "scripts/dts/python-devicetree/src"))
from devicetree import dtlib

GPIO = {
    "key-l": ("KEY_L", 1),
    "key-r": ("KEY_R", 1),
    "motion": ("MOTION", 0),
    "usb-high": ("USB_HIGH", 0),
    "pack-ok": ("PACK_OK_N", 1),
    "pg": ("PG_N", 1),
    "charging": ("CHG_N", 1),
    "led-blue": ("LED_BLUE", 1),
    "led-amber": ("LED_AMBER", 1),
    "led-green": ("LED_GREEN", 1),
    "led-pg": ("LED_PG", 0),
    "light-en": ("LIGHT_EN", 0),
    "motor": ("HAPTIC", 0),
    "paper-en": ("PAPER_EN", 0),
    "paper-busy": ("EPD_BUSY", 0),
    "paper-sck": ("EPD_SCK", 0),
    "paper-mosi": ("EPD_MOSI", 0),
    "paper-cs": ("EPD_CS", 1),
    "paper-dc": ("EPD_DC", 0),
    "paper-rst": ("EPD_RST", 1),
}
BUS = {"bus": [(12, "SDA"), (11, "SCL")], "paper": [(4, "EPD_SCK"), (5, "EPD_MOSI")]}
MAP = {
    "boot": (0, 0x10000),
    "slot0": (0x10000, 0x62000),
    "slot1": (0x72000, 0x63000),
    "storage": (0xD5000, 0x2A000),
    "factory": (0xFF000, 0x1000),
}
FLAGS = {
    "boot": "BOOT_SWAP_USING_OFFSET MCUBOOT_DOWNGRADE_PREVENTION BOOT_SIGNATURE_TYPE_ECDSA_P256 BOOT_VALIDATE_SLOT0 BOOT_WATCHDOG_FEED_NRFX_WDT",
    "app": "BT_SMP_SC_PAIR_ONLY BT_PRIVACY BT_BROADCASTER BT_OBSERVER BT_PERIPHERAL BT_CTLR_PRIVACY BT_LL_SW_SPLIT BT_LLL_VENDOR_NORDIC "
    "MCUBOOT_BOOTLOADER_MODE_SWAP_USING_OFFSET HW_STACK_PROTECTION CSPRNG_ENABLED HARDWARE_DEVICE_CS_GENERATOR "
    "PSA_WANT_ALG_HMAC NRFX_GPPI SOC_FLASH_NRF_PARTIAL_ERASE SOC_FLASH_NRF_RADIO_SYNC_TICKER PM_DEVICE_RUNTIME "
    "CLOCK_CONTROL_NRF_K32SRC_RC_CALIBRATION CLOCK_CONTROL_NRF_K32SRC_500PPM MPU_STACK_GUARD",
}


def check(v, explain):
    if not v:
        raise ValueError(explain)


def board(model, path):
    rev = HARDWARE[model]
    project = BASE / "hardware" / {"C": "", "D": "D2", "E": "E1"}[rev] / model
    with (project / "pins.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
        pins = {row["Net"]: row["Pin"] for row in rows if row["Ref"] == "U1" and row["Net"] != "NC"}
    pads = {(r["Ref"], r["Land"]): r["Net"] for r in rows}
    if rev == "E":
        for ref, local, net in [
            ("R54", "DATA_M", "SDA"),
            ("R55", "CLK_M", "SCL"),
            ("R56", "HDATA_M", "HAP_SDA"),
            ("R57", "HCLK_M", "HAP_SCL"),
        ]:
            check(
                pads[ref, "1"] == local and pads[ref, "2"] == net and net not in pins,
                ref + " source resistor",
            )
            pins[net] = pins.pop(local)
        check([pads["U15", k] for k in "1234"] == ["SCL", "+3V3", "GND", "DATA_ALS"], "U15 pinout")
        check(pads["R58", "1"] == "DATA_ALS" and pads["R58", "2"] == "SDA", "U15 source resistor")
    else:
        check(all(ref != "U15" for ref, _ in pads), "unexpected U15")
    built = path / model
    dts = dtlib.DT(str(built / "app/zephyr/zephyr.dts"))
    node = dts.label2node
    boot_tree = dtlib.DT(str(built / "boot/zephyr/zephyr.dts"))
    for target, tree in (("app", dts), ("boot", boot_tree)):
        uicr = tree.label2node["uicr"]
        check(
            uicr.name == "uicr@10001000" and "gpio-as-nreset" in uicr.props, "PSELRESET " + target
        )
        build = (built / target / "build.ninja").read_text("utf8")
        check("-DNRF_CONFIG_GPIO_AS_PINRESET" in build, "nRESET SDK option " + target)
    user = dts.get_node("/zephyr,user").props
    check(dts.get_node("/").props["model"].to_string() == f"YAAR {model} Rev {rev}", "board model")
    extra = {"hap-sda": ("HAP_SDA", 6), "hap-scl": ("HAP_SCL", 6)} if rev in "DE" else {}
    # GPIO_OPEN_DRAIN = SINGLE_ENDED | LINE_OPEN_DRAIN. No internal pull.
    for p, (net, polarity) in (GPIO | extra).items():
        port, idx, active = dtlib.to_nums(user[p + "-gpios"].value)
        name = dts.phandle2node[port].labels[0].replace("gpio", "P")
        check(pins[net].split("/")[0] == f"{name}.{idx:02}" and active == polarity, net)
    # Nordic nRF52840 aQFN73 Table 1. Avoid all low-frequency-only pads
    # for either TWIM as well as the panel clock and data.
    fast = {"P0.06", "P0.07", "P0.08", "P0.13", "P0.24", "P0.26", "P1.00", "P1.09"}
    for n in ["SCL", "SDA", "EPD_SCK", "EPD_MOSI", *(["HAP_SDA", "HAP_SCL"] if extra else [])]:
        check(pins[n] in fast, "unqualified or LF-only pad: " + n)
    if extra:
        for x, y in [
            ("EPD_BUSY", "P1.02"),
            ("CHG_N", "P1.06"),
            ("HAP_SDA", "P1.09"),
            ("HAP_SCL", "P0.07"),
        ]:
            check(pins[x] == y, x + " integrated pin")
        for label in ("i2c1", "spi1"):
            check(
                node[label].props["status"].to_string() == "disabled", "reserve TWIM1 exclusively"
            )
    else:
        check("hap-scl-gpios" not in user and "hap-sda-gpios" not in user, "unexpected C2 bus")
    check(("window" in node) == (rev == "E"), "sensor presence")
    if rev == "E":
        light = node["window"]
        check(
            light.parent is node["i2c0"]
            and light.props["status"].to_string() == "okay"
            and light.props["reg"].to_num() == 16
            and light.props["compatible"].to_string() == "vishay,veml7700",
            "U15 bus and 7-bit address",
        )
    check(node["gpio1"].props["sense-edge-mask"].to_num() & 1, "PG low-power interrupt")
    for bus, bits in BUS.items():
        for state in ["on", "off"]:
            cfg = node[bus + "_" + state].nodes["group1"].props
            check(("low-power-enable" in cfg) == (state == "off"), bus + " sleep")
            if bus == "bus" and state == "on":
                check(cfg["nordic,drive-mode"].to_num() == 7, "SDA/SCL require H0D1")
            values = cfg["psels"].to_nums()
            check(len(values) == len(bits), "bus map width")
            for (func, net), value in zip(bits, values):
                check(
                    value >> 24 == func and pins[net] == f"P0.{value&31:02d}" and not value & 32,
                    net,
                )
    channels = dtlib.to_nums(user["io-channels"].value)
    check(len(channels) == 6, "ADC count")
    for i, net in enumerate(("VBAT_SENSE", "CC_A_ADC", "CC_B_ADC")):
        ref, ain = channels[i * 2 : 2 * i + 2]
        check(dts.phandle2node[ref] is node["adc"] and pins[net].endswith("/A" + str(ain)), net)
    check(pins["RESET_N"] == "RESET" and "gpio-as-nreset" in node["uicr"].props, "reset")
    check(pins["SWDIO"] == "SWDIO" and pins["SWDCLK"] == "SWDCLK", "debug")
    check(node["reg1"].props["regulator-initial-mode"].to_num() == 1, "DCDC")
    for name, reg in MAP.items():
        check(tuple(node[name + "_partition"].props["reg"].to_nums()) == reg, name)
    check("read-only" in node["factory_partition"].props, "factory page")
    check(node["i2c0"].props["clock-frequency"].to_num() == 100000, "TWIM speed")
    for label in ["timer3", "timer4"]:
        check(node[label].props["status"].to_string() == "disabled", "reserved timer")
    for folder, flags in FLAGS.items():
        conf = (built / folder / "zephyr/.config").read_text("utf8")
        for key in flags.split():
            check("CONFIG_" + key + "=y\n" in conf, folder + " / " + key)
        if folder == "app":
            check("CONFIG_VEML7700=y" not in conf, "single sensor owner required")
            check("CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC=32768\n" in conf, "RTC cycle scale")
            check("CONFIG_ZERO_LATENCY_IRQS=y" not in conf, "unmasked IRQs in raise callbacks")
            check("CONFIG_BT_BONDABLE=y" not in conf, "unexpected system bond")
            check("CONFIG_ROM_START_OFFSET=0x200" in conf, "ROM offset")
            check("CONFIG_BT_ATT_PREPARE_COUNT=14" in conf, "long writes")
            for source in ("RC", "RC_CALIBRATION", "500PPM"):
                check(f"CONFIG_CLOCK_CONTROL_NRF_K32SRC_{source}=y" in conf, "LFRC " + source)
    with (built / "app/zephyr/zephyr.elf").open("rb") as f:
        elf = ELFFile(f)
        check(elf["e_machine"] == "EM_ARM", "ELF architecture")
        syms = elf.get_section_by_name(".symtab")
        for symbol in (
            "bt_enable",
            "guard_charge",
            "guard_charge_live",
            "nrfx_gppi_conn_alloc",
            "io_render",
            "y_ring_render",
            "y_lamp_update",
            "y_test_pattern",
            "power_start",
            "power_charge_valid",
            "power_lost",
            "radio_poll",
            "y_handle",
            "y_energy_start",
            "y_energy_poll",
            "y_energy_goal",
            "y_energy_sync",
            "y_energy_health",
            "y_gauge_read",
            "y_clock_read",
            "y_clock_store",
            "instrument_bus",
            "boot_request_upgrade",
            "boot_write_img_confirmed",
            "y_finish",
            "power_poll",
            "panel_poll",
            "panel_isolate",
            "y_screen_begin",
            "y_screen_finish",
            "y_screen_info",
            "y_agenda_poll",
            "y_agenda_set",
            "y_agenda_info",
            "ep_stamp",
            "ep_cue",
            "ep_peek",
            "y_next_info",
            "ep_solo_lock",
            "ep_hand_lock",
            "ep_slots",
            "ep_read_rule",
            "radio_stopping",
            "ep_countdown",
            "ep_receive_at",
            "y_owner_read",
        ):
            check(syms.get_symbol_by_name(symbol), "missing from ELF: " + symbol)
        for name in ("y_haptic", "hbus_discharged", "hbus_off", "hbus_read", "hbus_write"):
            check(
                bool(syms.get_symbol_by_name(name)) == bool(extra),
                "wrong switched-bus ELF: " + name,
            )
        for name in ("y_window_poll", "y_window_off", "y_window_wait"):
            check(bool(syms.get_symbol_by_name(name)) == (rev == "E"), "window driver: " + name)
        memory = sum(
            x["sh_size"]
            for x in elf.iter_sections()
            if x["sh_flags"] & 2 and 0x20000000 <= x["sh_addr"] < 0x20040000
        )
        check(memory < 230 * 1024, "RAM headroom")
    sizes = {i: (built / i / "zephyr/zephyr.bin").stat().st_size for i in ("app", "boot")}
    check(sizes["boot"] <= 65536 and sizes["app"] <= 0x61000 - 256, "flash headroom")
    ninja = (built / "boot/build.ninja").read_text(encoding="utf8")
    check("MIN_SECTOR_COUNT=99" in ninja, "boot simulator/real sector count")
    return [
        f"PASS {model} Rev {rev}: {len(GPIO|extra)} GPIO maps+polarities, 4 active/sleep bus pins{' and two switched high-speed pins' if extra else ''}, 3 ADC channels, RESET + SWD, boot and app GPIO-as-nRESET",
        f"PASS {model}: 5 partitions, factory read-only, 99 sectors max, 2 timer reservations, security flags, ARM ELF functions incl. PG interrupt, gauge, calendar, power policy, agenda, one-shot progress, solo and on-demand locks, admission, guarded settings, stop retry, next alert, group photo, RX timestamp, screen receipts and isolation",
        *(
            [
                f"PASS {model}: four series MCU nets, U15 pinout and SDA damper, TWIM0 address 0x10, single sensor driver and ARM ELF entry points"
            ]
            if rev == "E"
            else []
        ),
        f"{model}: boot {sizes['boot']}/65536 B, unsigned app {sizes['app']}/401408 B including header space, allocated RAM sections {memory}/262144 B",
    ]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    default = WORK / "firmware"
    if os.name == "nt" and (WORK / "stageroot").is_file():
        default = (
            Path((WORK / "stageroot").read_text(encoding="utf-8-sig").strip()) / ".work/firmware"
        )
    p.add_argument("--build", type=Path, default=default)
    args = p.parse_args()
    result = []
    for m in HARDWARE:
        result.extend(board(m, args.build))
    print(*result, sep="\n")
    (BASE / "verification/firmware.txt").write_bytes(("\n".join(result) + "\n").encode("utf8"))
