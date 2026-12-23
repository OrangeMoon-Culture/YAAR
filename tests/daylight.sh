#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .work/test verification/E1
flags=(-std=c11 -Wall -Wextra -Wpedantic -Werror -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie -Ifirmware/core -iquote firmware/simulator)
gcc "${flags[@]}" firmware/core/{echo,lights,nvm,agenda,link,screen,energy,instruments,daylight,lamp_policy,ring}.c firmware/simulator/mock_ring.c tests/daylight.c -o .work/test/daylight
.work/test/daylight "$@"
gcc "${flags[@]}" firmware/core/{echo,lights,lamp_policy,ring}.c tests/shade.c -o .work/test/shade
.work/test/shade
