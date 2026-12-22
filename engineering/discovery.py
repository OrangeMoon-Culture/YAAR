"""BLE event-level estimates. No RF measurements. Run from the project root."""
from pathlib import Path
import math
import csv
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'verification'
# adv_ms, scan_interval_ms, window_ms, TX duration/event as an equivalent energy charge.
# Scan intervals are exact multiples of 0.625 ms. ADV adds random 0..10 ms.
PROFILES = {
    'beacon': (640, 0, 0),
    'economy': (320, 400, 25),
    'radar': (180, 200, 50),
    'focus': (100, 100, 72.5),
    'team': (120, 140, 65),
    'sync': (160, 300, 50),
}
def trial(name, other, others, losses=0.20, n=4096, seed=2077, horizon=30):
    # One packet on the scanner's current channel out of the three advertising channels.
    # Unslotted ALOHA vulnerable window 2*376 us. Independent radios, no capture,
    # no co-channel Wi-Fi model. Hybrid crowd: half beacons, half 180-ms advertisers.
    gen=np.random.default_rng(seed)
    local,scan,window=PROFILES[name]
    adv=PROFILES[other][0]
    offered=others*(0.5/645+0.5/185)
    good=(1-losses)*math.exp(-2*0.376*offered)*(1-2.1/(local+5))
    phase=gen.uniform(0,scan,n)
    t=gen.uniform(0,adv+5,n)
    first=np.full(n,np.inf)
    count=np.zeros(n,dtype=int)
    early=np.zeros(n,dtype=int)
    while t.min()<horizon*1000:
        hit=(((phase+t)%scan)<(window-0.376)) & (t<=horizon*1000) & (gen.random(n)<good)
        early += hit & (t<=6000)
        count += hit
        first=np.where(hit,np.minimum(first,t/1000),first)
        t+=adv+gen.random(n)*10
    pct=lambda b:round(np.mean(b)*100,2)
    ordered=np.sort(first)
    def q(p):
        val=ordered[math.ceil(n*p)-1]
        return round(float(val),3) if math.isfinite(val) else f'>{horizon}'
    return [name,other,others,q(.50),q(.95),pct(first<=5),pct(first<=10),
            pct(count>0),pct(early>=3)]
def current(name):
    # DC/DC typical SoC total currents per Nordic; board overhead is an explicit hypothesis.
    # Model includes 1.9ms TX-equivalent + 0.45ms processing at 6.4mA per event.
    a,i,w=PROFILES[name]
    scan=(w+0.25)/i if w else 0
    base=0.048
    return round(base+6.26*scan + 6.4*2.35/(a+5),4)
def table(path,header,rows):
    with (OUT/path).open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(header);w.writerows(rows)
if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    rows=[trial(a,b,n) for a,b in [('economy','beacon'),('radar','beacon'),
            ('radar','radar'),('focus','focus'),('sync','sync'),('team','team')]
        for n in [0,49,245,799,1599]]
    table('discovery.csv','listener,advertiser,other_nodes,p50_s,p95_s,first_by_5s_pct,first_by_10s_pct,first_by_30s_pct,at_least_3_by_6s_pct'.split(','),rows)
    power=[[k,*params,current(k),round(400/current(k),1)] for k,params in PROFILES.items()]
    table('radio_power.csv','profile,adv_ms,scan_ms,window_ms,board_with_radio_mA,hours_500mAh_80pct_no_lights'.split(','),power)
    for row in rows:
        if row[2] in (0,245,799): print(*row)
    for row in power:print(*row)
    # Reproducible checks for the chosen schedule (not a delivery guarantee).
    assert trial('radar','radar',245)[6]>=95
    assert trial('focus','focus',245)[-1]>99
    assert current('beacon')<.15 and current('radar')<2
