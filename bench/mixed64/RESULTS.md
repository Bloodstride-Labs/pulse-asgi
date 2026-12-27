# FastAPI mixed traffic at 64 clients

Each rate is **valid requests/s @ observed p99 in milliseconds**. Each median is calculated separately across six rounds. The paired columns count outcomes measured in the same round. Recovery means at least alpha 2 throughput at no higher p99. A win requires higher throughput at no higher p99 with zero errors. Both refers to Uvicorn and Granian. [Methods and limits](README.md) · [All points](points.csv)

| Study | Points | Requests | Errors | Error rate |
|---|---:|---:|---:|---:|
| [hosted](hosted/points.jsonl) | 108 | 2,212,602 | 0 | 0.00000% |
| [local](local/points.jsonl) | 108 | 645,559 | 0 | 0.00000% |
| [components](components/points.jsonl) | 72 | 324,654 | 0 | 0.00000% |
| [confirm](confirm/points.jsonl) | 18 | 454,206 | 0 | 0.00000% |

![FastAPI mixed throughput and latency with every round](rounds.svg)

## GitHub runner

### Primary result at 64 clients

| Comparison | Median rule met | Paired rounds meeting rule |
|---|---:|---:|
| Recover alpha 2 | Yes | 3/6 |
| Beat alpha 3 | No | 2/6 |
| Beat Uvicorn and Granian together | Yes | 6/6 |

| Server | Req/s | Range | p99 ms | Range ms | CPU % | Client CPU % | RSS MiB | Start ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Candidate | 10,100.0 | 9,967–10,344 | 18.835 | 17.666–20.547 | 90.8 | 83.1 | 48.1 | 211.5 |
| Alpha 2 | 9,150.8 | 8,794–9,289 | 18.852 | 18.353–22.190 | 89.4 | 77.9 | 48.6 | 206.8 |
| Alpha 3 | 10,135.2 | 10,055–10,286 | 19.346 | 17.623–20.374 | 89.8 | 82.2 | 47.9 | 211.3 |
| Uvicorn | 8,183.3 | 8,094–8,375 | 26.002 | 25.792–26.737 | 96.0 | 73.2 | 54.0 | 241.7 |
| Granian | 7,765.4 | 7,605–7,842 | 24.502 | 24.059–24.970 | 99.3 | 65.2 | 107.5 | 241.9 |
| Hypercorn | 3,438.5 | 3,423–3,477 | 39.992 | 39.162–40.970 | 99.7 | 42.3 | 96.5 | 367.1 |

Changes below compare the candidate with each server. Positive p99 changes are regressions. Wins and losses compare paired rounds. Some rounds trade latency for throughput.

| Against | Rate Δ | p99 Δ ms | Wins | Losses |
|---|---:|---:|---:|---:|
| Alpha 2 | +10.37% | -0.017 | 3/6 | 0/6 |
| Alpha 3 | -0.35% | -0.511 | 2/6 | 2/6 |
| Uvicorn | +23.42% | -7.166 | 6/6 | 0/6 |
| Granian | +30.06% | -5.666 | 6/6 | 0/6 |
| Hypercorn | +193.73% | -21.157 | 6/6 | 0/6 |

### Mixed traffic by client count

| Clients | Candidate | Alpha 2 | Alpha 3 | Uvicorn | Granian | Hypercorn | Wins vs both |
|---|---:|---:|---:|---:|---:|---:|---:|
| 64 | 10,100 @ 18.835 | 9,151 @ 18.852 | 10,135 @ 19.346 | 8,183 @ 26.002 | 7,765 @ 24.502 | 3,439 @ 39.992 | 6/6 |
| 16 | 4,383 @ 11.494 | 4,198 @ 11.788 | 4,359 @ 11.910 | 3,955 @ 11.924 | 5,225 @ 11.159 | 2,576 @ 14.713 | 0/6 |
| 32 | 7,208 @ 12.494 | 6,384 @ 13.796 | 7,036 @ 12.636 | 6,092 @ 15.185 | 7,359 @ 15.139 | 3,194 @ 20.042 | 2/6 |

### Route p99 within the 64-client mix

Median per-route p99 in ms. These percentiles cannot be added to obtain the overall p99.

| Server | JSON | 64 KiB upload | Streaming | 10 ms delay |
|---|---:|---:|---:|---:|
| Candidate | 5.732 | 6.146 | 22.794 | 19.553 |
| Alpha 2 | 5.464 | 5.948 | 23.774 | 23.172 |
| Alpha 3 | 5.845 | 6.119 | 22.814 | 19.605 |
| Uvicorn | 6.032 | 6.265 | 30.007 | 26.545 |
| Granian | 14.350 | 23.184 | 23.895 | 26.704 |
| Hypercorn | 15.511 | 17.383 | 48.359 | 38.681 |

