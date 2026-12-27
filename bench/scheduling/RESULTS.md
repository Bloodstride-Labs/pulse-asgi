# Delayed I/O and mixed traffic

Read each rate as **valid responses/s @ p99 milliseconds**. Ahead requires higher throughput and no higher p99 than **both** Uvicorn and Granian at zero errors. Behind means both rivals were faster at no higher p99. Split covers other outcomes. Hypercorn is included for reference. See [methods and limits](README.md) and [all points](points.csv).

| Study | Points | Requests | Errors | Error rate | p99 > 30 ms |
|---|---:|---:|---:|---:|---:|
| [control](control/points.jsonl) | 50 | 227,360 | 0 | 0.00000% | 13 |
| [pilot](pilot/points.jsonl) | 12 | 52,342 | 0 | 0.00000% | 11 |
| [sweep](sweep/points.jsonl) | 200 | 828,025 | 0 | 0.00000% | 59 |
| [matched](matched/points.jsonl) | 200 | 588,291 | 0 | 0.00000% | 33 |
| [repeat](repeat/points.jsonl) | 135 | 1,039,246 | 0 | 0.00000% | 5 |
| [stream-check](stream-check/points.jsonl) | 90 | 1,448,300 | 0 | 0.00000% | 9 |

## Repeated focus trials · GitHub runner

Pulse beat Uvicorn and Granian on both metrics in **4/9** median comparisons. Both rivals beat Pulse in **0/9**. Pulse met the strict rule in **8/27** individual rounds.

![Throughput and p99 changes at each client count](focus.svg)

At each client count we took the median of three rates and the median of three p99s separately. These need not come from the same round. Δ vs a2 gives the change in throughput and p99. Positive latency changes mean slower tails. Round wins use simultaneous comparisons within a round.

| Route | Clients | Pulse | Uvicorn | Granian | Hypercorn | Alpha 2 | Δ vs a2 | vs both | Round wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Starlette / Delayed I/O | 16 | 1,479 @ 13.007 | 1,475 @ 12.572 | 1,481 @ 13.133 | 1,243 @ 14.828 | 1,490 @ 12.489 | -0.8% / +0.52 ms | Split | 0/3 |
| Starlette / Delayed I/O | 32 | 2,915 @ 13.405 | 2,971 @ 13.847 | 2,942 @ 14.005 | 2,002 @ 17.668 | 2,997 @ 12.817 | -2.7% / +0.59 ms | Split | 1/3 |
| Starlette / Delayed I/O | 64 | 5,880 @ 15.348 | 5,875 @ 17.311 | 5,747 @ 17.473 | 3,226 @ 27.934 | 5,905 @ 15.709 | -0.4% / -0.36 ms | Ahead | 2/3 |
| FastAPI / Delayed I/O | 16 | 1,488 @ 12.458 | 1,476 @ 12.571 | 1,476 @ 12.676 | 1,237 @ 16.908 | 1,453 @ 13.000 | +2.4% / -0.54 ms | Ahead | 1/3 |
| FastAPI / Delayed I/O | 32 | 2,948 @ 13.948 | 2,909 @ 15.333 | 2,897 @ 16.063 | 2,485 @ 18.598 | 2,890 @ 13.878 | +2.0% / +0.07 ms | Ahead | 3/3 |
| FastAPI / Delayed I/O | 64 | 5,731 @ 20.144 | 5,697 @ 21.469 | 5,653 @ 21.410 | 3,909 @ 28.591 | 5,644 @ 19.495 | +1.5% / +0.65 ms | Ahead | 0/3 |
| FastAPI / Mixed | 16 | 3,663 @ 12.067 | 3,917 @ 12.153 | 5,225 @ 11.182 | 2,298 @ 15.323 | 3,513 @ 12.016 | +4.3% / +0.05 ms | Split | 0/3 |
| FastAPI / Mixed | 32 | 5,403 @ 14.228 | 4,865 @ 16.090 | 7,318 @ 15.447 | 2,890 @ 24.824 | 5,094 @ 14.287 | +6.1% / -0.06 ms | Split | 0/3 |
| FastAPI / Mixed | 64 | 6,552 @ 25.896 | 7,278 @ 27.037 | 7,684 @ 22.998 | 3,347 @ 41.208 | 7,444 @ 24.664 | -12.0% / +1.23 ms | Split | 1/3 |

<details><summary>Every round, including losses</summary>

