/* Echo Pass. Portable state machine shared by the board, WASM demo and test bench. */
#ifndef ECHO_PASS_H
#define ECHO_PASS_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include "cadence.h"
#define EP_CAP 1536u
#define EP_MAP 4096u
#define EP_LEN 13u
#define EP_EID 6
#define EP_PIXELS 10
#define EP_VERSION 1
#define EP_CUE_MS 6500u
#define EP_PEEK_MS 3400u
#define EP_SPLIT 4u
#define EP_RECEIPT_MS 5700u
#define EP_COUNTDOWN_MS 8000u
#define EP_PICTURE_MS 3000u
#define EP_DISCONNECT_MS 1250u
#define EP_QUEUE_MS 500u
#define EP_BEAT_MS 2000u
#define EP_SYNC_LIFE_MS 5000u
#define EP_SYNC_WAKE_MS 4000u
#define EP_SYNC_COOL_MS 60000u
enum ep_mode { EP_PAUSED, EP_BEACON, EP_RADAR, EP_SYNC, EP_TEAM, EP_ANCHOR, EP_SOLO };
enum ep_effect { EP_HEART, EP_BREATHE, EP_SOLID };
enum ep_option {
 EP_AUTO=1, EP_HAPTIC=2, EP_QUIET=4, EP_RELAY=8, EP_REDUCE_FLASH=16,
 EP_ECONOMY=32, EP_PRIVATE=64, EP_GUARD=128
};
/* Local-only admission rules. The on-air mode and twenty-byte record stay unchanged. */
enum ep_policy { EP_ORDERED, EP_FAIR, EP_TOPICS, EP_HAND };
enum ep_section { EP_WALK, EP_MATCHED, EP_SHARED, EP_PERSONAL };
#define EP_KEEP_WALK 256u
#define EP_KEEP_TOPIC 96u
#define EP_KEEP_SHARED 32u
enum ep_kind { EP_NEAR=1, EP_TOUCH, EP_SQUAD, EP_LIGHTHOUSE, EP_MARK, EP_TIMER };
enum ep_signal { EP_CALL=1, EP_READY, EP_PHOTO, EP_WAIT };
enum ep_button { EP_LEFT, EP_RIGHT, EP_LEFT_LONG, EP_RIGHT_LONG, EP_BOTH, EP_BOTH_LONG, EP_DOUBLE, EP_RIGHT_DOUBLE };
enum ep_id { EP_OFF, EP_PASSIVE, EP_ECO, EP_NORMAL, EP_BURST, EP_SQUAD_RX, EP_SYNC_RX, EP_CONTROL, EP_REST, EP_SYNC_WAKE };
enum ep_ind { EP_DARK, EP_BLUE, EP_GREEN, EP_AMBER };
enum ep_action { EP_W_PAGE=1, EP_W_LINK=2, EP_W_SAVE=4, EP_W_FORGET=8, EP_W_PEEK=16, EP_W_CANCEL=32 };
struct ep_config {
 uint8_t mode, effect, brightness, options;
 uint16_t team;
 uint8_t topics; /* high nibble wanted, low nibble offered */
 uint8_t color;
 uint16_t timer_min;
 uint16_t anchor;
};
struct ep_profile {
 uint16_t adv; /* milliseconds */
 uint16_t interval, window; /* controller units of 0.625 ms */
};
struct ep_record {
 uint8_t mine[6], peer[6], stamp[4]; /* epoch little endian or zero */
 int8_t rssi;
 uint8_t kind, topic, aux;
};
struct ep_output {
 uint8_t pixel[EP_PIXELS][3];
 uint8_t indicator, motor, trend, page, timer_pc, topic, signal, fault;
 uint16_t crest; /* maximum PWM sum of the selected sync effect, zero for other outputs */
};
struct ep_slot { uint8_t id[6]; int8_t db; uint8_t hits; uint32_t last; };
struct ep_msg { uint32_t due, until; uint16_t id; uint8_t cmd,ttl; };
struct ep_recent { uint32_t when; uint16_t id; uint8_t cmd; };
struct ep_store {
 void *ctx;
 /* Append before publishing to RAM. index is reused only for upgrades. */
 int (*put)(void *,uint16_t,const struct ep_record *);
 int (*clear)(void *,uint32_t next);
};
struct ep {
 struct ep_config cfg, pending;
 struct ep_store store;
 struct ep_record records[EP_CAP];
 uint16_t map[EP_MAP];
 uint16_t count, battery, leader, phase, touch_index;
 uint32_t generation, cue_at, peek_at;
 uint32_t now, last, last_sync, wall, wall_ms, armed_at, near_at, touched_at;
 uint32_t alert_at, tone_at, last_alert, last_boost, boost_at, target_at;
 uint32_t timer_at, timer_ms, check_at, team_seen, locate_at, feedback_at;
 uint32_t weak_at, power_at, last_tone, feature_at, link_at, book_at;
 uint8_t id[6], candidate[6], partner[6];
 uint8_t actions, return_mode, resume_mode, page, bg, notify, topic, event_seen, last_cmd;
 uint8_t haptic, relay_pos, touch_count, guard_state, low_count, relay_allowance;
 uint8_t conserve, trend, strong_streak, alert_repeats, peer_ack;
 int8_t filtered;
 uint8_t daylight_cap,daylight_shade; /* transient, decorative upper rows only */
 bool daylight_limit;
 bool bound, connected, pending_solo, valid_time, usb, restricted, low, asleep, io_fault, stationary, edge_lights;
 bool armed, boosting, targeting, confirmed, echoed, fast_reply, reminding, alert, tone, locating;
 bool timer_on, guard_armed, feedback, team_rx, book, boost_used, tone_used;
 struct ep_slot close[8];
 struct ep_msg msg;
 struct ep_recent recent[12];
 uint32_t relay_start, last_forward, msg_at, signal_at;
 bool forwarding, message_visible, cue_lead, cue_dark, cue_pulse;
 uint8_t cue_row,peek_band,peek_row;
 bool peek_lead,peek_dark;
 uint16_t counter;
 int16_t phase_debt;
 uint16_t slew_frac;
 uint8_t policy, held;
 uint8_t sync_hops, sync_tag;
 uint32_t sync_at;
 bool sync_wake, sync_used, sync_met;
};
extern const struct ep_profile ep_profiles[];
void ep_init(struct ep *,const uint8_t[6],uint32_t now,uint32_t generation,bool bound);
bool ep_valid_config(const struct ep_config *);
bool ep_configure(struct ep *,const struct ep_config *);
void ep_identity(struct ep *,const uint8_t[6]);
void ep_clock(struct ep *,uint32_t unix_s);
uint32_t ep_time(const struct ep *);
void ep_link(struct ep *,bool on);
void ep_tick(struct ep *,uint32_t now);
void ep_press(struct ep *,unsigned button);
void ep_supply(struct ep *,unsigned mv,bool usb,bool pack_qualified);
bool ep_high_load(const struct ep *);
void ep_battery(struct ep *,unsigned mv,bool usb);
unsigned ep_profile_id(const struct ep *);
unsigned ep_advert_ms(const struct ep *,unsigned role);
bool ep_make(const struct ep *,uint8_t frame[EP_LEN]);
bool ep_make_after(const struct ep *,uint8_t frame[EP_LEN],uint32_t refresh_ms);
bool ep_receive(struct ep *,const uint8_t *,size_t,int db);
bool ep_receive_at(struct ep *,const uint8_t *,size_t,int db,uint32_t captured_ms);
bool ep_send(struct ep *,unsigned cmd);
bool ep_countdown(struct ep *,uint32_t request_ms);
bool ep_restore(struct ep *,unsigned at,const struct ep_record *);
uint32_t ep_crc(uint32_t,const void *,size_t);
unsigned ep_slots(unsigned policy,unsigned section,unsigned count);
bool ep_automatic(const struct ep *s);
uint32_t ep_digest(const struct ep *);
bool ep_commit(struct ep *,uint32_t gen,unsigned count,uint32_t digest);
void ep_render(const struct ep *,struct ep_output *);
void ep_arm(struct ep *);
void ep_locate(struct ep *);
void ep_timer(struct ep *,unsigned minutes);
bool ep_solo_lock(const struct ep *);
bool ep_hand_lock(const struct ep *);
void ep_peek(struct ep *,uint8_t band,uint8_t row,bool lead,bool dark,bool pulse);
void ep_cue(struct ep *,uint8_t row,bool lead,bool dark,bool pulse);
uint8_t ep_match(uint8_t a,uint8_t b);
void ep_put16(uint8_t *,uint16_t);
void ep_put32(uint8_t *,uint32_t);
uint16_t ep_get16(const uint8_t *);
uint32_t ep_get32(const uint8_t *);
#endif
