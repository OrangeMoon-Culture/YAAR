#!/usr/bin/env bash
# Build the production adapters as separate translation units without a target SDK.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .work/test verification
headers=$(mktemp -d)
trap 'rm -r "$headers"' EXIT
for h in zephyr/{kernel,bluetooth/{bluetooth,conn,gatt,hci},random/random,drivers/{gpio,gpio/gpio_nrf,spi,i2c,adc},dt-bindings/adc/nrf-saadc,pm/device_runtime,sys/{atomic,util}} nrfx_gpiote hal/nrf_timer helpers/nrfx_gppi; do
    mkdir -p "$headers/$(dirname "$h")"
    printf '#include "rail_hal.h"\n' > "$headers/$h.h"
done
flags=(-std=c11 -Wall -Wextra -Wpedantic -Werror -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie)
gcc "${flags[@]}" -I"$headers" -Itests -Ifirmware/core -Ifirmware/app/src -DCONFIG_BOARD_YAAR_AK50 \
    firmware/core/{link,echo,screen,agenda,energy,instruments,nvm}.c tests/radio.c -o .work/test/radio
.work/test/radio
if [[ ${1:-} == --radio ]]; then exit 0; fi
for board in AK50 AK50D AK50E; do
    gcc "${flags[@]}" -I"$headers" -Itests -Ifirmware/core -Ifirmware/app/src -DCONFIG_BOARD_YAAR_"$board" \
        firmware/app/src/{guard,power,drivers,io,display}.c \
        firmware/core/{lamp_policy,daylight,ring,controls,screen,haptics,panel,link,echo,lights,nvm,agenda,energy,instruments}.c \
        tests/rails.c -o ".work/test/rails-$board"
    ".work/test/rails-$board"
done
