#!/usr/bin/env bash
# From repository root. Leave the C2 and D2 fabrication paths intact.
set -euo pipefail
export YAAR_HARDWARE_REV=E1
mkdir -p .work/route hardware/E1/{AK50E,EF47E}
python3 hardware/source/route_input.py
g++ -O3 -Wall -Wextra -Werror -pedantic -std=c++17 hardware/source/router.cpp -o .work/route/router_e1
top=(GND SYS +3V3 HAPTIC RTC_BACK)
common=(EPD_DIN EPD_CLK PAPER_EN PACK_OK_N EPD_CS EPD_RST EPD_BUSY LIGHT_EN LED_PG HAP_SDA HAP_SCL LED_GREEN LED_BLUE LED_AMBER VLED)
.work/route/router_e1 .work/route/AK50E.in hardware/E1/AK50E/routes.txt "${top[@]}" SCL SDA EPD_DC "${common[@]}" \
  L1R L1G L2R L7R L3R L6R L7G
.work/route/router_e1 .work/route/EF47E.in hardware/E1/EF47E/routes.txt "${top[@]}" EPD_DC SCL SDA "${common[@]}" \
  L3R L1R L6B KEY_R L8R L5B L4G L6R L7R L3B L5G L2R L6G L5R L4B
