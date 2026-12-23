"""Dimensions in mm, F side = electronics/back, B side = optics facing the insert.
Pad coordinates use the top view, +y down. No KiCad installation is needed to edit.
"""
from dataclasses import dataclass, field, replace
from math import hypot
import csv, json, re
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
ROOT=BASE.parent
BOARDS={'AK50':(50.,100.),'EF47':(47.,120.)}
@dataclass
class Pad:
    number:str
    x:float
    y:float
    w:float
    h:float
    net:str=''
    pin:str=''
    drill:tuple=()
    shape:str='rect'
    paste:bool=True
    def __post_init__(self):
        self.number=str(self.number)
        if not self.pin:self.pin=self.number
        if self.drill:self.paste=False
@dataclass
class Part:
    ref:str
    value:str
    part:str
    pkg:str
    group:str
    x:float
    y:float
    body:tuple
    pads:list=field(default_factory=list)
    side:int=0
    rot:int=0
    note:str=''
    def relative(self):
        for p in self.pads:
            x,y,w,h=p.x,p.y,p.w,p.h
            dx,dy=p.drill or (0,0)
            if self.side:y=-y
            for _ in range((self.rot//90)%4):
                x,y,w,h,dx,dy=y,-x,h,w,dy,dx
            yield replace(p,x=round(x,4),y=round(y,4),w=w,h=h,drill=(dx,dy) if dx else ())
    def absolute(self):
        for p in self.relative():
            yield replace(p,x=round(p.x+self.x,4),y=round(p.y+self.y,4))
    def bounds(self):
        a,b=self.body[:2]
        if self.rot%180:a,b=b,a
        return self.x-a/2,self.y-b/2,self.x+a/2,self.y+b/2
    def connect(self, nets, names=()):
        for p in self.pads:
            if not p.number:continue
            p.net=nets[p.number] if isinstance(nets,dict) else nets[int(p.number)-1]
            if names:p.pin=names[p.number] if isinstance(names,dict) else names[int(p.number)-1]
def chip(pkg):
    # center-to-center/2, solder pad x,y and body x,y,z
    x,w,h,*body={
      '0402':(.49,.56,.62,1,.5,.5),
      '0603':(.80,.90,.96,1.6,.8,.8),
      '0805':(.975,1.05,1.4,2,1.25,1.25),
      '1206':(1.5,1.25,1.85,3.2,1.6,1.6),
      '1206_PTC':(1.4,1.,1.8,3.4,1.8,1.25),
      '1206_LOW':(1.4,1.,1.8,3.4,1.8,.70),
      'SOD-123':(1.65,1.1,1.25,2.7,1.6,1.2),
      'DPY':(.375,.45,.60,1,.6,.55)
    }[pkg]
    return tuple(body),[Pad(1,-x,0,w,h),Pad(2,x,0,w,h)]
def sot(n,dck=False):
    # Use the package drawing, not one shared SOT-23 centre span.
    x,p,w,h={
        (3,False):(1.2,.95,.8,.8), # AOS SOT23
        (5,False):(1.295,.95,.99,.69), # SG Micro SGM2210 package drawing p13
        (6,False):(1.35,.95,1.1,.6), # TI DDC0006A
        (6,True):(1.10,.65,.9,.4),   # TI DCK0006A
    }[n,dck]
    pads=[Pad(1,-x,-p,w,h),Pad(2,-x,p if n==3 else 0,w,h)]
    if n==3:pads.append(Pad(3,x,0,w,h))
    else:
        pads.append(Pad(3,-x,p,w,h))
        pads.append(Pad(4,x,p,w,h))
        if n==6:pads.append(Pad(5,x,0,w,h))
        pads.append(Pad(n,x,-p,w,h))
    body=(1.4,2.2,1.1) if dck else {3:(1.80,3.10,1.25),5:(1.70,3.02,1.25),6:(1.75,3.05,1.1)}[n]
    return body,pads
def qfn(big):
    # TI RJV0046A and RGT0016 exposed-pad land patterns.
    nx,ny,p,x,y,l,w,a,b=(10,13,.4,2.425,2.925,.55,.2,2.8,3.8) if big else (4,4,.5,1.4,1.4,.60,.24,1.68,1.68)
    pads=[]
    def add(i,j,u,v):pads.append(Pad(len(pads)+1,round(i,4),round(j,4),u,v))
    for i in range(ny):add(-x,p*(i-(ny-1)/2),l,w)
    for i in range(nx):add(p*(i-(nx-1)/2),y,w,l)
    for i in range(ny):add(x,p*((ny-1)/2-i),l,w)
    for i in range(nx):add(p*((nx-1)/2-i),-y,w,l)
    add(0,0,a,b);pads[-1].paste=False
    return ((5,6,1) if big else (3,3,1)),pads
# Pin 1 is the first signal on the left when the ceramic antenna points north.
# Re-expressed from Ebyte mechanical drawing and nominal pad centres (Pcb_E73).
MODULE_PINS='P1.11 P1.10 P0.03/A1 P0.28/A4 GND P1.13 P0.02/A0 P0.29/A5 P0.31/A7 P0.30/A6 XL1 P0.26 XL2 P0.06 P0.05/A3 P0.08 P1.09 P0.04/A2 VCC P0.12 GND P0.07 VDDH GND DCCH RESET VBUS P0.15 D- P0.17 D+ P0.20 P0.13 P0.22 P0.24 P1.00 SWDIO P1.02 SWDCLK P1.04 NFC1 P1.06 NFC2'.split()
SIGNALS={1:'KEY_R',2:'MOTION',3:'CC_A_ADC',4:'CC_B_ADC',5:'GND',6:'USB_HIGH',7:'VBAT_SENSE',
         8:'PG_N',9:'LED_BLUE',10:'LED_AMBER',12:'SDA',14:'SCL',15:'LED_GREEN',16:'LIGHT_EN',
         17:'CHG_N',18:'HAPTIC',19:'+3V3',20:'PAPER_EN',21:'GND',22:'EPD_BUSY',23:'+3V3',
         24:'GND',26:'RESET_N',28:'EPD_RST',30:'EPD_DC',32:'EPD_CS',33:'EPD_SCK',
         34:'PACK_OK_N',35:'EPD_MOSI',36:'LED_PG',37:'SWDIO',39:'SWDCLK',40:'KEY_L'}
def module():
    pads=[]
    for i in range(1,44):
        if i<=10:x,y,w,h=-6.5,-5.03+(i-1)*1.27,2,.8
        elif i<=25:
            if i%2:x,y,w,h=-4.445+(i-11)*.635,9,.8,2
            else:x,y,w,h=-3.81+(i-12)*.635,6.7,.8,1.2
        elif i==26:x,y,w,h=6.5,6.4,2,.8
        elif i%2:x,y,w,h=6.5,5.13-(i-27)*.635,2,.8
        else:x,y,w,h=4.2,4.495-(i-28)*.635,1.2,.8
        pads.append(Pad(i,round(x,3),round(y,3),w,h,SIGNALS.get(i,''),MODULE_PINS[i-1]))
    return (13,18,3),pads
def gauge():
    # ADI/Maxim T822+3, outline 21-0168. 0.8 x 1.2 exposed ground pad.
    pads = [Pad(i+1,-.9875,-.75+i*.50,.775,.25) for i in range(4)]
    pads += [Pad(i+5,.9875,.75-i*.50,.775,.25) for i in range(4)]
    pads.append(Pad(9,0,0,.8,1.2,paste=False))
    return (2,2,.8),pads

def clock_c7():
    # Micro Crystal C7, rotated to put pin 1 at upper left in the CAD view.
    pads = [Pad(i+1,-.6,-1.35+i*.9,.8,.5) for i in range(4)]
    pads += [Pad(i+5,.6,1.35-i*.9,.8,.5) for i in range(4)]
    return (1.5,3.2,.8),pads

def lsensor():
    pads=[]
    for i in range(4):
        pads.extend([Pad(i+1,-.7625,-.75+i*.5,.375,.35),
                     Pad(i+7,.7625,.75-i*.5,.375,.35)])
    for i in range(2):
        pads.extend([Pad(i+5,-.25+.5*i,.7625,.35,.375),
                     Pad(i+11,.25-.5*i,-.7625,.35,.375)])
    return (2,2,.7),sorted(pads,key=lambda p:int(p.number))
def usb():
    pads=[]
    # USB4105 16 contacts, one combined land for each outer pair.
    for i,x in enumerate([-3.2,-2.4,-1.75,-1.25,-.75,-.25,.25,.75,1.25,1.75,2.4,3.2]):
        pin=['A1/B12','A4/B9','B8','A5','B7','A6','A7','B6','A8','B5','A9/B4','A12/B1'][i]
        net=['GND','USB_IN','','CC_A','','','','','','CC_B','USB_IN','GND'][i]
        # Trim 40 um off the toe of the two outer GND lands for 0.20 mm to the locating drill.
        peg=abs(x)>3
        pads.append(Pad(i+1,x,-3.70 if peg else -3.68,.60 if abs(x)>2 else .3,1.11 if peg else 1.15,net,pin))
    for i,k in enumerate([-1,1]):
        pads.append(Pad('',k*2.89,-2.605,.65,.65,drill=(.65,.65),shape='circle'))
        pads.append(Pad(13+i*2,k*4.32,-3.105,1,2.1,'GND','SHIELD',(.6,1.7),'oval'))
        pads.append(Pad(14+i*2,k*4.32,1.075,1,1.8,'GND','SHIELD',(.6,1.4),'oval'))
    return (8.94,7.35,3.31),pads
def rgb():
    return (3.2,2.8,2.1),[Pad(1,-1.25,-.7,1,.8),Pad(2,-1.25,.7,1,.8),Pad(3,1.25,.7,1,.8),Pad(4,1.25,-.7,1,.8)]
def line(n,pitch,w,h,paste=False,shape='rect'):
    return (n*pitch,h,.1),[Pad(i+1,(i-(n-1)/2)*pitch,0,w,h,shape=shape,paste=paste) for i in range(n)]

def switch():
    p=[Pad(i+1,x,y,1.4,1.05) for i,(x,y) in enumerate([(-1.8,-.72),(1.8,-.72),(-1.8,.72),(1.8,.72)])]
    return (3.5,2.9,1.35),p
def jst(n):
    a=(n-1)/2
    p=[Pad(i+1,i-a,-2,.6,1.55) for i in range(n)]
    for i,x in enumerate([-a-1.3,a+1.3]):p.append(Pad(n+1+i,x,1.875,1.2,1.8))
    return (n+2.,4.5,2.9),p

def design(model):
    W,H=BOARDS[model];M=W/2
    parts=[]
    group='Radio'
    def add(ref,val,mpn,pkg,geometry,x,y,nets=None,names=(),rot=0,side=0,note=''):
        p=Part(ref,val,mpn,pkg,group,x,y,*geometry,side=side,rot=rot,note=note)
        if nets:p.connect(nets,names)
        assert len([i for i in parts if i.ref==p.ref])==0,ref
        parts.append(p)
        return p
    def R(num,r,x,y,a,b,rot=0,pkg='0603',note=''):
        parts_rc=''.join(r.upper().split())+('R' if r.isdigit() else '')
        thermal=num in (25,26,27,28)
        tol=' 0.1%' if thermal else ' 1%'
        code='Yageo RT0603BRD07' if thermal else 'Yageo RC'+pkg+'FR-07'
        return add('R'+str(num),r+tol,code+parts_rc+'L', 'R_'+pkg,chip(pkg),x,y,
                   [a,b],('1','2'),rot,note=note)
    def C(num,c,x,y,v,rot=0,pkg='0603',low='GND',note=''):
        cap={
         ('100p','0603'):('Murata GRM1885C1H101JA01D','50V C0G'),
         ('100n','0603'):('Samsung CL10B104KB8NNNC','50V X7R'),
         ('10n','0603'):('Murata GRM188R71H103KA01D','50V X7R'),
         ('1n','0603'):('Murata GRM1885C1H102JA01D','50V C0G'),
         ('1u','0603'):('Samsung CL10B105KA8NNNC','25V X7R'),
         ('4u7','0805'):('Samsung CL21B475KAFNNNE','25V X7R'),
         ('10u','0805'):('Samsung CL21B106KOQNNNE','16V X7R'),
         ('10u','1206'):('Samsung CL31B106KBHNNNE','50V X7R'),
         ('22u','1206'):('Samsung CL31B226KPHNNNE','10V X7R'),
        }[c,pkg]
        return add('C'+str(num),c+' '+cap[1],cap[0],'C_'+pkg,chip(pkg),x,y,[v,low],('1','2'),rot,note=note)
    def mos(n,x,y,gate,src,drain,rot=0,p=False):
        v='AO3401A' if p else 'AO3400A'
        return add('Q'+str(n),v,'AOS '+v,'SOT23',sot(3),x,y,[gate,src,drain],['G','S','D'],rot)
    def ldo(n,x,y,v,rot=0):
        vout='SGM2210-'+('3.3' if v=='+3V3' else '3.0')
        mpn=vout+'XN5G/TR'
        return add('U'+str(n),vout,'SGMICRO '+mpn,'SOT23-5_SGM',sot(5),x,y,['SYS','GND','SYS','',v],['IN','GND','EN','NC','OUT'],rot,note=mpn)
    def tvs(n,x,y,net,rot=0):
        add('D'+str(n),'ESD 5V5','TI TPD1E10B06DPYR','DPY',((1,.6,.45),[Pad(1,-.35,0,.3,.5),Pad(2,.35,0,.3,.5)]),
            x,y,[net,'GND'],['IO','GND'],rot)
    def land(n,x,y,net,diam=1.1):
        add('TP'+str(n),net,'PCB test land','TP_'+str(diam).replace('.','_'),line(1,diam,diam,diam,False,'circle'),x,y,[net],['TP'])
    add('U1','E73-2G4M08S1C','Ebyte E73-2G4M08S1C','E73_S1C',module(),M,9.3,note='Ceramic antenna north. Not S1CX.')
    C(1,'100n',M+.5,20.6,'+3V3')
    C(2,'10u',M+3.9,20.7,'+3V3',pkg='0805')
    R(1,'47k',M+10.1,16,'RESET_N','+3V3')
    def supervisor(ref,tag,x,y,net):
        add(ref,'TLV803EA'+tag,'TI TLV803EA'+tag+'DBZR','DBZ0003A',((1.4,3.04,1.12),
            [Pad(1,-1.05,-.95,1.3,.6),Pad(2,-1.05,.95,1.3,.6),Pad(3,1.05,0,1.3,.6)]),
            x,y,['GND',net,'+3V3'],['GND','RESET_N','VDD'],
            note=('3.08' if tag=='30' else '2.64')+' V open drain, 200 ms. Use pin 1 GND, not R pinout.')
    supervisor('U13','26',M+11.5,11.3,'RESET_N')
    C(45,'100n',M+14.35,11.3,'+3V3',rot=90)
    for n,k in enumerate(['+3V3','SWDIO','GND','SWDCLK','RESET_N']):
        land(1+n,W-6,8+n*2,k,1.25)
    R(2,'1k5',M-5.5,20.6,'SDA','+3V3')
    R(3,'1k5',M-2.5,20.6,'SCL','+3V3')
    R(4,'1M',M-10.1,11.0,'VBAT_SENSE','BAT')
    R(5,'470k',M-10.1,12.6,'VBAT_SENSE','GND')
    C(3,'100n',M-10.1,14.2,'VBAT_SENSE')
    land(6,M-10.9,16.1,'VBAT_SENSE')
    group='Controls'
    # Viewed through the insert from B, the physical left button lies at positive X on F.
    for n,net,x,rot in [(1,'KEY_L',W-1.6,90),(2,'KEY_R',1.6,270)]:
        sign=1 if n==2 else -1
        add('SW'+str(n),'LEFT' if n==1 else 'RIGHT','Panasonic EVQP7A01P','EVQP7A',switch(),x,21.5,
            [net,net,'GND','GND'],['A','A2','B','B2'],rot)
        R(5+n,'100k',x+sign*3.7,20.1,net,'+3V3')
        C(3+n,'10n',x+sign*3.7,21.7,net)
        tvs(10+n,x+sign*3.5,23.2,net)
    add('U6','LIS2DW12','ST LIS2DW12TR','LGA12',lsensor(),9.5,30,
        ['SCL','+3V3','+3V3','SDA','','GND','GND','GND','+3V3','+3V3','','MOTION'],
        ['SCL','CS','SA0','SDA','NC','GND','RES','GND','VDD','VDDIO','INT2','INT1'])
    C(6,'100n',12.3,29.2,'+3V3',rot=90)
    C(7,'1u',13.9,29.2,'+3V3',rot=90)
    R(8,'100k',9.1,27.5,'MOTION','GND')
    group='Paper'
    X=W-10
    add('J3','PAPER 8P','JST SM08B-SRSS-TB(LF)(SN)','SH8',jst(8),X,33,
        ['EPD_V','GND','EPD_DIN','EPD_CLK','EPD_CS','EPD_DC','EPD_RST','EPD_BUSY','GND','GND'],
        ['3V3','GND','DIN','CLK','CS','DC','RST','BUSY','SH1','SH2'])
    add('U7','TPS22919','TI TPS22919DCKR','SC70-6',sot(6,True),X-3.5,25.6,
        ['+3V3','GND','PAPER_EN','','EPD_V','EPD_V'],['VIN','GND','ON','NC','QOD','VOUT'])
    C(8,'1u',X-6.2,25.6,'+3V3',rot=90)
    C(9,'4u7',X-.6,25.6,'EPD_V',rot=90,pkg='0805')
    R(9,'100k',X-4.8,28,'PAPER_EN','GND')
    R(10,'47',X-1.6,28.2,'EPD_MOSI','EPD_DIN')
    R(11,'47',X+1.5,28.2,'EPD_SCK','EPD_CLK')
    R(12,'47k',X+2.1,25.6,'EPD_CS','EPD_V',rot=90)
    R(13,'100k',X+4,25.6,'EPD_BUSY','GND',rot=90)
    group='Lights'
    Y=round(.43*H,1)
    lpins=['OUT'+str(i) for i in range(30)]+['NC']*6+['GND','ADDR0','ADDR1','VCC','SDA','SCL','EN','IREF','VCAP','GND','EP']
    lnet=['L'+str(i//3)+k for i in range(0,30,3) for k in 'RGB']+['']*6+['GND','GND','GND','SYS','SDA','SCL','LIGHT_EN','IREF','VCAP','GND','GND']
    add('U4','LP5030','TI LP5030RJVR','RJV46',qfn(True),M,Y,lnet,lpins)
    C(10,'1u',M+2.2,Y-5.2,'SYS',rot=90)
    C(11,'1u',M-3.0,Y-5.2,'VCAP',rot=90)
    R(14,'14k7',M-1.5,Y-5.2,'IREF','GND',rot=90,note='5 mA/channel nominal')
    R(15,'100k',M-5.1,Y-4.6,'LIGHT_EN','GND',rot=90)
    C(12,'100n',M+3.9,Y-5.2,'SYS',rot=90)
    for i in range(10):
        y=13+(H-30)/4*(i if i<5 else 9-i)
        x=5.5 if i<5 else W-5.5
        add('D'+str(i+1),'RGB CA','Cree CLV1A-FKB-CkmqrNRFHBB79353','PLCC4',rgb(),x,y,
           [f'L{i}R','VLED',f'L{i}B',f'L{i}G'],['K_RED','A','K_BLUE','K_GREEN'],side=1)
    group='Haptics'
    X=W-9;Y=H-34
    ldo(8,X,Y,'VMOT')
    C(13,'4u7',X-3,Y,'SYS',rot=90,pkg='0805')
    C(14,'10u',X+3,Y,'VMOT',rot=90,pkg='0805')
    mos(1,X-2,Y+5,'GATE_M','GND','MOTOR_N')
    R(16,'4k7',X-5.5,Y+4,'HAPTIC','GATE_M')
    R(17,'100k',X-5.5,Y+5.7,'GND','GATE_M')
    add('D13','Schottky','Diodes Inc. B5819W-7-F','SOD-123',chip('SOD-123'),X+2,Y+5,
        ['VMOT','MOTOR_N'],['K','A'],rot=90)
    add('J4','ERM 3V','Precision Microdrives 310-103','ERM2',line(2,2.54,1.65,2.25),X,Y-4.1,
        ['VMOT','MOTOR_N'],['RED+','BLACK-'],note='Solder lead wires. Adhere motor to frame.')
    C(15,'10n',X-4,Y-4.1,'VMOT',low='MOTOR_N')
    group='Power'
    add('J2','1S DUAL NTC','JST SM04B-SRSS-TB(LF)(SN)','SH4',jst(4),7.8,H-34,
        ['PACK+','TS','NTC2','GND','GND','GND'],['PACK+','NTC1','NTC2','PACK-','SH1','SH2'],rot=180)
    add('F2','0.75A 6V','Littelfuse 1206L075SLYR','F_1206SL',chip('1206_LOW'),8,H-29.4,
        ['PACK+','BAT'],note='Battery only. Low Rho -G. Do not fit at USB.')
    x=M-1.5;y=H-16.7
    add('U2','BQ24074','TI BQ24074RGTR','RGT16',qfn(False),x,y,
        ['TS','BAT','BAT','CE_N','USB_HIGH','GND','PG_N','GND','CHG_N','SYS','SYS','ILIM','VBUS','TMR','','ISET','GND'],
        ['TS','BAT1','BAT2','CE','EN2','EN1','PGOOD','VSS','CHG','OUT1','OUT2','ILIM','IN','TMR','ITERM','ISET','EP'])
    C(16,'4u7',x+1.6,y-3.8,'VBUS',rot=90,pkg='0805')
    C(17,'22u',x-4,y,'BAT',rot=90,pkg='1206')
    C(18,'10u',x+4.2,y+.8,'SYS',rot=90,pkg='1206')
    C(19,'100n',x+3.4,y-3.6,'VBUS',rot=90)
    R(18,'4k42',x-1.7,y-3.6,'ISET','GND',rot=90)
    R(19,'68k1',x-.1,y-3.6,'TMR','GND',rot=90)
    R(20,'4k75',x+5.7,y-2.9,'ILIM','GND')
    R(21,'47k',x-4.2,y+3.4,'SYS','CE_N')
    R(22,'100k',x-1.4,y+3.6,'USB_HIGH','GND',rot=270)
    R(23,'47k',x+.3,y+3.6,'PG_N','+3V3',rot=270)
    R(24,'47k',x+2,y+3.6,'CHG_N','+3V3',rot=270)
    ldo(3,7.8,H-20,'+3V3')
    C(20,'4u7',4.6,H-20,'SYS',rot=90,pkg='0805')
    C(21,'10u',11,H-20,'+3V3',rot=90,pkg='0805')
    land(7,5,H-24,'SYS');land(8,8,H-24,'BAT');land(9,11,H-24,'PG_N')
    group='Thermal'
    x=W-9;y=H-17.5
    add('U5','TPS3700','TI TPS3700DDCR','SOT23-6',sot(6),x,y,
        ['SAFE_NTC','GND','HOT_IN','COLD_IN','SYS','SAFE_NTC'],['OUTA','GND','INA+','INB-','VDD','OUTB'])
    # Retain the discharge path if +3V3 collapses below U12's POR voltage.
    C(22,'100n',x+2.95,y,'SYS',rot=90)
    mos(2,x-5,y-6.4,'T_OK','GND','CE_N')
    mos(3,x,y-6.4,'PG_N','+3V3','T_BIAS',p=True)
    R(25,'23k2',x+3.2,y-6.4,'T_BIAS','NTC2',rot=90)
    R(26,'69k8',x-2.3,y+3.1,'NTC2','HOT_IN')
    R(27,'49k9',x+.9,y+3.1,'HOT_IN','COLD_IN')
    R(28,'49k9',x+3.8,y+3.1,'COLD_IN','GND',rot=90)
    R(29,'100k',x-2.3,y-3.45,'SAFE_NTC','T_BIAS')
    R(30,'1M',x+1,y-3.45,'T_OK','GND')
    # U12, both U5 outputs and R29 share one wired-AND charge permit node.
    # R51 limits C23 discharge into any low output. Hold both FET gates low on loss of bias.
    C(23,'1u',x-5.6,y-3.45,'T_OK')
    R(51,'1k8',x-5.6,y-1.90,'T_OK','SAFE_NTC')
    supervisor('U12','30',W-2.6,H-20.2,'SAFE_NTC')
    C(44,'100n',W-2.6,H-17.65,'+3V3',rot=180)
    land(10,x-.8,y+5.1,'T_OK');land(11,x+2,y+5.1,'NTC2');land(12,M-8.1,H-16.6,'TS')
    group='USB'
    add('J1','USB-C 5V','GCT USB4105-GF-A-120','USB4105',usb(),M,H-3.1,note='Power sink only; no USB data / PD')
    add('F1','0.75A 16V','Littelfuse 1206L075/16WR','F_1206',chip('1206_PTC'),M-8,H-8.6,
        ['USB_IN','VBUS'],rot=180,note='USB only. GF. 16 V part required.')
    tvs(14,M-3.6,H-8.65,'USB_IN')
    for i,k in enumerate([-1,1]):
        cc='CC_A' if i==0 else 'CC_B'
        tvs(15+i,M+1.3*k,H-8.5,cc)
        R(31+i,'5k1',M+k*1.7,H-10.1,cc,'GND')
        R(33+i,'47k',M+8*k,H-5.4,cc,cc+'_ADC')
        C(24+i,'1n',M+8*k,H-3.7,cc+'_ADC')
    land(13,M+7,H-9.2,'VBUS')
    group='Indicators'
    for i,(net,r,led,mpn,x) in enumerate([
        ('CHG_N','1k5','RED','Kingbright APHD1608LSURCK',W-9.5),
        ('LED_BLUE','1k','BLUE','Kingbright APHD1608LVBC/D',W-13),
        ('LED_GREEN','1k','GREEN','Kingbright APHD1608LZGCK',13),
        ('LED_AMBER','2k2','AMBER','Kingbright APHD1608LSYCK',9.5)]):
        # Kingbright dome, 0.65 mm nominal. Preserve the 0.8 mm mechanical allowance.
        light=((1.6,.8,.8),[Pad(1,-.75,0,.7,.8),Pad(2,.75,0,.7,.8)])
        add('D'+str(17+i),led,mpn,'LED_0603',light,x,H-6,[net,'AN_'+led],['K','A'],rot=90,
            side=1,note='APHD1608 low current dome. Pin 1 cathode toward USB. ECO 1.')
        R(35+i,r,(M-12.1 if i==2 else (M-15.0 if i==3 else x)),H-9.2,'+3V3','AN_'+led,rot=270)
    group='Telemetry'
    # Sense after the fuse. Disagreement with the independent SAADC invalidates the estimate.
    x,y=14.8,H-28.7
    add('U10','MAX17048','ADI MAX17048G+T10','T822',gauge(),x,y,
        ['GND','BAT','BAT','GND','','GND','SCL','SDA','GND'],
        ['CTG','CELL','VDD','GND','ALRT','QSTRT','SCL','SDA','EP'])
    C(29,'100n',x-2.4,y+1.05,'BAT',rot=270)
    x,y=M-1,31
    add('U11','RV-3032-C7','Micro Crystal RV-3032-C7','C7',clock_c7(),x,y,
        ['RTC_BACK','SDA','','GND','GND','+3V3','','SCL'],
        ['VBACKUP','SDA','INT','EVI','VSS','VDD','CLKOUT','SCL'])
    C(30,'100n',x+2.1,y+1.25,'+3V3',rot=270)
    R(42,'10k',x-2.2,y-.55,'RTC_BACK','GND',rot=270)
    # Read only the interlock permission. No MCU connection to the gate of Q2.
    x,y=W-17.9,H-24.3
    mos(4,x,y,'T_OK','GND','THERM_N')
    R(41,'47k',x,y+2.55,'THERM_N','+3V3')
    R(43,'1k',x-4.1,y,'PACK_OK_N','THERM_N')
    land(15,x-7.0,y,'PACK_OK_N')
    group='Boost'
    boost(add,R,C,land,M,round(.43*H,1))
    return parts


def boost(add,R,C,land,M,Y):
    # TI SLVSAG3A sections 10/11/13 and DSG0008A top view.
    x,y=8,Y
    pads=[Pad(i+1,-.95,-.75+.5*i,.50,.25) for i in range(4)]
    pads+=[Pad(i+5,.95,.75-.5*i,.50,.25) for i in range(4)]
    pads.append(Pad(9,0,0,.9,1.6,paste=False))
    add('U9','TPS61252','TI TPS61252DSGR','DSG8',((2,2,.8),pads),x,y,
        ['GND','VLED','FB','BS_ILIM','LED_PG','LIGHT_EN','SW','SYS','GND'],
        ['GND','VOUT','FB','ILIM','PG','EN','SW','VIN','EP'])
    add('L1','1uH','Coilcraft XEL4030-102MEC','XEL4030',((4.3,4.3,3.1),
        [Pad(1,-1.185,0,.98,3.4),Pad(2,1.185,0,.98,3.4)]),x+4.6,y-1.4,['SYS','SW'],rot=270,note='Bar toward pad 2 / SW / board bottom.')
    C(26,'22u',x-3.35,y-1.85,'VLED',90,'1206')
    C(27,'10u',x,y-2.65,'SYS',180,'1206')
    C(28,'100n',x-5.2,y-1.15,'VLED',90)
    R(39,'243k',x-2.35,y+2.65,'GND','FB',rot=90)
    R(40,'750k',x-4.5,y+1.85,'FB','VLED',rot=180,note='4.90 V nominal')
    C(31,'100p',x-4.5,y+3.25,'VLED',low='FB',note='Feedforward across R40')
    R(44,'20k',x-.9,y+2.65,'BS_ILIM','GND',rot=270,note='500 mA input limit nominal')
    R(45,'47k',x+1.9,y+2.6,'LIGHT_EN','LED_PG',rot=180)
    R(46,'470k',M+7.8,20.25,'LED_PG','GND',note='Receiver fails low on open trace')
    land(14,x-5.3,y+5.15,'VLED')
    land(16,x+1.1,y+4.3,'LED_PG')

def mounts(model):
    w,h=BOARDS[model]
    return [(x,y) for x in (3.3,w-3.3) for y in (4.2,h-3.3)]

def component_map(model):
    return {p.ref:p for p in design(model)}
