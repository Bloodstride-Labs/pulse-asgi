# HTTP optimization measurements

All point estimates below are **valid responses/s @ observed p99 in ms**. Each sample includes a full response body check. See [procedure and limitations](README.md) and the [combined CSV](points.csv) for all points including retries and misses.

| Study | Points | Requests | Errors | Error rate | p99 > 30 ms |
|---|---:|---:|---:|---:|---:|
| [control](control/points.jsonl) | 50 | 113,686 | 0 | 0.0000% | 23 |
| [pilot](pilot/points.jsonl) | 18 | 72,040 | 0 | 0.0000% | 3 |
| [sweep](sweep/points.jsonl) | 200 | 837,403 | 0 | 0.0000% | 61 |
| [matched](matched/points.jsonl) | 231 | 676,321 | 0 | 0.0000% | 40 |

## Near 20 ms p99

Pick the closest p99 per server, independent of throughput. A † means an error or a miss outside 18–22 ms. Exclude the entire row from head-to-head totals if any server misses. The band is an approximation. The final column also requires Pulse to have no higher measured p99 and higher throughput than each of Uvicorn and Granian.

| Workload | Pulse | Uvicorn | Granian | Hypercorn | Both at ≤ p99 |
|---|---:|---:|---:|---:|---:|
| Starlette / JSON | 3,794 @ 18.285 | 2,741 @ 18.640 | 4,428 @ 19.392 | 2,097 @ 18.087 | no |
| Starlette / Upload | 3,372 @ 20.898 | 4,210 @ 22.189 † | 2,431 @ 22.294 † | 1,065 @ 19.683 | — |
| Starlette / Stream | 4,127 @ 17.690 † | 2,003 @ 20.999 | 1,856 @ 21.461 | 503 @ 19.263 | — |
| Starlette / Delayed I/O | 1,668 @ 19.670 | 1,782 @ 18.968 | 1,673 @ 19.612 | 379 @ 21.520 | no |
| Starlette / Mixed | 2,049 @ 21.048 | 2,762 @ 18.958 | 2,761 @ 20.717 | 581 @ 19.794 | no |
| FastAPI / JSON | 4,197 @ 19.702 | 3,747 @ 19.890 | 3,864 @ 18.058 | 1,240 @ 19.825 | no |
| FastAPI / Upload | 3,851 @ 20.064 | 2,021 @ 21.592 | 1,638 @ 18.447 | 766 @ 19.535 | no |
| FastAPI / Stream | 1,131 @ 21.568 | 1,460 @ 18.870 | 1,028 @ 20.008 | 360 @ 19.058 | no |
| FastAPI / Delayed I/O | 1,154 @ 21.004 | 1,579 @ 18.717 | 886 @ 18.608 | 305 @ 20.953 | no |
| FastAPI / Mixed | 1,538 @ 20.648 | 1,389 @ 19.760 | 1,757 @ 19.625 | 475 @ 18.539 | no |

All four servers qualified in **8/10** rows. Pulse had higher throughput than both Uvicorn and Granian in **2/8** qualifying rows. It also had equal or lower p99 than both in **0/8** of those comparisons.

Among the same 8 rows, Pulse had higher throughput than Uvicorn in 4, Granian in 4 and Hypercorn in 8. The complete rows show every loss and the actual latency differences.

## Shared 30 ms ceiling

Fastest zero-error point within the ceiling at 1, 4, 16, 32 or 64 clients. Δ compares the candidate with a fresh control run of the released wheel. Different concurrency levels can qualify. A dash means no point met the budget.

