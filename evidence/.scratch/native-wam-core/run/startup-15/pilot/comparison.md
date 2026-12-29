16 paired blocks on CPU 0, excluding one warmup block.
| Measurement | Baseline (ms) | Candidate (ms) | Median paired change [95% interval] |
|---|---:|---:|---:|
| empty | 3.965 | 3.983 | -3.9% [-8.3%, +1.7%] |
| arithmetic | 204.190 | 191.579 | -6.1% [-9.2%, -0.7%] |
| core_us | 121.975 | 110.442 | -9.4% [-10.6%, -6.4%] |
| lists_us | 0.069 | 0.062 | -6.3% [-11.3%, +0.0%] |
| prelude_us | 76.349 | 77.084 | +0.3% [-4.3%, +3.5%] |
| app_us | 186.231 | 187.160 | -1.5% [-7.1%, +3.8%] |
