/* On-wire ID, ownership page, settings slot and immutable signed image profile. */
#ifndef YAAR_MODELS_H
#define YAAR_MODELS_H
#include <stdbool.h>
#include <stddef.h>
enum y_model { Y_AK50=1,Y_EF47=2,Y_AK50D=3,Y_EF47D=4,Y_AK50E=5,Y_EF47E=6 };
static inline bool y_valid_model(unsigned model){
 return model>=Y_AK50&&model<=Y_EF47E;
}
static inline bool y_daylight(unsigned model){
 return model==Y_AK50E||model==Y_EF47E;
}
static inline bool y_raw_glass(unsigned model){
 return model==Y_AK50D||model==Y_EF47D||y_daylight(model);
}
static inline const char *y_image_tag(unsigned model){
 switch(model){
 case Y_AK50:return "AK50REVC";
 case Y_EF47:return "EF47REVC";
 case Y_AK50D:return "AK50REVD";
 case Y_EF47D:return "EF47REVD";
 case Y_AK50E:return "AK50REVE";
 case Y_EF47E:return "EF47REVE";
 default:return NULL;
 }
}
#endif
