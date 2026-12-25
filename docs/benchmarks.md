# Benchmark evidence

Reference single-system measurement, RTX 4070 SUPER / Windows 11 / PyTorch
2.9.1+cu128, CUDA runtime 12.8, driver 621.47. The upstream benchmark
`tools/bench_gemm.py` was used; the dual-monitor run used a local copy limited to
4096 so thermal load was shorter.

## 4096 × 4096

| Workload | Locked TFLOPS | Initial unlock TFLOPS | Dual patch TFLOPS | Dual GPU MHz | Dual watts | Dual °C |
|---|---:|---:|---:|---:|---:|---:|
| FP16 FP32 acc | 73.9 | 99.3 | 99.2 | 1965 | 242 | 63 |
| BF16 FP32 acc | 74.7 | 103.3 | 104.8 | 2055 | 242 | 64 |
| FP16 FP16 acc | 107.8 | 108.0 | 108.2 | 2085 | 241 | 66 |
| TF32 | 36.6 | 54.9 | 54.8 | 2130 | 242 | 67 |
| FP32 | 24.5 | 24.8 | 24.7 | 2400 | 242 | 73 |

Earlier full run at 8192 × 8192 (not rerun after dual-display change):

| Workload | Locked TFLOPS | Initial unlocked TFLOPS |
|---|---:|---:|
| FP16 FP32 acc | 75.4 | 116.3 |
| BF16 FP32 acc | 76.3 | 124.1 |
| TF32 | 37.8 | 55.3 |
| FP32 | 21.5 | 21.9 |

## Numeric verification

The numeric check used the same seeded inputs. Identical fingerprints and
errors vs FP64 were reported for locked, initially unlocked and dual-monitor
patched runs.

| Type | Truncated SHA-256 | Max absolute error vs FP64 |
|---|---|---:|
| FP16 | c3f1ddd25edb519c | 0.09166 |
| BF16 | de50264f2f575a74 | 0.91777 |
| TF32 | 37a650eedc71299c | 0.04716 |

These are compute microbenchmarks, not measurements of a specific AI model
or games. Clock, thermal state, and power may affect reproducibility. Power
limit stayed 242 W, BAR1 256 MiB, PCIe maximum Gen3 x16 on this system.

## Firmware handoff evidence

The prior dual-display trial was stopped at ownership with EFI_UNSUPPORTED.
On the updated build the inactive display child passed the added check,
then the log reported a successful final status, attempted=1,
driver_release=1, and clean=1. Register verification after GOP reconnection
was successful. The operating system's NVIDIA driver responded afterward.
The firmware log is not a substitute for Windows-side numerical validation.

Only summarized observations are included here; original logs, personal
paths and local boot identifiers are intentionally excluded.