| Route | Clients | Round | Pulse | Uvicorn | Granian | Hypercorn | Alpha 2 | vs both |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Starlette / Delayed I/O | 16 | 1 | 1,479 @ 13.007 | 1,464 @ 13.262 | 1,486 @ 13.133 | 1,243 @ 14.551 | 1,493 @ 12.471 | Split |
| Starlette / Delayed I/O | 16 | 2 | 1,457 @ 13.110 | 1,497 @ 12.572 | 1,472 @ 12.613 | 1,268 @ 14.828 | 1,490 @ 12.489 | Behind |
| Starlette / Delayed I/O | 16 | 3 | 1,489 @ 12.188 | 1,475 @ 12.134 | 1,481 @ 13.721 | 1,185 @ 16.260 | 1,452 @ 12.582 | Split |
| Starlette / Delayed I/O | 32 | 1 | 2,915 @ 13.459 | 2,971 @ 13.396 | 2,967 @ 12.571 | 2,002 @ 22.526 | 2,999 @ 12.108 | Behind |
| Starlette / Delayed I/O | 32 | 2 | 2,898 @ 13.405 | 2,974 @ 14.357 | 2,924 @ 14.812 | 2,163 @ 17.137 | 2,984 @ 13.115 | Split |
| Starlette / Delayed I/O | 32 | 3 | 2,982 @ 12.623 | 2,956 @ 13.847 | 2,942 @ 14.005 | 1,889 @ 17.668 | 2,997 @ 12.817 | Ahead |
| Starlette / Delayed I/O | 64 | 1 | 5,895 @ 14.913 | 5,875 @ 17.414 | 5,885 @ 17.473 | 2,932 @ 34.791 | 5,905 @ 15.709 | Ahead |
| Starlette / Delayed I/O | 64 | 2 | 5,872 @ 15.348 | 5,870 @ 16.452 | 5,747 @ 18.783 | 3,764 @ 25.941 | 5,927 @ 14.734 | Ahead |
| Starlette / Delayed I/O | 64 | 3 | 5,880 @ 15.404 | 5,891 @ 17.311 | 5,737 @ 17.146 | 3,226 @ 27.934 | 5,798 @ 16.551 | Split |
| FastAPI / Delayed I/O | 16 | 1 | 1,499 @ 12.211 | 1,447 @ 11.908 | 1,476 @ 12.964 | 1,132 @ 16.908 | 1,453 @ 13.118 | Split |
| FastAPI / Delayed I/O | 16 | 2 | 1,488 @ 12.458 | 1,484 @ 12.571 | 1,455 @ 12.676 | 1,243 @ 20.948 | 1,488 @ 12.764 | Ahead |
| FastAPI / Delayed I/O | 16 | 3 | 1,471 @ 12.969 | 1,476 @ 12.879 | 1,481 @ 12.341 | 1,237 @ 15.225 | 1,451 @ 13.000 | Behind |
| FastAPI / Delayed I/O | 32 | 1 | 2,957 @ 14.539 | 2,879 @ 15.687 | 2,897 @ 16.063 | 2,463 @ 22.567 | 2,880 @ 13.878 | Ahead |
| FastAPI / Delayed I/O | 32 | 2 | 2,945 @ 13.948 | 2,926 @ 15.333 | 2,860 @ 23.022 | 2,520 @ 18.557 | 2,955 @ 12.772 | Ahead |
| FastAPI / Delayed I/O | 32 | 3 | 2,948 @ 13.371 | 2,909 @ 15.254 | 2,917 @ 14.019 | 2,485 @ 18.598 | 2,890 @ 14.037 | Ahead |
| FastAPI / Delayed I/O | 64 | 1 | 5,641 @ 20.144 | 5,697 @ 23.099 | 5,653 @ 21.410 | 3,909 @ 29.374 | 5,501 @ 21.329 | Split |
| FastAPI / Delayed I/O | 64 | 2 | 5,731 @ 19.244 | 5,768 @ 19.069 | 5,596 @ 22.824 | 3,971 @ 28.591 | 5,766 @ 19.385 | Split |
| FastAPI / Delayed I/O | 64 | 3 | 5,760 @ 20.396 | 5,583 @ 21.469 | 5,706 @ 19.191 | 3,572 @ 28.138 | 5,644 @ 19.495 | Split |
| FastAPI / Mixed | 16 | 1 | 3,662 @ 12.067 | 3,990 @ 11.543 | 5,298 @ 11.009 | 2,367 @ 15.323 | 3,469 @ 12.310 | Behind |
| FastAPI / Mixed | 16 | 2 | 3,663 @ 12.306 | 3,917 @ 12.153 | 4,877 @ 11.370 | 2,298 @ 14.712 | 4,118 @ 11.679 | Behind |
| FastAPI / Mixed | 16 | 3 | 3,831 @ 11.772 | 3,341 @ 12.870 | 5,225 @ 11.182 | 1,906 @ 16.363 | 3,513 @ 12.016 | Split |
| FastAPI / Mixed | 32 | 1 | 5,284 @ 14.477 | 4,865 @ 16.090 | 7,318 @ 15.447 | 2,890 @ 24.824 | 5,094 @ 15.103 | Split |
| FastAPI / Mixed | 32 | 2 | 5,403 @ 14.228 | 4,926 @ 17.464 | 6,572 @ 17.135 | 3,041 @ 21.569 | 6,271 @ 14.287 | Split |
| FastAPI / Mixed | 32 | 3 | 6,246 @ 13.145 | 4,775 @ 15.944 | 7,508 @ 13.047 | 2,413 @ 27.573 | 5,086 @ 14.082 | Split |
| FastAPI / Mixed | 64 | 1 | 6,469 @ 26.959 | 5,552 @ 33.002 | 7,684 @ 22.998 | 3,347 @ 41.208 | 6,186 @ 25.682 | Split |
| FastAPI / Mixed | 64 | 2 | 6,552 @ 25.896 | 8,352 @ 26.781 | 5,517 @ 28.899 | 3,402 @ 38.646 | 9,074 @ 17.761 | Split |
| FastAPI / Mixed | 64 | 3 | 10,269 @ 14.183 | 7,278 @ 27.037 | 7,734 @ 21.507 | 2,920 @ 50.927 | 7,444 @ 24.664 | Ahead |

