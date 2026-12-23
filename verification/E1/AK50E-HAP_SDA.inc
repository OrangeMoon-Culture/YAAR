* AK50E HAP_SDA / PCB LF SHA256 09aea98a07c514c14753c3bab69e10c50c520c66a372169c56396eabe984d1e8
* Names host=U1.17 als=U8.3
* R53 pull-up 2200 ohm
* 60 C conductor screen. 0.2 pF/mm plus 1 pF/via. Inductance is a sensitivity input.
Rr56 taphost linehost {damp*68}
Rr63 tapals lineals {damp*68}
* HAP_SDA 63.4754 mm / 1 vias / 11 sections
Rt0 bias mid0 0.033289597
Lt0 mid0 n0x3 {lscale*3.9046194n}
Rt1 n0x3 mid1 0.03380438356
Lt1 mid1 n0x4 {lscale*3.965n}
Rt2 n0x4 mid2 0.03380438356
Lt2 mid2 n0x5 {lscale*3.965n}
Rt3 n0x5 mid3 0.03401761513
Lt3 mid3 n0x6 {lscale*3.9900105n}
Rt4 n0x6 mid4 0.0340243723
Lt4 mid4 n0x7 {lscale*3.990803n}
Rt5 n0x7 mid5 0.03362097957
Lt5 mid5 n0x8 {lscale*3.9434881n}
Rt6 n0x8 mid6 0.0332569705
Lt6 mid6 n0x9 {lscale*3.9007926n}
Rt7 n0x9 mid7 0.0336997469
Lt7 mid7 n0x10 {lscale*3.9527269n}
Rt8 n0x10 mid8 0.03366036323
Lt8 mid8 n0x11 {lscale*3.9481075n}
Rt9 n0x11 mid9 0.01310992418
Lt9 mid9 linehost {lscale*1.5376955n}
Rt10 bias mid10 0.02955946523
Lt10 mid10 lineals {lscale*4.2684776n}
Ct0x0 bias 0 {cscale*1.77325902p}
Ct0x1 lineals 0 {cscale*1.05112698p}
Ct0x2 linehost 0 {cscale*0.293137085p}
Ct0x3 n0x10 0 {cscale*1.21551299p}
Ct0x4 n0x11 0 {cscale*0.843969696p}
Ct0x5 n0x3 0 {cscale*1.21071068p}
Ct0x6 n0x4 0 {cscale*1.22p}
Ct0x7 n0x5 0 {cscale*1.22384776p}
Ct0x8 n0x6 0 {cscale*1.22781746p}
Ct0x9 n0x7 0 {cscale*1.22066017p}
Ct0x10 n0x8 0 {cscale*1.20681241p}
Ct0x11 n0x9 0 {cscale*1.20823376p}
* HDATA_M 2.3899 mm / 1 vias / 1 sections
Rt11 taphost mid11 0.008382845791
Lt11 mid11 host {lscale*1.7846194n}
Ct1x0 host 0 {cscale*12.8172792p}
Ct1x1 taphost 0 {cscale*0.660710678p}
* HDATA_D 2.2000 mm / 1 vias / 1 sections
Rt12 tapals mid12 0.008897632348
Lt12 mid12 als {lscale*1.845n}
Ct2x0 als 0 {cscale*12.77p}
Ct2x1 tapals 0 {cscale*0.67p}
Cprobe als 0 {extra}