| Workload | Pulse a1 | Pulse PR | Uvicorn | Granian | Hypercorn | Δ vs a1 |
|---|---:|---:|---:|---:|---:|---:|
| Starlette / JSON | 2,395 @ 11.886 | 6,581 @ 16.907 | 6,071 @ 10.220 | 6,512 @ 14.930 | 2,106 @ 13.961 | +174.8% |
| Starlette / Upload | 1,879 @ 3.434 | 4,223 @ 13.943 | 3,602 @ 9.848 | 4,104 @ 25.929 | 1,657 @ 27.989 | +124.7% |
| Starlette / Stream | 1,198 @ 6.559 | 3,501 @ 11.430 | 1,968 @ 5.492 | 1,842 @ 6.077 | 873 @ 8.729 | +192.3% |
| Starlette / Delayed I/O | 1,753 @ 28.927 | 2,730 @ 17.033 | 3,924 @ 26.207 | 1,217 @ 21.927 | 840 @ 28.459 | +55.8% |
| Starlette / Mixed | 684 @ 15.554 | 5,233 @ 16.070 | 3,137 @ 25.769 | 3,265 @ 25.606 | 541 @ 18.260 | +665.2% |
| FastAPI / JSON | 1,608 @ 6.014 | 5,725 @ 12.449 | 4,896 @ 9.753 | 6,350 @ 9.400 | 1,400 @ 26.131 | +256.0% |
| FastAPI / Upload | 1,179 @ 6.861 | 3,793 @ 8.885 | 2,225 @ 19.480 | 1,993 @ 4.804 | 591 @ 12.034 | +221.6% |
| FastAPI / Stream | 840 @ 14.134 | 2,857 @ 26.776 | 1,441 @ 6.568 | 1,046 @ 7.815 | 444 @ 15.096 | +240.2% |
| FastAPI / Delayed I/O | 292 @ 16.832 | 1,359 @ 15.348 | 5,242 @ 29.682 | 1,152 @ 19.856 | 272 @ 16.463 | +365.9% |
| FastAPI / Mixed | 596 @ 16.573 | 2,288 @ 20.572 | 3,599 @ 25.218 | 2,496 @ 18.229 | 432 @ 20.363 | +284.0% |

![Throughput at all five loads, hollow points exceed budget or have errors](sweep.svg)

## Same client count

In **22 of 50** fixed-load comparisons Pulse delivered higher throughput at equal or lower observed p99 than **both** Uvicorn and Granian (Ahead). In 6 it delivered lower throughput and equal or higher p99 than both (Behind). Other includes tradeoffs, ties and cases where only one competitor was beaten. This supplementary comparison uses every load in the sweep, even above the 30 ms budget. It does not require proximity to 20 ms. Hypercorn is shown for reference.

