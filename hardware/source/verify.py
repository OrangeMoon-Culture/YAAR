"""Run KiCad, compare its exported nets to the design, audit every physical pad and through via.
Requires KiCad 10, Python 3.11+ and sexpdata. Reports are written only after all checks pass.
"""
import argparse, xml.etree.ElementTree as ET, subprocess, os, math
from collections import Counter
import sexpdata
from cad import *
from board import ORIGIN,LAYERS,netname,needs_fill,board,local_lib
from schematic import schematic
from check import inspect
import route_input, topology

WORK=ROOT/'.work/eda'
def require(condition,detail):
    if not condition:raise ValueError(detail)
def children(t,name):
    return (v for v in t if isinstance(v,list) and str(v[0])==name)
def ch(t,name,default=None):
    return next(children(t,name),default)
def attr(t,name,default=''):
    return str(ch(t,name,[None,default])[1])
def loc(t):
    return tuple(float(c)-o for c,o in zip(ch(t,'at')[1:3],ORIGIN))

def netlist(model,xml):
    design=component_map(model)
    expected={(c.ref,p.number):netname(c,p) for c in design.values() for p in c.pads if p.number}
    nodes=ET.parse(xml).findall('nets/net')
    found={(p.get('ref'),p.get('pin')):n.get('name') for n in nodes for p in n.findall('node')}
    require(sum(len(n.findall('node')) for n in nodes)==len(found),'duplicate exported nodes')
    require(expected==found,sorted(set(expected.items())^set(found.items())))
    return expected

def audit(model,path,expected):
    tree=sexpdata.loads(path.read_text('utf8'))
    design=component_map(model)
    labs={p.ref+'.'+pad.number:pad for p in design.values() for pad in p.absolute() if pad.number}
    pads={}
    for c in children(tree,'footprint'):
        ref=next(p[2] for p in children(c,'property') if p[1]=='Reference')
        if ref.startswith('H'):continue
        exp=design[ref]
        angle=float((ch(c,'at')+[0])[3])
        cx,cy=loc(c)
        require(attr(c,'layer')==('B.Cu' if exp.side else 'F.Cu'),ref+' side')
        require(math.hypot(exp.x-cx,exp.y-cy)<.0001 and (exp.rot-angle)%360==0,ref+' placement')
        ca,sa=math.cos(math.radians(angle)),math.sin(math.radians(angle))
        for p in children(c,'pad'):
            if not p[1]:continue
            name=ref+'.'+p[1]
            require(name not in pads,name+' duplicate')
            s=labs[name]
            x,y=ch(p,'at')[1:3]
            gx,gy=cx+x*ca+y*sa,cy+y*ca-x*sa
            pw,ph=ch(p,'size')[1:]
            if float((ch(p,'at')+[0])[3])%180:pw,ph=ph,pw
            require(math.dist((gx,gy,pw,ph),(s.x,s.y,s.w,s.h))<.001,name+' geometry')
            require(attr(p,'net')==expected[ref,p[1]],name+' net')
            pads[name]=(gx,gy,pw,ph)
    require(set(labs)==set(pads),set(labs)^set(pads))
    via=list(children(tree,'via'))
    vip=[]
    for v in via:
        x,y=loc(v)
        r=float(attr(v,'size'))*.5
        require(abs(r-.25)<.0001 and abs(float(attr(v,'drill'))-.25)<.0001,'unexpected via dimensions')
        inside=False
        for name,(cx,cy,pw,ph) in pads.items():
            gap=math.hypot(max(0,abs(x-cx)-pw*.5),max(0,abs(y-cy)-ph*.5))-r
            if gap>=.12-1e-5:continue
            require(name in ['U2.17','U4.47','U9.9'] and attr(v,'net')=='GND',(name,x,y,gap))
            require(attr(v,'filling')=='yes' and attr(v,'capping')=='yes',name+' via process')
            require(abs(x-cx)+r<=pw*.5 and abs(y-cy)+r<=ph*.5,'EP breakout')
            vip.append((name,round(x,4),round(y,4)))
            inside=True
        require(inside==needs_fill(model,x,y),'EP identification')
    require(Counter(n for n,*_ in vip)=={'U2.17':2,'U4.47':4,'U9.9':2},vip)
    seg=list(children(tree,'segment'))
    minimum=min(float(attr(t,'width')) for t in seg)
    require(minimum>=.15,'track width')
    lengths=Counter()
    for t in seg:
        length=math.dist(ch(t,'start')[1:],ch(t,'end')[1:])
        require(length>.01,'zero length track')
        lengths[attr(t,'net')]+=length
    require(lengths['SW']<6 and lengths['FB']<5,(lengths['SW'],lengths['FB']))
    require(len(set(attr(p,'layer') for z in children(tree,'zone') for p in children(z,'filled_polygon')))==len(LAYERS),
            'save the board after refilling all copper layers')
    with (project(model)/'via_fill.csv').open('w',newline='',encoding='utf8') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow(['EP','Board X right mm','Board Y down mm','Plot X right mm','Plot Y up mm','Drill mm','Required process'])
        for n,x,y in sorted(vip):out.writerow([n,x,y,x,-y,.25,'resin filled planarized plated over'])
    return [f'{len(pads)} placed electrical lands match schematic and absolute geometry',
            f'{len(seg)} segments, {sum(lengths.values()):.2f} mm, minimum track {minimum:.2f} mm',
            f'{len(via)} through vias, 8 designated filled and capped, remaining vias >=0.12 mm from all lands',
            f'SW total {lengths["SW"]:.3f} mm, FB total {lengths["FB"]:.3f} mm',
            f'All {len(LAYERS)} copper layers filled']

