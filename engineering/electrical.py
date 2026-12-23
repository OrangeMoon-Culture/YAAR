"""Component limits and corner sweeps for the YAAR power tree. Units V, A, ohm, s, C."""
import math, csv, sys, re
from pathlib import Path
from itertools import product
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'hardware/source'))
from family import component_map, REV, BOARDS, BASE, report as result_path
D=component_map(next(iter(BOARDS)))
SLIM=REV in ('D2','E1')

def R(n):
    s=D[f'R{n}'].value.split()[0].lower()
    for c,v in [('m',1e6),('k',1e3),('r',1)]:
        if c in s:return float(s.replace(c,'.'))*v
    return float(s)

def verify(ok,what):
    if not np.all(ok):raise AssertionError(what)

# Semitec 103AT, interpolate ln(R) against 1/T. Values in the manufacturer's R/T table.
tc=np.array([-20,-10,0,10,20,25,30,40,50,60,70])
ln=np.log(np.array([67.77,42.47,27.28,17.96,12.09,10,8.313,5.827,4.16,3.02,2.228])*1e3)
inv=1/(tc+273.15)
def ntc_temp(r,r25=1,beta=1):
    q=(np.log(r/(10000*r25))/beta)+math.log(1e4)
    return 1/np.interp(q,ln[::-1],inv[::-1])-273.15

def results(x):return float(np.min(x)),float(np.max(x))
def window(div=None,ground=.030,precision=.002,baseline=False,volts=(3.00,3.38)):
    # R25..R28 0.1% parts with 25 ppm/K x 40K drift. T_BIAS is measured after Q3.
    bias,b,u,l=div or [R(i) for i in (25,26,27,28)]
    a,c,d,e,f,g,h,i,j,k,m=np.array(list(product((-1.,1.),repeat=11))).T
    if baseline:
        a,c,d,e,f,g,h,i,j,k,m=[0]*11
    rail=3.30 if baseline else .5*(sum(volts)+a*(volts[1]-volts[0]))
    return_drop=m*ground
    rb=bias*(1+precision*c)
    r1=b*(1+precision*d);r2=u*(1+precision*e);r3=l*(1+precision*f)
    ih=25e-9*g;ic=15e-9*h
    # Thresholds include the independent extremes of offset and hysteresis.
    for event,vt in [('hot_stop',.3935+.0065*i),('hot_restart',.400+.004*i),
                     ('cold_stop',.400+.004*i),('cold_restart',.3935+.0065*i)]:
        cold=event.startswith('cold')
        cnode=vt if cold else (vt-r2*ic)/(1+r2/r3)
        hnode=cnode+r2*(cnode/r3+ic)
        junction=hnode+r1*(cnode/r3+ic+ih)
        r=(junction-return_drop)/((rail-junction)/rb-cnode/r3-ic-ih)
        t=ntc_temp(r,1+.01*j,1+.01*k)
        yield event,results(t)

def pack_window():
    a,b,c,d=np.array(list(product((-1.,1.),repeat=4))).T
    for name,voltage in [('hot',.3+.03*a),('cold',2.1+.1*a)]:
        r=(voltage-.03*d)/(75e-6+3e-6*b)
        for beta in [.99,1.01]:
            t=ntc_temp(r,1+.01*c,beta)
            yield name,beta,results(t)

