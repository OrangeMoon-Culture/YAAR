/* Link to the published 1.10 firmware core, never the candidate. */
#include "link.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
_Static_assert(YAAR_MAJOR == 1 && YAAR_MINOR == 10 && YAAR_PATCH == 0, "wrong historical reader");
static uint8_t flash[EP_STORAGE_SIZE];
static struct ep s;
static struct y_device d;
static int unused(const uint8_t *k, size_t a, const uint8_t *p, size_t b, uint8_t tag[32]) {
    (void)k;
    (void)a;
    (void)p;
    (void)b;
    (void)tag;
    assert(0);
    return -1;
}
static int no_write(void *ctx, uint32_t off, const void *src, size_t len) {
    (void)ctx;
    (void)off;
    (void)src;
    (void)len;
    assert(0);
    return -1;
}
static int no_erase(void *ctx, uint32_t off, size_t len) { return no_write(ctx, off, NULL, len); }
int main(void) {
    const uint8_t key[16] = {1, 11, 23, 45, 56, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17};
    unsigned count = 0;
    uint8_t tx[EP_LEN];
    struct ep_nvm nv = {flash, NULL, no_write, no_erase};
    for (unsigned m = 1; m <= 4; m++)
        for (unsigned page = 0; page < 2; page++)
            for (unsigned rule = 1; rule <= 3; rule++)
                for (unsigned mode = 0; mode <= EP_SOLO; mode++) {
                    assert(fread(flash, 1, sizeof flash, stdin) == sizeof flash);
                    ep_init(&s, key, 0, 1, false);
                    y_init(&d, &s, &nv, (struct y_port){.mac = unused}, m, key);
                    assert(!y_restore(&d) && s.bound && s.page == page && s.cfg.mode == EP_PAUSED &&
                           ep_solo_lock(&s));
                    assert(d.view.approved && d.view.restored && d.agenda.count == 1 &&
                           !d.agenda.error);
                    for (unsigned t = 0; t <= 70000; t += 250) {
                        ep_tick(&s, t);
                        if (t == 1000)
                            ep_press(&s, EP_BOTH_LONG);
                        if (t == 5000)
                            ep_press(&s, EP_RIGHT);
                        assert(ep_profile_id(&s) == EP_OFF && !ep_make(&s, tx) &&
                               !(s.actions & EP_W_LINK));
                    }
                    assert(s.cfg.mode == EP_SOLO);
                    count++;
                }
    assert(getchar() == EOF && count == 168);
    printf("PASS %u current settings images read by f5b856b (1.10.0), page + approval + itinerary "
           "intact, locked pause, resume to solo\n",
           count);
    return 0;
}
