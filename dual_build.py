"""Dual-monitor experiment: local compilation only; never installs or boots."""
from __future__ import annotations
import hashlib
import json
import platform
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

BASE = Path(__file__).resolve().parent
COMMIT = "2ffc3b0039d0e8cfc33d68e7f48dbfbd52e829f8"
OLD_EFI = "5926c64385d733b9d10cbbefecbf73cea7b43693dce7d012393cb588b1e70b29"
OLD_AUTH = "e806c3db40fbbaca013c2cb034c9b46404ac9d7e36f582d11c5adfe78318653f"
OLD_BLOB = "4a6d8ef24b7c4c733fb01a25d5e3713ff88bed50"
NEW_SHA = "771a59c0d5e5122226833542284afb9c82a441dce8fff71d861c7c74947ae247"
PATCH_SHA = "9bd6aeea2ecfac3c55b2d7ec606ffdd7f2249209031fd50df58b3272f7320fa1"
HELPER_SHA = "531d322786396cbfae1a5c751e84811608f96f83981b3ce82b6c8cbe22236422"
MANIFEST_SHA = "32f343a4f9a0c8db174753c0aa1a6e6579173757ecc4f30d98b636a5a394aa81"

def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def verify(path: Path, expected: str) -> None:
    if not path.is_file() or digest(path) != expected:
        raise ValueError(f"Missing or changed file: {path}")

def find_original() -> Path:
    for f in sorted((BASE / "build-runs").glob("run-*/BUILD-REPORT.json"),
                    key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            r = json.loads(f.read_text(encoding="utf-8-sig"))
            if (r.get("status"), r.get("source_commit"), r.get("efi_sha256"), r.get("authenticode_sha256")) != (
                "BUILT_NOT_INSTALLED", COMMIT, OLD_EFI, OLD_AUTH):
                continue
            verify(f.parent / "efi-build/EFI/BOOT/BOOTX64.EFI", OLD_EFI)
            if not all((f.parent / name).is_file() for name in ("source.zip", "zig.zip")):
                continue
            return f.parent
        except (ValueError, OSError):
            continue
    raise ValueError("Original proven build and its source.zip / zig.zip were not found. Keep your original build-runs folder.")

def main() -> None:
    if sys.version_info < (3, 11) or platform.system() != "Windows" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise ValueError("Use the existing 64-bit Windows PC with Python 3.11 or newer.")
    # Verify the existing helper before importing it.
    verify(BASE / "build_only.py", HELPER_SHA)
    verify(BASE / "source-manifest.json", MANIFEST_SHA)
    verify(BASE / "dual_ownership.c", NEW_SHA)
    verify(BASE / "ownership.patch", PATCH_SHA)
    import build_only as original
    profile = original.read_gpu()
    old = find_original()
    print("Matched original successful build:", old, flush=True)
    print("Matched GPU:", json.dumps(profile), flush=True)
    print("BUILD ONLY - no USB writes, installation, keys, boot changes or reboot.", flush=True)
    root = BASE / "dual-monitor-runs"
    root.mkdir(exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="run-", dir=root))
    print("New independent build:", run, flush=True)
    stage = run / "review-source"
    original.extract_source(old / "source.zip", stage, original.source_manifest())
    target = stage / "efi/windows/uefi/ownership.c"
    if original.git_blob_sha(target.read_bytes()) != OLD_BLOB:
        raise ValueError("Base ownership.c differs from expected revision")
    shutil.copyfile(BASE / "dual_ownership.c", target)
    verify(target, NEW_SHA)
    print("Applied the strict inactive-display-child adaptation.", flush=True)
    zig = original.extract_zig(old / "zig.zip", run / "compiler")
    version = subprocess.check_output([str(zig), "version"], text=True, timeout=30).strip()
    if version != "0.15.2":
        raise ValueError(f"Unexpected Zig version: {version}")
    out = run / "efi-build"
    subprocess.run([sys.executable, str(stage / "efi/windows/build.py"), "generic",
                    "--zig", str(zig), "--output", str(out)], cwd=stage / "efi", check=True)
    report_path = original.verify_build(stage, out, version, profile)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report["efi_sha256"] == OLD_EFI:
        raise ValueError("Unexpected unchanged EFI binary")
    manifest_path = stage / "installer/payload/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    # Ensure the Authenticode hash matches the new local build.
    manifest["efi"]["authenticode_sha256"] = report["authenticode_sha256"]
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    report.update(variant="dual-monitor-strict", base_efi_sha256=OLD_EFI,
                  patch_sha256=PATCH_SHA, patched_ownership_sha256=NEW_SHA,
                  original_build_preserved=True, install_authorized=False)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("\nDUAL MONITOR BUILD SUCCEEDED. NOTHING WAS INSTALLED.", flush=True)
    print(f"Send this file for review: {report_path}", flush=True)
    print("New EFI SHA256:", report["efi_sha256"], flush=True)
    print("New Authenticode SHA256:", report["authenticode_sha256"], flush=True)
    print("Do not install or boot the new EFI yet.", flush=True)

if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print(f"BUILD STOPPED: {exc}", file=sys.stderr)
        print("Nothing installed. Send the error message.", file=sys.stderr)
        sys.exit(1)
