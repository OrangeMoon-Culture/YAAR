#!/usr/bin/env bash
# From repository root. D2 and C2 deliberately use distinct output directories.
set -euo pipefail
export YAAR_HARDWARE_REV=D2
mkdir -p .work/route hardware/D2/{AK50D,EF47D}
python3 hardware/source/route_input.py
g++ -O3 -Wall -Wextra -Werror -pedantic -std=c++17 hardware/source/router.cpp -o .work/route/router_d2
common=(GND SYS +3V3 EPD_CS EPD_RST EPD_CLK EPD_DIN EPD_DC EPD_BUSY LIGHT_EN LED_PG SCL SDA HAP_SDA HAP_SCL LED_GREEN LED_BLUE LED_AMBER VLED)
.work/route/router_d2 .work/route/AK50D.in hardware/D2/AK50D/routes.txt "${common[@]}" \
  L1B L5B L6B L0R L0G L1R L2R L3R L3B L5R L6R L7R L9G L8R L9R L1G L2G L3G L4G L5G L6G L7G L8G L0B L2B L4R L4B L7B L8B L9B
.work/route/router_d2 .work/route/EF47D.in hardware/D2/EF47D/routes.txt "${common[@]}" \
  PAPER_EN L2R L2G L6G L8R L6R L7R L1R L0B L6B L5R L2B L5G L3B
