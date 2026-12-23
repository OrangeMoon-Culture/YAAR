"""Grouped A2 schematic with labelled real pin nets. No global library dependencies."""
from cad import *

def layout():
    if REV in ('D2','E1'):
        from slim_drawing import groups
        return groups(REV)
    pos={}
    boxes=[]
    def area(x,y,h,title,notes):
        boxes.append((x,y,146,h,title,notes))
    def put(ref,x,y):
        assert ref not in pos
        pos[ref]=(round(x),round(y))
    def small(refs,x,y,dy=10,cols=2,dx=37):
        for i,ref in enumerate(refs.split()):
            put(ref,x+dx*(i%cols),y+dy*(i//cols))
    area(11,22,93,'01    RF  /  nRF52840','LFRC   •   VDDH = VCC    /    3.3 V SWD')
    put('U1',45,69)
    put('U13',45,110)
    small('C1 C2 R1 R2 R3 R4 R5 C3 TP6 TP1 TP2 TP3 TP4 TP5 C45',99,38,10)
    area(11,119,86,'02    Keys & movement','INT1   /   I²C 0x19   /   active-low keys')
    put('U6',45,147)
    put('SW1',45,172)
    put('SW2',45,192)
    small('R6 C4 R7 C5 D11 D12 C6 C7 R8',99,137,14)
    area(11,209,78,'03    Paper','3.3 V module   /   SPI mode 0   /   switched rail')
    put('J3',45,236)
    put('U7',45,265)
    small('C8 C9 R9 R10 R11 R12 R13',99,227,15)
    area(161,22,77,'04    Type-C sink','Power only    /    5 V   /   Rd on both CC pins')
    put('J1',195,63)
    small('F1 D14 D15 D16 R31 R32 R33 R34 C24 C25 TP13',249,38,10.5)
    area(161,103,99,'05    Power path','1S Li-ion   /   protected pack   /   4.20 V CV')
    put('U2',195,132)
    put('U3',195,161)
    put('J2',195,184)
    small('F2 C16 C17 C18 C19 R18 R19 R20 R21 R22 R23 R24 C20 C21 TP7 TP8 TP9',249,117,9.6)
    area(161,206,81,'06    Charge interlock','Two NTCs   /   inhibit on undervoltage')
    put('U5',195,226)
    put('Q2',195,259)
    put('Q3',195,276)
    put('U12',195,243)
    small('R25 R26 R27 R28 R29 R30 C22 C23 TP10 TP11 TP12 C44 R51',249,222,9.5)
    area(311,22,122,'07    Light guide','LP5030   /   I²C 0x30   /   common anode')
    put('U4',344,75)
    small('D1 D6 D2 D7 D3 D8 D4 D9 D5 D10',399,40,17)
    small('R14 R15 C10 C11 C12',335,126,11,3,48)
    area(311,148,54,'08    LED rail','4.90 V   /   0.50 A in   /   monitor PG')
    put('U9',345,177)
    small('L1 C26 C27 C28 R39 R40 R44 C31 R45 R46',399,160,9)
    small('TP14 TP16',332,195,10,2,29)
    area(311,206,47,'09    Tactile cues','3 V ERM   /   separate motor regulator')
    put('U8',345,225)
    put('Q1',345,243)
    small('C13 C14 C15 R16 R17 D13 J4',399,219,9.2)
    area(311,257,30,'10    State indicators','Active low   /   blue, green, amber, charge')
    small('R35 R36 R37 R38 D17 D18 D19 D20',330,270,10,4,36)
    boxes.append((11,290,296,29,'11    Power & time','I²C 0x36    /   RTC 0x51    /   battery window sense only'))
    put('U10',41,310)
    put('U11',101,310)
    put('Q4',164,308)
    small('C29 C30 TP15 R41 R42 R43',211,304,10,3,38)
    return boxes,pos

def g(x,y):return xy(x*1.27,y*1.27)
def fx(size=1,hide=False,just='',bold=False):
    return ('(effects (font (size '+xy(size,size)+')'+(' (bold yes)' if bold else '')+')'
            +(' (justify '+just+')' if just else '')+(' (hide yes)' if hide else '')+')')
def prop(k,v,x,y,size=1,hidden=True):
    return f'(property {q(k)} {q(v)} (at {g(x,y)} 0) {fx(size,hidden)})'
def libname(c):
    return (c.value if c.ref[0] in 'QU' else
            c.ref if c.ref[0]=='F' else c.pkg)
def line(points,width=.24):
    return '(polyline (pts '+''.join(f'(xy {g(*p)})' for p in points)+f') (stroke (width {width}) (type default)) (fill (type none)))'
def rec(a,b,c,d):
    return f'(rectangle (start {g(a,b)}) (end {g(c,d)}) (stroke (width 0.254) (type default)) (fill (type background)))'
def body(c):
    # Schematic dimensions use a 50 mil grid. Positive library Y points up.
    pins=[p for p in c.pads if p.number]
    n=len(pins)
    if n==1:
        return ['(circle (center 0 0) (radius 0.762) (stroke (width 0.254) (type default)) (fill (type none)))'],[(pins[0],-3,0)],2
    pts=[]
    if n==2:
        shape=[rec(-2, .75,2,-.75)]
        if c.ref.startswith('C'):
            shape=[line([(-.45,-1),(-.45,1)],.36),line([(.45,-1),(.45,1)],.36),
                   line([(-2,0),(-.45,0)]),line([(.45,0),(2,0)])]
        if c.ref.startswith('D'):
            shape=[line([(-2,0),(2,0)]),line([(-.9,0),(.9,1),(.9,-1),(-.9,0)]),line([(-.9,-1),(-.9,1)])]
            if c.pkg=='LED_0603':
                for x in (.2,1.1):
                    shape.extend([line([(x,1.1),(x-.6,1.7),(x-.3,1.7)])])
        if c.ref[0]=='F':shape.append(line([(-2,0),(2,0)]))
        if c.ref.startswith('L'):
            shape=[line([(-2,.0),(-1.5,.72),(-1,0),(-.5,.72),(0,0),(.5,.72),(1,0),(1.5,.72),(2,0)])]
        if c.ref=='J4':shape=[rec(-2,1,2,-1),line([(-1,0),(-1,.5)]),line([(-1.25,.25),(-.75,.25)])]
        return shape,[(pins[0],-5,0),(pins[1],5,0)],2.45
    w=7 if c.pkg in ('PLCC4','APFA2507') else 13
    left=(n+1)//2
    height=1.5*(left-1)+1.75
    for i,p in enumerate(pins):
        j=i if i<left else n-1-i
        pts.append((p,-(w+3) if i<left else w+3,int(1.5*(left-1))-3*j))
    return [rec(-w,height,w,-height)],pts,height+1.6

def make_symbol(c,lib):
    shapes,pins,r=body(c)
    name=libname(c)
    hide='(hide yes)' if len(pins)<=2 else ''
    props=[prop('Reference',refbase(c.ref),0,r,1.15,False),
           prop('Value',name,0,r+1.7,1,False),prop('Footprint','YAAR:'+c.pkg,0,0),
           prop('Datasheet','',0,0)]
    lines=[f'(symbol {q(lib+name)} (pin_numbers {hide}) (pin_names (offset 0.76) {hide})',
           '(exclude_from_sim no)(in_bom yes)(on_board yes)',*props,
           f'(symbol "{name}_0_1"',' '.join(shapes),')',f'(symbol "{name}_1_1"']
    for p,x,y in pins:
        lines.append(f'(pin {pin_type(c,p)} line (at {g(x,y)} {0 if x<0 else 180}) (length 3.81) '
                     f'(name {q(p.pin)} {fx(.89)}) (number {q(p.number)} {fx(.8)}))')
    return '\n'.join(lines+['))'])

def make_instance(c,model,x,y):
    ref=c.ref
    _,pins,r=body(c)
    code=uid(model,ref)
    ty=-r-1.7 if len(pins)>2 else r
    lines=[f'(symbol (lib_id "YAAR:{libname(c)}") (at {g(x,y)} 0) (unit 1)',
           f'(exclude_from_sim no)(in_bom yes)(on_board yes)(dnp no)(uuid "{code}")',
           prop('Reference',ref,x,y-r,1.16,False),prop('Value',c.value,x,y+ty,1.02,False),
           prop('Footprint',footprint_id(c),x,y),prop('Datasheet','',x,y),
           prop('MPN',c.part,x,y),prop('Description',c.note,x,y)]
    wires=[]
    for p,l,t in pins:
        lines.append(f'(pin {q(p.number)} (uuid "{uid(code,p.number)}"))')
        if p.net:
            a=g(x+l,y-t)
            b=g(x+l+(-2 if l<0 else 2),y-t)
            direct='180' if l<0 else '0'
            just='right' if l<0 else 'left'
            wires.append(f'(wire (pts (xy {a})(xy {b})) (stroke (width 0)(type default)) (uuid "{uid(code,p.number,"wire")}"))')
            wires.append(f'(global_label {q(p.net)} (shape bidirectional) (at {b} {direct}) '
                         f'{fx(.91,False,just)} (uuid "{uid(code,p.number,"net")}"))')
        elif pin_type(c,p)!='no_connect':
            wires.append(f'(no_connect (at {g(x+l,y-t)}) (uuid "{uid(code,p.number,"nc")}"))')
    lines.append(f'(instances (project "{model}" (path "/{uid(model,"sch")}" (reference "{ref}") (unit 1)))))')
    return '\n'.join(lines+wires)

def check_rows(cs,boxes,pos):
    # Most colours in the KiCad editor and the plotted PDF draw boxes behind symbols.
    # Budget for reference/value glyphs as well as bodies, using our 50 mil grid.
    spans=[]
    for ref,c in cs.items():
        x,y=pos[ref]
        _,pins,r=body(c)
        large=len(pins)>2
        top=y-r-(1.7 if large else 0)-.58
        bottom=y+(r-1.6 if large else r+.58)
        if not any(a<x<a+w and b+8.3<=top and bottom<=b+h-.3 for a,b,w,h,*_ in boxes):
            raise ValueError('label or symbol crosses a group rule: '+ref)
        for old,u,a,b in spans:
            if abs(x-u)<15 and min(bottom,b)-max(top,a)>-.3:
                raise ValueError('overlapping schematic rows: '+old+' / '+ref)
        spans.append((ref,x,top,bottom))

def schematic(model):
    cs=component_map(model)
    boxes,pos=layout()
    assert set(pos)==set(cs),set(pos)^set(cs)
    check_rows(cs,boxes,pos)
    symbols={}
    for ref,c in cs.items():
        k=libname(c)
        if k in symbols:assert make_symbol(c,'')==make_symbol(symbols[k],''),c
        symbols[k]=c
    write(BASE/'library/YAAR.kicad_sym','\n'.join([
        '(kicad_symbol_lib (version 20241209) (generator "kicad_symbol_editor")',
        *[make_symbol(s,'') for s in symbols.values()],')']))
    paper='A1' if REV in ('D2','E1') else 'A2'
    lines=['(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0")',
           f'(uuid "{uid(model,"sch")}") (paper "{paper}")',
           f'(title_block (title "YAAR / {model}     •     Personal encounter badge") (rev "{REV}") (company "OrangeMoon Culture")',
           '(comment 1 "Prototype   /   bench qualification required") (comment 2 "All values nominal unless marked"))',
           '(lib_symbols',*[make_symbol(s,'YAAR:') for s in symbols.values()],')']
    def caption(x,y,t,h=1.4,bold=False):
        lines.append(f'(text {q(t)} (exclude_from_sim no)(at {g(x,y)} 0) {fx(h,False,"left",bold)} (uuid "{uid(model,"text",x,y)}"))')
    if REV in ('D2','E1'):
        from slim_drawing import header
        header(model,caption)
    else:
        caption(11,14,'YAAR   /   '+model,4.2,True)
        caption(62,14,'PERSONAL   ENCOUNTER   BADGE       •       MAINBOARD      REV C2',2.2)
        caption(311,14,'RADIO        /        POWER        /        OPTICAL & HAPTIC OUTPUT',1.75)
    for x,y,w,h,name,notes in boxes:
        for j,pt in enumerate([[(x,y),(x+w,y),(x+w,y+h),(x,y+h),(x,y)],[(x,y+8),(x+w,y+8)]]):
            lines.append('(polyline (pts '+''.join(f'(xy {g(*p)})' for p in pt)+') '+
                         f'(stroke (width {".38" if j==0 else ".16"}) (type default)(color 65 114 128 1)) (fill (type none)) (uuid "{uid(model,name,j)}"))')
        caption(x+3,y+4,name,1.94,True)
        caption(x+66,y+4,notes,1.28)
    if REV=='C2':caption(166,294,'J2    PACK+  /  NTC1  /  NTC2  /  PACK−     •     Two 10 kΩ thermistors     •     See pins.csv before wiring',1.28,True)
    for ref,c in cs.items():lines.append(make_instance(c,model,*pos[ref]))
    lines+=['(sheet_instances (path "/" (page "1")))',')']
    write(project(model)/(model+'.kicad_sch'),'\n'.join(lines))

if __name__=='__main__':
    for model in BOARDS:
        aux(model)
        components(model)
        schematic(model)