<details><summary>All six rounds at each load</summary>

| Clients | Round | Candidate | Alpha 2 | Alpha 3 | Uvicorn | Granian | Hypercorn | Recover a2 | Beat a3 | Beat both |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 64 | 1 | 10,344 @ 19.008 | 8,794 @ 22.190 | 10,147 @ 17.623 | 8,187 @ 25.792 | 7,824 @ 24.471 | 3,451 @ 40.067 | Yes | No | Yes |
| 64 | 2 | 10,224 @ 17.666 | 8,997 @ 20.268 | 10,055 @ 19.491 | 8,351 @ 25.989 | 7,652 @ 24.059 | 3,426 @ 40.945 | Yes | Yes | Yes |
| 64 | 3 | 10,131 @ 18.662 | 9,161 @ 19.220 | 10,098 @ 19.200 | 8,179 @ 26.581 | 7,842 @ 24.532 | 3,423 @ 39.346 | Yes | Yes | Yes |
| 64 | 4 | 9,979 @ 18.626 | 9,289 @ 18.465 | 10,123 @ 20.239 | 8,115 @ 26.737 | 7,605 @ 24.970 | 3,424 @ 39.917 | No | No | Yes |
| 64 | 5 | 9,967 @ 20.233 | 9,227 @ 18.483 | 10,193 @ 19.182 | 8,375 @ 25.870 | 7,725 @ 24.677 | 3,456 @ 40.970 | No | No | Yes |
| 64 | 6 | 10,069 @ 20.547 | 9,141 @ 18.353 | 10,286 @ 20.374 | 8,094 @ 26.014 | 7,806 @ 24.316 | 3,477 @ 39.162 | No | No | Yes |
| 16 | 1 | 4,368 @ 11.196 | 4,122 @ 12.380 | 4,361 @ 11.709 | 3,922 @ 13.219 | 5,132 @ 11.286 | 2,562 @ 14.935 | Yes | Yes | No |
| 16 | 2 | 4,340 @ 12.640 | 4,195 @ 11.795 | 4,370 @ 11.587 | 4,093 @ 11.905 | 5,189 @ 11.228 | 2,596 @ 14.613 | No | No | No |
| 16 | 3 | 4,371 @ 11.693 | 4,188 @ 11.782 | 4,322 @ 12.581 | 3,948 @ 11.888 | 5,214 @ 11.130 | 2,449 @ 15.534 | Yes | Yes | No |
| 16 | 4 | 4,395 @ 11.478 | 4,208 @ 11.717 | 4,389 @ 12.111 | 4,003 @ 12.053 | 5,235 @ 11.188 | 2,591 @ 14.814 | Yes | Yes | No |
| 16 | 5 | 4,424 @ 11.509 | 4,200 @ 11.821 | 4,357 @ 12.361 | 3,930 @ 11.911 | 5,274 @ 11.053 | 2,561 @ 14.572 | Yes | Yes | No |
| 16 | 6 | 4,427 @ 11.342 | 4,245 @ 11.698 | 4,320 @ 11.678 | 3,963 @ 11.936 | 5,344 @ 10.977 | 2,649 @ 14.488 | Yes | Yes | No |
| 32 | 1 | 7,438 @ 12.156 | 6,217 @ 13.407 | 7,293 @ 11.987 | 6,078 @ 16.897 | 7,420 @ 14.994 | 3,236 @ 19.700 | Yes | No | Yes |
| 32 | 2 | 7,410 @ 12.633 | 6,140 @ 16.130 | 6,807 @ 13.005 | 6,107 @ 14.016 | 7,287 @ 14.696 | 3,168 @ 20.591 | Yes | Yes | Yes |
| 32 | 3 | 6,999 @ 12.176 | 6,413 @ 13.534 | 7,009 @ 13.943 | 6,158 @ 13.936 | 7,388 @ 15.489 | 3,168 @ 19.875 | Yes | No | No |
| 32 | 4 | 7,083 @ 12.594 | 6,549 @ 14.090 | 7,213 @ 12.583 | 5,993 @ 15.665 | 7,256 @ 15.428 | 3,191 @ 19.780 | Yes | No | No |
| 32 | 5 | 7,232 @ 12.611 | 6,590 @ 14.059 | 6,992 @ 12.327 | 6,219 @ 15.282 | 7,439 @ 14.715 | 3,197 @ 20.209 | Yes | No | No |
| 32 | 6 | 7,185 @ 12.393 | 6,356 @ 13.113 | 7,064 @ 12.690 | 6,012 @ 15.088 | 7,330 @ 15.284 | 3,198 @ 20.346 | Yes | Yes | No |

