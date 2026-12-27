# Measured throughput

Highest valid responses/s among observed points with p99 ≤ 30 ms and zero errors. A dash means no qualifying measurement. Δ compares Pulse to the fastest qualifying alternative.

| App | Workload | Pulse | Uvicorn | Granian | Hypercorn | Δ |
|---|---|---:|---:|---:|---:|---:|
| star | json | 1,817 | 6,046 | 6,232 | 1,272 | -70.9% |
| star | upload | 1,126 | 3,864 | 2,959 | 1,203 | -70.9% |
| star | stream | 1,035 | 1,893 | 2,216 | 779 | -53.3% |
| star | delay | 1,114 | 2,148 | 2,381 | 261 | -53.2% |
| star | mixed | 564 | 3,643 | 3,289 | 641 | -84.5% |
| fast | json | 1,120 | 5,934 | 4,802 | 1,833 | -81.1% |
| fast | upload | 798 | 3,382 | 1,365 | 1,104 | -76.4% |
| fast | stream | 579 | 2,046 | 1,191 | 749 | -71.7% |
| fast | delay | 971 | 2,209 | 2,471 | 1,084 | -60.7% |
| fast | mixed | 552 | 1,855 | 2,716 | 549 | -79.7% |

200 points, 653,035 measured requests, 0 errors (0.0000%). 79 points exceeded 30 ms p99. See [every run](points.jsonl) for actual percentiles and resource samples.

## Selected points

| App | Workload | Server | Clients | Valid/s | p99 ms | CPU % | Peak MiB | Startup ms |
|---|---|---|---:|---:|---:|---:|---:|---:|
| star | json | pulse | 16 | 1816.7 | 16.465 | 100.2 | 41.6 | 653.0 |
| star | json | uvicorn | 16 | 6046.0 | 6.021 | 75.5 | 49.6 | 643.7 |
| star | json | granian | 32 | 6232.4 | 9.109 | 78.4 | 81.8 | 590.1 |
| star | json | hypercorn | 16 | 1272.0 | 18.231 | 99.9 | 87.4 | 1267.3 |
| star | upload | pulse | 4 | 1126.1 | 8.278 | 99.7 | 42.2 | 653.0 |
| star | upload | uvicorn | 16 | 3864.3 | 11.695 | 77.0 | 50.3 | 643.7 |
| star | upload | granian | 32 | 2959.0 | 19.225 | 94.4 | 92.1 | 590.1 |
| star | upload | hypercorn | 4 | 1203.5 | 6.763 | 99.9 | 88.4 | 1267.3 |
| star | stream | pulse | 4 | 1035.2 | 7.238 | 99.8 | 42.9 | 653.0 |
| star | stream | uvicorn | 4 | 1893.0 | 5.274 | 98.0 | 50.4 | 643.7 |
| star | stream | granian | 16 | 2215.7 | 19.950 | 98.8 | 90.5 | 590.1 |
| star | stream | hypercorn | 4 | 778.9 | 10.007 | 99.9 | 94.0 | 1267.3 |
| star | delay | pulse | 16 | 1114.4 | 19.555 | 74.9 | 43.4 | 653.0 |
| star | delay | uvicorn | 32 | 2148.1 | 23.837 | 77.1 | 51.5 | 643.7 |
| star | delay | granian | 32 | 2381.0 | 18.985 | 71.1 | 91.1 | 590.1 |
| star | delay | hypercorn | 4 | 260.9 | 19.201 | 34.4 | 94.9 | 1267.3 |
| star | mixed | pulse | 4 | 564.4 | 16.455 | 65.4 | 43.4 | 653.0 |
| star | mixed | uvicorn | 16 | 3643.2 | 13.171 | 85.2 | 51.5 | 643.7 |
| star | mixed | granian | 32 | 3289.2 | 25.720 | 99.4 | 91.3 | 590.1 |
| star | mixed | hypercorn | 4 | 640.7 | 16.889 | 60.1 | 94.9 | 1267.3 |
| fast | json | pulse | 16 | 1119.9 | 29.705 | 99.4 | 42.3 | 713.7 |
| fast | json | uvicorn | 16 | 5933.6 | 7.137 | 99.4 | 49.7 | 625.9 |
| fast | json | granian | 32 | 4801.9 | 16.728 | 97.9 | 80.1 | 837.3 |
| fast | json | hypercorn | 32 | 1833.2 | 27.278 | 99.7 | 87.9 | 1639.6 |
| fast | upload | pulse | 4 | 798.2 | 18.634 | 99.6 | 42.9 | 713.7 |
| fast | upload | uvicorn | 4 | 3381.8 | 3.836 | 95.5 | 50.3 | 625.9 |
| fast | upload | granian | 4 | 1364.8 | 13.205 | 88.5 | 89.7 | 837.3 |
| fast | upload | hypercorn | 16 | 1103.9 | 28.567 | 100.0 | 89.9 | 1639.6 |
| fast | stream | pulse | 4 | 579.1 | 12.339 | 100.0 | 45.3 | 713.7 |
| fast | stream | uvicorn | 16 | 2046.1 | 14.463 | 99.9 | 51.0 | 625.9 |
| fast | stream | granian | 4 | 1191.1 | 7.158 | 96.9 | 93.0 | 837.3 |
| fast | stream | hypercorn | 1 | 748.7 | 2.683 | 95.0 | 93.1 | 1639.6 |
| fast | delay | pulse | 16 | 971.4 | 29.911 | 90.3 | 43.4 | 713.7 |
| fast | delay | uvicorn | 32 | 2209.4 | 26.740 | 84.5 | 52.0 | 625.9 |
| fast | delay | granian | 32 | 2471.1 | 26.782 | 70.1 | 89.6 | 837.3 |
| fast | delay | hypercorn | 16 | 1084.1 | 23.378 | 83.9 | 94.1 | 1639.6 |
| fast | mixed | pulse | 4 | 551.9 | 17.017 | 65.8 | 43.7 | 713.7 |
| fast | mixed | uvicorn | 16 | 1854.6 | 24.392 | 86.3 | 52.2 | 625.9 |
| fast | mixed | granian | 16 | 2715.8 | 15.289 | 96.1 | 90.1 | 837.3 |
| fast | mixed | hypercorn | 4 | 549.3 | 18.811 | 66.1 | 94.1 | 1639.6 |