| Workload | Clients | Pulse | Uvicorn | Granian | Hypercorn | vs both |
|---|---:|---:|---:|---:|---:|---:|
| Starlette / JSON | 1 | 961 @ 4.672 | 1,437 @ 1.490 | 1,869 @ 1.363 | 703 @ 3.043 | Behind |
| Starlette / JSON | 4 | 3,036 @ 10.262 | 5,109 @ 2.116 | 5,506 @ 2.046 | 1,227 @ 8.112 | Behind |
| Starlette / JSON | 16 | 4,234 @ 15.997 | 5,970 @ 5.803 | 4,989 @ 17.763 | 2,106 @ 13.961 | Other |
| Starlette / JSON | 32 | 6,322 @ 10.964 | 6,071 @ 10.220 | 6,338 @ 10.222 | 2,036 @ 28.474 | Other |
| Starlette / JSON | 64 | 6,581 @ 16.907 | 4,590 @ 42.596 | 6,512 @ 14.930 | 2,168 @ 44.773 | Other |
| Starlette / Upload | 1 | 1,029 @ 2.210 | 552 @ 6.524 | 1,190 @ 2.257 | 865 @ 2.412 | Other |
| Starlette / Upload | 4 | 3,541 @ 3.041 | 2,657 @ 4.505 | 3,551 @ 2.731 | 1,179 @ 7.453 | Other |
| Starlette / Upload | 16 | 3,952 @ 9.545 | 3,602 @ 9.848 | 4,013 @ 9.236 | 1,344 @ 22.477 | Other |
| Starlette / Upload | 32 | 4,223 @ 13.943 | 3,586 @ 15.828 | 3,839 @ 15.682 | 1,657 @ 27.989 | Ahead |
| Starlette / Upload | 64 | 4,167 @ 31.505 | 3,319 @ 31.102 | 4,104 @ 25.929 | 1,425 @ 85.605 | Other |
| Starlette / Stream | 1 | 1,110 @ 2.422 | 827 @ 2.835 | 844 @ 2.983 | 698 @ 3.713 | Ahead |
| Starlette / Stream | 4 | 3,379 @ 3.654 | 1,968 @ 5.492 | 1,842 @ 6.077 | 873 @ 8.729 | Ahead |
| Starlette / Stream | 16 | 3,501 @ 11.430 | 1,794 @ 22.540 | 1,975 @ 32.583 | 680 @ 47.066 | Ahead |
| Starlette / Stream | 32 | 3,224 @ 23.409 | 2,196 @ 51.391 | 2,210 @ 42.909 | 1,001 @ 66.293 | Ahead |
| Starlette / Stream | 64 | 2,511 @ 74.514 | 2,240 @ 58.919 | 2,512 @ 54.649 | 889 @ 191.320 | Other |
| Starlette / Delayed I/O | 1 | 84 @ 12.792 | 84 @ 13.118 | 87 @ 12.970 | 77 @ 15.764 | Other |
| Starlette / Delayed I/O | 4 | 330 @ 16.009 | 327 @ 14.638 | 343 @ 12.820 | 277 @ 19.142 | Other |
| Starlette / Delayed I/O | 16 | 1,341 @ 14.861 | 1,290 @ 16.201 | 1,217 @ 21.927 | 840 @ 28.459 | Ahead |
| Starlette / Delayed I/O | 32 | 2,730 @ 17.033 | 2,521 @ 18.571 | 2,326 @ 34.323 | 1,155 @ 43.997 | Ahead |
| Starlette / Delayed I/O | 64 | 3,780 @ 43.048 | 3,924 @ 26.207 | 4,587 @ 38.432 | 1,581 @ 73.312 | Behind |
| Starlette / Mixed | 1 | 252 @ 12.998 | 237 @ 12.852 | 255 @ 12.731 | 222 @ 12.950 | Other |
| Starlette / Mixed | 4 | 948 @ 13.174 | 876 @ 13.797 | 717 @ 21.007 | 541 @ 18.260 | Ahead |
| Starlette / Mixed | 16 | 3,805 @ 13.823 | 2,284 @ 18.549 | 2,389 @ 28.046 | 765 @ 43.937 | Ahead |
| Starlette / Mixed | 32 | 5,233 @ 16.070 | 3,137 @ 25.769 | 3,265 @ 25.606 | 725 @ 118.066 | Ahead |
| Starlette / Mixed | 64 | 4,977 @ 25.874 | 3,329 @ 51.095 | 3,590 @ 49.666 | 962 @ 136.510 | Ahead |
| FastAPI / JSON | 1 | 808 @ 2.956 | 761 @ 3.638 | 1,298 @ 1.328 | 551 @ 3.340 | Other |
| FastAPI / JSON | 4 | 3,134 @ 4.868 | 3,375 @ 4.462 | 4,954 @ 1.890 | 1,052 @ 9.959 | Behind |
| FastAPI / JSON | 16 | 4,754 @ 8.059 | 4,896 @ 9.753 | 5,880 @ 6.146 | 1,400 @ 26.131 | Other |
| FastAPI / JSON | 32 | 5,725 @ 12.449 | 4,571 @ 16.832 | 6,350 @ 9.400 | 1,532 @ 38.514 | Other |
| FastAPI / JSON | 64 | 4,941 @ 26.203 | 4,368 @ 36.571 | 6,654 @ 32.791 | 1,614 @ 65.961 | Other |
| FastAPI / Upload | 1 | 806 @ 3.354 | 549 @ 4.150 | 553 @ 5.601 | 494 @ 4.410 | Ahead |
| FastAPI / Upload | 4 | 2,676 @ 4.804 | 1,932 @ 5.880 | 1,993 @ 4.804 | 591 @ 12.034 | Ahead |
| FastAPI / Upload | 16 | 3,793 @ 8.885 | 2,225 @ 19.480 | 1,869 @ 20.786 | 604 @ 37.074 | Ahead |
| FastAPI / Upload | 32 | 2,925 @ 20.640 | 1,962 @ 44.393 | 1,848 @ 56.795 | 691 @ 66.105 | Ahead |
| FastAPI / Upload | 64 | 3,343 @ 33.117 | 2,410 @ 62.551 | 1,827 @ 82.739 | 826 @ 98.587 | Ahead |
| FastAPI / Stream | 1 | 1,062 @ 2.866 | 670 @ 3.311 | 453 @ 6.562 | 381 @ 4.794 | Ahead |
| FastAPI / Stream | 4 | 2,073 @ 5.933 | 1,441 @ 6.568 | 1,046 @ 7.815 | 444 @ 15.096 | Ahead |
| FastAPI / Stream | 16 | 2,274 @ 18.520 | 1,577 @ 40.869 | 1,233 @ 45.329 | 434 @ 86.526 | Ahead |
| FastAPI / Stream | 32 | 2,857 @ 26.776 | 1,495 @ 55.139 | 1,380 @ 47.841 | 494 @ 107.761 | Ahead |
| FastAPI / Stream | 64 | 2,563 @ 56.277 | 1,419 @ 90.875 | 1,424 @ 90.650 | 602 @ 148.555 | Ahead |
| FastAPI / Delayed I/O | 1 | 82 @ 13.666 | 83 @ 13.746 | 80 @ 13.347 | 76 @ 16.043 | Other |
| FastAPI / Delayed I/O | 4 | 325 @ 13.978 | 335 @ 14.457 | 320 @ 14.278 | 272 @ 16.463 | Other |
| FastAPI / Delayed I/O | 16 | 1,359 @ 15.348 | 1,317 @ 16.449 | 1,152 @ 19.856 | 785 @ 47.300 | Ahead |
| FastAPI / Delayed I/O | 32 | 2,247 @ 38.291 | 2,653 @ 18.359 | 2,042 @ 49.871 | 931 @ 52.359 | Other |
| FastAPI / Delayed I/O | 64 | 2,773 @ 91.123 | 5,242 @ 29.682 | 2,566 @ 66.980 | 1,081 @ 105.277 | Other |
| FastAPI / Mixed | 1 | 239 @ 12.603 | 257 @ 12.120 | 218 @ 13.177 | 199 @ 13.808 | Other |
| FastAPI / Mixed | 4 | 843 @ 13.912 | 896 @ 13.630 | 917 @ 13.048 | 432 @ 20.363 | Behind |
| FastAPI / Mixed | 16 | 2,288 @ 20.572 | 2,516 @ 14.304 | 2,496 @ 18.229 | 588 @ 61.488 | Behind |
| FastAPI / Mixed | 32 | 2,267 @ 57.638 | 3,599 @ 25.218 | 1,802 @ 40.695 | 505 @ 183.050 | Other |
| FastAPI / Mixed | 64 | 2,835 @ 97.381 | 3,088 @ 66.537 | 1,562 @ 106.647 | 517 @ 286.982 | Other |

