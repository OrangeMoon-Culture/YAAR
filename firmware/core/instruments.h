#ifndef YAAR_INSTRUMENTS_H
#define YAAR_INSTRUMENTS_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#define Y_GAUGE 0x36u
#define Y_RTC 0x51u
#define Y_EPOCH_MIN 1704067200u
#define Y_EPOCH_LIMIT 4102444800u
#define Y_RTC_MARK 2u
#define Y_RAM_SIZE 16u
/* Zero means success. A bus failure must be reported even if some bytes were transferred. */
struct y_bus {
 void *ctx;
 int (*read)(void *,uint8_t address,uint8_t reg,uint8_t *data,size_t n);
 int (*write)(void *,uint8_t address,uint8_t reg,const uint8_t *data,size_t n);
};
struct y_instant {
 uint32_t epoch;
 int8_t board_c;
 uint8_t flags;
 bool temperature;
};
struct y_gauge {
 uint16_t mv,percent_256;
 int16_t rate_208; /* 0.208 percentage points per hour. Positive means charging. */
 bool hibernate,matched;
};
bool y_calendar_encode(uint32_t epoch,uint8_t out[7]);
uint32_t y_calendar_decode(const uint8_t raw[7]);
/* Clock operations return -1 on I/O error, 1 if the clock needs setting, 0 on success. */
int y_clock_read(const struct y_bus *,struct y_instant *);
int y_clock_set(const struct y_bus *,uint32_t epoch);
int y_clock_store(const struct y_bus *,const uint8_t payload[Y_RAM_SIZE]);
int y_clock_load(const struct y_bus *,uint8_t payload[Y_RAM_SIZE]);
int y_gauge_read(const struct y_bus *,unsigned adc_mv,struct y_gauge *);
#endif
