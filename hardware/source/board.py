"""Generate actual KiCad footprints, traces, planes, keep-outs and assembly information."""
from cad import *
from parts import Part, Pad
from dataclasses import replace
import math, argparse
from check import outline

N=8 if REV in ('D2','E1') else 6
LAYERS=('F.Cu',*(f'In{i}.Cu' for i in range(1,N-1)),'B.Cu')
ROUTING=('F.Cu','In5.Cu' if REV in ('D2','E1') else 'In3.Cu','B.Cu')
GAPS=(.077,.20,.077,.294,.077,.20,.077) if REV in ('D2','E1') else (.10,.22,.398,.22,.10)
FOILS=(.035,*(.018 for _ in range(N-2)),.035)
assert abs(sum(GAPS)+sum(FOILS)+.02-1.20)<1e-6
ORIGIN=100.,40.
VIA=.50
DRILL=.25
def a(x,y):return xy(x+ORIGIN[0],y+ORIGIN[1])

def netname(c,p):
    if not p.number:return ''
    return p.net or f'unconnected-({c.ref}-{p.pin}-Pad{p.number})'

def stack():
    layers=[f'({k} "{n}" signal)' for k,n in zip((0,*range(4,2*N,2),2),LAYERS)]
    for i,name in [(9,'F.Adhes'),(11,'B.Adhes'),(13,'F.Paste'),(15,'B.Paste'),(5,'F.SilkS'),(7,'B.SilkS'),
                   (1,'F.Mask'),(3,'B.Mask'),(17,'Dwgs.User'),(19,'Cmts.User'),(21,'Eco1.User'),(23,'Eco2.User'),
                   (25,'Edge.Cuts'),(27,'Margin'),(31,'F.CrtYd'),(29,'B.CrtYd'),(35,'F.Fab'),(33,'B.Fab')]:
        layers.append(f'({i} "{name}" user)')
    st=['(layer "F.SilkS" (type "Top Silk Screen") (color "White"))',
        '(layer "F.Paste" (type "Top Solder Paste"))',
        '(layer "F.Mask" (type "Top Solder Mask") (color "Black") (thickness 0.01))']
    for j,n in enumerate(LAYERS):
        st.append(f'(layer "{n}" (type "copper") (thickness {FOILS[j]}))')
        if j<N-1:
            t=GAPS[j]
            st.append(f'(layer "dielectric {j+1}" (type "{"core" if j%2 else "prepreg"}") '
                      f'(thickness {t}) (material "FR4") (epsilon_r 4.3) (loss_tangent 0.019))')
    st+=['(layer "B.Mask" (type "Bottom Solder Mask") (color "Black") (thickness 0.01))',
         '(layer "B.Paste" (type "Bottom Solder Paste"))',
         '(layer "B.SilkS" (type "Bottom Silk Screen") (color "White"))',
         '(copper_finish "ENIG") (dielectric_constraints no)']
    return '\n'.join(['(layers',*layers,')','(setup (stackup',*st,') (pad_to_mask_clearance 0.025)',
        '(solder_mask_min_width 0.08) (allow_soldermask_bridges_in_footprints no)',
        '(aux_axis_origin '+xy(*ORIGIN)+') (grid_origin '+xy(*ORIGIN)+'))'])

def mask_windows(pkg):
    if pkg=='DSG8':
        for y in (-.45,.45):yield 0,y,.9,.70
    if pkg=='T822':
        for y in (-.30,.30):yield 0,y,.62,.45
    if pkg=='RGT16':
        for x in (-.4,.4):
            for y in (-.4,.4):yield x,y,.65,.65
    if pkg=='RJV46':
        for x in (-.68,.68):
            for y in (-1.22,0,1.22):yield x,y,1.12,.98

