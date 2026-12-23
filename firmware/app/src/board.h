#ifndef YAAR_BOARD_H
#define YAAR_BOARD_H
#include "link.h"
#include "lamp_policy.h"
#include "controls.h"
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/sys/util.h>

#define HW_NODE DT_PATH(zephyr_user)
#define PIN(name) GPIO_DT_SPEC_GET(HW_NODE,name##_gpios)
#if DT_HAS_COMPAT_STATUS_OKAY(yaar_ak50) || defined(CONFIG_BOARD_YAAR_AK50)
#define YAAR_MODEL 1
#define YAAR_LABEL "YAAR AK50"
#elif DT_HAS_COMPAT_STATUS_OKAY(yaar_ef47) || defined(CONFIG_BOARD_YAAR_EF47)
#define YAAR_MODEL 2
#define YAAR_LABEL "YAAR EF47"
#else
#error "Select a supported YAAR board"
#endif

extern struct k_sem y_wake;
extern struct y_device badge;
extern struct ep pass;

/* Hardware bounds each motor pulse and each renewable charge request. */
int guards_init(void);
bool guard_charge(bool authorized,uint32_t sampled);
void guard_haptic(bool active);
void guard_shutdown(void);

int io_init(void);
int power_init(void);
void power_poll(void);
void power_changed(void);
int power_request_mv(enum y_load type);
void io_keys(uint32_t now);
void io_render(struct ep_output *output);
uint32_t io_next_wait(void);
bool io_moving(uint32_t now);
void io_off(void);
struct y_bus instrument_bus(void);
int lights_init(void);
void lights_render(const uint8_t *rgb);
bool lights_off(void);
bool motion_init(void);
void motion_trigger(void);

int paper_init(void);
void paper_poll(void);
bool paper_busy(void);
void paper_shutdown(void);

int port_init(struct ep_nvm *,struct y_port *,uint8_t owner[16]);
int watchdog_start(void);
void watchdog_feed(void);

int radio_init(void);
void radio_control(void);
void radio_poll(void);
void radio_off(void);
bool radio_control_active(void);
bool radio_reboot(void);
#endif