</details>

### What took time inside FastAPI mixed traffic

Median of the three per-route p99s in milliseconds, calculated from valid responses within each mixed window. These values cannot be added or averaged to obtain the overall p99.

| Clients | Server | JSON | Upload | Stream | Delayed I/O |
|---|---:|---:|---:|---:|---:|
| 16 | pulse | 2.946 | 3.772 | 5.966 | 12.991 |
| 16 | uvicorn | 3.220 | 3.231 | 15.541 | 12.881 |
| 16 | granian | 1.333 | 2.860 | 2.430 | 11.808 |
| 16 | hypercorn | 4.961 | 5.990 | 20.011 | 17.258 |
| 16 | alpha2 | 2.610 | 3.717 | 6.986 | 12.344 |
| 32 | pulse | 4.227 | 5.814 | 18.791 | 14.624 |
| 32 | uvicorn | 6.198 | 6.130 | 23.048 | 16.231 |
| 32 | granian | 2.942 | 8.497 | 8.800 | 21.404 |
| 32 | hypercorn | 10.183 | 11.489 | 30.248 | 24.984 |
| 32 | alpha2 | 3.955 | 6.626 | 19.285 | 14.294 |
| 64 | pulse | 8.641 | 9.164 | 30.253 | 19.745 |
| 64 | uvicorn | 10.511 | 8.486 | 32.723 | 25.986 |
| 64 | granian | 7.553 | 21.744 | 24.077 | 25.458 |
| 64 | hypercorn | 23.877 | 23.090 | 49.577 | 36.383 |
| 64 | alpha2 | 7.632 | 8.194 | 25.945 | 22.597 |

## Follow-up on FastAPI mixed traffic · separate GitHub runner

Five rounds compared the scheduling candidate against a variant that formats intermediate HTTP chunks directly. Each rate and p99 is a separate median. Δ compares the variant to the scheduling candidate. The two final columns compare each build to Uvicorn and Granian.

The variant did not meet the predeclared retention criterion. It improved throughput at no higher p99 versus the scheduling candidate at 0 of three loads (none). The rule required 64 clients and at least one other load.

| Clients | Candidate | Variant | Alpha 2 | Uvicorn | Granian | Hypercorn | Δ vs candidate | Candidate vs both | Variant vs both |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 16 | 4,255 @ 11.730 | 4,305 @ 12.208 | 3,801 @ 12.181 | 3,379 @ 12.611 | 4,379 @ 11.744 | 2,220 @ 15.706 | +1.2% / +0.48 ms | Split | Split |
| 32 | 7,057 @ 13.265 | 6,113 @ 13.992 | 6,153 @ 14.786 | 5,192 @ 15.999 | 6,352 @ 16.348 | 2,717 @ 27.701 | -13.4% / +0.73 ms | Ahead | Split |
| 64 | 9,818 @ 21.551 | 6,858 @ 26.767 | 6,626 @ 27.383 | 7,348 @ 29.626 | 7,103 @ 27.590 | 2,672 @ 57.386 | -30.1% / +5.22 ms | Ahead | Split |

<details><summary>All five rounds</summary>

| Clients | Round | Candidate | Variant | Alpha 2 | Uvicorn | Granian | Hypercorn |
|---|---:|---:|---:|---:|---:|---:|---:|
| 16 | 1 | 4,169 @ 11.730 | 4,378 @ 12.208 | 3,801 @ 12.181 | 3,220 @ 13.233 | 5,071 @ 11.167 | 2,220 @ 16.126 |
| 16 | 2 | 4,450 @ 11.392 | 4,232 @ 11.953 | 3,653 @ 12.806 | 4,044 @ 11.918 | 4,337 @ 11.744 | 2,123 @ 15.562 |
| 16 | 3 | 4,255 @ 11.437 | 3,611 @ 12.323 | 3,294 @ 13.589 | 3,337 @ 12.611 | 4,214 @ 11.888 | 2,173 @ 16.354 |
| 16 | 4 | 3,666 @ 11.732 | 4,379 @ 12.459 | 4,148 @ 11.596 | 4,096 @ 11.718 | 4,379 @ 11.774 | 2,265 @ 15.463 |
| 16 | 5 | 4,388 @ 12.420 | 4,305 @ 12.177 | 4,119 @ 11.811 | 3,379 @ 12.774 | 5,028 @ 11.260 | 2,250 @ 15.706 |
| 32 | 1 | 7,146 @ 12.395 | 7,017 @ 13.172 | 5,241 @ 16.603 | 4,757 @ 16.238 | 6,999 @ 15.430 | 2,586 @ 27.701 |
| 32 | 2 | 7,057 @ 13.523 | 5,279 @ 14.837 | 4,949 @ 15.621 | 6,126 @ 15.135 | 5,743 @ 18.442 | 2,950 @ 23.448 |
| 32 | 3 | 7,052 @ 13.265 | 5,201 @ 15.469 | 6,153 @ 13.681 | 5,192 @ 15.999 | 6,352 @ 16.316 | 2,290 @ 28.936 |
| 32 | 4 | 5,342 @ 14.764 | 6,113 @ 13.992 | 6,356 @ 13.837 | 6,391 @ 14.765 | 7,033 @ 16.348 | 2,796 @ 26.043 |
| 32 | 5 | 7,251 @ 12.694 | 7,298 @ 12.502 | 6,160 @ 14.786 | 4,920 @ 16.702 | 6,026 @ 17.985 | 2,717 @ 27.901 |
| 64 | 1 | 9,645 @ 24.079 | 6,890 @ 26.767 | 6,626 @ 27.383 | 7,348 @ 29.626 | 7,161 @ 26.369 | 2,600 @ 60.017 |
| 64 | 2 | 9,818 @ 21.551 | 6,456 @ 27.691 | 6,063 @ 28.559 | 7,904 @ 28.040 | 5,545 @ 31.123 | 3,230 @ 43.613 |
| 64 | 3 | 9,724 @ 20.644 | 6,456 @ 27.266 | 7,455 @ 25.483 | 6,150 @ 32.527 | 6,099 @ 30.227 | 2,672 @ 57.386 |
| 64 | 4 | 10,019 @ 22.535 | 8,769 @ 23.218 | 8,736 @ 20.463 | 8,118 @ 26.882 | 7,103 @ 27.590 | 3,041 @ 48.816 |
| 64 | 5 | 9,896 @ 20.112 | 6,858 @ 24.593 | 6,068 @ 27.407 | 5,542 @ 33.143 | 7,424 @ 26.072 | 2,496 @ 59.322 |