def validate(model,cli,gen=False):
    d=project(model)
    def call(*args):
        subprocess.run([cli,*map(str,args)],check=True,cwd=ROOT)
    errors=inspect(model)
    require(not errors,errors)
    if gen:
        aux(model);components(model);schematic(model);local_lib(model);board(model)
    fixed_nets,allpads=topology.check(model,(d/'routes.txt').read_text('utf8').splitlines())
    sch=d/(model+'.kicad_sch')
    pcb=d/(model+'.kicad_pcb')
    xml=WORK/(model+'.xml');erc_path=WORK/(model+'-erc.json');drc_path=WORK/(model+'-drc.json')
    call('sch','erc','--exit-code-violations','--format','json','-o',erc_path,sch)
    call('sch','export','netlist','--format','kicadxml','-o',xml,sch)
    expected=netlist(model,xml)
    call('pcb','drc','--exit-code-violations','--refill-zones','--schematic-parity','--all-track-errors',
         *(['--save-board'] if gen else []),'--format','json','-o',drc_path,pcb)
    erc=json.loads(erc_path.read_text('utf8'))
    drc=json.loads(drc_path.read_text('utf8'))
    require(not any(s['violations'] for s in erc['sheets']),'ERC failed')
    require(not any(drc[k] for k in ['unconnected_items','schematic_parity','violations']),'DRC failed')
    info=[model+'   /   KiCad '+drc['kicad_version'],
          'PASS   ERC (0 violations), DRC (0 violations, 0 unconnected, 0 schematic parity issues)',
          f'PASS   Grid topology on {fixed_nets} nets with {allpads} connected pads',
          f'PASS   {len(expected)} pin nets checked against KiCad XML, including NC pins',
          *['PASS   '+x for x in audit(model,pcb,expected)]]
    return expected,info

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--kicad',default=os.environ.get('KICAD_CLI','kicad-cli'))
    p.add_argument('--generate',action='store_true',help='Replace ECAD files using parts.py and routes.txt before checking')
    args=p.parse_args()
    WORK.mkdir(parents=True,exist_ok=True)
    reports=[];last=None
    for m in BOARDS:
        exp,lines=validate(m,args.kicad,args.generate)
        if last is not None:require(last==exp,'variant wiring mismatch')
        last=exp
        print(*lines,sep='\n')
        reports.extend(lines+[''])
    reports+=['PASS   Both variants have identical logical pin-to-net assignments.',
              'Scope: file-based checks, not a bench, RF or production qualification.']
    write(report('kicad.txt'),'\n'.join(reports))
