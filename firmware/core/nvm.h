#ifndef YAAR_NVM_H
#define YAAR_NVM_H
#include "echo.h"
/* All offsets relative to storage_partition at 0xD5000. Last page is the
 * independently provisioned 16-byte secret, never writable through these APIs. */
#define EP_BANK 65536u
#define EP_PAPER_ADDR (2*EP_BANK)
#define EP_PAPER_BYTES 5000
#define EP_CONFIG_ADDR (EP_PAPER_ADDR+32768u)
#define EP_STORAGE_SIZE (EP_CONFIG_ADDR+8192u)
#define EP_ITEM 32u
/* Byte 31 is still a one-bit page to pre-1.7 readers. Both flags are
 * only written with PAUSED in the old mode nibble, never with a beacon. */
#define EP_SAVED_SOLO 0x80u
#define EP_SAVED_PAUSE 0x40u
static inline unsigned ep_saved_page(uint8_t b){
 return (b&0x3eu)||(b&0xc0u)==0xc0u?2u:b&1u;
}
struct ep_nvm {
 const uint8_t *base;
 void *ctx;
 int (*write)(void *,uint32_t,const void *,size_t);
 int (*erase)(void *,uint32_t,size_t);
};
/* The two fields identify one committed card slot. They are not an optical test. */
struct ep_revision {uint32_t number,crc;};
/* Optional tail after the legacy settings record. One independently written
 * word per alert keeps the two settings sectors out of the reminder loop. */
#define EP_AGENDA_BYTES 11u
#define EP_STAMPS 10u
struct ep_plan {
 uint8_t data[EP_AGENDA_BYTES];
 uint32_t issued;
 uint16_t dispatched,skipped;
};
int ep_retire_plan(struct ep_nvm *,bool powered);
int ep_read_plan(const struct ep_nvm *,struct ep_plan *);
/* The v1.11 policy is opt-in. The legacy profile beneath a nonzero
 * extension always boots paused with a solo-only resume. */
struct ep_rule { uint8_t policy,mode,solo; };
int ep_read_rule(const struct ep_nvm *,struct ep_rule *);
int ep_save_plan(struct ep_nvm *,const uint8_t[32],const struct ep_revision *,const struct ep_plan *,
                 const struct ep_rule *);
int ep_stamp(struct ep_nvm *,const struct ep_plan *,unsigned,bool);
struct ep_log {
 struct ep_nvm nv;
 struct ep *app;
 uint32_t start, seq, tail;
};
enum ep_file { EP_CARD0, EP_CARD1, EP_SETTINGS };
int ep_mount(struct ep_log *,struct ep_nvm,struct ep *);
int ep_purge_log(struct ep_log *);
int ep_save(struct ep_nvm *,enum ep_file,const void *,size_t);
const uint8_t *ep_load(const struct ep_nvm *,enum ep_file,size_t);
const uint8_t *ep_card(const struct ep_nvm *,unsigned,struct ep_revision *);
bool ep_displayed(const struct ep_nvm *,unsigned,struct ep_revision *);
int ep_save_settings(struct ep_nvm *,const uint8_t[32],const struct ep_revision *);
int ep_retire_previous(struct ep_nvm *,enum ep_file);
int ep_forget(struct ep_nvm *,enum ep_file);
#endif
