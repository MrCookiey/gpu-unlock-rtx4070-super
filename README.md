# RTX 4070 SUPER — Windows GPU Unlock experiment

An independently maintained **reference build kit** for testing an experimental
GPU compute optimization on a specific RTX 4070 SUPER configuration. It documents
a successful single-monitor and later dual-monitor trial on Windows, records
reproducible matrix-multiply benchmarks, and includes a conservative display-child
compatibility patch. This is a source-only repository, not a general-purpose
installer or a replacement NVIDIA driver.

> **Experimental UEFI software.** A successful trial on one PC is not a guarantee
> of compatibility or stability on another. This can cause display loss, boot
> problems, driver errors, crashes, or data loss. Do not use it on computers you
> do not own or administer. Keep an independent recovery path and backups.
> Use a standard Windows boot for games; no game or anti-cheat compatibility is
> asserted. The repository does not supply firmware binaries, signing keys,
> credentials, or a procedure to evade game security.

## Tested reference configuration

| Component | Reference |
|---|---|
| GPU | ASUS NVIDIA GeForce RTX 4070 SUPER, PCI 10de:2783, subsystem 1043:896e |
| GPU memory | 12 GB dedicated; unchanged |
| VBIOS | 95.04.69.00.90 |
| CPU / system RAM | Ryzen 7 5700X3D / 32 GB DDR4 |
| Mainboard / BIOS | ASUS ROG STRIX B450-F GAMING / 6102 |
| OS | Windows 11 Pro x64 |
| NVIDIA driver | 621.47 |
| PyTorch | 2.9.1+cu128 |
| Secure Boot | Reported enabled during validation |
| Power limit | 242 W, unchanged |

All identifiers above describe the **hardware model and software revision**, not
a personal machine serial number.

## Measured AI compute performance

4096 × 4096 GEMM, same PyTorch environment, measured on the reference PC.
Figures are empirical TFLOPS, not peak advertised theoretical throughput or game FPS.

| Workload | Locked | Initial unlock | Dual-monitor patch | Dual vs locked |
|---|---:|---:|---:|---:|
| FP16, FP32 accumulation | 73.9 | 99.3 | 99.2 | +34.2% |
| BF16, FP32 accumulation | 74.7 | 103.3 | 104.8 | +40.3% |
| FP16, FP16 accumulation | 107.8 | 108.0 | 108.2 | +0.4% |
| TF32 | 36.6 | 54.9 | 54.8 | +49.7% |
| FP32 | 24.5 | 24.8 | 24.7 | +0.8% |

Numeric fingerprints matched across the runs. The shorter dual-monitor test
peaked at 73 °C; the earlier full 8192-size benchmark reached 88 °C. No added
VRAM or increased power limit is claimed. See [benchmark details](docs/benchmarks.md).

## Project contents

- `BUILD.cmd` / `build_only.py`: build-only pinned source helper, validates the
  compiler and every source blob. Does not install or reboot.
- `source-manifest.json`: exact source revision blob hashes and sizes.
- `BUILD-DUAL.cmd` / `dual_build.py`: independent dual-monitor reference build;
  reuses the verified source and compiler archives from the original run.
- `dual_ownership.c` / `ownership.patch`: strict inactive-display-child
  adaptation; existing active-output checks are retained.
- `CHECK-MODES.cmd` / `GPU-MODES.cmd` / `gpu_modes.ps1`: reference console
  boot-mode selector. Checks the exact validated USB binary, hardware, installer,
  MOK status and firmware entry. Normal Windows is the default; experimental AI
  mode is requested for one boot only, after confirmation.
- `tests/test_inactive_child.py`: host-only synthetic C function checks.

## Build-only procedure

1. Download or clone this repository into a **new** local directory. For the
   mode-selector reference, the expected directory name is
   `RTX4070_SUPER_SecureBoot_BuildKit` on the Windows Desktop.
2. Install Python 3.11+ (the original reference used 3.12).
3. On the exact reference system, run `BUILD.cmd` with an ordinary user account.
   It fetches the pinned public source archive and official Zig 0.15.2 compiler,
   verifies them, and creates an independent build report.
4. On the matching verified original reference build, run `BUILD-DUAL.cmd`.
   This checks the known base EFI and both archives, uses a fresh source copy,
   and writes a new report under `dual-monitor-runs`.
5. Review the build report and delta before considering any separate deployment.
   These scripts do not install, enroll keys or restart. They intentionally
   reject configurations or hashes outside the validated reference.

The public version removes the original user's name and fixed local firmware
entry GUID and fixes the original helper's local Authenticode manifest field.
The revised public helper files are not byte-identical to the private reference
kit. Do **not** replace individual files in an existing validated kit: keep the
versions together. Build outputs can differ across toolchains or setups, and the
reference launcher refuses a different EFI hash. No installer or firmware
download aside from the build helper's verified upstream input is included here.

## Validation and limitations

The dual-display patch was exercised in a real reference boot: the previously
rejected display-child record was accepted by the new strict inactive check,
the boot log ended with status 0 and clean handoff, and NVIDIA-SMI responded in
Windows. The shorter benchmark reproduced the single-monitor unlock throughput.
This does not establish compatibility with every monitor topology or validate
long-duration stability. Physical display visibility must be confirmed by the
operator. The original machine-specific launcher preflight passed; actual
mode-switching through the launcher and the public generalized entry discovery
are not independently tested on Windows.

For a host-only mock test, run:

```sh
python3 tests/test_inactive_child.py
```

Requires GCC; tests do not access GPU registers or UEFI services.

## Upstream and licensing

This is not the official GPU Unlock project and is not affiliated with NVIDIA.

- Original project: [zagitta/gpu-unlock](https://github.com/zagitta/gpu-unlock)
- Windows port: [Zihao-Wu06/gpu-unlock-for-windows](https://github.com/Zihao-Wu06/gpu-unlock-for-windows)
- Pinned source: [Parideboy/gpu-unlock-for-windows, 2ffc3b0](https://github.com/Parideboy/gpu-unlock-for-windows/tree/2ffc3b0039d0e8cfc33d68e7f48dbfbd52e829f8)
- Reference secure-boot integration: [Windows port PR #39](https://github.com/Zihao-Wu06/gpu-unlock-for-windows/pull/39)
- Inactive display-child idea: [Windows port PR #4](https://github.com/Zihao-Wu06/gpu-unlock-for-windows/pull/4), by lincolnp-oss; this repository's narrower adaptation retains stricter checks.

GPL-2.0-only for the derivative source in this repository; see [LICENSE](LICENSE).
The upstream fetched source and its separately licensed components retain
their own notices and licenses. No proprietary NVIDIA firmware, boot binaries,
or shim binaries are committed.
