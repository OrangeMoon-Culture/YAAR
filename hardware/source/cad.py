"""YAAR: shared naming, dimensions and file generation. KiCad 9 interchange syntax."""
from collections import defaultdict
from pathlib import Path
import json, re, uuid, csv
from family import REV, report, BOARDS, BASE, ROOT, mounts, component_map

def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(data.rstrip()+'\n',encoding='utf8',newline='\n')

def uid(*args):
    return str(uuid.uuid5(uuid.NAMESPACE_URL,'https://github.com/OrangeMoon-Culture/YAAR/'+
                          '/'.join(str(x) for x in args)))

def num(n):
    return f'{n:.5f}'.rstrip('0').rstrip('.') if abs(n)>0.000001 else '0'
def xy(x,y):
    return f'{num(x)} {num(y)}'
def q(s):return json.dumps(str(s),ensure_ascii=False)

def pin_type(part,p):
    r=part.ref
    n=int(p.number)
    if r=='U1':
        if n in (5,19,21,23,24):return 'power_in'
        if p.net in ('HAP_SDA','HAP_SCL'):return 'bidirectional'
        if p.net in ('CHG_N','EPD_BUSY'):return 'input'
        if n in (1,2,3,4,7,8,34,36,39,40):return 'input'
        if n in (6,9,10,15,16,18,20,28,30,32,33,35):return 'output'
        return 'bidirectional'
    types={
      'U2':'i p p i i i d v d w p p v p p p v',
      'U3':'v v i n w','U8':'v v i n w',
      'U5':'d v i i v d','U6':'i i i b n v p v v v o o',
      'U7':'v v i n p w','U9':'v w i p d i p v v',
      'U10':'p p v v d i i b v','U11':'p b d i v v o i','U12':'v d v','U13':'v d v','U14':'v v i p p w','U15':'i v v b',
      'U4':' '.join(['d']*30+['n']*6)+' v i i v b i i p p v v'}
    if part.pkg=='DGS10':types['U8']='w i b i i p o v o v'
    if part.pkg=='FH12_24':
        types['J3']='n o i n p d b i o i i i i i v v v w p p p p p p p p'
    if r in types:
        t=types[r].split()[n-1]
        return dict(i='input',o='output',d='open_collector',b='bidirectional',
                    p='passive',n='no_connect',v='power_in',w='power_out')[t]
    if r=='J2' and n in (1,4):return 'power_out'
    if r in ('F1','F2') and n==2:return 'power_out'
    return 'passive'

def refbase(ref):return re.search('^[A-Z]+',ref)[0]
def natural(ref):return refbase(ref),int(ref[len(refbase(ref)):])
def project(model):return BASE/model
def footprint_id(c):return 'YAAR:'+c.pkg
def aux(model):
    dest=project(model)
    write(dest/'sym-lib-table','''(sym_lib_table (version 7)
  (lib (name "YAAR")(type "KiCad")(uri "${KIPRJMOD}/../library/YAAR.kicad_sym")(options "")(descr "YAAR local symbols"))
)''')
    write(dest/'fp-lib-table','''(fp_lib_table (version 7)
  (lib (name "YAAR")(type "KiCad")(uri "${KIPRJMOD}/../library/YAAR.pretty")(options "")(descr "YAAR local footprints"))
)''')
    rules=dict(max_error=.005,min_clearance=.15,min_connection=.1,
        min_copper_edge_clearance=.30,min_hole_clearance=.20,min_hole_to_hole=.25,
        min_resolved_spokes=2,min_silk_clearance=.1,min_text_height=.8,
        min_text_thickness=.12,min_through_hole_diameter=.2,min_track_width=.15,
        min_via_annular_width=.115,min_via_diameter=.45,
        solder_mask_to_copper_clearance=.05)
    netclass=dict(name='Default',clearance=.15,track_width=.15,via_diameter=.5,
        via_drill=.25,microvia_diameter=.3,microvia_drill=.1,diff_pair_gap=.15,
        diff_pair_width=.15,diff_pair_via_gap=.25)
    obj=dict(meta=dict(filename=model+'.kicad_pro',version=3),
        board=dict(design_settings=dict(rules=rules,track_widths=[0,.15,.2,.25,.3,.4,.5,.6],
                  via_dimensions=[{'diameter':0,'drill':0},{'diameter':.5,'drill':.25}])),
        net_settings=dict(classes=[netclass],meta=dict(version=3)),
        sheets=[[uid(model,'sch'),'Root']])
    write(dest/(model+'.kicad_pro'),json.dumps(obj,indent=2))

def components(model, dest=None):
    d=component_map(model)
    if dest is None:dest=project(model)
    g=defaultdict(list)
    with (dest/'placement.csv').open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow(['Ref','MPN','Land pattern','X from left (mm)','Y from top (mm)',
                      'Side viewed from F','CCW deg after Y-mirror on B','Pin 1 X','Pin 1 Y','Note'])
        for ref in sorted(d,key=natural):
            c=d[ref]
            n=next(p for p in c.absolute() if p.number=='1')
            out.writerow([ref,c.part,c.pkg,num(c.x),num(c.y),'B' if c.side else 'F',c.rot,num(n.x),num(n.y),c.note])
            g[c.part,c.value,c.pkg].append(ref)
    with (dest/'BOM.csv').open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow(['Manufacturer and order code','Value','Land pattern','Qty','Refs','Process'])
        for key,refs in g.items():
            proc='bare land' if refs[0].startswith('TP') else 'lead wires' if refs==['J4'] else 'reflow'
            out.writerow([*key,len(refs),' '.join(refs),proc])
    with (dest/'pins.csv').open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow(['Ref','Land','Pin','Net','Type','Center X','Center Y','Side'])
        for ref in sorted(d,key=natural):
            for p in d[ref].absolute():
                if p.number:out.writerow([ref,p.number,p.pin,p.net or 'NC',
                                         pin_type(d[ref],p),p.x,p.y,'B' if d[ref].side else 'F'])