</details>

## Local WSL2 host

### Primary result at 64 clients

| Comparison | Median rule met | Paired rounds meeting rule |
|---|---:|---:|
| Recover alpha 2 | No | 2/6 |
| Beat alpha 3 | No | 2/6 |
| Beat Uvicorn and Granian together | Yes | 3/6 |

| Server | Req/s | Range | p99 ms | Range ms | CPU % | Client CPU % | RSS MiB | Start ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Candidate | 2,401.0 | 2,116–3,045 | 82.569 | 66.230–110.791 | 98.9 | 93.2 | 47.6 | 680.4 |
| Alpha 2 | 2,577.0 | 1,692–3,343 | 83.883 | 58.001–105.795 | 98.4 | 91.1 | 47.5 | 700.2 |
| Alpha 3 | 2,496.9 | 1,487–3,398 | 87.816 | 60.958–172.711 | 98.7 | 91.8 | 46.7 | 744.8 |
| Uvicorn | 2,280.4 | 1,684–2,762 | 90.565 | 80.484–118.133 | 99.4 | 83.5 | 53.2 | 927.9 |
| Granian | 1,861.1 | 1,209–2,177 | 90.847 | 72.718–136.940 | 99.3 | 74.7 | 93.4 | 840.1 |
| Hypercorn | 864.9 | 825–1,058 | 172.513 | 128.264–240.476 | 99.6 | 51.4 | 94.3 | 1332.7 |

Changes below compare the candidate with each server. Positive p99 changes are regressions. Wins and losses compare paired rounds. Some rounds trade latency for throughput.

| Against | Rate Δ | p99 Δ ms | Wins | Losses |
|---|---:|---:|---:|---:|
| Alpha 2 | -6.83% | -1.314 | 2/6 | 3/6 |
| Alpha 3 | -3.84% | -5.247 | 2/6 | 3/6 |
| Uvicorn | +5.29% | -7.996 | 3/6 | 2/6 |
| Granian | +29.01% | -8.278 | 4/6 | 0/6 |
| Hypercorn | +177.60% | -89.944 | 6/6 | 0/6 |

### Mixed traffic by client count

| Clients | Candidate | Alpha 2 | Alpha 3 | Uvicorn | Granian | Hypercorn | Wins vs both |
|---|---:|---:|---:|---:|---:|---:|---:|
| 64 | 2,401 @ 82.569 | 2,577 @ 83.883 | 2,497 @ 87.816 | 2,280 @ 90.565 | 1,861 @ 90.847 | 865 @ 172.513 | 3/6 |
| 16 | 2,223 @ 20.345 | 2,017 @ 24.166 | 1,847 @ 23.762 | 1,802 @ 23.418 | 1,553 @ 27.880 | 723 @ 56.062 | 3/6 |
| 32 | 2,632 @ 37.328 | 2,575 @ 41.763 | 2,631 @ 47.224 | 2,147 @ 56.911 | 1,766 @ 49.941 | 834 @ 91.826 | 4/6 |

### Route p99 within the 64-client mix

Median per-route p99 in ms. These percentiles cannot be added to obtain the overall p99.

| Server | JSON | 64 KiB upload | Streaming | 10 ms delay |
|---|---:|---:|---:|---:|
| Candidate | 38.436 | 37.990 | 98.641 | 62.245 |
| Alpha 2 | 32.833 | 45.972 | 102.463 | 61.660 |
| Alpha 3 | 42.078 | 43.120 | 114.516 | 56.797 |
| Uvicorn | 40.816 | 38.874 | 113.376 | 65.162 |
| Granian | 51.412 | 90.495 | 107.279 | 66.160 |
| Hypercorn | 82.955 | 92.035 | 187.405 | 109.178 |

<details><summary>All six rounds at each load</summary>

