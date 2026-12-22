#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .work/test verification
flags=(-std=c11 -Wall -Wextra -Wpedantic -Werror -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie -Ifirmware/core)
gcc "${flags[@]}" firmware/core/echo.c firmware/core/lights.c tests/core.c -o .work/test/core
.work/test/core | tee verification/core.txt
gcc "${flags[@]}" firmware/core/echo.c firmware/core/nvm.c tests/nvm.c -o .work/test/nvm
.work/test/nvm | tee verification/flash.txt