def footprint(c,model='',nets=None):
    mounted=nets is not None
    if not mounted:c=replace(c,side=0,rot=0)
    side='B' if c.side else 'F'
    ref=c.ref if mounted else 'REF**'
    val=c.value if mounted else c.pkg
    key=uid(model,'pcb',ref,c.pkg)
    def id(tag):return f'(uuid "{uid(key,tag)}")'
    def f(x,y):return xy(x,-y if c.side else y)
    def txt(k,v,y,hidden=True):
        return (f'(property {q(k)} {q(v)} (at {f(0,y)} {c.rot}) (layer "{side}.Fab") '
                +('(hide yes)' if hidden else '')+id(k)+' (effects (font (size 0.7 0.7)(thickness 0.1))'
                +('(justify mirror)' if c.side else '')+'))')
    spec=f'"YAAR:{c.pkg}"' if mounted else f'"{c.pkg}" (version 20241229) (generator "pcbnew")'
    ls=[f'(footprint {spec} (layer "{side}.Cu")']
    if mounted:ls+=[f'(uuid "{key}") (at {a(c.x,c.y)} {c.rot})']
    attr='smd'
    if c.pkg.startswith('TP_') or c.pkg in ('ERM2','LRA2'):attr='exclude_from_pos_files'
    if c.pkg.startswith('MOUNT'):attr='board_only exclude_from_pos_files exclude_from_bom'
    if c.pkg=='USB4105':attr='through_hole'
    ls.append(f'(descr "YAAR local land pattern {c.pkg}")')
    ls+=[txt('Reference',ref,0,False),txt('Value',val,c.body[1]/2+1)]
    if mounted:
        # Give KiCad's mandatory empty properties deterministic identifiers.
        ls.append(txt('Datasheet','',0))
        if c.pkg.startswith('MOUNT'):ls.append(txt('Description','',0))
    if mounted and not c.pkg.startswith('MOUNT'):
        ls.append(txt('MPN',c.part,0))
        ls.append(txt('Description',c.note,0))
        ls.append(f'(path "/{uid(model,c.ref)}") (sheetname "/") (sheetfile "{model}.kicad_sch")')
    ls.append(f'(attr {attr})')
    # Outline, index mark and courtyard stay with the part when the user edits the placement.
    left,top,right,bottom=outline(replace(c,x=0,y=0,side=0,rot=0))
    for kind,stroke,rect in [('Fab',.09,(-c.body[0]/2,-c.body[1]/2,c.body[0]/2,c.body[1]/2)),
                              ('CrtYd',.05,(left-.095,top-.095,right+.095,bottom+.095))]:
        x1,y1,x2,y2=rect
        ls.append(f'(fp_rect (start {f(x1,y1)}) (end {f(x2,y2)}) '
                  f'(stroke (width {stroke})(type solid)) (fill none) (layer "{side}.{kind}") {id(kind)})')
    if c.ref[0] in 'UDQJ' or c.pkg=='EVQP7A':
        p=c.pads[0]
        dx=-1 if p.x<0 else 1
        px,py=p.x+dx*(p.w/2+.23),p.y
        if c.pkg in ('USB4105','SH4','SH8','E73_S1C'):
            px,py=p.x,p.y-(p.h/2+.29)
        # Pin 1 on Fab. Additional, layout-aware silk marks are on the board.
        ls.append(f'(fp_circle (center {f(px,py)}) (end {f(px+.14,py)}) (stroke (width .08) (type solid)) '
                  f'(fill solid) (layer "{side}.Fab") {id("pin1")})')
    for j,p in enumerate(c.pads):
        kind='smd'
        layers=f'"{side}.Cu" "{side}.Mask"'+(f' "{side}.Paste"' if p.paste else '')
        hole=''
        paste=''
        if c.pkg=='LGA12':
            # ST TN0018: 70-90% aperture area. A 20 um inset on each edge
            # gives 79.1%; mask expansion stays at 25 um to retain a 100 um web.
            paste='(solder_paste_margin -0.02)'
        if c.pkg=='FH12_24' and int(p.number)<=24:
            # EDC3-150229-1. Aperture .25 by 1.30, equal length, narrower width.
            layers=f'"{side}.Cu" "{side}.Mask"'
            ls.append(f'(pad "" smd rect (at {f(p.x,p.y)} {c.rot}) (size .25 1.30) (layers "{side}.Paste") {id("zif"+str(j))})')
        if p.drill:
            layers='"*.Cu" "*.Mask"'
            kind='thru_hole' if p.number else 'np_thru_hole'
            dx,dy=p.drill
            hole=f'(drill {num(dx)})' if dx==dy else f'(drill oval {xy(dx,dy)})'
        con=''
        if mounted and p.number:
            n=netname(c,p)
            con=f'(net {nets[n]} {q(n)}) (pinfunction {q(p.pin)}) (pintype {q(pin_type(c,p))})'
        ls.append(f'(pad {q(p.number)} {kind} {p.shape} (at {f(p.x,p.y)} {c.rot}) (size {xy(p.w,p.h)}) '
                  f'{hole} (layers {layers}) {paste}{con} {id("pad"+str(j))})')
    for j,(x,y,w,h) in enumerate(mask_windows(c.pkg)):
        ls.append(f'(pad "" smd rect (at {f(x,y)} {c.rot}) (size {xy(w,h)}) (layers "{side}.Paste") {id("stencil"+str(j))})')
    return '\n'.join(ls+[')'])