</details>

## Near 20 ms p99 · local WSL2 host

**1/10** qualifying rows met the strict rule. Each entry is the sample nearest 20 ms for that server. A † marks a miss outside 18–22 ms or a response error. A miss excludes the row. All attempts remain in the raw data.

| Route | Pulse | Uvicorn | Granian | Hypercorn | vs both |
|---|---:|---:|---:|---:|---:|
| Starlette / JSON | 4,997 @ 18.620 | 4,230 @ 18.850 | 4,589 @ 20.211 | 2,198 @ 18.470 | Ahead |
| Starlette / Upload | 3,673 @ 19.284 | 2,976 @ 19.354 | 3,985 @ 20.662 | 1,027 @ 18.503 | Split |
| Starlette / Stream | 2,563 @ 20.533 | 2,118 @ 21.193 | 1,908 @ 18.378 | 739 @ 20.428 | Split |
| Starlette / Delayed I/O | 2,157 @ 19.039 | 2,590 @ 18.009 | 1,347 @ 18.112 | 495 @ 19.564 | Split |
| Starlette / Mixed | 2,645 @ 19.226 | 3,607 @ 20.074 | 3,557 @ 21.346 | 704 @ 18.287 | Split |
| FastAPI / JSON | 2,984 @ 18.536 | 6,079 @ 20.633 | 5,797 @ 18.568 | 958 @ 18.613 | Split |
| FastAPI / Upload | 2,114 @ 20.015 | 2,278 @ 20.820 | 1,989 @ 19.437 | 736 @ 19.321 | Split |
| FastAPI / Stream | 1,862 @ 21.868 | 1,218 @ 21.449 | 1,138 @ 20.490 | 527 @ 18.926 | Split |
| FastAPI / Delayed I/O | 1,708 @ 19.400 | 1,063 @ 20.812 | 755 @ 19.044 | 436 @ 19.915 | Split |
| FastAPI / Mixed | 3,030 @ 21.802 | 2,322 @ 18.162 | 2,596 @ 20.890 | 591 @ 19.074 | Split |

## Fixed concurrency · local WSL2 host

Pulse led both on **39/50** observations. Both led Pulse on **1/50**. This uses every client count irrespective of latency budget. The alpha 2 control ran separately.

