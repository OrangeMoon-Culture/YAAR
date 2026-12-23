#ifndef YAAR_OPTICS_H
#define YAAR_OPTICS_H
#include <stdint.h>
#include <string.h>

/* Linear RGB intent to APFA2507 PWM. 4096 means unity. See engineering/optics.py.
 * Apply before brightness and sum limits. Diagnostics deliberately select single
 * electrical channels and therefore bypass this transform. */
static inline void y_apfa_mix(uint8_t pixel[3]){
 static const int16_t mix[3][3]={{2356,1665,75},{56,818,37},{5,-24,550}};
 int red=pixel[0],green=pixel[1],blue=pixel[2];
 for(unsigned k=0;k<3;k++){
  int value=mix[k][0]*red+mix[k][1]*green+mix[k][2]*blue;
  pixel[k]=(uint8_t)(value<=0?0:(value+2048)/4096);
 }
}

/* Both sides are reversed on the D2 LP5030. An involution used in each direction.
 * Non-overlapping buffers. Logical 0 is at the upper right as seen by an observer. */
static inline void y_apfa_reverse(uint8_t dst[30],const uint8_t src[30]){
 for(unsigned i=0;i<10;i++)memcpy(dst+3*i,src+3*(i<5?4-i:14-i),3);
}
#endif
