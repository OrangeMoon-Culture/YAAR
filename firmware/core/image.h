#ifndef YAAR_IMAGE_H
#define YAAR_IMAGE_H
#include "link.h"
#define Y_PAGE 4096u
#define Y_SLOT1 0x63000u
#define Y_HEADER 0x200u
struct y_writer {
 struct ep_nvm slot;
 const uint8_t *current;
 uint32_t expected,received,used,next;
 uint8_t model;
 bool active;
 _Alignas(4) uint8_t page[Y_PAGE];
};
/* Parse the strict image profile emitted by build_firmware.py.
 * This is a compatibility check. MCUboot owns signature verification. */
bool y_image_profile(const uint8_t *,size_t,unsigned model,uint32_t *version,const uint8_t **keyid);
int y_begin(struct y_writer *,const struct ep_nvm *,const uint8_t *,unsigned model,uint32_t size);
int y_write(struct y_writer *,const uint8_t *,size_t);
int y_finish(struct y_writer *,uint32_t size,uint32_t crc);
void y_cancel(struct y_writer *);
#endif
