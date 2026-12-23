* AK50E SDA / PCB LF SHA256 09aea98a07c514c14753c3bab69e10c50c520c66a372169c56396eabe984d1e8
* Names host=U1.12 als=U15.4 accel=U6.4 gauge=U10.8 rtc=U11.2 driver=U4.41
* R2 pull-up 1690 ohm
* 60 C conductor screen. 0.2 pF/mm plus 1 pF/via. Inductance is a sensitivity input.
Rr54 taphost linehost {damp*33}
Rr58 tapals lineals {damp*33}
Rr60 tapaccel lineaccel {damp*33}
Rr62 tapgauge linegauge {damp*33}
Rr59 taprtc linertc {damp*33}
Rr61 tapdriver linedriver {damp*33}
* SDA 122.7891 mm / 5 vias / 25 sections
Rt0 n0x7 mid0 0.03340774799
Lt0 mid0 n0x8 {lscale*3.9184776n}
Rt1 n0x8 mid1 0.03338467758
Lt1 mid1 n0x9 {lscale*3.9157716n}
Rt2 n0x9 mid2 0.03380438356
Lt2 mid2 n0x10 {lscale*3.965n}
Rt3 n0x10 mid3 0.03380438356
Lt3 mid3 n0x11 {lscale*3.965n}
Rt4 n0x11 mid4 0.02552273902
Lt4 mid4 lineaccel {lscale*3.795n}
Rt5 n0x7 mid5 0.03380438356
Lt5 mid5 n0x12 {lscale*3.965n}
Rt6 n0x12 mid6 0.03380438356
Lt6 mid6 n0x13 {lscale*3.965n}
Rt7 n0x13 mid7 0.03365360606
Lt7 mid7 n0x14 {lscale*3.9473149n}
Rt8 n0x14 mid8 0.02171447641
Lt8 mid8 linegauge {lscale*2.5469448n}
Rt9 n0x7 mid9 0.03380438356
Lt9 mid9 n0x15 {lscale*3.965n}
Rt10 n0x15 mid10 0.033289597
Lt10 mid10 n0x16 {lscale*3.9046194n}
Rt11 n0x16 mid11 0.01340976146
Lt11 mid11 linedriver {lscale*2.3742388n}
Rt12 n0x17 mid12 0.0336997469
Lt12 mid12 n0x18 {lscale*3.9527269n}
Rt13 n0x18 mid13 0.0336997469
Lt13 mid13 n0x19 {lscale*3.9527269n}
Rt14 n0x19 mid14 0.01331468088
Lt14 mid14 linertc {lscale*2.3630866n}
Rt15 n0x17 mid15 0.03145688731
Lt15 mid15 n0x20 {lscale*3.89n}
Rt16 n0x17 mid16 0.02116030619
Lt16 mid16 linehost {lscale*2.4819448n}
Rt17 n0x20 mid17 0.0672284448
Lt17 mid17 n0x21 {lscale*3.9426955n}
Rt18 n0x21 mid18 0.06686163682
Lt18 mid18 n0x22 {lscale*3.9211836n}
Rt19 n0x22 mid19 0.053292623
Lt19 mid19 n0x23 {lscale*3.125412n}
Rt20 n0x20 mid20 0.005513265216
Lt20 mid20 bias {lscale*1.2476955n}
Rt21 n0x23 mid21 0.03474982275
Lt21 mid21 n0x24 {lscale*4.6769239n}
Rt22 n0x24 mid22 0.001662510667
Lt22 mid22 lineals {lscale*0.195n}
Rt23 n0x23 mid23 0.03406064768
Lt23 mid23 n0x25 {lscale*4.1954015n}
Rt24 n0x25 mid24 0.008945490886
Lt24 mid24 lineaccel {lscale*1.0492388n}
Ct0x0 bias 0 {cscale*0.531568542p}
Ct0x1 lineaccel 0 {cscale*1.2079899p}
Ct0x2 lineals 0 {cscale*0.0865685425p}
Ct0x3 linedriver 0 {cscale*0.771421356p}
Ct0x4 linegauge 0 {cscale*0.451837662p}
Ct0x5 linehost 0 {cscale*0.438406204p}
Ct0x6 linertc 0 {cscale*0.769705627p}
Ct0x7 n0x10 0 {cscale*1.22p}
Ct0x8 n0x11 0 {cscale*1.54p}
Ct0x9 n0x12 0 {cscale*1.22p}
Ct0x10 n0x13 0 {cscale*1.21727922p}
Ct0x11 n0x14 0 {cscale*0.999116882p}
Ct0x12 n0x15 0 {cscale*1.21071068p}
Ct0x13 n0x16 0 {cscale*1.31213203p}
Ct0x14 n0x17 0 {cscale*1.67494949p}
Ct0x15 n0x18 0 {cscale*1.21622366p}
Ct0x16 n0x19 0 {cscale*1.31781746p}
Ct0x17 n0x20 0 {cscale*1.74313708p}
Ct0x18 n0x21 0 {cscale*1.20982756p}
Ct0x19 n0x22 0 {cscale*1.08409163p}
Ct0x20 n0x23 0 {cscale*2.19195959p}
Ct0x21 n0x24 0 {cscale*1.00914214p}
Ct0x22 n0x25 0 {cscale*0.893406204p}
Ct0x23 n0x7 0 {cscale*1.82284271p}
Ct0x24 n0x8 0 {cscale*1.20526912p}
Ct0x25 n0x9 0 {cscale*1.21242641p}
* DATA_M 1.9000 mm / 1 vias / 1 sections
Rt25 taphost mid25 0.008343462126
Lt25 mid25 host {lscale*1.78n}
Ct1x0 host 0 {cscale*12.72p}
Ct1x1 taphost 0 {cscale*0.66p}
* DATA_ALS 2.4414 mm / 0 vias / 1 sections
Rt26 tapals mid26 0.007758383111
Lt26 mid26 als {lscale*0.91n}
Ct2x0 als 0 {cscale*20.28p}
Ct2x1 tapals 0 {cscale*0.208284271p}
* DATA_ACC 1.6000 mm / 1 vias / 1 sections
Rt27 tapaccel mid27 0.008343462126
Lt27 mid27 accel {lscale*1.78n}
Ct3x0 accel 0 {cscale*12.64p}
Ct3x1 tapaccel 0 {cscale*0.68p}
* DATA_BAT 1.0000 mm / 0 vias / 1 sections
Rt28 tapgauge mid28 0.002770851111
Lt28 mid28 gauge {lscale*0.325n}
Ct4x0 gauge 0 {cscale*60.11p}
Ct4x1 tapgauge 0 {cscale*0.09p}
* DATA_RTC 4.0899 mm / 2 vias / 1 sections
Rt29 taprtc mid29 0.02203846532
Lt29 mid29 rtc {lscale*4.1876955n}
Ct5x0 rtc 0 {cscale*13.4131371p}
Ct5x1 taprtc 0 {cscale*1.40485281p}
* DATA_RGB 2.7828 mm / 0 vias / 1 sections
Rt30 tapdriver mid30 0.01265083453
Lt30 mid30 driver {lscale*1.4838478n}
Ct6x0 driver 0 {cscale*12.2682843p}
Ct6x1 tapdriver 0 {cscale*0.288284271p}
Cprobe als 0 {extra}
