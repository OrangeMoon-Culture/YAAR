#!/usr/bin/env bash
# WSL/Linux. A normal (non-shallow) git checkout is required for the old reader.
set -euo pipefail
cd "$(dirname "$0")/.."
ref=8ebd38be314c2ab8398a296bf1739cdf46a7031b
older=$(mktemp -d)
trap 'rm -r "$older"' EXIT
git archive "$ref" firmware/core | tar -x -C "$older"
flags=(-std=c11 -Wall -Wextra -Wpedantic -Werror -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie)
for tree in "$older" .; do
    if [[ $tree == . ]]; then suite=solo; else suite=legacy_pause; fi
    core="$tree/firmware/core"
    gcc "${flags[@]}" -I"$core" "$core"/{echo,lights,nvm,agenda,link,screen,energy,instruments}.c \
        "tests/$suite.c" -o "$older/$suite"
done
"$older/solo" --images | "$older/legacy_pause" | tee verification/rollback.txt
ref=f5b856b4a7045b082299a1757a8a16ae1ccf0383
mkdir -p "$older/v110"
git archive "$ref" firmware/core | tar -x -C "$older/v110"
for tree in "$older/v110" .; do
    if [[ $tree == . ]]; then suite=journal; else suite=legacy_rule; fi
    core="$tree/firmware/core"
    gcc "${flags[@]}" -I"$core" "$core"/{echo,lights,nvm,agenda,link,screen,energy,instruments}.c \
        "tests/$suite.c" -o "$older/$suite"
done
"$older/journal" --images | "$older/legacy_rule" | tee -a verification/rollback.txt
