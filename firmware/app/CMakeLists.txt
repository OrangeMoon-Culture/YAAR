cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(yaar)
if(NOT YAAR_VERSION MATCHES "^([0-9]+)\\.([0-9]+)\\.([0-9]+)$")
  message(FATAL_ERROR "Use tools/build_firmware.py to set YAAR_VERSION and board signing profile")
endif()
target_compile_definitions(app PRIVATE YAAR_MAJOR=${CMAKE_MATCH_1}
    YAAR_MINOR=${CMAKE_MATCH_2} YAAR_PATCH=${CMAKE_MATCH_3})
target_include_directories(app PRIVATE ../core)
target_sources(app PRIVATE ../core/echo.c ../core/lights.c ../core/ring.c ../core/lamp_policy.c ../core/nvm.c ../core/agenda.c ../core/link.c ../core/screen.c
    ../core/instruments.c ../core/energy.c ../core/controls.c ../core/image.c ../core/panel.c src/guard.c src/io.c src/power.c src/drivers.c
    src/main.c src/port.c src/ble.c src/display.c)
if(CONFIG_BOARD_YAAR_AK50D OR CONFIG_BOARD_YAAR_EF47D OR CONFIG_BOARD_YAAR_AK50E OR CONFIG_BOARD_YAAR_EF47E)
  target_sources(app PRIVATE ../core/haptics.c src/haptic_bus.c)
endif()
if(CONFIG_BOARD_YAAR_AK50E OR CONFIG_BOARD_YAAR_EF47E)
  target_sources(app PRIVATE ../core/daylight.c)
endif()
target_compile_options(app PRIVATE -Wall -Wextra -Werror)
