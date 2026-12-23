#ifndef YAAR_RHYTHM_PORT
#define YAAR_RHYTHM_PORT
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Different core versions have different struct ep layouts. Never share
 * structs across versions. Each shared object owns up to 16 nodes per thread. */
struct beat_port {
    uint32_t (*origin)(uint32_t);
    void (*start)(int, uint32_t, uint32_t, int, int, int);
    void (*make)(int, uint32_t, uint8_t *, unsigned);
    int (*hear)(int, uint32_t, const uint8_t *, uint32_t);
    int (*phase)(int, uint32_t);
    int (*rank)(int);
    int (*hops)(int);
    void (*tune)(unsigned, unsigned, unsigned);
};
const struct beat_port *rhythm_port(void);
#ifdef __cplusplus
}
#endif
#endif