def fixing(j,x,y):
    return Part(f'H{j}','NPTH 2.1','Unplated','MOUNT21','Mechanical',x,y,(4.6,4.6,0),
                [Pad('',0,0,2.1,2.1,drill=(2.1,2.1),shape='circle')])

def local_lib(model):
    d=component_map(model)
    d['H1']=fixing(1,0,0)
    libs={}
    for c in d.values():
        s=footprint(c)
        if c.pkg in libs:assert s==libs[c.pkg],c.ref
        libs[c.pkg]=s
    for name,s in libs.items():
        write(BASE/f'library/YAAR.pretty/{name}.kicad_mod',s)

def outline_graphics(model):
    w,h=BOARDS[model];r=3.
    for j,(x,y,u,v) in enumerate([(r,0,w-r,0),(w,r,w,h-r),(w-r,h,r,h),(0,h-r,0,r)]):
        yield (f'(gr_line (start {a(x,y)}) (end {a(u,v)}) (stroke (width 0.05)(type default))'
               f' (layer "Edge.Cuts") (uuid "{uid(model,"edge",j)}"))')
    for j,(x,y) in enumerate([(w-r,r),(w-r,h-r),(r,h-r),(r,r)]):
        start,mid,end=[a(x+r*math.cos(t),y+r*math.sin(t)) for t in [(j-1+s)*math.pi/2 for s in (0,.5,1)]]
        yield (f'(gr_arc (start {start}) (mid {mid})(end {end}) (stroke (width 0.05)(type default))'
               f' (layer "Edge.Cuts") (uuid "{uid(model,"arc",j)}"))')
    for i,(x,y) in enumerate(mounts(model),1):
        yield footprint(fixing(i,x,y),model,{})

def zones(model,nets):
    def poly(pts):return '(polygon (pts '+''.join(f'(xy {a(x,y)})' for x,y in pts)+'))'
    def keep(name,pts,layers,forbid='not_allowed'):
        return (f'(zone (net 0) (net_name "") (layers {layers}) (uuid "{uid(model,"keep",name)}") (name "{name}") '
                f'(hatch edge 0.45) (connect_pads (clearance 0)) (min_thickness 0.15) '
                f'(keepout (tracks {forbid})(vias {forbid})(pads {"allowed" if name.startswith("FIX") else forbid})(copperpour not_allowed)(footprints allowed)) '
                f'(fill (thermal_gap 0.3)(thermal_bridge_width 0.3)) {poly(pts)})')
    w,h=BOARDS[model];m=w/2
    layers=' '.join(f'"{z}"' for z in LAYERS)
    # Keep the assembly face clear inside the sensor except for its own lands
    # and short outward fan-outs. Leave the adjacent buried return intact.
    x,y=component_map(model)['U6'].x,component_map(model)['U6'].y
    points=[(x-1.15,y-1.15),(x+1.15,y-1.15),(x+1.15,y+1.15),(x-1.15,y+1.15)]
    yield keep('U6_NO_FILL',points,'"F.Cu"','allowed').replace('(vias allowed)','(vias not_allowed)')
    yield keep('U6_CENTRE',[(x-.5,y-.5),(x+.5,y-.5),(x+.5,y+.5),(x-.5,y+.5)],'"F.Cu"')
    # Both R27 variants left two pieces of top GND only 9.5 um apart in the
    # final artwork. Trim both tips between the cold divider and NTC2 trace.
    r=component_map(model)['R27']
    x,y=r.x+.24,r.y+.69
    key=[(x-.27,y-.24),(x+.27,y-.24),(x+.27,y+.24),(x-.27,y+.24)]
    yield keep('R27_ETCH',key,'"F.Cu"','allowed').replace('(pads not_allowed)','(pads allowed)')
    if REV in ('D2','E1'):
        # Equal-potential GND cusps are exempt from electrical clearance checks,
        # but a 50..120 um etch slot is still a fabrication risk. Remove fill
        # only at the cusps identified from the plotted X2 geometry.
        slots={
            "AK50E": [("PACK","B",21.41,74.23)],
            "EF47E": [("FACE","F",18.15,54.35),("INNER","In5",20.25,54.35)],
            "EF47D": [("RGB","F",30.40,66.50),("GATE","F",34.30,112.39),
                      ("ILIM","F",6.83,51.75),("FLY","B",18.50,38.20),("HAP","B",15.31,60.91)],
            "AK50D": [("RGB","F",21.75,51.35),("PACK","In5",27.40,34.30),
                      ("EAST","F",31.90,56.50),("WEST","In5",18.40,60.10)],
        }
        for label,layer,x,y in slots[model]:
            trim=[(x-.20,y-.16),(x+.20,y-.16),(x+.20,y+.16),(x-.20,y+.16)]
            yield keep(f'{REV}_{label}_ETCH',trim,f'"{layer}.Cu"','allowed').replace('(pads not_allowed)','(pads allowed)')
    yield keep('ANTENNA',[(m-13,0),(m+13,0),(m+13,3.6),(m-13,3.6)],layers)
    for i,(x,y) in enumerate(mounts(model)):
        yield keep(f'FIX{i+1}',[(x+2.3*math.cos(t*math.pi/16),y+2.3*math.sin(t*math.pi/16)) for t in range(32)],layers)
    outline=poly([(0,0),(w,0),(w,h),(0,h)])
    for j,z in enumerate(LAYERS):
        net='SYS' if j==2 else '+3V3' if j==3 else 'GND'
        gap=.2 if j==3 else .18
        yield (f'(zone (net {nets[net]}) (net_name "{net}") (layer "{z}") (uuid "{uid(model,"zone",z)}") '
               f'(hatch edge 0.5) (connect_pads yes (clearance {gap})) (min_thickness 0.16) '
               f'(fill yes (thermal_gap 0.3)(thermal_bridge_width 0.3)) {outline})')

