/* Browser-only optical environment. Never linked into a pass or sent to GATT. */
#ifndef YAAR_POUCH_H
#define YAAR_POUCH_H
#include "lightbox.h"
#include "mock_window.h"
struct pouch {
    struct lb_field field;
    struct lb_context c;
    uint32_t at;
    uint8_t indicator, pct;
    bool enabled;
};
bool pouch_stage(struct pouch *, const struct y_device *, const struct mock_window *,
                 unsigned profile, unsigned ambient, unsigned gain, unsigned pct, unsigned floor);
void pouch_poll(struct pouch *, struct y_device *, struct mock_window *, const uint8_t rgb[30]);
void pouch_status(const struct pouch *, const struct y_device *, const uint8_t rgb[30],
                  uint8_t out[16]);
#endif
