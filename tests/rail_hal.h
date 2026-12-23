/* Synthetic Zephyr/nrfx interface for compiling the unmodified board adapters.
 * Pin numbers below are local test indices. The ELF checks own the DT pin map. */
#pragma once
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define BUILD_ASSERT(x) _Static_assert(x,#x)
#define ARG_UNUSED(x) ((void)(x))
#define BIT(n) (1u<<(n))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(*(a)))
#define DT_HAS_COMPAT_STATUS_OKAY(x) 0
#define DT_NODE_HAS_STATUS(x,y) 0
#define DT_REG_ADDR(x) 0x10u
#define DT_NODELABEL(x) TEST_##x
#define DEVICE_DT_GET(n) (&devices[n])
#define GPIO_DT_SPEC_GET(n,p) {.pin=P_##p,.port=&devices[TEST_gpio0]}
enum {TEST_adc,TEST_gpio0,TEST_gpio1,TEST_i2c0,TEST_spi2,DEVICES};
enum pin_id {
 P_pg_gpios,P_pack_ok_gpios,P_charging_gpios,P_motor_gpios,P_usb_high_gpios,
 P_light_en_gpios,P_led_pg_gpios,P_motion_gpios,P_key_l_gpios,P_key_r_gpios,
 P_led_blue_gpios,P_led_green_gpios,P_led_amber_gpios,P_paper_en_gpios,
 P_paper_cs_gpios,P_paper_dc_gpios,P_paper_rst_gpios,P_paper_busy_gpios,
 P_paper_sck_gpios,P_paper_mosi_gpios,PINS
};
#define P(name) P_##name##_gpios
struct k_sem {unsigned given;};
struct device {bool ready;};
extern struct device devices[DEVICES];
uint32_t k_uptime_get_32(void);
#define CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC 32768u
uint32_t k_cycle_get_32(void);
static inline uint32_t k_cyc_to_ms_ceil32(uint32_t n){return (n*1000u+32767u)/32768u;}
void k_msleep(unsigned);
unsigned irq_lock(void);
void irq_unlock(unsigned);
static inline void k_sem_give(struct k_sem *s){s->given++;}
typedef int atomic_t;
static inline int atomic_get(const atomic_t *x){return *x;}
static inline int atomic_set(atomic_t *x,int v){int old=*x;*x=v;return old;}
static inline bool atomic_cas(atomic_t *x,int expected,int v){
 if(*x!=expected)return false;
 *x=v;return true;
}
static inline bool device_is_ready(const struct device *d){return d->ready;}
typedef unsigned gpio_flags_t;
enum {GPIO_DISCONNECTED,GPIO_INPUT,GPIO_OUTPUT_INACTIVE,GPIO_PULL_UP=4,
      GPIO_INT_EDGE_TO_ACTIVE=8,GPIO_INT_EDGE_TO_INACTIVE=16,GPIO_INT_EDGE_BOTH=24};
struct gpio_dt_spec {unsigned pin;const struct device *port;};
struct gpio_callback;
typedef void (*edge_func)(const struct device *,struct gpio_callback *,uint32_t);
struct gpio_callback {uint32_t mask;edge_func fn;};
static inline bool gpio_is_ready_dt(const struct gpio_dt_spec *p){return p->port->ready;}
static inline void gpio_init_callback(struct gpio_callback *cb,edge_func fn,uint32_t mask){
 cb->mask=mask;cb->fn=fn;
}
int gpio_add_callback(const struct device *,struct gpio_callback *);
int gpio_pin_interrupt_configure_dt(const struct gpio_dt_spec *,unsigned);
int gpio_pin_configure_dt(const struct gpio_dt_spec *,unsigned);
int gpio_pin_set_dt(const struct gpio_dt_spec *,int);
int gpio_pin_get_dt(const struct gpio_dt_spec *);

enum {NRF_SAADC_AIN0=1,NRF_SAADC_AIN1=2,NRF_SAADC_AIN4=5,ADC_GAIN_1_6,ADC_REF_INTERNAL};
#define ADC_ACQ_TIME(unit,n) (n)
struct adc_channel_cfg {
 unsigned gain,reference,input_positive,acquisition_time,channel_id;
 bool differential;
};
struct adc_sequence {
 unsigned channels;void *buffer;size_t buffer_size;
 unsigned resolution,oversampling;bool calibrate;
};
int adc_channel_setup(const struct device *,const struct adc_channel_cfg *);
int adc_read(const struct device *,const struct adc_sequence *);
bool pm_device_runtime_is_enabled(const struct device *);
int pm_device_runtime_enable(const struct device *);
int pm_device_runtime_get(const struct device *);
int pm_device_runtime_put(const struct device *);
enum {SPI_OP_MODE_MASTER=1,SPI_TRANSFER_MSB=0};
#define SPI_WORD_SET(n) ((n)<<8)
struct spi_config {unsigned frequency,operation;};
struct spi_buf {void *buf;size_t len;};
struct spi_buf_set {const struct spi_buf *buffers;size_t count;};
int spi_write(const struct device *,const struct spi_config *,const struct spi_buf_set *);
int i2c_reg_write_byte(const struct device *,unsigned,unsigned,unsigned);
int i2c_reg_read_byte(const struct device *,unsigned,unsigned,uint8_t *);
int i2c_write_read(const struct device *,unsigned,const uint8_t *,size_t,uint8_t *,size_t);
int i2c_write(const struct device *,const uint8_t *,size_t,unsigned);

enum {NRF_TIMER_TASK_STOP,NRF_TIMER_TASK_START,NRF_TIMER_TASK_CLEAR,
 NRF_TIMER_MODE_TIMER,NRF_TIMER_BIT_WIDTH_16,NRF_TIMER_CC_CHANNEL0,
 NRF_TIMER_EVENT_COMPARE0,NRF_TIMER_SHORT_COMPARE0_CLEAR_MASK,
 NRF_GPIO_PIN_S0S1,NRF_GPIO_PIN_INPUT_DISCONNECT,NRF_GPIO_PIN_NOPULL,
 NRF_GPIOTE_POLARITY_LOTOHI,NRF_GPIOTE_INITIAL_VALUE_LOW};
typedef struct {
 unsigned ticks,pin,starts,clears,expiries;
 uint32_t began;
 bool connected,started;
} NRF_TIMER_Type;
extern NRF_TIMER_Type timer3,timer4;
#define NRF_TIMER3 (&timer3)
#define NRF_TIMER4 (&timer4)
typedef struct {uint8_t next;} nrfx_gpiote_t;
typedef struct {unsigned drive,input_connect,pull;} nrfx_gpiote_output_config_t;
typedef struct {unsigned task_ch,polarity,init_val;} nrfx_gpiote_task_config_t;
typedef unsigned nrfx_gppi_handle_t;
nrfx_gpiote_t *gpio_nrf_gpiote_by_port_get(const struct device *);
int nrfx_gpiote_channel_alloc(nrfx_gpiote_t *,uint8_t *);
int nrfx_gpiote_output_configure(nrfx_gpiote_t *,unsigned,const nrfx_gpiote_output_config_t *,
                               const nrfx_gpiote_task_config_t *);
void nrfx_gpiote_out_task_enable(nrfx_gpiote_t *,unsigned);
void nrfx_gpiote_clr_task_trigger(nrfx_gpiote_t *,unsigned);
void nrfx_gpiote_set_task_trigger(nrfx_gpiote_t *,unsigned);
uint32_t nrfx_gpiote_clr_task_address_get(nrfx_gpiote_t *,unsigned);
void nrf_timer_task_trigger(NRF_TIMER_Type *,unsigned);
#define nrf_timer_mode_set(t,v) assert((t)&&(v)==NRF_TIMER_MODE_TIMER)
#define nrf_timer_bit_width_set(t,v) assert((t)&&(v)==NRF_TIMER_BIT_WIDTH_16)
#define nrf_timer_prescaler_set(t,v) assert((t)&&(v)==7)
#define nrf_timer_shorts_set(t,v) assert((t)&&(v)==NRF_TIMER_SHORT_COMPARE0_CLEAR_MASK)
void nrf_timer_cc_set(NRF_TIMER_Type *,unsigned,unsigned);
uint32_t nrf_timer_event_address_get(NRF_TIMER_Type *,unsigned);
int nrfx_gppi_conn_alloc(uint32_t,uint32_t,nrfx_gppi_handle_t *);
void nrfx_gppi_conn_enable(nrfx_gppi_handle_t);