| Clients | Round | Candidate | Alpha 2 | Alpha 3 | Uvicorn | Granian | Hypercorn | Recover a2 | Beat a3 | Beat both |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 64 | 1 | 2,416 @ 83.896 | 1,692 @ 105.795 | 2,422 @ 90.027 | 1,751 @ 113.287 | 1,209 @ 136.940 | 872 @ 174.642 | Yes | No | Yes |
| 64 | 2 | 2,116 @ 91.719 | 2,343 @ 100.350 | 1,487 @ 172.711 | 1,684 @ 118.133 | 1,638 @ 96.632 | 825 @ 240.476 | No | Yes | Yes |
| 64 | 3 | 2,386 @ 75.594 | 3,343 @ 58.001 | 3,398 @ 60.958 | 2,642 @ 80.484 | 2,177 @ 72.718 | 846 @ 170.384 | No | No | No |
| 64 | 4 | 2,422 @ 81.242 | 2,814 @ 69.896 | 2,859 @ 65.121 | 2,762 @ 80.785 | 1,956 @ 91.002 | 1,058 @ 129.059 | No | No | No |
| 64 | 5 | 2,188 @ 110.791 | 2,810 @ 70.424 | 2,572 @ 85.605 | 2,361 @ 85.851 | 1,766 @ 90.692 | 1,051 @ 128.264 | No | No | No |
| 64 | 6 | 3,045 @ 66.230 | 2,142 @ 97.343 | 1,928 @ 108.593 | 2,200 @ 95.278 | 2,048 @ 83.761 | 858 @ 182.730 | Yes | Yes | Yes |
| 16 | 1 | 1,781 @ 21.694 | 1,712 @ 24.885 | 1,754 @ 21.629 | 1,554 @ 27.297 | 1,270 @ 36.751 | 741 @ 54.575 | Yes | No | Yes |
| 16 | 2 | 1,998 @ 18.958 | 1,664 @ 33.257 | 1,728 @ 28.993 | 1,535 @ 29.199 | 1,555 @ 23.022 | 542 @ 81.913 | Yes | Yes | Yes |
| 16 | 3 | 2,215 @ 19.840 | 2,378 @ 17.425 | 2,497 @ 16.023 | 2,157 @ 17.043 | 1,834 @ 31.437 | 838 @ 48.985 | No | No | No |
| 16 | 4 | 2,493 @ 21.215 | 1,956 @ 27.842 | 1,546 @ 48.929 | 2,293 @ 19.488 | 1,493 @ 37.264 | 706 @ 57.548 | Yes | Yes | No |
| 16 | 5 | 2,263 @ 17.807 | 2,079 @ 23.446 | 1,940 @ 25.859 | 1,981 @ 19.538 | 1,551 @ 24.322 | 969 @ 45.141 | Yes | Yes | Yes |
| 16 | 6 | 2,231 @ 20.849 | 2,154 @ 20.202 | 2,058 @ 21.664 | 1,623 @ 32.393 | 1,769 @ 20.127 | 672 @ 73.034 | No | Yes | No |
| 32 | 1 | 1,604 @ 69.410 | 2,154 @ 45.944 | 2,023 @ 46.888 | 1,489 @ 72.118 | 1,518 @ 53.033 | 826 @ 97.452 | No | No | No |
| 32 | 2 | 3,005 @ 35.065 | 2,584 @ 42.231 | 2,078 @ 50.387 | 1,537 @ 67.467 | 1,775 @ 54.249 | 803 @ 93.543 | Yes | Yes | Yes |
| 32 | 3 | 2,370 @ 39.591 | 2,966 @ 38.961 | 3,216 @ 29.095 | 1,967 @ 69.514 | 2,180 @ 46.849 | 843 @ 89.429 | No | No | Yes |
| 32 | 4 | 2,813 @ 32.654 | 2,245 @ 41.295 | 2,444 @ 59.707 | 2,873 @ 38.054 | 1,517 @ 66.507 | 801 @ 90.109 | Yes | Yes | No |
| 32 | 5 | 2,452 @ 42.091 | 2,758 @ 36.934 | 2,818 @ 37.277 | 2,445 @ 46.355 | 1,758 @ 44.973 | 879 @ 82.116 | No | No | Yes |
| 32 | 6 | 3,172 @ 29.703 | 2,566 @ 42.695 | 2,827 @ 47.561 | 2,327 @ 45.349 | 2,099 @ 36.621 | 870 @ 102.052 | Yes | Yes | Yes |

</details>

## Longer local check · 64 clients

After seeing the initial host differences, we ran an additional study of the three Pulse builds in all six orders with ten-second windows. This check is reported separately. It does not replace either primary comparison.

| Against | Rate Δ | p99 Δ ms | Median rule met | Paired rounds |
|---|---:|---:|---:|---:|
| Alpha 2 | +19.90% | -2.544 | Yes | 4/6 |
| Alpha 3 | -6.89% | -2.627 | No | 3/6 |

