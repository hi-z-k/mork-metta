24 paired blocks on CPU 0, excluding one warmup block.
| Measurement | Baseline (ms) | Candidate (ms) | Median paired change [95% interval] |
|---|---:|---:|---:|
| empty | 3.934 | 3.953 | -0.1% [-1.5%, +1.9%] |
| arithmetic | 183.687 | 171.104 | -6.3% [-7.1%, -5.4%] |
| core_us | 104.712 | 90.243 | -13.4% [-14.2%, -12.1%] |
| lists_us | 0.056 | 0.058 | +1.9% [-5.5%, +15.0%] |
| prelude_us | 72.317 | 73.769 | +2.0% [+1.4%, +2.9%] |
| app_us | 170.824 | 157.197 | -8.1% [-8.7%, -7.7%] |
