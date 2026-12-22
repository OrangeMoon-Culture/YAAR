#!/usr/bin/env bash
# Optional regeneration of the checked-in trace lists. Run from the repository root.
set -euo pipefail
mkdir -p .work/route
python3 hardware/source/route_input.py
g++ -O3 -Wall -Wextra -Werror -pedantic -std=c++17 hardware/source/router.cpp -o .work/route/router
priorities=(GND SYS +3V3 LIGHT_EN LED_PG SCL SDA EPD_DIN EPD_CLK LED_GREEN LED_BLUE)
.work/route/router .work/route/AK50.in hardware/AK50/routes.txt "${priorities[@]}" L2B L7R L5R L9R VLED EPD_BUSY EPD_RST EPD_CS
.work/route/router .work/route/EF47.in hardware/EF47/routes.txt "${priorities[@]}" VLED L9R L1B L1R L5R L6R L6G L6B L7R
