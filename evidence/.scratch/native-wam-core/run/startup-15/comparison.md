40 paired blocks on CPU 0, excluding one warmup block.
| Measurement | Baseline (ms) | Candidate (ms) | Median paired change [95% interval] |
|---|---:|---:|---:|
| empty | 4.006 | 3.966 | +0.3% [-2.7%, +3.0%] |
| arithmetic | 200.311 | 195.253 | -1.9% [-3.9%, -0.8%] |
| core_us | 118.441 | 110.299 | -6.0% [-8.1%, -4.3%] |
| lists_us | 0.062 | 0.062 | +5.1% [-3.2%, +8.6%] |
| prelude_us | 76.969 | 76.147 | -0.2% [-1.7%, +2.4%] |
| app_us | 188.579 | 185.106 | -2.1% [-4.0%, +0.0%] |
