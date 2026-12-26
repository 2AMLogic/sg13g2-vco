## Local pre-flight probe (this host's engine; not fleet evidence; nothing above uses it)

One unit per connection at source 1.65 V (oscillator Vctrl 1.65 V for the substrate-connected deck), run
with `klt sim --backend local` before the submit. Known answer: 28 of 28 reference points within 0.1 % of |Y|.

| Cell | C_sub (fF) | Q_sub | C_tied (fF) | Q_tied | J (fF) | Card J, series R, 5 GHz (fF) |
|---|---:|---:|---:|---:|---:|---:|
| small | 14.0945 | 20.45 | 5.7347 | 82.42 | 8.3598 | 8.3598 |
| p1 | 20.7069 | 22.60 | 11.4602 | 35.66 | 9.2468 | 9.2468 |
| p2 | 27.2821 | 17.96 | 17.1556 | 19.08 | 10.1265 | 10.1265 |
| p3 | 33.7748 | 12.97 | 22.7708 | 11.73 | 11.0040 | 11.0040 |
| p4 | 19.1240 | 15.41 | 7.9071 | 64.08 | 11.2170 | 11.2169 |
| p5 | 18.7895 | 21.20 | 10.1119 | 46.27 | 8.6776 | 8.6776 |
