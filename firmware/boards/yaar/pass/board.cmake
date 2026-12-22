board_runner_args(jlink "--device=nRF52840_xxAA" "--speed=2000")
board_runner_args(pyocd "--target=nrf52840" "--frequency=2000000")
include(${ZEPHYR_BASE}/boards/common/jlink.board.cmake)
include(${ZEPHYR_BASE}/boards/common/pyocd.board.cmake)
