"""Cross-check pin tables exported from KiCad with the compiled Zephyr app/device tree."""
from pathlib import Path
import csv
import os
import sys
import argparse
from elftools.elf.elffile import ELFFile

BASE = Path(__file__).resolve().parents[1]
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
    with (BASE / "hardware" / model / "pins.csv").open(encoding="utf-8-sig") as f:
        pins = {
            row["Net"]: row["Pin"]
            for row in csv.DictReader(f)
            if row["Ref"] == "U1" and row["Net"] != "NC"
        }
    built = path / model
    dts = dtlib.DT(str(built / "app/zephyr/zephyr.dts"))
    node = dts.label2node
    boot_tree = dtlib.DT(str(built / "boot/zephyr/zephyr.dts"))
    for target, tree in (("app", dts), ("boot", boot_tree)):
        uicr = tree.label2node["uicr"]
        check(uicr.name == "uicr@10001000" and "gpio-as-nreset" in uicr.props, "PSELRESET " + target)
        build = (built / target / "build.ninja").read_text("utf8")
        check("-DNRF_CONFIG_GPIO_AS_PINRESET" in build, "nRESET SDK option " + target)
    user = dts.get_node("/zephyr,user").props
    check(dts.get_node("/").props["model"].to_string() == f"YAAR {model} Rev C", "board model")
    for p, (net, polarity) in GPIO.items():
        port, idx, active = dtlib.to_nums(user[p + "-gpios"].value)
        name = dts.phandle2node[port].labels[0].replace("gpio", "P")
        check(pins[net].split("/")[0] == f"{name}.{idx:02}" and active == polarity, net)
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
            check("CONFIG_BT_BONDABLE=y" not in conf, "unexpected system bond")
            check("CONFIG_ROM_START_OFFSET=0x200" in conf, "ROM offset")
            check("CONFIG_BT_ATT_PREPARE_COUNT=14" in conf, "long writes")
    with (built / "app/zephyr/zephyr.elf").open("rb") as f:
        elf = ELFFile(f)
        check(elf["e_machine"] == "EM_ARM", "ELF architecture")
        syms = elf.get_section_by_name(".symtab")
        for symbol in (
            "bt_enable",
            "guard_charge",
            "nrfx_gppi_conn_alloc",
            "io_render",
            "y_ring_render",
            "y_lamp_update",
            "y_test_pattern",
            "power_request_mv",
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
            "y_owner_read",
        ):
            check(syms.get_symbol_by_name(symbol), "missing from ELF: " + symbol)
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
        f"PASS {model} Rev C: {len(GPIO)} GPIO maps+polarities, 4 active/sleep bus pins, 3 ADC channels, RESET + SWD, boot and app GPIO-as-nRESET",
        f"PASS {model}: 5 partitions, factory read-only, 99 sectors max, 2 timer reservations, security flags, ARM ELF functions incl. PG interrupt, gauge, calendar, power policy, screen receipts and isolation",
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
    for m in ["AK50", "EF47"]:
        result.extend(board(m, args.build))
    print(*result, sep="\n")
    (BASE / "verification/firmware.txt").write_bytes(("\n".join(result) + "\n").encode("utf8"))
