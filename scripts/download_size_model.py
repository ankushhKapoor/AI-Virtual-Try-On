"""Download the size model (Multi-HMR 2, 1.6 GB) from NAVER LABS Europe.

Run:  uv run python scripts/download_size_model.py

Licence: non-commercial use only (https://github.com/naver/multi-hmr2).
The server limits each connection, so the file is fetched in parallel pieces.
Re-run the command to resume an interrupted download.
"""
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

URL = "https://download.europe.naverlabs.com/ComputerVision/MultiHMR/multihmr2.pt"
SIZE = 1_613_132_154
CONNECTIONS = 16
CHUNK = 8 * 1024 * 1024
DEST = Path(__file__).resolve().parent.parent / "models" / "size" / "multihmr2.pt"
PARTS = DEST.parent / "parts"


def fetch(start):
    end = min(start + CHUNK, SIZE) - 1
    part = PARTS / f"{start:012d}"
    for attempt in range(20):
        have = part.stat().st_size if part.exists() else 0
        if have == end - start + 1:
            return
        try:
            request = urllib.request.Request(URL, headers={"Range": f"bytes={start + have}-{end}"})
            with urllib.request.urlopen(request, timeout=60) as response, open(part, "ab") as out:
                if response.status != 206:
                    raise RuntimeError(f"expected partial content, got {response.status}")
                while block := response.read(64 * 1024):
                    out.write(block)
        except Exception as error:
            print(f"retry {attempt + 1} at byte {start}: {error}", flush=True)
            time.sleep(5)
    raise RuntimeError(f"could not download the piece at byte {start}")


def main():
    if DEST.exists() and DEST.stat().st_size == SIZE:
        print(f"Already downloaded: {DEST}")
        return
    PARTS.mkdir(parents=True, exist_ok=True)
    starts = range(0, SIZE, CHUNK)
    with ThreadPoolExecutor(CONNECTIONS) as pool:
        for count, _ in enumerate(pool.map(fetch, starts), 1):
            if count % 10 == 0 or count == len(starts):
                print(f"{count}/{len(starts)} pieces", flush=True)

    joined = DEST.with_suffix(".joining")
    with open(joined, "wb") as out:
        for start in starts:
            out.write((PARTS / f"{start:012d}").read_bytes())
    if joined.stat().st_size != SIZE:
        sys.exit(f"Downloaded size is wrong; delete {DEST.parent} and retry.")
    joined.replace(DEST)
    for part in PARTS.iterdir():
        part.unlink()
    PARTS.rmdir()
    print(f"Saved {DEST}")


if __name__ == "__main__":
    main()
