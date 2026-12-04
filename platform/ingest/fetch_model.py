#!/usr/bin/env python3
"""Download pinned model files from the Hugging Face Hub and verify their checksums. Stdlib only.

Used once, by the fetch-models service (the only container with internet access), to fill the
"models" volume that the offline embedding server reads. Every large (LFS) file is checked
against the SHA-256 the Hub publishes for that exact revision; a mismatch aborts.
Writes <dest>/FETCHED.json (repo, revision, files, sizes, checksums).

Replaces `hf download`, which stalled on the 2.3 GB weights file in this setup.

    python ingest/fetch_model.py BAAI/bge-m3 <revision> /models/bge-m3 config.json onnx/model.onnx ...
"""

import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

HUB = "https://huggingface.co"


def tree(repo, rev, folder=""):
    url = f"{HUB}/api/models/{repo}/tree/{rev}/{folder}".rstrip("/")
    with urllib.request.urlopen(url, timeout=60) as r:
        return {f["path"]: f for f in json.load(r) if f["type"] == "file"}


def download(url, target, size):
    """Resumable download into target (via a .part file)."""
    part = target.with_suffix(target.suffix + ".part")
    done = part.stat().st_size if part.exists() else 0
    if done < size:
        req = urllib.request.Request(url, headers={"Range": f"bytes={done}-"} if done else {})
        with urllib.request.urlopen(req, timeout=60) as r, part.open("ab") as out:
            t0, last = time.time(), 0
            while chunk := r.read(1 << 20):
                out.write(chunk)
                done += len(chunk)
                if size > 50 << 20 and time.time() - last > 10:
                    last = time.time()
                    print(f"  {target.name}: {done >> 20}/{size >> 20} MB "
                          f"({(done >> 20) / max(1e-3, last - t0):.0f} MB/s)", flush=True)
    part.replace(target)


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def main():
    repo, rev, dest, files = sys.argv[1], sys.argv[2], Path(sys.argv[3]), sys.argv[4:]
    listing = {}
    for folder in sorted({str(Path(f).parent) for f in files}):
        listing |= tree(repo, rev, "" if folder == "." else folder)
    record = []
    for f in files:
        meta = listing.get(f)
        if meta is None:
            sys.exit(f"{f}: not in {repo}@{rev}")
        target = dest / f
        target.parent.mkdir(parents=True, exist_ok=True)
        expected = (meta.get("lfs") or {}).get("oid")
        if not (target.exists() and target.stat().st_size == meta["size"]):
            print(f"{f} ({meta['size'] >> 10} KB)", flush=True)
            download(f"{HUB}/{repo}/resolve/{rev}/{f}", target, meta["size"])
        if target.stat().st_size != meta["size"]:
            sys.exit(f"{f}: size {target.stat().st_size} != {meta['size']}")
        if expected and sha256(target) != expected:
            sys.exit(f"{f}: SHA-256 mismatch")
        record.append({"file": f, "size": meta["size"], "sha256": expected, "verified": bool(expected)})
    (dest / "FETCHED.json").write_text(json.dumps({"repo": repo, "revision": rev, "files": record}, indent=2) + "\n")
    print(f"{len(record)} files in {dest}; {sum(r['verified'] for r in record)} large files SHA-256 verified")


if __name__ == "__main__":
    main()
