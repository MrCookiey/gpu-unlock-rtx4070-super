"""Build-only helper. Never installs, boots, or authorizes the EFI program."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

BASE = Path(__file__).resolve().parent
COMMIT = "2ffc3b0039d0e8cfc33d68e7f48dbfbd52e829f8"
REPO = "Parideboy/gpu-unlock-for-windows"
SOURCE_URL = f"https://github.com/{REPO}/archive/{COMMIT}.zip"
ZIG_URL = "https://ziglang.org/download/0.15.2/zig-x86_64-windows-0.15.2.zip"
ZIG_SHA = "3a0ed1e8799a2f8ce2a6e6290a9ff22e6906f8227865911fb7ddedc3cc14cb0c"
ZIG_SIZE = 92614574
EXPECTED = {"device_id": "0x278310de", "subsystem_id": "0x896e1043",
            "vbios": "95.04.69.00.90"}
ALLOWED_HOSTS = {"github.com", "codeload.github.com", "ziglang.org"}


def sha256_file(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hash_stream(f)


def hash_stream(f) -> str:
    h = hashlib.sha256()
    for part in iter(lambda: f.read(1024 * 1024), b""):
        h.update(part)
    return h.hexdigest()


def download(url: str, path: Path, maximum: int, expected_size: int | None = None) -> None:
    from urllib.parse import urlparse
    class SafeRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            dest = urlparse(newurl)
            if dest.scheme != "https" or dest.hostname not in ALLOWED_HOSTS:
                raise ValueError(f"Unexpected redirect: {dest.hostname}")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    opener = urllib.request.build_opener(SafeRedirect())
    print(f"Downloading {url}", flush=True)
    count = 0
    with opener.open(urllib.request.Request(url, headers={"User-Agent": "GPUUnlock-BuildOnly/1.0"}), timeout=120) as response:
        dest = urlparse(response.geturl())
        if dest.scheme != "https" or dest.hostname not in ALLOWED_HOSTS:
            raise ValueError("Unexpected download host")
        with path.open("xb") as target:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                count += len(chunk)
                if count > maximum:
                    raise ValueError("Download exceeds size limit")
                target.write(chunk)
    if expected_size is not None and count != expected_size:
        raise ValueError(f"Incorrect downloaded size: {count} vs {expected_size}")


def source_manifest() -> dict[str, dict]:
    m = json.loads((BASE / "source-manifest.json").read_text(encoding="utf-8"))
    if m["commit"] != COMMIT or m["repository"] != REPO:
        raise ValueError("Wrong source manifest identity")
    out = {}
    for entry in m["blobs"]:
        rel = entry["path"]
        if rel in out or not re.fullmatch(r"[0-9a-f]{40}", entry["sha"]) or entry["size"] < 0:
            raise ValueError("Invalid source manifest entry")
        out[rel] = entry
    if len(out) != 146:
        raise ValueError("Unexpected manifest file count")
    return out


def safe_parts(info: zipfile.ZipInfo) -> tuple[str, ...]:
    name = info.filename
    if "\\" in name or name.startswith("/") or "\x00" in name:
        raise ValueError(f"Unsafe archive name: {name!r}")
    parts = tuple(name.rstrip("/").split("/"))
    if any(p in ("", ".", "..") or ":" in p or p.endswith((" ", ".")) for p in parts):
        raise ValueError(f"Unsafe archive component: {name!r}")
    kind = (info.external_attr >> 16) & 0o170000
    if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
        raise ValueError(f"Unsupported archive member: {name!r}")
    if any(ord(c) < 32 or c in '<>"|?*' for c in name):
        raise ValueError(f"Invalid archive member name: {name!r}")
    return parts


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def extract_source(archive: Path, destination: Path, manifest: dict[str, dict]) -> None:
    destination.mkdir()
    seen, seen_folded, roots = set(), set(), set()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            parts = safe_parts(info)
            roots.add(parts[0])
            if info.is_dir():
                continue
            rel = "/".join(parts[1:])
            if rel not in manifest or rel in seen or rel.casefold() in seen_folded:
                raise ValueError(f"Unexpected or duplicate source file: {rel}")
            expected = manifest[rel]
            if info.file_size != expected["size"]:
                raise ValueError(f"Incorrect source file size: {rel}")
            data = z.read(info)
            if git_blob_sha(data) != expected["sha"]:
                raise ValueError(f"Git blob hash mismatch: {rel}")
            target = destination.joinpath(*parts[1:])
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as f:
                f.write(data)
            seen.add(rel)
            seen_folded.add(rel.casefold())
    if len(roots) != 1 or seen != manifest.keys():
        raise ValueError("Incomplete source archive")
    print(f"Verified all {len(seen)} Git blob hashes against the pinned source manifest.", flush=True)


def extract_zig(archive: Path, destination: Path) -> Path:
    if archive.stat().st_size != ZIG_SIZE or sha256_file(archive) != ZIG_SHA:
        raise ValueError("Zig archive size or official SHA-256 mismatch")
    destination.mkdir()
    with zipfile.ZipFile(archive) as z:
        if sum(i.file_size for i in z.infolist()) > 900 * 1024 * 1024:
            raise ValueError("Unexpected compiler archive expansion size")
        seen = set()
        for info in z.infolist():
            parts = safe_parts(info)
            if parts[0] != "zig-x86_64-windows-0.15.2":
                raise ValueError("Unexpected Zig archive root")
            if info.is_dir():
                continue
            rel = "/".join(parts).casefold()
            if rel in seen:
                raise ValueError("Duplicate compiler archive member")
            seen.add(rel)
            target = destination.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
    exe = destination / "zig-x86_64-windows-0.15.2" / "zig.exe"
    if not exe.is_file():
        raise ValueError("Verified archive lacks zig.exe")
    return exe


def parse_gpu(text: str) -> dict:
    rows = list(csv.reader(io.StringIO(text), skipinitialspace=True))
    rows = [[x.strip() for x in row] for row in rows if row]
    if len(rows) != 1 or len(rows[0]) != 5:
        raise ValueError("Expected exactly one NVIDIA GPU and five query fields")
    name, device, subsystem, vbios, memory = rows[0]
    profile = {"name": name, "device_id": device.lower(), "subsystem_id": subsystem.lower(),
               "vbios": vbios, "memory_mib": int(memory)}
    if "RTX 4070 SUPER" not in name or any(profile[k] != v for k, v in EXPECTED.items()):
        raise ValueError(f"Detected GPU differs from the recorded reference GPU profile: {profile}")
    if not 12160 <= profile["memory_mib"] <= 12288:
        raise ValueError(f"VRAM outside the upstream EFI acceptance range: {profile['memory_mib']}")
    return profile


def read_gpu() -> dict:
    nvidia = shutil.which("nvidia-smi")
    if not nvidia:
        raise ValueError("nvidia-smi was not found; verify the installed NVIDIA driver")
    text = subprocess.check_output([nvidia, "--query-gpu=name,pci.device_id,pci.sub_device_id,vbios_version,memory.total",
                                    "--format=csv,noheader,nounits"], text=True, timeout=30)
    return parse_gpu(text)


def verify_build(stage: Path, out: Path, zig_version: str, profile: dict) -> Path:
    image = out / "EFI" / "BOOT" / "BOOTX64.EFI"
    report = json.loads((out / "build-result.json").read_text(encoding="utf-8"))
    actual = sha256_file(image)
    if report.get("sha256") != actual or report.get("size") != image.stat().st_size:
        raise ValueError("Build report does not match the produced EFI")
    if (report.get("mode") != "generic" or report.get("subsystem") != "EFI_APPLICATION"
            or report.get("machine") != "AMD64" or report.get("imports") is not False
            or report.get("relocations") is not True or report.get("zig_version") != zig_version
            or report.get("hardware_tested") is not False
            or not re.fullmatch(r"[0-9a-f]{64}", report.get("authenticode_sha256", ""))):
        raise ValueError("Unexpected build metadata")
    payload = stage / "installer" / "payload"
    manifest_file = payload / "manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    for f in manifest["shim"]["files"]:
        p = payload / f["file"]
        if p.stat().st_size != f["size"] or sha256_file(p) != f["sha256"]:
            raise ValueError("Bundled shim verification failed")
    # Modify ONLY the new local source copy, never the existing installation.
    shutil.copyfile(image, payload / "gpuunlock.efi")
    manifest["efi"]["size"] = image.stat().st_size
    manifest["efi"]["sha256"] = actual
    manifest["efi"]["authenticode_sha256"] = report["authenticode_sha256"]
    manifest_file.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    result = out.parent / "BUILD-REPORT.json"
    result.write_text(json.dumps({"status": "BUILT_NOT_INSTALLED", "source_commit": COMMIT,
                                  "local_gpu": profile, "zig_version": zig_version,
                                  "efi_sha256": actual, "authenticode_sha256": report["authenticode_sha256"],
                                  "efi_size": image.stat().st_size, "source_blob_count": 146,
                                  "hardware_tested": False, "secure_boot_tested": False,
                                  "boot_configuration_modified": False}, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    if sys.version_info < (3, 10):
        raise ValueError("Python 3.10 or newer is required")
    if platform.system() != "Windows" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise ValueError("This helper targets 64-bit Windows on the recorded PC")
    profile = read_gpu()
    print("Matched local GPU:", json.dumps(profile, indent=2), flush=True)
    print("BUILD ONLY: No administrator access, installation, firmware settings, keys, or reboot.", flush=True)
    runs = BASE / "build-runs"
    runs.mkdir(exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="run-", dir=runs))
    print(f"Working directory: {run}", flush=True)
    source_zip = run / "source.zip"
    download(SOURCE_URL, source_zip, 30 * 1024 * 1024)
    stage = run / "review-source"
    extract_source(source_zip, stage, source_manifest())
    zig_zip = run / "zig.zip"
    download(ZIG_URL, zig_zip, ZIG_SIZE, ZIG_SIZE)
    zig = extract_zig(zig_zip, run / "compiler")
    print("Verified Zig SHA-256 against the official release index.", flush=True)
    zig_version = subprocess.check_output([str(zig), "version"], text=True, timeout=30).strip()
    if zig_version != "0.15.2":
        raise ValueError(f"Unexpected Zig version {zig_version}")
    out = run / "efi-build"
    subprocess.run([sys.executable, str(stage / "efi" / "windows" / "build.py"), "generic",
                    "--zig", str(zig), "--output", str(out)], cwd=stage / "efi", check=True)
    result = verify_build(stage, out, zig_version, profile)
    print("\nBUILD SUCCEEDED. NOTHING WAS INSTALLED.", flush=True)
    print(f"Send only this file back for review: {result}", flush=True)
    print("Do not run the installer or boot the EFI yet.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as e:
        print(f"\nBUILD STOPPED: {e}", file=sys.stderr)
        print("Nothing was installed. Send the error text for troubleshooting.", file=sys.stderr)
        sys.exit(1)