## Resources for the closest points

CPU is the process-tree percentage of one logical CPU. RSS is peak sampled process-tree MiB. Startup includes the first verified JSON response, measured once per launch. Repeated startup values refer to the same launch.

| Workload | Server | Clients | CPU % | RSS MiB | Startup ms | Raw |
|---|---:|---:|---:|---:|---:|---:|
| Starlette / JSON | pulse | 43 | 61.4 | 44.9 | 850.2 | [CSV](matched/star-pulse-json-2-43.csv.gz) |
| Starlette / JSON | uvicorn | 25 | 62.0 | 50.2 | 804.0 | [CSV](matched/star-uvicorn-json-2-25.csv.gz) |
| Starlette / JSON | granian | 50 | 59.0 | 83.5 | 1019.1 | [CSV](matched/star-granian-json-3-50.csv.gz) |
| Starlette / JSON | hypercorn | 22 | 99.8 | 88.3 | 1017.2 | [CSV](matched/star-hypercorn-json-retry1-22.csv.gz) |
| Starlette / Upload | pulse | 29 | 82.9 | 45.9 | 501.2 | [CSV](matched/star-pulse-upload-retry9-29.csv.gz) |
| Starlette / Upload | uvicorn | 47 | 75.7 | 50.7 | 807.1 | [CSV](matched/star-uvicorn-upload-retry11-47.csv.gz) |
| Starlette / Upload | granian | 26 | 86.9 | 90.2 | 1019.1 | [CSV](matched/star-granian-upload-3-26.csv.gz) |
| Starlette / Upload | hypercorn | 13 | 99.3 | 89.4 | 1017.2 | [CSV](matched/star-hypercorn-upload-retry4-13.csv.gz) |
| Starlette / Stream | pulse | 36 | 99.5 | 45.5 | 501.2 | [CSV](matched/star-pulse-stream-retry5-36.csv.gz) |
| Starlette / Stream | uvicorn | 15 | 99.5 | 50.9 | 804.0 | [CSV](matched/star-uvicorn-stream-2-15.csv.gz) |
| Starlette / Stream | granian | 13 | 99.7 | 84.6 | 890.7 | [CSV](matched/star-granian-stream-retry3-13.csv.gz) |
| Starlette / Stream | hypercorn | 6 | 99.7 | 89.4 | 1385.0 | [CSV](matched/star-hypercorn-stream-3-6.csv.gz) |
| Starlette / Delayed I/O | pulse | 23 | 64.2 | 45.7 | 850.2 | [CSV](matched/star-pulse-delay-5-23.csv.gz) |
| Starlette / Delayed I/O | uvicorn | 23 | 59.6 | 50.9 | 804.0 | [CSV](matched/star-uvicorn-delay-3-23.csv.gz) |
| Starlette / Delayed I/O | granian | 22 | 49.2 | 89.0 | 1019.1 | [CSV](matched/star-granian-delay-3-22.csv.gz) |
| Starlette / Delayed I/O | hypercorn | 6 | 42.1 | 89.4 | 1385.0 | [CSV](matched/star-hypercorn-delay-3-6.csv.gz) |
| Starlette / Mixed | pulse | 16 | 74.5 | 45.7 | 850.2 | [CSV](matched/star-pulse-mixed-0-16.csv.gz) |
| Starlette / Mixed | uvicorn | 20 | 95.9 | 50.9 | 804.0 | [CSV](matched/star-uvicorn-mixed-2-20.csv.gz) |
| Starlette / Mixed | granian | 16 | 95.8 | 85.5 | 890.7 | [CSV](matched/star-granian-mixed-retry0-16.csv.gz) |
| Starlette / Mixed | hypercorn | 6 | 84.3 | 89.5 | 1385.0 | [CSV](matched/star-hypercorn-mixed-2-6.csv.gz) |
| FastAPI / JSON | pulse | 46 | 95.7 | 45.5 | 548.2 | [CSV](matched/fast-pulse-json-1-46.csv.gz) |
| FastAPI / JSON | uvicorn | 41 | 94.8 | 50.1 | 949.3 | [CSV](matched/fast-uvicorn-json-4-41.csv.gz) |
| FastAPI / JSON | granian | 34 | 92.6 | 83.8 | 793.8 | [CSV](matched/fast-granian-json-retry2-34.csv.gz) |
| FastAPI / JSON | hypercorn | 16 | 99.6 | 87.7 | 1499.1 | [CSV](matched/fast-hypercorn-json-0-16.csv.gz) |
| FastAPI / Upload | pulse | 55 | 93.1 | 47.0 | 548.2 | [CSV](matched/fast-pulse-upload-4-55.csv.gz) |
| FastAPI / Upload | uvicorn | 22 | 89.5 | 50.7 | 949.3 | [CSV](matched/fast-uvicorn-upload-1-22.csv.gz) |
| FastAPI / Upload | granian | 15 | 100.3 | 90.9 | 793.8 | [CSV](matched/fast-granian-upload-retry1-15.csv.gz) |
| FastAPI / Upload | hypercorn | 8 | 100.7 | 88.5 | 1499.1 | [CSV](matched/fast-hypercorn-upload-2-8.csv.gz) |
| FastAPI / Stream | pulse | 11 | 95.6 | 47.1 | 548.2 | [CSV](matched/fast-pulse-stream-3-11.csv.gz) |
| FastAPI / Stream | uvicorn | 12 | 100.2 | 51.1 | 949.3 | [CSV](matched/fast-uvicorn-stream-3-12.csv.gz) |
| FastAPI / Stream | granian | 9 | 97.4 | 85.7 | 956.7 | [CSV](matched/fast-granian-stream-3-9.csv.gz) |
| FastAPI / Stream | hypercorn | 3 | 99.7 | 88.2 | 1499.1 | [CSV](matched/fast-hypercorn-stream-2-3.csv.gz) |
| FastAPI / Delayed I/O | pulse | 15 | 65.8 | 47.1 | 548.2 | [CSV](matched/fast-pulse-delay-4-15.csv.gz) |
| FastAPI / Delayed I/O | uvicorn | 20 | 66.6 | 50.2 | 970.1 | [CSV](matched/fast-uvicorn-delay-retry1-20.csv.gz) |
| FastAPI / Delayed I/O | granian | 12 | 54.7 | 83.3 | 793.8 | [CSV](matched/fast-granian-delay-retry7-12.csv.gz) |
| FastAPI / Delayed I/O | hypercorn | 5 | 56.1 | 88.2 | 1499.1 | [CSV](matched/fast-hypercorn-delay-4-5.csv.gz) |
| FastAPI / Mixed | pulse | 12 | 89.8 | 47.1 | 548.2 | [CSV](matched/fast-pulse-mixed-1-12.csv.gz) |
| FastAPI / Mixed | uvicorn | 12 | 92.7 | 51.1 | 949.3 | [CSV](matched/fast-uvicorn-mixed-3-12.csv.gz) |
| FastAPI / Mixed | granian | 17 | 100.3 | 86.9 | 956.7 | [CSV](matched/fast-granian-mixed-2-17.csv.gz) |
| FastAPI / Mixed | hypercorn | 4 | 75.0 | 88.4 | 1499.1 | [CSV](matched/fast-hypercorn-mixed-2-4.csv.gz) |

## Soak

The [120-second FastAPI soak](soak.json) completed 345,226 validated mixed responses with 24 clients. The final recorded sample had 37 open descriptors. The soak is separate from both performance comparisons.

## Worker profiles

Self time recorded under the CPython extension dispatch entry, in microseconds per verified Starlette request. Includes native calls that the profiler cannot separate. Attribution changes with the event loop and parser. These figures are diagnostic only.

| Workload | Released wheel | Pilot | Candidate wheel |
|---|---:|---:|---:|
| JSON | 192.1 | 76.9 | 88.8 |
| Upload | 287.4 | 147.9 | 129.1 |
| Stream | 322.8 | 217.3 | 225.2 |
| Mixed | 216.6 | 128.8 | 138.8 |