| Route | Clients | Pulse | Uvicorn | Granian | Hypercorn | Alpha 2 | Δ vs a2 | vs both |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Starlette / JSON | 1 | 2,398 @ 0.972 | 1,002 @ 2.858 | 857 @ 2.855 | 1,238 @ 1.740 | 1,147 @ 2.008 | +109.0% / -1.04 ms | Ahead |
| Starlette / JSON | 4 | 5,766 @ 1.507 | 4,057 @ 3.358 | 2,959 @ 6.086 | 2,198 @ 3.354 | 4,393 @ 2.727 | +31.2% / -1.22 ms | Ahead |
| Starlette / JSON | 16 | 6,220 @ 4.254 | 3,409 @ 14.491 | 3,295 @ 14.432 | 2,514 @ 11.843 | 5,013 @ 8.813 | +24.1% / -4.56 ms | Ahead |
| Starlette / JSON | 32 | 5,972 @ 10.493 | 3,245 @ 18.820 | 5,133 @ 13.360 | 2,665 @ 20.787 | 4,623 @ 21.410 | +29.2% / -10.92 ms | Ahead |
| Starlette / JSON | 64 | 3,161 @ 48.486 | 3,292 @ 38.864 | 4,283 @ 26.862 | 2,646 @ 38.833 | 4,138 @ 36.138 | -23.6% / +12.35 ms | Behind |
| Starlette / Upload | 1 | 601 @ 5.878 | 540 @ 4.255 | 563 @ 3.968 | 749 @ 3.607 | 872 @ 3.802 | -31.0% / +2.08 ms | Split |
| Starlette / Upload | 4 | 2,325 @ 8.564 | 2,193 @ 4.970 | 3,093 @ 3.711 | 933 @ 9.791 | 3,026 @ 3.306 | -23.2% / +5.26 ms | Split |
| Starlette / Upload | 16 | 3,175 @ 9.954 | 2,962 @ 13.361 | 3,482 @ 9.315 | 1,587 @ 18.089 | 2,762 @ 13.287 | +15.0% / -3.33 ms | Split |
| Starlette / Upload | 32 | 3,560 @ 16.752 | 2,316 @ 29.886 | 3,160 @ 19.454 | 1,506 @ 37.176 | 3,590 @ 16.700 | -0.8% / +0.05 ms | Ahead |
| Starlette / Upload | 64 | 2,966 @ 41.324 | 2,671 @ 47.612 | 2,800 @ 52.916 | 1,840 @ 48.902 | 3,072 @ 37.009 | -3.4% / +4.31 ms | Ahead |
| Starlette / Stream | 1 | 1,600 @ 1.673 | 647 @ 3.386 | 617 @ 4.512 | 789 @ 3.155 | 910 @ 3.516 | +75.8% / -1.84 ms | Ahead |
| Starlette / Stream | 4 | 4,049 @ 2.573 | 1,587 @ 7.096 | 1,378 @ 7.180 | 974 @ 6.215 | 2,012 @ 7.600 | +101.3% / -5.03 ms | Ahead |
| Starlette / Stream | 16 | 3,666 @ 11.271 | 1,632 @ 34.804 | 1,795 @ 20.141 | 1,097 @ 28.086 | 2,860 @ 17.051 | +28.2% / -5.78 ms | Ahead |
| Starlette / Stream | 32 | 5,448 @ 11.757 | 1,843 @ 48.976 | 1,898 @ 54.043 | 1,079 @ 58.801 | 2,387 @ 42.214 | +128.2% / -30.46 ms | Ahead |
| Starlette / Stream | 64 | 5,546 @ 28.548 | 1,745 @ 100.119 | 1,583 @ 95.049 | 1,126 @ 105.775 | 2,586 @ 68.568 | +114.5% / -40.02 ms | Ahead |
| Starlette / Delayed I/O | 1 | 86 @ 12.603 | 83 @ 13.543 | 81 @ 15.098 | 83 @ 13.134 | 80 @ 14.100 | +8.2% / -1.50 ms | Ahead |
| Starlette / Delayed I/O | 4 | 345 @ 14.211 | 335 @ 13.719 | 320 @ 17.066 | 303 @ 15.546 | 319 @ 14.870 | +8.3% / -0.66 ms | Split |
| Starlette / Delayed I/O | 16 | 1,373 @ 13.824 | 1,353 @ 15.069 | 1,244 @ 17.917 | 907 @ 31.827 | 1,184 @ 18.743 | +16.0% / -4.92 ms | Ahead |
| Starlette / Delayed I/O | 32 | 2,759 @ 14.560 | 2,438 @ 18.711 | 2,327 @ 31.239 | 1,753 @ 29.918 | 1,722 @ 46.888 | +60.2% / -32.33 ms | Ahead |
| Starlette / Delayed I/O | 64 | 4,779 @ 23.067 | 4,181 @ 25.168 | 3,358 @ 36.125 | 2,378 @ 45.422 | 2,967 @ 36.787 | +61.0% / -13.72 ms | Ahead |
| Starlette / Mixed | 1 | 277 @ 11.886 | 243 @ 12.936 | 220 @ 13.448 | 235 @ 13.217 | 227 @ 14.008 | +21.9% / -2.12 ms | Ahead |
| Starlette / Mixed | 4 | 1,057 @ 12.740 | 964 @ 13.301 | 795 @ 13.829 | 619 @ 16.348 | 847 @ 14.959 | +24.7% / -2.22 ms | Ahead |
| Starlette / Mixed | 16 | 3,779 @ 13.840 | 2,939 @ 16.029 | 2,409 @ 17.801 | 943 @ 51.752 | 2,424 @ 17.625 | +55.9% / -3.79 ms | Ahead |
| Starlette / Mixed | 32 | 5,053 @ 16.502 | 3,052 @ 33.069 | 2,664 @ 27.310 | 1,247 @ 59.671 | 3,040 @ 29.058 | +66.2% / -12.56 ms | Ahead |
| Starlette / Mixed | 64 | 5,149 @ 25.917 | 2,663 @ 62.611 | 2,377 @ 81.363 | 1,192 @ 129.209 | 3,455 @ 57.474 | +49.0% / -31.56 ms | Ahead |
| FastAPI / JSON | 1 | 975 @ 2.422 | 728 @ 3.220 | 846 @ 2.745 | 684 @ 3.788 | 851 @ 4.215 | +14.6% / -1.79 ms | Ahead |
| FastAPI / JSON | 4 | 5,302 @ 2.067 | 3,809 @ 3.293 | 4,233 @ 2.584 | 1,126 @ 11.835 | 3,801 @ 3.769 | +39.5% / -1.70 ms | Ahead |
| FastAPI / JSON | 16 | 5,539 @ 7.488 | 3,776 @ 12.774 | 4,630 @ 7.747 | 1,309 @ 20.950 | 3,985 @ 11.801 | +39.0% / -4.31 ms | Ahead |
| FastAPI / JSON | 32 | 6,865 @ 10.093 | 3,471 @ 25.686 | 4,316 @ 20.709 | 1,317 @ 35.936 | 4,247 @ 17.099 | +61.6% / -7.01 ms | Ahead |
| FastAPI / JSON | 64 | 5,183 @ 26.064 | 4,332 @ 33.849 | 5,693 @ 20.874 | 1,635 @ 59.123 | 4,682 @ 24.770 | +10.7% / +1.29 ms | Split |
| FastAPI / Upload | 1 | 917 @ 2.593 | 748 @ 4.246 | 755 @ 2.800 | 560 @ 2.630 | 688 @ 4.358 | +33.3% / -1.76 ms | Ahead |
| FastAPI / Upload | 4 | 3,147 @ 3.069 | 2,754 @ 3.921 | 2,640 @ 3.618 | 764 @ 9.821 | 2,938 @ 4.323 | +7.1% / -1.25 ms | Ahead |
| FastAPI / Upload | 16 | 4,157 @ 7.417 | 2,382 @ 13.977 | 2,783 @ 15.021 | 963 @ 25.431 | 3,567 @ 9.645 | +16.5% / -2.23 ms | Ahead |
| FastAPI / Upload | 32 | 2,769 @ 21.806 | 1,924 @ 42.594 | 2,880 @ 38.810 | 931 @ 57.425 | 3,043 @ 18.621 | -9.0% / +3.19 ms | Split |
| FastAPI / Upload | 64 | 4,530 @ 31.584 | 1,955 @ 75.484 | 2,280 @ 62.892 | 1,193 @ 76.221 | 3,026 @ 43.362 | +49.7% / -11.78 ms | Ahead |
| FastAPI / Stream | 1 | 1,352 @ 1.910 | 606 @ 8.021 | 686 @ 3.366 | 559 @ 3.730 | 625 @ 4.363 | +116.3% / -2.45 ms | Ahead |
| FastAPI / Stream | 4 | 2,669 @ 3.814 | 1,248 @ 7.314 | 1,406 @ 6.366 | 613 @ 12.395 | 1,568 @ 6.461 | +70.2% / -2.65 ms | Ahead |
| FastAPI / Stream | 16 | 3,666 @ 8.305 | 1,420 @ 17.267 | 1,417 @ 38.796 | 879 @ 33.699 | 1,852 @ 18.019 | +97.9% / -9.71 ms | Ahead |
| FastAPI / Stream | 32 | 3,189 @ 24.736 | 1,105 @ 75.815 | 1,737 @ 44.475 | 764 @ 72.230 | 1,717 @ 45.340 | +85.7% / -20.60 ms | Ahead |
| FastAPI / Stream | 64 | 2,273 @ 59.114 | 1,230 @ 109.322 | 1,768 @ 67.095 | 742 @ 131.544 | 1,646 @ 73.879 | +38.0% / -14.77 ms | Ahead |
| FastAPI / Delayed I/O | 1 | 82 @ 13.534 | 82 @ 13.348 | 83 @ 14.028 | 77 @ 16.272 | 81 @ 16.933 | +0.8% / -3.40 ms | Split |
| FastAPI / Delayed I/O | 4 | 334 @ 14.343 | 318 @ 14.107 | 332 @ 14.385 | 288 @ 15.453 | 320 @ 16.325 | +4.3% / -1.98 ms | Split |
| FastAPI / Delayed I/O | 16 | 1,349 @ 14.367 | 1,221 @ 19.057 | 1,320 @ 16.524 | 1,074 @ 18.813 | 1,301 @ 17.080 | +3.7% / -2.71 ms | Ahead |
| FastAPI / Delayed I/O | 32 | 2,673 @ 22.011 | 2,699 @ 16.620 | 2,345 @ 27.164 | 1,471 @ 35.856 | 2,306 @ 24.711 | +15.9% / -2.70 ms | Split |
| FastAPI / Delayed I/O | 64 | 3,855 @ 42.827 | 3,647 @ 55.750 | 4,233 @ 43.952 | 1,499 @ 99.351 | 2,773 @ 54.082 | +39.0% / -11.26 ms | Split |
| FastAPI / Mixed | 1 | 268 @ 12.144 | 237 @ 13.062 | 240 @ 12.836 | 189 @ 17.220 | 243 @ 13.141 | +10.3% / -1.00 ms | Ahead |
| FastAPI / Mixed | 4 | 984 @ 12.943 | 826 @ 14.782 | 957 @ 13.083 | 570 @ 16.545 | 921 @ 12.964 | +6.9% / -0.02 ms | Ahead |
| FastAPI / Mixed | 16 | 2,526 @ 16.053 | 1,729 @ 27.167 | 1,488 @ 35.574 | 959 @ 39.648 | 2,291 @ 19.560 | +10.2% / -3.51 ms | Ahead |
| FastAPI / Mixed | 32 | 3,210 @ 38.776 | 2,455 @ 40.020 | 2,126 @ 43.102 | 1,207 @ 60.041 | 2,706 @ 35.711 | +18.6% / +3.07 ms | Ahead |
| FastAPI / Mixed | 64 | 4,335 @ 44.410 | 1,809 @ 145.680 | 2,229 @ 75.625 | 1,092 @ 145.583 | 2,498 @ 81.692 | +73.6% / -37.28 ms | Ahead |