def report():
    lines=[]
    corners=[]
    def out(k,v):lines.append(f'{k:<36} {v}')
    def limits(n,lo,ty,hi):
        return lo/(1.01*R(n)),ty/R(n),hi/(.99*R(n))
    rows=list(window())
    old=dict(window((10000,100000,20000,28000),volts=(3.05,3.05)))
    out('Family',REV+'  '+' '.join(BOARDS))
    out('Thermal detector','2048 corners per threshold, +/-30 mV harness, T_BIAS 3.00..3.38 V')
    verify(D['U12'].part=='TI TLV803EA30DBZR' and D['U3'].part=='SGMICRO SGM2210-3.3XN5G/TR','supply interlock')
    verify([R(n) for n in [25,26,27,28,29,30,51]]==[23200,69800,49900,49900,100000,1000000,1800],'divider and gate parts')
    trip=3.08*.98
    release=3.08*1.02*1.015
    verify(trip-.018>=3.0 and release+.018<3.3*.985,'U12 static thresholds')
    out('U12 DC threshold V',f'{trip:.4f} min trip, {release:.4f} max release, allow 18 mV local difference')
    out('U12 time limits','130..270 ms release. 50 us trip maximum only for 10% overdrive. Test rail collapse.')
    out('Retired C1 cold corner at 3.05 V',f'{old["cold_stop"][0]:.2f} C')
    verify(old['cold_stop'][0]<0,'C1 supply-dependence counterexample')
    for k,(lo,hi) in rows:
        nom=dict(window(baseline=True))[k][0]
        out(k+' C',f'{lo:.2f} .. {hi:.2f}   midpoint model {nom:.2f}')
        corners.append([k,round(lo,3),round(nom,3),round(hi,3)])
    verify(dict(rows)['hot_stop'][1]<42.5 and dict(rows)['cold_stop'][0]>3,'charge guard margin')
    verify(dict(rows)['cold_restart'][1]<15 and dict(rows)['hot_restart'][0]>32,'usable range')
    for name in ['hot','cold']:
        allcases=[v for k,b,v in pack_window() if name==k]
        out('BQ TS alone '+name+' C',f'{min(x[0] for x in allcases):.2f} .. {max(x[1] for x in allcases):.2f}')
    # NTC open and short: solve values even with worst threshold, drift and offset.
    for rt,desc in [(1e12,'open'),(.01,'short')]:
        samples=[]
        for signs in product([-1,1],repeat=8):
            a,b,c,d,e,f,g,h=signs
            v=3.19+.19*a
            rb=R(25)*(1+b*.002)
            r1,r2,r3=[R(i)*(1+s*.002) for i,s in zip([26,27,28],[c,d,e])]
            nodal=np.array([[1/rb+1/rt+1/r1,-1/r1,0],
                            [-1/r1,1/r1+1/r2,-1/r2],
                            [0,-1/r2,1/r2+1/r3]])
            x,hot,cold=np.linalg.solve(nodal,[v/rb+.03*f/rt,-25e-9*g,-15e-9*h])
            verify(cold>.404 if desc=='open' else hot<.387,desc+' not safe')
            samples.append(cold if desc=='open' else hot)
        out('NTC2 '+desc+' trip V',f'{min(samples):.3f} .. {max(samples):.3f}   CE inhibited')
    # Conservative RC allowance for the logic supply ramp and comparator wake.
    verify(D['C23'].value.startswith('1u '),'charge delay capacitor')
    td=-(R(29)+R(51))*.99*.4e-6*math.log(1-.2/3.38)
    verify(td>.00045+.00115,'detector not settled')
    out('Q2 RC to 0.20 V',f'>= {td*1000:.3f} ms vs 1.60 ms start + detector budget (cap >=400 nF)')
    up=(R(29)+R(51))*1.01
    gate=(3.00/up-1.15e-6)/(1/up+1/(R(30)*.99))
    verify(gate>2.5,'Q2 on-state voltage')
    out('Q2 high with leakage',f'{gate:.3f} V at 1150 nA effective leakage, 3.00 V bias')
    drain=3.38/(R(51)*.99)+3.38/(R(29)*.99)
    verify(drain<.002,'peak initial supervisor current')
    out('Gate capacitor discharge',f'{drain*1000:.3f} mA peak including pull-up, below 2 mA at 3.3 V')
    # Current-limited at 0.50 mA. Allow 0.30 V at RESET and 2 uA extra injection.
    spare=.0005-3.38/(R(29)*.99)-2e-6
    t1=1.3e-6*(3.38-(.30+spare*(R(51)*1.01)))/spare
    t2=(R(51)*1.01)*1.3e-6*math.log((spare*(R(51)*1.01))/(.40-.30-.004))
    verify(t1+t2<.012,'slow discharge time allowance')
    out('Gate to 0.40 V scenario',f'{(t1+t2)*1000:.3f} ms (500 uA sink to 0.3 V, 1.3 uF). Excludes detection and CE latency.')
    ioff=(2.9-1.4)/(R(21)*1.01)-10e-6
    verify(ioff>20e-6,'Q2 off current allowance')
    out('Q2 inhibited leakage budget',f'{ioff*1e6:.2f} uA at SYS >=2.9 V, CE >=1.4 V and 10 uA input, verify at hot')
    out('NTC2 self-heat estimate',f'{(3.38**2/(4*R(25)*.998))/.002:.2f} C using nominal 2 mW/K dissipation')
    currents={'fast charge':limits(18,797,890,975),'precharge':limits(18,70,88,106),
              'CC-qualified input limit':limits(20,1330,1525,1720)}
    for name,x in currents.items():out(name+' mA',' / '.join(f'{a*1000:.1f}' for a in x))
    out('Default USB input limit mA','90 / 95 / 100')
    vfast=currents['fast charge']
    vin=currents['CC-qualified input limit']
    verify(vfast[2]<.225 and vin[2]<.375 and vin[0]>vfast[2]+.04,'charger sizing')
    verify(18000<R(19)*.99 and R(19)*1.01<72000,'timer')
    hrs=[R(19)*c*t*10/3600000 for c,t in [(.99,36),(1,48),(1.01,60)]]
    out('Fast charge timer h',' / '.join(f'{v:.2f}' for v in hrs))
    out('Precharge timer min',' / '.join(f'{v*6:.1f}' for v in hrs))
    # Worst supported input and lowest fast-charge cell, 40 mA system; not a guarantee of enclosure temperature.
    loss=(5.5-2.9)*vfast[2]+(5.5-4.3)*.040+5.5*.0015
    out('Charger heat estimate',f'{loss:.3f} W, delta {loss*44.5:.1f} K JEDEC, {loss*90:.1f} K at assumed 90 K/W')
    verify(45+loss*90<110,'charger thermal screen')
    # Typical list: 105*0.7/R; component variation at 5 mA is a test hypothesis, not the 10 mA spec.
    ch=105*.7/R(14)
    out('LED sink per colour',f'{ch*1000:.2f} mA nominal, all-on {ch*30000:.1f} mA')
    verify(ch<.006,'driver setting')
    # TPS61252. Add the two 0.5% regulation terms, separately sweep a hypothetical FB leakage.
    verify(D['U9'].part=='TI TPS61252DSGR' and R(44)==20000,'boost part and ILIM')
    verify(180000<=R(39)<=360000 and R(39)+R(40)<=1e6,'feedback ratio and noise')
    lo=1.182*(1+.99*R(40)/(1.01*R(39)))*.99-1.01*R(40)*20e-9
    hi=1.218*(1+1.01*R(40)/(.99*R(39)))*1.01+1.01*R(40)*20e-9
    vo=1.2*(1+R(40)/R(39))
    ceiling=.075 if SLIM else .165
    vf=3.5 if SLIM else 4
    drop=.00001995*240/(.035*.30)*ceiling
    out('VLED envelope V',f'{lo:.3f} / {vo:.3f} / {hi:.3f} with 20 nA sensitivity and 1% line+load')
    out('LED static headroom',f'{lo-vf-.35-drop:.3f} V above {vf} V LED + 0.35 V sink plus {drop*1e3:.1f} mV trace scenario')
    verify(vf+.35+drop<lo<hi<5.15,'LED rail margin')
    # LP5030 default LEDx_BRIGHTNESS=FF. Use linear PWM, a 12-bit rounding
    # allowance per channel, and ceiling per channel of 5.5 mA (C2) or 2.5 mA (D2).
    code=ROOT/'firmware/core'
    pwm=int(re.search(r'#define Y_USB_PWM (\d+)u',(code/'lamp_policy.h').read_text('utf8'))[1])
    verify('config=0x1c;' in (code/'ring.c').read_text('utf8'),'LP5030 linear mode and dithering')
    led=ceiling/30*(pwm/255+30/4095)
    for eta in (.55,.65,.78,.90):
        mean=led*hi/(3.0*eta)
        out('Capped VLED at '+str(round(100*eta))+'%',f'{pwm} codes, {led*1000:.2f} mA LED, {mean*1000:.2f} mA input excluding standing loss')
        if eta==.78:verify(mean+.005<=.020,'20 mA VLED input case with assumed 5 mA standing loss')
    il=hi*ceiling/(3.0*.78)
    ilow,inom,ihigh=limits(44,8000,10000,12000)
    # Eqs 7,8. Conservative ripple estimate at 80% of typical f, 70% L.
    ripple=3*(1-3*.78/hi)/(.7e-6*2.6e6)
    out('Boost programmed limit A',f'{ilow:.4f} / {inom:.4f} / {ihigh:.4f} incl. R44 tolerance')
    out('Boost stress screen',f'{il:.3f} A mean required, {ihigh+ripple:.3f} A pulse bound at 0.7 uH, 2.6 MHz, 78%')
    verify(il<ilow and ihigh+ripple<1.9,'inductor current')
    verify(ihigh+.055<.7 and ihigh<.61,'precharge allowance')
    # Worst read with VDD=2.85 V. EN follows a loaded GPIO. No specified VOL for PG.
    vmin=2.85
    up,down=R(45)*1.01,R(46)*.99
    ok=((vmin-.4)/up-1.5e-6)/(1/up+1/down)
    floating=R(46)*1.01*1e-6
    verify(ok>.7*vmin and floating<.3*vmin,'PG high and open return')
    out('PG input logic screen',f'{ok-.7*vmin:.3f} V high margin, {floating:.3f} V open return at 1 uA')
    out('PG low acceptance',f'bench VOL < {vmin*.3:.3f} V at <= {3.36e6/(R(45)*.99):.1f} uA')
    # The battery divider is always on, the CC RC filters draw no nominal DC.
    div=lambda r4,r5:r5/(r4+r5)
    out('BAT ADC expected voltage at 4.23 V',f'{4.23*div(R(4)*1.01,R(5)*.99):.3f} .. {4.23*div(R(4)*.99,R(5)*1.01):.3f} V')
    out('BAT divider drain at 4.23 V',f'{4.23e6/(R(4)+R(5)):.2f} uA')
    out('BAT RC time to 99.3%',f'{5e-4*R(4)*R(5)/(R(4)+R(5)):.1f} ms nominal')
    out('CC filter time to 99.3%',f'{5e-3*R(33):.1f} us nominal')
    # Direction: the extra detector must not upgrade a default-current source despite +70 mV ADC error.
    verify(.61+.07<.72 and 2.04+.07<2.12,'CC detection thresholds')
    verify(4.35*div(R(4)*.99,R(5)*1.01)+.032<1.8,'nominal battery ADC headroom')
    verify(R(2)==R(3)==(1690 if REV=='E1' else 1500),'I2C pull-up rating after adding gauge')
    # MAX17048 limits rise time to 300 ns. RV-3032 low level specified at 3 mA.
    added=20 if REV=='E1' else 0
    rail_max=3.38 if REV=='E1' else 3.36
    if added:
        verify(D["U15"].part=="Vishay VEML7700-TR" and D["C48"].value=="100n 50V X7R","ambient part")
        out("U15 0x10, main bus","20 pF/pin allocation, not a data-sheet maximum. Verify actual load and VOL.")
    sink=(rail_max-.4)/(.99*R(2))
    verify(sink<.003 and rail_max/(.99*R(2))<.003,'I2C pull-down current')
    out('I2C sink at 0.4 V',f'{sink*1000:.3f} mA, high-drive open drain')
    for c in [100e-12,150e-12,200e-12]:
        tr=.8473*R(2)*1.01*c
        out('I2C rise at '+str(round(c*1e12))+' pF',f'{tr*1e9:.0f} ns, 100 kHz')
        verify(tr<300e-9,'I2C slope')
    for model in BOARDS:
        rows=[v.split() for v in (BASE/model/'routes.txt').read_text('utf8').splitlines()]
        nets=('SDA','SCL')+(('HAP_SDA','HAP_SCL') if SLIM else ())
        if SLIM:
            verify(R(52)==R(53)==2200 and R(17)==100000,'switch bias')
            verify(3.38/(.99*R(52))<.003,'TWIM1 sink')
            verify(.8473*R(52)*1.01*200e-12<1e-6,'100 kHz haptic I2C slope')
            verify(D['U14'].part=='TI TPS22917DBVR' and D['C47'].value=='180p 50V C0G','slew control')
        for net in nets:
            branches={net}
            if REV=='E1':
                branches.update(D[f'R{r}'].pads[0].net for r in range(54,64) if D[f'R{r}'].pads[1].net==net)
            length=sum(math.dist(list(map(float,v[4:6])),list(map(float,v[6:8])))
                       for v in rows if v[0]=='T' and v[1] in branches)
            via=sum(1 for v in rows if (v[0]=='V' and v[1] in branches))
            # Main bus: 60 pF gauge, 4 x 12 pF (nRF, MEMS, RTC, LP5030).
            # Switched bus: nRF and DRV2605L only. Each estimate adds 0.20 pF/mm,
            # 1 pF/via and 20 pF for pads, coupling and probe. Bench-confirm.
            switched=net.startswith('HAP_')
            pf=(24 if switched else 60+4*12+added)+length*.20+via+20
            rise=pf*.8473*R(52 if switched else 2)*.00101
            out(model+' '+net+' geometry estimate',f'{length:.1f} mm, {via} vias, {pf:.1f} pF, {rise:.0f} ns')
            verify(pf<200 and rise<300,'I2C geometric screen')
    verify(R(41)==47000 and R(43)==1000,'interlock feedback')
    # 2 uA total drain leakage and 1 uA logic input leakage for voltage tests.
    sense_high=3.24-2e-6*R(41)*1.01-1e-6*R(43)*1.01
    sense_low=.01+3.36*(R(43)*1.01)/(11000+R(43)*1.01)+1e-6*R(43)*1.01
    verify(sense_high>3.36*.7 and sense_low<3.24*.3,'feedback margin')
    out('Q4 isolated readback V',f'low <= {sense_low:.3f}, high >= {sense_high:.3f}, assuming leakage budget')
    verify(D['F1'].part=='Littelfuse 1206L075/16WR' and D['F2'].part=='Littelfuse 1206L075SLYR','fuse choice')
    verify(vin[2]<.54 and .374<.38,'60 C hold screen')
    out('PTC hold at 60 C (reference)','F1 540 mA, F2 380 mA. Qualify brief inrush and hot operation separately.')
    out('Old USB protector at 60 C','350 mA reference, insufficient for high-limit corner')
    lines.append('PASS analytical limits within the audited assumptions; dynamic faults and physical fit require bench tests.')
    dest=result_path('electrical.txt').parent
    (dest/'electrical.txt').write_text('\n'.join(lines)+'\n',encoding='utf8',newline='\n')
    with (dest/'thermal.csv').open('w',encoding='utf8',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([['event','min_C','typical_model_C','max_C'],*corners])
    print(*lines,sep='\n')

if __name__=='__main__':report()
