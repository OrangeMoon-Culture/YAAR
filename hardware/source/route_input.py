"""Manual high di/dt loops and machine-readable routing constraints."""
from family import REV, BOARDS, ROOT, component_map, mounts
from cad import write,project,num,xy
from collections import Counter
from topology import check as preflight
import sys

def create(model):
    d=component_map(model)
    w,h=BOARDS[model]
    m=w/2
    base=[f'B {xy(w,h)}',f'K {xy(m-13,0)} {xy(m+13,3.60)}']
    for x,y in mounts(model):base.append(f'O {xy(x,y)} 2.3')
    routed=set()
    sig=[]
    fixed=[]
    flip=False
    turn=False
    def pt(a,b):
        if turn:a,b=-b,a
        return origin[0]+a, origin[1]+(-b if flip else b)
    def run(net,width,points,layer=0):
        for u,v in zip(points,points[1:]):
            a,b=pt(*u)
            c,e=pt(*v)
            assert min(abs(c-a),abs(e-b),abs(abs(c-a)-abs(e-b)))<.00001,(net,u,v)
            fixed.append(f'T {net} {2-layer if flip else layer} {num(width)} {xy(a,b)} {xy(c,e)}')
    def via(net,*points):
        for a,b in points:fixed.append(f'V {net} {xy(*pt(a,b))}')
    def done(text):
        for ref in text.split():
            p,n=ref.split('.')
            assert any(v.number==n and v.net for v in d[p].pads),ref
            routed.add(ref)
    # TDFN. Join EP from the south without in-pad vias. Route the battery
    # sense pin to its own local bypass, not through the LED boost supply.
    turn=REV=='E1'
    origin=d['U10'].x,d['U10'].y
    run('GND',.25,[(0,0),(0,1.4)])
    via('GND',(0,1.4))
    run('GND',.2,[(-1,.7),(0,.7)])
    run('GND',.2,[(0,.3),(1,.3)])
    run('BAT',.20,[(-1,-.3),(-1,.3),(-2.4,.3)])
    done('U10.9 U10.4 U10.6 U10.2 U10.3 C29.1')
    # Wide unswitched path. Sense branches at the fuse rather than the charger.
    turn=False
    origin=0,h
    if REV=='E1':
        from day_routes import battery
        battery(run,via,done,m)
    elif REV=='D2':
        run('BAT',.22,[(8.5,-29.4),(9.4,-29.4),(10.4,-28.4),(10.6,-28.4)])
    else:
        run('BAT',.22,[(9.4,-29.4),(10.4,-29.4),(11.4,-28.4),(12.4,-28.4)])
    if REV!='E1':
        fuse=[(8.5,-29.4),(8.5,-27.2),(10.5,-25.2)] if REV=='D2' else [(9.4,-29.4),(9.4,-27.7),(11.9,-25.2)]
        run('BAT',.5,fuse+[(m-9.6,-25.2),
                  (m-9.6,-16.5),(m-8.3,-15.2),(m-5.5,-15.2)])
    done('F2.2')
    origin=d['U11'].x,d['U11'].y
    run('GND',.25,[(-.7,1.4),(.7,1.4)])
    run('GND',.2,[(0,1.4),(0,2.2)])
    via('GND',(0,2.2))
    run('+3V3',.25,[(.7,.5),(2.1,.5)])
    run('+3V3',.25,[(2.1,.5),(2.1,-.7)])
    via('+3V3',(2.1,-.7))
    done('U11.4 U11.5 U11.6 C30.1')
    # TPS61252. Loop confined to F and two ground vias embedded in the EP.
    # Output reservoir to the west, input bypass to north, coil immediately east.
    origin=d['U9'].x,d['U9'].y
    via('GND',(0,-.4),(0,.4))
    run('GND',.23,[(-1,-.8),(-.4,-.8),(0,-.4)])
    run('GND',.28,[(-1,-.8),(-1.5,-1.3),(-1.5,-2.6)])
    run('GND',.46,[(-1.5,-2.6),(-2.2,-3.3),(-3.4,-3.3)])
    run('GND',.36,[(-3.4,-3.3),(-3.9,-3.3),(-5.2,-2.0)])
    for x,y in [(-1.5,-2.6),(-3.4,-3.3),(-5.2,-2.)]:
        run('GND',.40,[(x,y),(x,y-1.5)])
        via('GND',(x,y-1.5))
    run('VLED',.24,[(-1,-.3),(-1.7,-.3)])
    run('VLED',.43,[(-1.7,-.3),(-5.3,-.3)])
    run('VLED',.31,[(-5.3,-.3),(-5.3,5.1)])
    run('FB',.16,[(-1,.3),(-1.5,.3),(-3.,1.8),(-3.7,1.8),(-3.7,3.2)])
    run('BS_ILIM',.17,[(-.9,.8),(-.9,1.9)])
    run('GND',.25,[(-.9,3.4),(0,4.3)])
    run('GND',.25,[(-2.4,3.4),(-2.4,4.6)])
    via('GND',(0,4.3),(-2.4,4.6))
    run('SW',.25,[(1,-.2),(1.7,-.2)])
    run('SW',.46,[(1.7,-.2),(4.6,-.2)])
    run('SYS',.25,[(1,-.8),(1,-1.1),(1.5,-1.6)])
    run('SYS',.48,[(1.5,-1.6),(1.5,-4.1)])
    run('SYS',.54,[(1.5,-2.6),(4.6,-2.6)])
    run('SYS',.48,[(4.6,-2.6),(4.6,-3.8)])
    via('SYS',(1.5,-4.1),(4.6,-3.8))
    run('LED_PG',.16,[(1.1,.8),(1.1,4.3)])
    run('LIGHT_EN',.16,[(1,.3),(1.4,.3),(2.7,1.6),(2.7,2.6),(3.8,2.6)])
    via('LIGHT_EN',(3.8,2.6))
    done('U9.1 U9.2 U9.3 U9.4 U9.5 U9.6 U9.7 U9.8 U9.9 L1.1 L1.2 C26.1 C26.2 C27.1 C27.2 '
         'C28.1 C28.2 R39.1 R39.2 R40.1 R40.2 C31.1 C31.2 R44.1 R44.2 R45.1 R45.2')
    # Power-path IC. Two exposed-pad vias, epoxy filled and plated over.
    origin=d['U2'].x,d['U2'].y
    via('GND',(-.4,0),(.4,0))
    done('U2.17')
    for delta,net,cy in [(-1,'BAT',1.5),(1,'SYS',2.3)]:
        for oy in (-.3,.3):
            run(net,.20,[(1.4*delta,oy),(2.1*delta,oy)])
        run(net,.32,[(2.1*delta,-.3),(2.1*delta,.3)])
        if delta<0:run(net,.40,[(-2.1,.3),(-3.3,cy),(-4,cy)])
        else:run(net,.40,[(2.1,.3),(4.1,cy),(4.2,cy)])
    via('SYS',(2.8,1.0),(5.6,2.3))
    run('SYS',.40,[(4.2,2.3),(5.6,2.3)])
    run('VBUS',.2,[(.8,-1.4),(.8,-2.),(1.6,-2.8)])
    run('VBUS',.35,[(1.6,-2.8),(3.4,-2.8)])
    run('ISET',.16,[(-.8,-1.4),(-.8,-1.9),(-1.7,-2.8)])
    run('TMR',.16,[(.2,-1.4),(.2,-2.5),(-.1,-2.8)])
    done('U2.2 U2.3 U2.10 U2.11 U2.13 U2.14 U2.16 C16.1 C19.1 C17.1 C18.1 R18.1 R19.1')
    run('USB_HIGH',.16,[(-.8,1.4),(-.8,1.9),(-1.4,2.5),(-1.4,2.8)])
    run('PG_N',.16,[(.3,1.4),(.3,2.8)])
    run('CHG_N',.16,[(1.4,.8),(1.6,.8),(2.,1.2),(2.,2.8)])
    done('U2.5 R22.1 U2.7 R23.1 U2.9 R24.1')
    # LP5030. Place VCAP and current set-point at the IC. Kelvin return to GND.
    flip=bool(d['U4'].side)
    origin=d['U4'].x,d['U4'].y
    for x in (-.8,.8):via('GND',(x,-1.2),(x,1.2))
    for x in (-1.8,1.4,1.8,1.0):
        dx=max(-1.2,min(1.2,x))
        run('GND',.16,[(x,-2.9),(x,-2.4),(dx,-2.4+abs(dx-x)),(dx,-1.6)] if x!=dx
            else [(x,-2.9),(x,-1.6)])
    run('VCAP',.16,[(-1.4,-2.9),(-1.4,-3.4),(-1.6,-3.6),(-2.3,-3.6),(-3.,-4.3)])
    run('IREF',.16,[(-1,-2.9),(-1,-3.9),(-1.5,-4.4)])
    run('SYS',.16,[(.6,-2.9),(.6,-3.4),(1.4,-4.2)])
    run('SYS',.30,[(1.4,-4.2),(3.7,-4.2),(3.9,-4.4)])
    via('SYS',(1.3,-5.1))
    run('SYS',.24,[(1.4,-4.2),(1.4,-5.0),(1.3,-5.1)])
    done('U4.37 U4.38 U4.39 U4.40 U4.44 U4.45 U4.46 U4.47 C10.1 C11.1 C12.1 R14.1')
    for n,x,vx in [('LIGHT_EN',-.6,-1.3),('SCL',-.2,-.2),('SDA',.2,.9)]:
        if REV=='E1' and n=='SDA':
            run('DATA_RGB',.15,[(x,-2.9),(x,-4.3),(.4,-4.5),(.4,-5.6)])
            run(n,.15,[(.4,-6.5),(.4,-7.),(vx,-7.5)])
            done('R61.1 R61.2')
        else:
            run(n,.15,[(x,-2.9),(x,-6.8),(vx,-7.5)])
        via(n,(vx,-7.5))
    done('U4.41 U4.42 U4.43')
    # Guard each outer LED fanout from the adjacent escape vias.
    for pad in d['U4'].pads[:30]:
        x,y=round(pad.x,1),round(pad.y,1)
        u,v=(x,3.55) if pad.y>2.8 else ((3.1 if x>0 else -3.1),y)
        if v==3.55:v=3.5
        if x>2.3:
            k=round(y/.4)
            start=3.1+.6*k
            end=6.9
            run(pad.net,.15,[(x,y),(start,y),(end,y+start-end)])
            via(pad.net,(end,y+start-end))
        elif x<-2.3 and y<0:
            k=round((y+2.4)/.4)
            end=-6.6
            start=end+.6*k
            run(pad.net,.15,[(x,y),(start,y)]+([(end,y+start-end)] if k else []))
            via(pad.net,(end,y+start-end))
        elif x<-2.3:
            k=round(y/.4)
            start=-3.3+.1*k
            end=-7.1+.7*k
            b=6.5+.7*(k%2)
            run(pad.net,.15,[(x,y),(start,y),(end,y+start-end),(end,b)])
            via(pad.net,(end,b))
        else:run(pad.net,.15,[(x,y),(u,v)])
        done('U4.'+pad.number)
    flip=False
    origin=d['U6'].x,d['U6'].y
    data='DATA_ACC' if REV=='E1' else 'SDA'
    run(data,.15,[(-.8,.8),(-1.5,.8)])
    run('SCL',.15,[(-.8,-.8),(-1.2,-.8),(-1.9,-1.5)])
    via(data,(-1.5,.8))
    via('SCL',(-1.9,-1.5))
    done('U6.4 U6.1')
    # U6: short outward escapes only. Join like nets outside the package.
    run('+3V3',.15,[(-.8,-.2),(-1.5,-.2)])
    run('+3V3',.15,[(-.8,.2),(-1.2,.2),(-1.2,-.2)])
    run('+3V3',.15,[(.8,-.8),(1.5,-.8)])
    run('+3V3',.15,[(.8,-.2),(1.2,-.2),(1.2,-.8)])
    run('GND',.15,[(.2,.8),(.2,1.2),(.8,1.2),(1.2,.8),(1.2,.2)])
    run('GND',.15,[(.8,.8),(1.2,.8)])
    run('GND',.15,[(.8,.2),(1.5,.2)])
    via('GND',(1.5,.2))
    # Tap the supply below the two local capacitors. A via beside pin 10
    # can land on a little isolated island of In3 after VLED and RGB escape.
    run('+3V3',.25,[(1.5,-.8),(2.3,0),(4.4,0)])
    run('+3V3',.25,[(4.4,0),(4.4,1.4)])
    via('+3V3',(-1.5,-.2),(4.4,1.4))
    done('C6.1 C7.1 U6.2 U6.3 U6.9 U6.10 U6.6 U6.7 U6.8')
    # I2C trunk is on B, with a continuous In4 reference. The two drops to U1 attach to this tree.
    origin=0,0
    if REV in ('D2','E1'):
        from slim_routes import analog,flex
        origin=m,0
        analog(run,via,done,m)
        flex(run,via,done)
        origin=0,0
        from slim_routes import motor
        if REV=='E1':
            from day_routes import ambient,controls,haptics,master
            master(run,via,done,m)
            ambient(run,via,done)
            controls(run,via,done,m,d['U4'].y+7.5)
            origin=0,h-94
            motor(run,via,done)
            haptics(run,via,done)
        else:
            from slim_routes import controls
            motor(run,via,done)
            controls(run,via,done,m,d['U4'].y+7.5)
    else:
        yt=d['U4'].y-7.5
        run('LIGHT_EN',.16,[(11.8,yt+10.1),(14.6,yt+7.3),(14.6,yt+2.7),(17.3,yt),(m-1.3,yt)],1)
        run('SCL',.15,[(7.6,28.5),(12.0,28.5),(17.3,33.8),(17.3,yt-1.1),(m-1.3,yt-1.1),(m-.2,yt)],2)
        run('SDA',.15,[(8.,30.8),(11.5,30.8),(16.3,35.6),(16.3,yt+1.5),(m-.6,yt+1.5),(m+.9,yt)],2)
    # Cores in the adjacent layers are not used as nets to route between IC pins.
    preflight(model,fixed,routed)
    base.extend(fixed)
    count=Counter()
    for c in d.values():
        for p in c.absolute():
            name=c.ref+'.'+(p.number or 'NPTH')
            lay=(-1 if p.net else -2) if p.drill else c.side*2
            pos,size=(p.x,p.y),(p.w,p.h)
            if c.pkg=='LED_0603':
                # Keep a conservative routing envelope also containing the APHD lands.
                assert c.rot==90 and c.side==1
                pos,size=(c.x,c.y+(.80 if p.number=='1' else -.80)),(.96,.90)
            base.append(f'P {name} {lay} {xy(*pos)} {xy(*size)} {p.net or "NC"} {int(name in routed)}')
            if p.net and name not in routed:count[p.net]+=1
    priority=('GND SYS +3V3 MOTION SDA SCL LIGHT_EN LED_PG EPD_BUSY EPD_RST EPD_DC EPD_CS EPD_SCK EPD_MOSI '
              'CC_A CC_B USB_IN VBUS CE_N PG_N CHG_N ILIM USB_HIGH BAT TS NTC2 SWDIO SWDCLK RESET_N '
              'KEY_L KEY_R HAPTIC VMOT MOTOR_N PACK+ EPD_V COLD_IN HOT_IN SAFE_NTC T_OK T_BIAS VBAT_SENSE '
              'CC_A_ADC CC_B_ADC').split()
    priority.extend(sorted(set(count)-set(priority)))
    widths={'PACK+':.4,'BAT':.35,'VLED':.30,'VBUS':.32,'USB_IN':.34,'CC_A':.2,'CC_B':.2,
            'HPLUS':.30,'HMINUS':.30,'VMOT':.32,'MOTOR_N':.32,'EPD_V':.25,'GND':.25,'SYS':.35,'+3V3':.25}
    for n in priority:
        if n in count:base.append(f'N {n} {num(widths.get(n,.15))} {int(n in ("GND","SYS","+3V3"))}')
    write(ROOT/'.work/route'/f'{model}.in','\n'.join(base))
    return fixed

if __name__=='__main__':
    for m in BOARDS:
        f=create(m)
        if '--manual-only' in sys.argv:write(project(m)/'routes.txt','\n'.join(f))