## Shared 30 ms ceiling · local WSL2 host

Highest measured throughput at zero errors and p99 ≤ 30 ms. Entries can have different client counts and very different latencies. A dash means no qualifying sample.

| Route | Pulse | Uvicorn | Granian | Hypercorn | Alpha 2 | Δ vs a2 |
|---|---:|---:|---:|---:|---:|---:|
| Starlette / JSON | 6,220 @ 4.254 | 4,057 @ 3.358 | 5,133 @ 13.360 | 2,665 @ 20.787 | 5,013 @ 8.813 | +24.1% / -4.56 ms |
| Starlette / Upload | 3,560 @ 16.752 | 2,962 @ 13.361 | 3,482 @ 9.315 | 1,587 @ 18.089 | 3,590 @ 16.700 | -0.8% / +0.05 ms |
| Starlette / Stream | 5,546 @ 28.548 | 1,587 @ 7.096 | 1,795 @ 20.141 | 1,097 @ 28.086 | 2,860 @ 17.051 | +93.9% / +11.50 ms |
| Starlette / Delayed I/O | 4,779 @ 23.067 | 4,181 @ 25.168 | 1,244 @ 17.917 | 1,753 @ 29.918 | 1,184 @ 18.743 | +303.7% / +4.32 ms |
| Starlette / Mixed | 5,149 @ 25.917 | 2,939 @ 16.029 | 2,664 @ 27.310 | 619 @ 16.348 | 3,040 @ 29.058 | +69.4% / -3.14 ms |
| FastAPI / JSON | 6,865 @ 10.093 | 3,809 @ 3.293 | 5,693 @ 20.874 | 1,309 @ 20.950 | 4,682 @ 24.770 | +46.6% / -14.68 ms |
| FastAPI / Upload | 4,157 @ 7.417 | 2,754 @ 3.921 | 2,783 @ 15.021 | 963 @ 25.431 | 3,567 @ 9.645 | +16.5% / -2.23 ms |
| FastAPI / Stream | 3,666 @ 8.305 | 1,420 @ 17.267 | 1,406 @ 6.366 | 613 @ 12.395 | 1,852 @ 18.019 | +97.9% / -9.71 ms |
| FastAPI / Delayed I/O | 2,673 @ 22.011 | 2,699 @ 16.620 | 2,345 @ 27.164 | 1,074 @ 18.813 | 2,306 @ 24.711 | +15.9% / -2.70 ms |
| FastAPI / Mixed | 2,526 @ 16.053 | 1,729 @ 27.167 | 957 @ 13.083 | 570 @ 16.545 | 2,291 @ 19.560 | +10.2% / -3.51 ms |

