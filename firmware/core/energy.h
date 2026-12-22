#ifndef YAAR_ENERGY_H
#define YAAR_ENERGY_H
#include "instruments.h"
#include "echo.h"
#define Y_HISTORY 11u
#define Y_HEALTH_LEN 44u
enum y_reason { Y_TREND_OK, Y_WARMING, Y_NO_METER, Y_MISMATCH, Y_PLUGGED, Y_LOCKED,
                Y_UNSTEADY, Y_JUMP, Y_TOO_SLOW, Y_LOW_SUPPLY };
enum y_flow { Y_FLOW_NONE, Y_OBSERVING, Y_DRAINING, Y_RISING, Y_FLAT, Y_DISAGREE };
enum y_stage { Y_UNCHANGED, Y_BALANCE, Y_RESERVE };
struct y_sample {
 uint32_t when;
 uint16_t soc;
 int16_t rate;
};
struct y_energy {
 struct y_bus bus;
 struct y_instant clock;
 struct y_gauge gauge;
 struct y_sample history[Y_HISTORY];
 uint32_t target,timer_at,timer_ms,timer_due,measured,inspected,attempt;
 uint16_t lower,upper,observed,reported;
 uint8_t reserve,count,above,below,reason,flow,usb_count;
 bool rtc,backup,meter,simulated,stored,dirty,clock_conflict;
 bool goal_restored,timer_restored,paused,on_usb,usb_hold;
};
void y_energy_start(struct y_energy *,struct ep *,struct y_bus,const uint8_t salt[16],bool simulated);
void y_energy_poll(struct y_energy *,struct ep *,const uint8_t salt[16]);
void y_energy_sync(struct y_energy *,struct ep *,const uint8_t salt[16],uint32_t epoch);
bool y_energy_goal(struct y_energy *,struct ep *,const uint8_t salt[16],uint32_t target,unsigned reserve);
void y_energy_forget(struct y_energy *,struct ep *);
void y_energy_health(const struct y_energy *,const struct ep *,uint8_t b[Y_HEALTH_LEN]);
#endif
