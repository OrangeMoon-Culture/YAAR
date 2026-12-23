/* VEML7700 bench. Uses integer milli-lux for test stimuli only.
 * Retain stale data until a full exposure. Never linked into a hardware build. */
#ifndef YAAR_MOCK_WINDOW_H
#define YAAR_MOCK_WINDOW_H
#include "link.h"
struct mock_window {
    uint32_t now, start, input, leak, on_ms, ops, fail, delay;
    uint16_t conf, psm, last;
    unsigned fault, early, writes;
    bool emitting, complete;
};
static uint32_t window_now(void *ctx) { return ((struct mock_window *)ctx)->now; }
static bool window_transfer(struct mock_window *m, uint8_t a, size_t n) {
    m->now += m->delay;
    m->ops++;
    return m->ops != m->fail && m->fault != 1 && a == Y_ALS && n == 2;
}
static int window_write(void *ctx, uint8_t a, uint8_t reg, const uint8_t *data, size_t n) {
    struct mock_window *m = ctx;
    if (!window_transfer(m, a, n))
        return -1;
    m->writes++;
    uint16_t value = ep_get16(data);
    if (reg == 3) {
        m->psm = value;
        return 0;
    }
    if (reg != 0)
        return -1;
    if ((value & 1) && !(m->conf & 1)) {
        uint32_t elapsed = m->now - m->start;
        m->on_ms += elapsed;
        m->complete = elapsed >= (m->conf == 0x1300 ? 36u : 133u);
        if (m->complete) {
            uint32_t ml = m->input + (m->emitting ? m->leak : 0);
            uint32_t div = m->conf == 0x1300 ? 21504 : m->conf == 0x1000 ? 5376 : 672;
            uint32_t counts = (ml * 10u + div / 2) / div;
            m->last = (uint16_t)(counts > 65535 ? 65535 : counts);
        }
    } else if (!(value & 1))
        m->start = m->now;
    m->conf = value;
    return 0;
}
static int window_read(void *ctx, uint8_t a, uint8_t reg, uint8_t *data, size_t n) {
    struct mock_window *m = ctx;
    if (!window_transfer(m, a, n))
        return -1;
    uint16_t v;
    switch (reg) {
    case 0:
        v = m->conf ^ (m->fault == 5 ? 0x800 : 0);
        break;
    case 3:
        v = m->psm | (m->fault == 6);
        break;
    case 4:
        if (!m->complete || !(m->conf & 1))
            m->early++;
        v = m->fault == 2 ? 1200 : m->fault == 3 ? 65535 : m->last;
        break;
    case 7:
        v = m->fault == 4 ? 0xd481 : Y_ALS_ID;
        break;
    default:
        return -1;
    }
    ep_put16(data, v);
    return 0;
}
static inline struct y_window_io window_bus(struct mock_window *m) {
    return (struct y_window_io){{m, window_read, window_write}, window_now};
}
#endif
