/* Host trace of the shipped renderer. A trace contains no wearer or peer data. */
#include "echo.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct ep pass;
static bool edge_lights;
static const char *const names[] = {
    [EP_OFF]="paused", [EP_PASSIVE]="beacon", [EP_ECO]="economy",
    [EP_NORMAL]="radar", [EP_BURST]="focus", [EP_SQUAD_RX]="team",
    [EP_SYNC_RX]="sync", [EP_CONTROL]="connection", [EP_REST]="rest",
    [EP_SYNC_WAKE]="joining"
};
static void scene(const char *name,unsigned mode,unsigned effect,unsigned level,
                  unsigned color,unsigned step){
    ep_init(&pass,(uint8_t[]){1,2,3,4,5,6},0,1,true);
    pass.edge_lights=edge_lights;
    pass.cfg.mode=mode;
    pass.cfg.effect=effect;
    pass.cfg.brightness=level;
    pass.cfg.color=color;
    if(!strcmp(name,"hand-idle"))pass.policy=EP_HAND;
    if(!strcmp(name,"quiet"))pass.cfg.options|=EP_QUIET;
    if(!strcmp(name,"ordinary-heart"))pass.cfg.options&=~EP_REDUCE_FLASH;
    if(!strcmp(name,"arrival"))pass.alert=true;
    if(!strcmp(name,"eco-moving")||!strcmp(name,"eco-still"))pass.cfg.options|=EP_ECONOMY;
    if(!strcmp(name,"eco-still"))pass.stationary=true;
    unsigned profile=ep_profile_id(&pass);
    const struct ep_profile *p=&ep_profiles[profile];
    unsigned elapsed=0,samples=0,blue=0,green=0,lit=0,sink=0,changes=0;
    uint8_t previous[EP_PIXELS][3]={0};
    /* LCM(2000, 3000, 70, 40) = 42000 ms, scene held for integration.
     * No boot spikes or link transitions. Arrival models a repeated light cue. */
    for(unsigned t=0;t<42000;t+=step){
        pass.now=t;
        pass.phase=t%2000;
        struct ep_output out;
        ep_render(&pass,&out);
        assert(!out.motor);
        if(out.indicator==EP_BLUE)blue+=step;
        if(out.indicator==EP_GREEN)green+=step;
        unsigned sum=0;
        for(unsigned i=0;i<EP_PIXELS;i++)for(unsigned k=0;k<3;k++)sum+=out.pixel[i][k];
        assert(sum<=12u*level+15);
        if(sum)lit+=step;
        sink+=sum*step;
        if(memcmp(out.pixel,previous,sizeof previous)){
            memcpy(previous,out.pixel,sizeof previous);
            changes++;
        }
        samples++;
        elapsed+=step;
    }
    assert(elapsed==42000);
    printf("%s %s %u %u %u %u %u %u %u %u %u %u %u %u\n",
           name,names[profile],p->adv,p->interval,p->window,step,elapsed,
           samples,lit,blue,green,sink,changes,level);
}
int main(int argc,char **argv){
    assert(argc==2&&(!strcmp(argv[1],"C2")||!strcmp(argv[1],"D2")));
    edge_lights=!strcmp(argv[1],"D2");
    scene("pocket",EP_BEACON,EP_HEART,90,0,1000);
    scene("hand-idle",EP_RADAR,EP_HEART,90,0,1000);
    scene("eco-moving",EP_RADAR,EP_HEART,90,0,70);
    scene("eco-still",EP_RADAR,EP_HEART,90,0,70);
    scene("looking",EP_RADAR,EP_HEART,90,0,70);
    scene("arrival",EP_RADAR,EP_HEART,90,0,40);
    scene("party",EP_TEAM,EP_HEART,90,0,40);
    scene("quiet",EP_SYNC,EP_BREATHE,90,0,40);
    scene("reduced-heart",EP_SYNC,EP_HEART,90,0,40);
    scene("ordinary-heart",EP_SYNC,EP_HEART,90,0,40);
    scene("breathing",EP_SYNC,EP_BREATHE,90,0,40);
    scene("solid",EP_SYNC,EP_SOLID,90,0,40);
    scene("violet",EP_SYNC,EP_HEART,90,3,40);
    scene("solid-max",EP_SYNC,EP_SOLID,255,0,40);
    return 0;
}
