#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .work/test verification
flags=(-std=c11 -Wall -Wextra -Wpedantic -Werror -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie -Ifirmware/core)
gcc "${flags[@]}" firmware/core/echo.c firmware/core/lights.c tests/core.c -o .work/test/core
.work/test/core | tee verification/core.txt
gcc "${flags[@]}" firmware/core/echo.c firmware/core/lights.c tests/optics.c -o .work/test/optics
.work/test/optics | tee verification/D2/colour-frames.txt
gcc "${flags[@]}" -iquote firmware/simulator firmware/core/{echo,lights,lamp_policy,ring}.c firmware/simulator/mock_ring.c tests/beat.c -o .work/test/beat
.work/test/beat | tee verification/rhythm.txt
gcc "${flags[@]}" firmware/core/echo.c firmware/core/nvm.c tests/nvm.c -o .work/test/nvm
.work/test/nvm | tee verification/flash.txt
gcc "${flags[@]}" firmware/core/controls.c tests/controls.c -o .work/test/controls
.work/test/controls | tee verification/controls.txt
gcc "${flags[@]}" firmware/core/echo.c tests/demand.c -o .work/test/demand
.work/test/demand | tee verification/demand.txt
bash tests/rails.sh | tee verification/rails.txt
gcc "${flags[@]}" firmware/core/ring.c firmware/core/lamp_policy.c firmware/core/echo.c tests/ring.c -o .work/test/ring
.work/test/ring | tee verification/ring.txt
gcc "${flags[@]}" firmware/core/haptics.c tests/haptics.c -o .work/test/haptics
.work/test/haptics | tee verification/D2/haptics.txt
gcc "${flags[@]}" -Itests/hbus_mock tests/hbus.c -o .work/test/hbus
.work/test/hbus | tee verification/D2/hbus.txt
gcc "${flags[@]}" firmware/core/panel.c tests/panel.c -o .work/test/panel
.work/test/panel | tee verification/panel.txt
gcc "${flags[@]}" firmware/core/panel.c tests/glass.c -o .work/test/glass
.work/test/glass | tee verification/D2/glass.txt
gcc "${flags[@]}" firmware/core/{echo,nvm,agenda,link,screen,energy,instruments}.c tests/screen.c -o .work/test/screen
.work/test/screen | tee verification/screen.txt
gcc "${flags[@]}" firmware/core/{echo,lights,nvm,agenda,link,screen,energy,instruments}.c tests/agenda.c -o .work/test/agenda
.work/test/agenda | tee verification/agenda.txt
gcc "${flags[@]}" firmware/core/{echo,lights,nvm,agenda,link,screen,energy,instruments}.c tests/solo.c -o .work/test/solo
.work/test/solo | tee verification/solo.txt
gcc "${flags[@]}" firmware/core/{echo,lights,nvm,agenda,link,screen,energy,instruments}.c tests/journal.c -o .work/test/journal
.work/test/journal | tee verification/journal.txt
bash tests/daylight.sh | tee verification/E1/daylight.txt
gcc "${flags[@]}" -iquote firmware/simulator firmware/simulator/lightbox.c tests/lightbox.c -o .work/test/lightbox
.work/test/lightbox | tee verification/E1/lightbox.txt
gcc "${flags[@]}" -iquote firmware/simulator firmware/core/{echo,lights,lamp_policy,ring,daylight}.c firmware/simulator/{mock_ring,lightbox}.c tests/optical_reference.c -o .work/test/optical_reference
.work/test/optical_reference > verification/E1/optical-reference.csv
gcc "${flags[@]}" firmware/core/instruments.c tests/instruments.c -o .work/test/instruments
.work/test/instruments | tee verification/instruments.txt
gcc "${flags[@]}" firmware/core/energy.c firmware/core/echo.c firmware/core/instruments.c firmware/core/lights.c tests/energy.c -o .work/test/energy
.work/test/energy | tee verification/energy.txt
gcc "${flags[@]}" firmware/core/image.c firmware/core/echo.c tests/images.c -o .work/test/images
.work/test/images | tee verification/images.txt
gcc -fPIC -shared -std=c11 -g -O1 -fsanitize=undefined -fno-sanitize-recover=all -Wall -Wextra -Werror \
 -Ifirmware/core firmware/core/echo.c firmware/core/nvm.c firmware/core/agenda.c firmware/core/link.c firmware/core/screen.c firmware/core/energy.c firmware/core/instruments.c tests/session_fixture.c -o .work/test/session.so
python3 -m unittest -v tests.test_link 2>&1 | tee .work/test/link.log
sed -E 's/in [0-9.]+s//;s/[[:space:]]+$//' .work/test/link.log > verification/link.txt
