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
#elif DT_HAS_COMPAT_STATUS_OKAY(yaar_ak50d) || defined(CONFIG_BOARD_YAAR_AK50D)
#define YAAR_MODEL 3
#define YAAR_LABEL "YAAR AK50D"
#elif DT_HAS_COMPAT_STATUS_OKAY(yaar_ef47d) || defined(CONFIG_BOARD_YAAR_EF47D)
#define YAAR_MODEL 4
#define YAAR_LABEL "YAAR EF47D"
#elif DT_HAS_COMPAT_STATUS_OKAY(yaar_ak50e) || defined(CONFIG_BOARD_YAAR_AK50E)
#define YAAR_MODEL 5
#define YAAR_LABEL "YAAR AK50E"
#elif DT_HAS_COMPAT_STATUS_OKAY(yaar_ef47e) || defined(CONFIG_BOARD_YAAR_EF47E)
#define YAAR_MODEL 6
#define YAAR_LABEL "YAAR EF47E"
#else
#error "Select a supported YAAR board"
#endif

#define YAAR_E1 (YAAR_MODEL==5 || YAAR_MODEL==6)
#define YAAR_INTEGRATED (YAAR_MODEL==3 || YAAR_MODEL==4 || YAAR_E1)
#if YAAR_INTEGRATED
#include "haptics.h"
void hbus_off(void);
bool hbus_discharged(void);
int hbus_read(void *,uint8_t,uint8_t,uint8_t *,size_t);
int hbus_write(void *,uint8_t,uint8_t,const uint8_t *,size_t);
#endif
#if YAAR_E1
void window_poll(void);
void window_off(void);
#endif
extern struct k_sem y_wake;
extern struct y_device badge;
extern struct ep pass;

/* Hardware bounds each motor pulse and each renewable charge request. */
int guards_init(void);
bool guard_charge(bool authorized,uint32_t sample_cycles);
bool guard_charge_live(void);
void guard_haptic(bool active);
void guard_shutdown(void);

int io_init(void);
int power_init(void);
void power_poll(void);
void power_changed(void);
/* raise() executes in a short interrupt-locked region. GPIO / MMIO only. */
int power_start(enum y_load type,int (*raise)(void *),void *ctx);
bool power_charge_valid(uint32_t sample_cycles,uint32_t limit_ms);
void io_keys(uint32_t now);
void io_render(struct ep_output *output);
uint32_t io_next_wait(void);
bool io_moving(void);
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
bool radio_stopping(void);
bool radio_reboot(void);
#endif