## Resources at the closest point

Process-tree CPU as a percentage of one logical CPU, peak sampled RSS in MiB, and milliseconds from process launch through the first verified JSON response. The same launch can serve several windows.

| Route | Server | Clients | CPU % | RSS MiB | Startup ms | Samples |
|---|---:|---:|---:|---:|---:|---:|
| Starlette / JSON | pulse | 59 | 59.8 | 45.2 | 715.4 | [CSV](matched/star-pulse-json-retry1-59.csv.gz) |
| Starlette / JSON | uvicorn | 48 | 59.0 | 50.1 | 684.3 | [CSV](matched/star-uvicorn-json-6-48.csv.gz) |
| Starlette / JSON | granian | 54 | 75.7 | 84.0 | 920.2 | [CSV](matched/star-granian-json-4-54.csv.gz) |
| Starlette / JSON | hypercorn | 23 | 100.1 | 88.4 | 1140.5 | [CSV](matched/star-hypercorn-json-retry0-23.csv.gz) |
| Starlette / Upload | pulse | 46 | 67.1 | 45.5 | 694.1 | [CSV](matched/star-pulse-upload-3-46.csv.gz) |
| Starlette / Upload | uvicorn | 33 | 64.5 | 50.6 | 684.3 | [CSV](matched/star-uvicorn-upload-1-33.csv.gz) |
| Starlette / Upload | granian | 34 | 94.3 | 94.4 | 920.2 | [CSV](matched/star-granian-upload-1-34.csv.gz) |
| Starlette / Upload | hypercorn | 10 | 100.1 | 89.4 | 1333.7 | [CSV](matched/star-hypercorn-upload-3-10.csv.gz) |
| Starlette / Stream | pulse | 23 | 84.6 | 45.9 | 694.1 | [CSV](matched/star-pulse-stream-3-23.csv.gz) |
| Starlette / Stream | uvicorn | 21 | 100.3 | 51.2 | 684.3 | [CSV](matched/star-uvicorn-stream-3-21.csv.gz) |
| Starlette / Stream | granian | 12 | 97.2 | 83.2 | 974.5 | [CSV](matched/star-granian-stream-retry7-12.csv.gz) |
| Starlette / Stream | hypercorn | 7 | 100.2 | 88.6 | 1140.5 | [CSV](matched/star-hypercorn-stream-retry2-7.csv.gz) |
| Starlette / Delayed I/O | pulse | 27 | 60.3 | 45.9 | 694.1 | [CSV](matched/star-pulse-delay-4-27.csv.gz) |
| Starlette / Delayed I/O | uvicorn | 32 | 60.3 | 49.9 | 669.4 | [CSV](matched/star-uvicorn-delay-retry0-32.csv.gz) |
| Starlette / Delayed I/O | granian | 17 | 40.4 | 91.8 | 920.2 | [CSV](matched/star-granian-delay-2-17.csv.gz) |
| Starlette / Delayed I/O | hypercorn | 8 | 37.3 | 89.7 | 1333.7 | [CSV](matched/star-hypercorn-delay-2-8.csv.gz) |
| Starlette / Mixed | pulse | 16 | 77.1 | 45.9 | 694.1 | [CSV](matched/star-pulse-mixed-0-16.csv.gz) |
| Starlette / Mixed | uvicorn | 24 | 95.9 | 51.2 | 684.3 | [CSV](matched/star-uvicorn-mixed-1-24.csv.gz) |
| Starlette / Mixed | granian | 30 | 98.3 | 91.6 | 920.2 | [CSV](matched/star-granian-mixed-2-30.csv.gz) |
| Starlette / Mixed | hypercorn | 6 | 75.0 | 88.9 | 1140.5 | [CSV](matched/star-hypercorn-mixed-retry0-6.csv.gz) |
| FastAPI / JSON | pulse | 24 | 95.7 | 44.7 | 513.2 | [CSV](matched/fast-pulse-json-2-24.csv.gz) |
| FastAPI / JSON | uvicorn | 60 | 98.5 | 50.6 | 667.7 | [CSV](matched/fast-uvicorn-json-4-60.csv.gz) |
| FastAPI / JSON | granian | 61 | 99.7 | 85.2 | 610.8 | [CSV](matched/fast-granian-json-3-61.csv.gz) |
| FastAPI / JSON | hypercorn | 11 | 99.2 | 88.3 | 1394.3 | [CSV](matched/fast-hypercorn-json-retry0-11.csv.gz) |
| FastAPI / Upload | pulse | 19 | 94.6 | 45.1 | 513.2 | [CSV](matched/fast-pulse-upload-1-19.csv.gz) |
| FastAPI / Upload | uvicorn | 27 | 98.5 | 52.2 | 667.7 | [CSV](matched/fast-uvicorn-upload-1-27.csv.gz) |
| FastAPI / Upload | granian | 19 | 99.5 | 88.8 | 741.0 | [CSV](matched/fast-granian-upload-retry3-19.csv.gz) |
| FastAPI / Upload | hypercorn | 6 | 100.1 | 88.3 | 951.3 | [CSV](matched/fast-hypercorn-upload-3-6.csv.gz) |
| FastAPI / Stream | pulse | 16 | 97.5 | 45.3 | 513.2 | [CSV](matched/fast-pulse-stream-0-16.csv.gz) |
| FastAPI / Stream | uvicorn | 14 | 99.4 | 50.7 | 754.7 | [CSV](matched/fast-uvicorn-stream-retry4-14.csv.gz) |
| FastAPI / Stream | granian | 11 | 98.8 | 93.5 | 610.8 | [CSV](matched/fast-granian-stream-3-11.csv.gz) |
| FastAPI / Stream | hypercorn | 6 | 99.7 | 88.3 | 1394.3 | [CSV](matched/fast-hypercorn-stream-retry1-6.csv.gz) |
| FastAPI / Delayed I/O | pulse | 21 | 53.1 | 45.1 | 513.2 | [CSV](matched/fast-pulse-delay-3-21.csv.gz) |
| FastAPI / Delayed I/O | uvicorn | 14 | 60.2 | 50.2 | 754.7 | [CSV](matched/fast-uvicorn-delay-retry3-14.csv.gz) |
| FastAPI / Delayed I/O | granian | 10 | 46.2 | 82.4 | 741.0 | [CSV](matched/fast-granian-delay-retry6-10.csv.gz) |
| FastAPI / Delayed I/O | hypercorn | 7 | 45.2 | 88.2 | 951.3 | [CSV](matched/fast-hypercorn-delay-2-7.csv.gz) |
| FastAPI / Mixed | pulse | 21 | 81.1 | 45.2 | 513.2 | [CSV](matched/fast-pulse-mixed-1-21.csv.gz) |
| FastAPI / Mixed | uvicorn | 16 | 81.5 | 51.7 | 667.7 | [CSV](matched/fast-uvicorn-mixed-0-16.csv.gz) |
| FastAPI / Mixed | granian | 19 | 100.1 | 92.9 | 610.8 | [CSV](matched/fast-granian-mixed-1-19.csv.gz) |
| FastAPI / Mixed | hypercorn | 5 | 74.8 | 88.4 | 951.3 | [CSV](matched/fast-hypercorn-mixed-1-5.csv.gz) |

## Dispatch profiles

Microseconds of cProfile self time at the extension entry per successful request. This includes native operations Python cannot distinguish. Eager execution changes which calls nest under dispatch. Do not use these profiles as throughput rankings.

| Route | Alpha 2 | Pilot | Candidate |
|---|---:|---:|---:|
| Starlette / Delayed I/O | 96.0 | 83.9 | 92.7 |
| FastAPI / Delayed I/O | 92.8 | 78.0 | 80.4 |
| FastAPI / Mixed | 155.7 | 115.8 | 142.8 |

## Separate soak test

The [two-minute FastAPI mixed soak](soak.json) completed 313,816 validated responses with 24 clients. The last sample recorded 37 open file descriptors. This local check of the scheduling candidate is excluded from the throughput comparisons.
