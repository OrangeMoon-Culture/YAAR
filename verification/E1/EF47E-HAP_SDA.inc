* EF47E HAP_SDA / PCB LF SHA256 40092c804a55b81663b6406e9527c3ef2c35caec97b6c1fa6dbea4dfc0e30e80
* Names host=U1.17 als=U8.3
* R53 pull-up 2200 ohm
* 60 C conductor screen. 0.2 pF/mm plus 1 pF/via. Inductance is a sensitivity input.
Rr56 taphost linehost {damp*68}
Rr63 tapals lineals {damp*68}
* HAP_SDA 82.8541 mm / 1 vias / 14 sections
Rt0 bias mid0 0.033289597
Lt0 mid0 n0x3 {lscale*3.9046194n}
Rt1 n0x3 mid1 0.03380438356
Lt1 mid1 n0x4 {lscale*3.965n}
Rt2 n0x4 mid2 0.03380438356
Lt2 mid2 n0x5 {lscale*3.965n}
Rt3 n0x5 mid3 0.03380438356
Lt3 mid3 n0x6 {lscale*3.965n}
Rt4 n0x6 mid4 0.03380438356
Lt4 mid4 n0x7 {lscale*3.965n}
Rt5 n0x7 mid5 0.03380438356
Lt5 mid5 n0x8 {lscale*3.965n}
Rt6 n0x8 mid6 0.03403392838
Lt6 mid6 n0x9 {lscale*3.9919239n}
Rt7 n0x9 mid7 0.0336997469
Lt7 mid7 n0x10 {lscale*3.9527269n}
Rt8 n0x10 mid8 0.0340243723
Lt8 mid8 n0x11 {lscale*3.990803n}
Rt9 n0x11 mid9 0.03365360606
Lt9 mid9 n0x12 {lscale*3.9473149n}
Rt10 n0x12 mid10 0.0336997469
Lt10 mid10 n0x13 {lscale*3.9527269n}
Rt11 n0x13 mid11 0.0336997469
Lt11 mid11 n0x14 {lscale*3.9527269n}
Rt12 n0x14 mid12 0.01855654582
Lt12 mid12 linehost {lscale*2.1765433n}
Rt13 bias mid13 0.02955946523
Lt13 mid13 lineals {lscale*4.2684776n}
Ct0x0 bias 0 {cscale*1.77325902p}
Ct0x1 lineals 0 {cscale*1.05112698p}
Ct0x2 linehost 0 {cscale*0.391421356p}
Ct0x3 n0x10 0 {cscale*1.22208153p}
Ct0x4 n0x11 0 {cscale*1.22124892p}
Ct0x5 n0x12 0 {cscale*1.21539105p}
Ct0x6 n0x13 0 {cscale*1.21622366p}
Ct0x7 n0x14 0 {cscale*0.942964646p}
Ct0x8 n0x3 0 {cscale*1.21071068p}
Ct0x9 n0x4 0 {cscale*1.22p}
Ct0x10 n0x5 0 {cscale*1.22p}
Ct0x11 n0x6 0 {cscale*1.22p}
Ct0x12 n0x7 0 {cscale*1.22p}
Ct0x13 n0x8 0 {cscale*1.22414214p}
Ct0x14 n0x9 0 {cscale*1.22225397p}
* HDATA_M 2.3899 mm / 1 vias / 1 sections
Rt14 taphost mid14 0.008382845791
Lt14 mid14 host {lscale*1.7846194n}
Ct1x0 host 0 {cscale*12.8172792p}
Ct1x1 taphost 0 {cscale*0.660710678p}
* HDATA_D 2.2000 mm / 1 vias / 1 sections
Rt15 tapals mid15 0.008897632348
Lt15 mid15 als {lscale*1.845n}
Ct2x0 als 0 {cscale*12.77p}
Ct2x1 tapals 0 {cscale*0.67p}
Cprobe als 0 {extra}
