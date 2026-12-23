"""Check connectivity assumptions and physical fit before running KiCad."""
from collections import defaultdict
from itertools import combinations
from math import hypot
import re
from family import BOARDS, mounts, component_map

def edges(p):
    return p.x-p.w/2,p.y-p.h/2,p.x+p.w/2,p.y+p.h/2

def distance(r,s):
    a,b,c,d=r
    e,f,g,h=s
    return hypot(max(0,a-g,e-c),max(0,b-h,f-d))

def outline(p):
    # Union of rectangular package limits, lands, and mounting ears
    rects=[p.bounds()]+[edges(i) for i in p.absolute()]
    x,y,r,b=zip(*rects)
    return min(x),min(y),max(r),max(b)

def inspect(model):
    parts=component_map(model)
    w,h=BOARDS[model]
    m=w/2
    bad=[]
    pads={r:list(v.absolute()) for r,v in parts.items()}
    for a,b in combinations(parts.values(),2):
        if a.side==b.side and distance(outline(a),outline(b))<.195:
            bad.append(f'courtyard {a.ref}/{b.ref} {distance(outline(a),outline(b)):.3f}')
        for p in pads[a.ref]:
            for q in pads[b.ref]:
                if a.side!=b.side and not (p.drill or q.drill):continue
                if distance(edges(p),edges(q))<.145:
                    bad.append(f'{a.ref}.{p.number} {b.ref}.{q.number} lands separated by <0.15 mm')
    nets=defaultdict(set)
    for ref,part in parts.items():
        for x,y in mounts(model):
            if distance(outline(part),(x,y,x,y))<2.4:bad.append(f'fastener {ref} {x},{y}')
        for p in part.absolute():
            if p.net:nets[p.net].add(f'{ref}.{p.number}')
            l,t,r,b=edges(p)
            if min(l,w-r,t,h-b)<.295:bad.append(f'edge {ref}.{p.number} {min(l,w-r,t,h-b):.3f}')
            if distance(edges(p),(m-13,0,m+13,3.45))<.18:bad.append(f'RF {ref}.{p.number}')
    for key,n in nets.items():
        if len(n)<2:bad.append(f'floating {key} {n}')
    print(f'{model}: {len(parts)} footprints, {len(nets)} routed nets')
    return bad

if __name__=='__main__':
    failures=[]
    for model in BOARDS:
        for v in inspect(model):
            failures.append(f'{model} {v}')
    if failures:raise SystemExit('\n'.join(failures))
    print('PASS placement and net fanout')