| Round | Candidate | Alpha 2 | Alpha 3 |
|---|---:|---:|---:|
| 1 | 2,305 @ 91.623 | 2,079 @ 92.193 | 1,864 @ 129.365 |
| 2 | 2,343 @ 96.465 | 1,968 @ 123.182 | 3,089 @ 69.951 |
| 3 | 2,925 @ 88.401 | 2,004 @ 102.278 | 3,094 @ 94.090 |
| 4 | 3,234 @ 64.001 | 2,476 @ 87.707 | 2,802 @ 90.755 |
| 5 | 2,617 @ 86.411 | 2,845 @ 80.209 | 2,353 @ 89.104 |
| 6 | 2,486 @ 85.387 | 2,177 @ 83.044 | 2,678 @ 89.312 |
| Median | 2,551 @ 87.406 | 2,128 @ 89.950 | 2,740 @ 90.034 |

## Individual routes · local WSL2 host

One two-second observation at each client count, separate from mixed traffic.

| Case | Clients | Candidate | Alpha 2 | Alpha 3 | Uvicorn | Granian | Hypercorn |
|---|---:|---:|---:|---:|---:|---:|---:|
| json | 64 | 4,581 @ 29.111 | 4,319 @ 27.661 | 4,410 @ 28.146 | 4,365 @ 30.681 | 3,684 @ 33.884 | 1,214 @ 98.928 |
| json | 16 | 4,636 @ 8.668 | 3,826 @ 9.458 | 3,669 @ 9.006 | 3,474 @ 8.453 | 3,733 @ 10.264 | 1,017 @ 25.940 |
| json | 32 | 4,212 @ 15.302 | 4,339 @ 15.366 | 3,623 @ 15.354 | 3,271 @ 18.370 | 3,486 @ 19.991 | 1,092 @ 55.554 |
| upload | 64 | 2,713 @ 45.603 | 2,722 @ 69.372 | 2,714 @ 42.118 | 2,428 @ 60.084 | 1,933 @ 68.016 | 807 @ 104.895 |
| upload | 16 | 2,297 @ 14.614 | 1,574 @ 46.708 | 2,476 @ 11.575 | 2,584 @ 13.627 | 1,835 @ 20.875 | 720 @ 34.741 |
| upload | 32 | 2,287 @ 26.358 | 1,693 @ 57.486 | 2,701 @ 28.182 | 2,328 @ 21.103 | 1,953 @ 31.788 | 912 @ 60.960 |
| stream | 64 | 1,857 @ 62.833 | 1,250 @ 104.188 | 1,680 @ 92.625 | 1,614 @ 76.992 | 1,203 @ 100.176 | 670 @ 130.831 |
| stream | 16 | 2,010 @ 19.038 | 1,884 @ 19.826 | 1,686 @ 20.400 | 1,303 @ 41.710 | 1,323 @ 43.744 | 372 @ 77.008 |
| stream | 32 | 2,640 @ 32.019 | 1,842 @ 51.491 | 1,979 @ 39.955 | 1,596 @ 50.030 | 1,697 @ 46.954 | 369 @ 147.708 |
| delay | 64 | 2,318 @ 71.706 | 3,302 @ 49.703 | 2,789 @ 60.778 | 3,526 @ 50.410 | 3,365 @ 51.982 | 671 @ 179.789 |
| delay | 16 | 1,183 @ 18.848 | 1,237 @ 19.856 | 1,239 @ 18.389 | 1,293 @ 16.431 | 1,191 @ 21.197 | 794 @ 34.994 |
| delay | 32 | 2,501 @ 38.348 | 2,192 @ 25.060 | 2,186 @ 34.191 | 2,216 @ 22.818 | 2,055 @ 48.108 | 802 @ 91.569 |

## Dispatch diagnostics

Local probes, microseconds per validated request excluding nested dispatch intervals. Application work that runs inline is counted in incoming data. Deferring it moves it outside that interval. These numbers are not an estimate of total CPU saved.

| Build | Incoming data | Request header | Response start | Nonfinal body | Final body | Task completion |
|---|---:|---:|---:|---:|---:|---:|
| a2 | 48.21 | 8.46 | 7.67 | 29.07 | 18.38 | 9.26 |
| a3 | 190.69 | 7.05 | 5.71 | 31.88 | 18.56 | 14.56 |
| candidate | 42.89 | 6.91 | 5.90 | 30.86 | 17.71 | 4.74 |

## Soak

The [separate 120-second soak](soak.json) with 64 clients completed 367,675 valid mixed requests. The last sample recorded 77 open file descriptors. It is excluded from the load tables.
