#!/usr/bin/env bash
# Uses the unmodified bootutil, TinyCrypt and ASN.1 sources of the pinned MCUboot checkout.
set -euo pipefail
cd "$(dirname "$0")/.."
mc=${MCUBOOT_DIR:-.work/z/bootloader/mcuboot}
sim="$mc/sim/mcuboot-sys/csupport"
bs="$mc/boot/bootutil"
tc="$mc/ext/tinycrypt/lib"
asn="$mc/ext/mbedtls-asn1"
flags=(-std=gnu11 -O2 -g -ffunction-sections -fdata-sections -Wl,--gc-sections -I"$sim" -I"$bs/include" -I"$bs/src" -I"$tc/include" -I"$asn/include"
 -D__BOOTSIM__ -DMCUBOOT_HAVE_LOGGING -DMCUBOOT_USE_FLASH_AREA_GET_SECTORS
 -DMCUBOOT_HAVE_ASSERT_H -DMCUBOOT_MAX_IMG_SECTORS=99 -DMCUBOOT_BOOT_MAX_ALIGN=8
 -DMCUBOOT_IMAGE_NUMBER=1 -DMCUBOOT_VALIDATE_PRIMARY_SLOT -DMCUBOOT_DOWNGRADE_PREVENTION=1
 -DMCUBOOT_DOWNGRADE_PREVENTION_SECURITY_COUNTER=0 -DMCUBOOT_SWAP_USING_OFFSET -DMCUBOOT_SIGN_EC256 -DMCUBOOT_USE_TINYCRYPT)
files=("$bs/src/"{image_validate,bootutil_find_key,bootutil_img_hash,bootutil_img_security_cnt,image_ecdsa,loader,swap_misc,swap_offset,caps,bootutil_misc,bootutil_area,bootutil_loader,bootutil_public,tlv,fault_injection_hardening}.c
 "$tc/source/"{utils,sha256,ecc,ecc_dsa,ecc_platform_specific}.c "$asn/src/"{asn1parse,platform_util}.c)
mkdir -p .work/test verification
gcc "${flags[@]}" tests/boot_board.c "${files[@]}" -o .work/test/boot_board
gcc -std=c11 -Wall -Wextra -Werror -O2 -Ifirmware/core tests/images.c firmware/core/image.c firmware/core/echo.c -o .work/test/images_board
[ "${1:-}" != "--compile" ] || exit 0
from="${1:-.work/images/1.4.1}"
to="${2:-.work/images/$(tr -d '\r\n' < firmware/release.txt)}"
for model in AK50 EF47 AK50D EF47D; do
  case "$model" in
    AK50) id=1; other=AK50D;;
    EF47) id=2; other=EF47D;;
    AK50D) id=3; other=AK50;;
    EF47D) id=4; other=EF47;;
  esac
  baseline=$from
  if [ "$id" -ge 3 ] && [ ! -d "$from/$model" ] && [ -z "${1:-}" ]; then
    baseline=.work/images/1.4.99
  fi
  echo "$model"
  cmp "$baseline/$model/public.der" "$to/$model/public.der"
  .work/test/images_board "$id" "$baseline/$model/update.bin" "$to/$model/update.bin"
  .work/test/boot_board "$to/$model/public.der" "$baseline/$model/update.bin" "$to/$model/update.bin" "$to/$other/update.bin"
done | tee .work/test/boot.txt
if [ -z "${YAAR_BOOT_QUICK:-}" ]; then
 cp .work/test/boot.txt verification/boot.txt
fi