def graphics(model,parts):
    w,h=BOARDS[model];m=w/2
    def txt(x,y,s,size=.85,side='F',rot=0):
        mirror='(justify mirror)' if side=='B' else ''
        return (f'(gr_text {q(s)} (at {a(x,y)} {rot}) (layer "{side}.SilkS") (uuid "{uid(model,"silk",s,x,y)}") '
                f'(effects (font (size {xy(size,size)}) (thickness {num(max(size/6.6,.12))})) {mirror}))')
    def line(x1,y1,x2,y2,width=.15,side='F'):
        return (f'(gr_line (start {a(x1,y1)}) (end {a(x2,y2)}) (stroke (width {width})(type solid)) '
                f'(layer "{side}.SilkS") (uuid "{uid(model,"mark",x1,y1,x2,y2,side)}"))')
    if REV in ('D2','E1'):
        from slim_drawing import silk
        yield from silk(model,parts,w,h,txt,line)
        return
    yield txt(m,2.0,'RF   /   NO METAL',.9,'B')
    yield txt(m,10.6,'Y A A R',2.25,'B')
    yield txt(m,14.1,f'{model}   /   C2',1.0,'B')
    yield txt(m,17,'OPEN ENCOUNTER BADGE',.84,'B')
    yield txt(m,h-15,'OPTICAL SIDE',.95,'B')
    yield txt(5.6,25.05,'RIGHT')
    yield txt(w-2.2,27.6,'LEFT',.85,'F',90)
    for j,label in enumerate(('V','D','G','C','R')):
        yield txt(w-4.2,8+j*2,label)
    yield txt(w-2.3,12,'SWD',.84,'F',90)
    yield txt(w-10,37.2,'1    E-PAPER    8')
    yield txt(7.8,h-39.2,'4   1S   1')
    yield txt(7.8,h-37.5,'-   T2 T1   +')
    yield txt(w-9,h-40.3,'+   ERM   -')
    yield txt(m,h-1.8,'5 V IN',.9,'B')
    yield txt(m,h-33,'YAAR',1.45)
    yield txt(m,h-30.5,f'{model}     C2')
    yield line(m-4.6,h-29.3,m+4.6,h-29.3,.18)
    yield txt(m,h-27.9,'1S   /   4.20 V')
    yield txt(m,26,'U1   E73-S1C')
    for i in range(1,11):
        c=parts[f'D{i}']
        yield line(c.x-2.02,c.y+1.60,c.x-2.02,c.y+.94,.18,'B')
        yield line(c.x-2.02,c.y+1.60,c.x-1.22,c.y+1.60,.18,'B')
        yield txt(c.x,c.y+2.6,f'{i-1:02}',.82,'B')
    for i in range(17,21):
        c=parts[f'D{i}']
        yield line(c.x-.55,c.y+1.57,c.x+.55,c.y+1.57,.18,'B')
    for s,x,y in [('CHG',w-9.5,h-8.3),('B',w-13,h-8.3),('G',13,h-8.3),('A',9.5,h-8.3)]:
        yield txt(x,y,s,.8,'B')
    c=parts['L1']
    yield line(c.x-1.25,c.y+2.42,c.x+1.25,c.y+2.42,.2)
    c=parts['D13']
    yield line(c.x-.69,c.y+2.64,c.x+.69,c.y+2.64,.2)
    # Corners of large ICs have space for a small screen-printed index.
    for ref,dx,dy in [('U9',-1.85,-1.27),('U10',-1.55,-1.22),('U11',-1.42,-1.98),('U4',-2.87,-3.15),('U2',-1.85,-1.6),('U1',-8.25,-5),('U6',-1.42,-1.28),
                      ('U12',-1.3,-1.77),('U13',-1.3,-1.77),('U3',-1.75,-1.72),('U5',-1.85,-1.72),('U8',-1.75,-1.72),('U7',-1.58,-1.31),
                      *[(q,-1.25,-1.86) for q in ('Q1','Q2','Q3','Q4')]]:
        c=parts[ref]
        yield line(c.x+dx-.13,c.y+dy,c.x+dx+.13,c.y+dy,.27)

