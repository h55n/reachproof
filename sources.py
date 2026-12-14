"""Fetch the exact pinned source of each flagged package, locally, from the public registries."""
from __future__ import annotations
import glob, os, subprocess, sys, tarfile, zipfile

from paths import VENDOR

def _safe_extract_tar(path: str, dest: str) -> None:
    with tarfile.open(path) as tf:
        members = [m for m in tf.getmembers() if m.isfile() or m.isdir()]
        for m in members:
            if m.name.startswith("/") or ".." in m.name.split("/"):
                raise RuntimeError(f"unsafe path in {path}: {m.name}")
        tf.extractall(dest, members=members)

def fetch_sdist(eco: str, name: str, version: str, python: str | None = None) -> str | None:
    """Download and extract one package version's source; returns the extracted directory."""
    out = os.path.join(VENDOR, f"{eco.lower()}-{name.replace('/', '__')}-{version}")
    if os.path.isdir(out) and os.listdir(out):
        return out
    os.makedirs(out, exist_ok=True)
    tmp = os.path.join(VENDOR, "_dl")
    os.makedirs(tmp, exist_ok=True)
    py = python or sys.executable
    if eco == "PyPI":
        cmd = [py, "-m", "pip", "download", "-q", "--no-deps", "--no-binary", ":all:",
               f"{name}=={version}", "-d", tmp]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"  ! sdist unavailable for {name}=={version}: {r.stderr.strip().splitlines()[-1][:120]}")
            return None
        cands = [p for p in glob.glob(os.path.join(tmp, f"{name.replace('-','_')}*")) + glob.glob(os.path.join(tmp, "*"))
                 if os.path.basename(p).lower().startswith(name.replace("-", "_").lower()[:6])]
    else:
        r = subprocess.run(["npm", "pack", f"{name}@{version}", "--pack-destination", tmp],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(f"  ! npm tarball unavailable for {name}@{version}")
            return None
        cands = glob.glob(os.path.join(tmp, "*.tgz"))
    if not cands:
        return None
    archive = max(cands, key=os.path.getmtime)
    if archive.endswith((".tar.gz", ".tgz")):
        _safe_extract_tar(archive, out)
    elif archive.endswith(".zip"):
        zipfile.ZipFile(archive).extractall(out)
    else:
        return None
    for stale in glob.glob(os.path.join(tmp, "*")):
        os.remove(stale)
    return out
