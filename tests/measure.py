"""The same clips asked for on this machine twice: from YouTube alone, then with the API behind it. Run by hand on a cloud
server (.github/workflows/measure.yml); it uses the credits of SUPRSONIC_API_KEY."""

import csv
import os
import subprocess
import sys
import time
from pathlib import Path


def run(out, *options):
    began = time.monotonic()
    subprocess.run([sys.executable, "-m", "youtube_dataset_downloader", "vggsound", "--split", "test", "--sample", "12", "-o", out,
                    *options])
    with open(f"{out}/clips.csv", newline="") as file:
        return list(csv.DictReader(file)), time.monotonic() - began


lines = ["| | Clips | Credits | Seconds |", "|---|---|---|---|"]
for name, out, options in (("From YouTube alone", "alone", ["--free-only"]), ("With a key", "helped", ["--max-credits", "40"])):
    rows, took = run(out, *options)
    saved = [row for row in rows if row["status"] == "done"]
    lines.append(f"| {name} | {len(saved)} of {len(rows)} | {sum(int(row.get('credits') or 0) for row in rows)} | {took:.0f} |")
print("\n".join(lines))
if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
    Path(summary).write_text("\n".join(lines))