def needs_fill(model,x,y):
    w,h=BOARDS[model]
    if REV in ('D2','E1'):
        bx,by=(10.9,25.2) if REV=='E1' else (7.1,49.3)
        return ((abs(x-bx)<.45 and abs(y-by)<.8) or
                (abs(x-w/2)<1.4 and abs(y-h/2-1.2)<1.9) or
                (abs(x-w/2+1.5)<.84 and abs(y-(h-16.7))<.84))
    return ((abs(x-8)<.45 and abs(y-.43*h)<.8) or
            (abs(x-w/2)<1.4 and abs(y-.43*h)<1.9) or
            (abs(x-w/2+1.5)<.84 and abs(y-(h-16.7))<.84))

def tracks(model,nets,path):
    if not path.exists():return
    for j,t in enumerate(path.read_text('utf8').splitlines()):
        v=t.split()
        if not v or t.startswith('#'):continue
        n=nets[v[1]]
        id=uid(model,'trace',j,t)
        if v[0]=='V':
            x,y=map(float,v[2:4])
            caps='(capping yes) (filling yes) ' if needs_fill(model,x,y) else ''
            yield (f'(via (at {a(x,y)}) (size {VIA})(drill {DRILL}) (layers "F.Cu" "B.Cu") '
                   f'{caps}(net {n}) (uuid "{id}"))')
        else:
            assert v[0]=='T'
            k=int(v[2])
            x,y,u,v2=map(float,v[4:8])
            yield (f'(segment (start {a(x,y)})(end {a(u,v2)}) (width {v[3]}) (layer "{ROUTING[k]}") '
                   f'(net {n})(uuid "{id}"))')

def board(model,skip=False):
    cs=component_map(model)
    nets={n:j for j,n in enumerate(sorted(set(netname(c,p) for c in cs.values() for p in c.pads if p.number)),1)}
    ls=['(kicad_pcb (version 20241229) (generator "pcbnew") (generator_version "9.0")',
        '(general (thickness 1.2) (legacy_teardrops no))(paper "A4")',
        f'(title_block(title "YAAR   /   {model}")(rev "{REV}")(comment 1 "Engineering prototype"))',
        stack(),'(net 0 "")']
    ls.extend(f'(net {i} {q(n)})' for n,i in nets.items())
    ls.extend(footprint(c,model,nets) for c in cs.values())
    ls.extend(outline_graphics(model))
    ls.extend(graphics(model,cs))
    if not skip:ls.extend(tracks(model,nets,project(model)/'routes.txt'))
    ls.extend(zones(model,nets))
    ls.append(')')
    write(project(model)/(model+'.kicad_pcb'),'\n'.join(ls))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('model',nargs='*')
    p.add_argument('--unrouted',action='store_true')
    opts=p.parse_args()
    for model in opts.model or BOARDS:
        local_lib(model)
        board(model,opts.unrouted)
