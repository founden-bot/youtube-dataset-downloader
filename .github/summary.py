"""online/summary.csv from the lists beside it: a row for each list, with the day it was asked."""

import csv
import datetime
from collections import Counter
from pathlib import Path

folder = Path("online")
summary = folder / "summary.csv"
rows = {row["list"]: row for row in csv.DictReader(summary.open())} if summary.exists() else {}
for file in sorted(folder.glob("*.csv")):
    if file == summary:
        continue
    states = Counter(row["state"] for row in csv.DictReader(file.open()))
    asked = sum(states.values())
    found = {name: str(states[name]) for name in ("online", "private", "removed", "unknown")}
    before = rows.get(file.stem, {})
    if any(before.get(name) != count for name, count in found.items()):
        rows[file.stem] = {"list": file.stem, "asked_on": str(datetime.date.today()), "videos": str(asked), **found}
with summary.open("w", newline="") as out:
    writer = csv.DictWriter(out, ["list", "asked_on", "videos", "online", "private", "removed", "unknown"])
    writer.writeheader()
    writer.writerows(rows[name] for name in sorted(rows))
