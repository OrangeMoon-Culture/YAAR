"""2-D DC sheet approximation of inner copper planes taken from KiCad's actual fill.
This is a design screen. It excludes outer stubs, joints, plated barrels, LDO dropout and load dynamics.
"""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
from verify import *
from scipy import ndimage,sparse
from shapely import Polygon,Point,contains_xy,prepare,union_all
import numpy as np
import math, pyamg

def copper(model,tree,layer):
    zones=[z for z in children(tree,'zone') if attr(z,'layer')==layer and attr(z,'net')]
    assert len(zones)==1
    z=zones[0];net=attr(z,'net')
    geoms=[]
    for p in children(z,'filled_polygon'):
        pts=[(x-ORIGIN[0],y-ORIGIN[1]) for _,x,y in children(ch(p,'pts'),'xy')]
        geoms.append(Polygon(pts).buffer(0))
    vs=[loc(v) for v in children(tree,'via') if attr(v,'net')==net]
    g=union_all(geoms)
    # A through via may reach only an isolated piece of copper. Ask the polygon
    # itself and also the two meshes below, for every tap including sensors.
    main=max(getattr(g,'geoms',[g]),key=lambda patch:patch.area)
    missing=[p for p in vs if not main.contains(Point(p))]
    require(not missing,('isolated plane taps',model,layer,missing))
    print(model,layer,net,f'{g.area:.1f} mm2',len(vs),'taps',flush=True)
    return net,g,vs

def grid(g,model,pitch):
    prepare(g)
    w,h=BOARDS[model]
    xs=np.arange(0,w+.001,pitch)
    ys=np.arange(0,h+.001,pitch)
    return contains_xy(g,xs[None,:],ys[:,None])

def anchors(model,net,vs):
    d=component_map(model)
    def find(ref,pin):
        tap=next(p for p in d[ref].absolute() if p.number==str(pin))
        assert tap.net==net
        return min(vs,key=lambda t:math.dist(t,(tap.x,tap.y)))
    # Inject at the local via nearest the component. Currents deliberately exceed normal simultaneous use.
    if net=='SYS':
        if REV in ('D2','E1'):
            return find('U2',10),{'boost':(find('L1',1),.61),'logic':(find('U3',1),.23)}
        return find('U2',10),{'boost':(find('L1',1),.61),'motor':(find('U8',1),.15),'logic':(find('U3',1),.08)}
    if net=='+3V3':
        if REV in ('D2','E1'):
            return find('U3',5),{'radio':(find('U1',19),.03),'paper':(find('U7',1),.11),'aux':(find('Q3',2),.01),'haptic':(find('U14',1),.15)}
        return find('U3',5),{'radio':(find('U1',19),.03),'paper':(find('U7',1),.06),'aux':(find('Q3',2),.01)}
    if net=='GND':
        return find('U2',17),{'boost':(find('U9',9),.61),'motor':((find('U8',8) if REV in ('D2','E1') else find('Q1',2)),.15),'logic':(find('U1',21),.08)}
    raise ValueError(net)

def solve(grid,source,loads,pitch,taps):
    def index(q):return round(q[1]/pitch),round(q[0]/pitch)
    labels,n=ndimage.label(grid)
    group=labels[index(source)]
    require(group!=0,('source outside plane',source))
    active=labels==group
    missing=[p for p in taps if not active[index(p)]]
    require(not missing,('disconnected tap in mesh',pitch,missing))
    for name,(tap,i) in loads.items():
        require(active[index(tap)],('load in another copper island',name,tap,source))
    num=np.full(active.shape,-1,dtype=np.int32)
    size=int(np.count_nonzero(active))
    num[active]=np.arange(size,dtype=np.int32)
    ed=[]
    for axis in (0,1):
        a,b=(num[:-1,:],num[1:,:]) if axis==0 else (num[:,:-1],num[:,1:])
        valid=(a>=0)&(b>=0)
        ed.append(np.stack((a[valid],b[valid])))
    x,y=np.concatenate(ed,axis=1)
    # 18 um inner foil at 60 C. One resistor per square between pixel centres.
    rs=1.724e-8*(1+.00393*40)/18e-6
    m=sparse.csr_matrix((np.ones(x.size),(x,y)),shape=(size,size))
    m=m+m.T
    rhs=np.zeros(size,dtype=float)
    fixed=np.zeros_like(rhs)
    def contact(tap):
        iy,ix=index(tap);r=int(math.ceil(.18/pitch))
        idx=num[iy-r:iy+r+1,ix-r:ix+r+1]
        Y,X=np.ogrid[-r:r+1,-r:r+1]
        s=((Y*pitch)**2+(X*pitch)**2<=.18**2)&(idx>=0)
        return idx[s]
    fixed[contact(source)]=10.
    for tap,i in loads.values():
        pts=contact(tap)
        rhs[pts]+=i*rs/len(pts)
    a=sparse.diags(np.asarray(m.sum(axis=1)).ravel()+fixed)-m
    solver=pyamg.ruge_stuben_solver(a.tocsr())
    v=solver.solve(rhs,tol=1e-8,maxiter=100,accel='cg')
    residual=np.linalg.norm(a@v-rhs)/np.linalg.norm(rhs)
    require(residual<1e-6,('nonconvergence',residual))
    return {k:float(1000*np.mean(v[contact(tap)])) for k,(tap,_) in loads.items()},size,residual

def main():
    csvrows=[['variant','layer','net','pitch_mm','unknowns','source_via_xy','load','load_via_xy',
              'load_mA','drop_mV','relative_residual','plane_taps_checked']]
    for model in BOARDS:
        tree=sexpdata.loads((project(model)/(model+'.kicad_pcb')).read_text('utf8'))
        for layer in ('In1.Cu','In2.Cu','In3.Cu','In4.Cu')+(('In6.Cu',) if REV in ('D2','E1') else ()):
            net,g,vs=copper(model,tree,layer)
            src,loads=anchors(model,net,vs)
            last=None
            for pitch in (.10,.05):
                drops,s,r=solve(grid(g,model,pitch),src,loads,pitch,vs)
                print(pitch,s,{k:round(v,3) for k,v in drops.items()},flush=True)
                for name,v in drops.items():
                    tap,i=loads[name]
                    csvrows.append([model,layer,net,pitch,s,xy(*src),name,xy(*tap),round(i*1000),round(v,4),f'{r:.3g}',len(vs)])
                    require(0<v<20,(net,src,name,v))
                    if last:require(abs(v-last[name])<max(.5,.25*v),(layer,'mesh check',v,last[name]))
                last=drops
    with report('copper.csv').open('w',encoding='utf8',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows(csvrows)

if __name__=='__main__':main()
