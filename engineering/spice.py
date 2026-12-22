"""Run on Linux/WSL or with a native ngspice executable. Only the Python standard library is used."""
from pathlib import Path
from itertools import product
from concurrent.futures import ThreadPoolExecutor
import csv,os,sys,re,subprocess
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'hardware/source'))
from parts import component_map
MODEL=ROOT/'hardware/spice'
TEMP=ROOT/'.work/ngspice'
COMMAND=os.environ.get('SPICE','ngspice')
rows=[]
def check(ok,msg):
    if not ok:raise ValueError(msg)

def params(data,extra):
    for k,v in extra.items():
        data,n=re.subn(r'(?<=\s)'+re.escape(k)+r'=\S+',k+'='+str(v),data,count=1,flags=re.I)
        check(n==1,k)
    return data

def measurement(spec):
    idx,model,config=spec
    folder=TEMP/f'{idx:03}_{model}'
    folder.mkdir(parents=True,exist_ok=True)
    data=params((MODEL/(model+'.cir')).read_text('utf8'),config)
    (folder/'run.cir').write_text(data,encoding='utf8')
    result=subprocess.run([COMMAND,'-b','run.cir'],cwd=folder,stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT,timeout=60,text=True,errors='replace')
    trace=result.stdout
    (folder/'run.log').write_text(trace,encoding='utf8')
    check(result.returncode==0 and not re.search(r'(?i)aborted|error:|failed!|timestep too small|warning:',trace),str(folder))
    v={k:float(t) for k,t in re.findall(r'(?m)^([a-z0-9_]+)\s+=\s+([-+0-9.eE]+)',trace)}
    for k in re.findall(r'(?mi)^\.meas tran (\w+) ',data):check(k in v,(folder,k))
    return model,config,v

def compare_model():
    parts=component_map('AK50')
    for model,values in {
       'guard':{21:'47k',25:'10k',26:'100k',27:'20k',28:'28k',29:'100k',30:'1M'},
       'cc':{31:'5k1',32:'5k1',33:'47k',34:'47k'},'switching':{39:'100k',40:'698k'}
    }.items():
        data=(MODEL/(model+'.cir')).read_text('utf8')
        for number,nom in values.items():
            name='R'+str(number)
            check(parts[name].value.split()[0]==nom,name+' BOM')
            wire=re.search(r'(?m)^'+name+r' (.+)$',data)[1].split()[-1]
            if wire=='{rd}':wire=re.search(r' rd=(\S+)',data)[1]
            check(wire==nom.replace('5k1','5.1k').replace('M','meg'),name+' SPICE')
    for name,v in [('C15','10n'),('R16','4k7'),('C23','1u'),('L1','1uH'),('C24','1n'),('C25','1n')]:
        check(parts[name].value.split()[0]==v,name+' BOM')

def main():
    global COMMAND
    if Path(COMMAND).exists():COMMAND=str(Path(COMMAND).resolve())
    compare_model()
    jobs=[]
    def add(m,**cfg):jobs.append((len(jobs),m,cfg))
    for r,g,c in product([3.24,3.30,3.36],[-.030,.03],['0.4u','1.1u']):add('guard',rail=r,voff=g,cmin=c)
    for rp,rd in product(['56k','22k','10k'],[5049,5100,5151]):add('cc',rp=rp,rd=rd)
    for rg,cb in product([330,1000,3300,4700,6800,10000],['100n','10n']):add('load',rg=rg,cb=cb)
    for vb,rr,l,cg in product([3.52,3.70,4.23],[.12,.45],['0.1m','0.8m','2m'],['0.5n','1.5n']):
        add('load',vb=vb,rpack=rr,rwire=.15,rfuse=.45,lm=l,cg=cg)
    for l,c,v in product(['0.7u','1u','1.2u'],['8u','14u','22u'],[3.05,3.65,4.40]):
        add('switching',l=l,c=c,vin=v,ton='430n' if v<3.2 else '340n' if v<4 else '155n')
    totals={}
    stats={}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for m,c,v in pool.map(measurement,jobs):
            tag=m
            if m=='guard':
                check(v['por_v']<.2 and v['normal']<.4 and v['recovery']<.4,(m,c,v))
                check(min(v[k] for k in ['open_start','hot_block','cold_block','open_block','short_block','unplugged'])>1.4,(m,c,v))
            if m=='cc':
                hi,lo=(.61,.25) if c['rp']=='56k' else (1.16,.7) if c['rp']=='22k' else (2.04,1.31)
                check(lo<v['sampled']<hi and v['idle']<.15 and v['released']<.01,(m,c,v))
            if m=='load':
                if 'rg' in c:
                    tag='motor_comparison'
                    if c['rg']==4700 and c['cb']=='10n':check(v['peak_fet']<.25,v)
                else:
                    check(v['peak_fet']<.50 and v['peak_pack']<.6 and v['min_mcu']>2.85,(m,c,v))
                check(v['motor_v']>2.3 and v['peak_vds']<5.5 and v['peak_coil']<=.15,(m,c,v))
            if m=='switching':
                check(4.35<v['low'] and v['high']<5.3 and v['ilmax']<2.7,(m,c,v))
            totals[tag]=totals.get(tag,0)+1
            for k,x in v.items():
                stats.setdefault(tag+' '+k,[]).append(x)
                rows.append([tag,' '.join(f'{k}={x}' for k,x in c.items()),k,f'{x:.8g}'])
    with (ROOT/'verification/spice.csv').open('w',encoding='utf8',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([['case','parameters','metric_SI','value_SI'],*rows])
    log=['ngspice -b | circuit-level sensitivity screens, not vendor transistor models']
    for tag,n in totals.items():log.append(f'PASS {tag} x {n}')
    for k,d in stats.items():log.append(f'{k:32} {min(d):.6g} .. {max(d):.6g}')
    (ROOT/'verification/spice.txt').write_text('\n'.join(log)+'\n',encoding='utf8')
    print(*log,sep='\n')

if __name__=='__main__':main()
