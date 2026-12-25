"""What a dataset's list says: which seconds of which YouTube video, and the words that go with them.

The public video datasets are lists, not videos. Each writes its list in its own way: AudioSet as rows of id, start, end
and labels under a comment line, VGGSound as rows of id, start, label and split without a heading, Kinetics as a CSV with
headings, YouCook2 and ActivityNet as JSON, Panda-70M as rows that hold several parts each. `parse` reads all of them and
any list of your own that names a video and its seconds; `load` also fetches the official list of a dataset in DATASETS.
"""

from __future__ import annotations

import ast
import csv
import io
import json
import os
import re
import sys
import tarfile
import urllib.request
import zipfile
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

_AUDIOSET = "https://storage.googleapis.com/us_audioset/youtube_corpus/v1/csv/"
_KINETICS = "https://s3.amazonaws.com/kinetics/"
_PANDA = "https://huggingface.co/datasets/multimodalart/panda-70m/resolve/main/data/"
# The lists that are fetched by name, each from where its makers (for Panda-70M, a copy of their file) keep it.
DATASETS = {
    "audioset-eval": _AUDIOSET + "eval_segments.csv",
    "audioset-balanced": _AUDIOSET + "balanced_train_segments.csv",
    "audioset-unbalanced": _AUDIOSET + "unbalanced_train_segments.csv",
    "vggsound": "https://www.robots.ox.ac.uk/~vgg/data/vggsound/vggsound.csv",
    "musiccaps": "https://huggingface.co/datasets/google/MusicCaps/resolve/main/musiccaps-public.csv",
    **{f"audiocaps-{split}": f"https://raw.githubusercontent.com/cdjkim/audiocaps/master/dataset/{split}.csv" for split in ("train", "val", "test")},
    **{f"kinetics-{name}-{split}": f"{_KINETICS}{folder}/annotations/{split}.csv"
       for name, folder in (("400", "400"), ("600", "600"), ("700", "700_2020")) for split in ("train", "val", "test")},
    "youcook2": "http://youcook2.eecs.umich.edu/static/YouCookII/youcookii_annotations_trainval.tar.gz",
    "youcook2-test": "http://youcook2.eecs.umich.edu/static/YouCookII/youcookii_annotations_test_segments_only.tar.gz",
    "activitynet-captions": "https://cs.stanford.edu/people/ranjaykrishna/densevid/captions.zip",
    "panda-70m-test": _PANDA + "test-00000-of-00000.csv",
    "panda-70m-val": _PANDA + "validation-00000-of-00000.csv",
}
_AUDIOSET_NAMES = _AUDIOSET + "class_labels_indices.csv"

# What a column is called in the lists read so far, in the order it is looked for. `columns` names any other.
VIDEO = ("youtube_id", "ytid", "video_id", "videoid", "yt_id", "youtubeid", "id", "url", "video_url", "youtube_url", "link", "video")
START = ("start_seconds", "time_start", "start_time", "start", "clip_start", "start_sec", "start_s", "begin", "from", "timestamp", "segment")
END = ("end_seconds", "time_end", "end_time", "end", "clip_end", "end_sec", "end_s", "stop", "to")
LABEL = ("label", "labels", "positive_labels", "caption", "sentence", "class", "category", "text", "description", "name")
SPLIT = ("split", "subset", "set")
OWN = ("clip_id", "clip_name", "video_id", "video")

_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_IN_LINK = re.compile(r"(?:[?&]v=|youtu\.be/|/(?:embed|shorts|live|v)/)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])")


@dataclass(frozen=True)
class Clip:
    """Seconds `start` to `end` of the YouTube video `video`. Without an end it is the whole video."""

    video: str
    start: float = 0.0
    end: float | None = None
    label: str = ""
    split: str = ""
    own: str = ""  # what the list itself calls the clip, where that is not the YouTube id: "video0" in MSR-VTT

    @property
    def link(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video}"

    @property
    def name(self) -> str:
        """The file's name without its ending: the list's own, else id_start_end, in seconds, as Kinetics names its clips."""
        return self.own or self.video if self.own or self.end is None else f"{self.video}_{_padded(self.start)}_{_padded(self.end)}"


def _padded(seconds: float) -> str:
    whole, _, rest = f"{seconds:.3f}".partition(".")
    return whole.zfill(6) + ("" if rest == "000" else "." + rest.rstrip("0"))


def video_id(said: object) -> str:
    """The id in what a list calls the video: the id itself, a link, or an id with a `v_` before it (ActivityNet)."""
    text = str(said or "").strip()
    if found := _IN_LINK.search(text):
        return found[1]
    text = text[2:] if text.startswith("v_") and len(text) == 13 else text
    return text if _ID.fullmatch(text) else ""


def seconds(said: object) -> float | None:
    """12, "12.5", "1:02:03.5" and "0:00:16.300" as seconds; None for anything else."""
    text = str(said if said is not None else "").strip()
    try:
        total = 0.0
        for part in text.split(":"):
            total = total * 60 + float(part)
    except ValueError:
        return None
    return total if text and total == total and 0 <= total < 10**6 else None


def _words(said: object) -> str:
    return "; ".join(map(str, said)) if isinstance(said, list) else str(said if said is not None else "").strip()


def _parts(said: object) -> list | None:
    """The list a cell holds as text: Panda-70M's "[['0:00:16.300', '0:00:32.566'], ...]"."""
    if isinstance(said, list):
        return said
    if isinstance(said, str) and said.lstrip().startswith("["):
        try:
            return list(ast.literal_eval(said.strip()))
        except (ValueError, SyntaxError):
            return None
    return None


def _clips(video: str, spans: list, labels: object, split: str) -> Iterator[Clip]:
    """One clip for each [start, end] of `spans`, with its own label where there is one each."""
    named = _parts(labels)
    for number, span in enumerate(spans):
        if isinstance(span, (list, tuple)) and len(span) >= 2:
            start, end = seconds(span[0]), seconds(span[1])
            if start is not None and end is not None:
                own = named[number] if named and len(named) == len(spans) else labels
                yield Clip(video, start, end, _words(own), split)


def _plain(name: object) -> str:
    return re.sub(r"[\s-]+", "_", str(name).strip().lower())


def _column(names: Iterable[str], wanted: tuple[str, ...], told: str | None) -> str | None:
    names = list(names)
    if told:
        if told not in names:
            raise ValueError(f"there is no column {told!r}; the list has {', '.join(names)}")
        return told
    plain = {_plain(name): name for name in reversed(names)}
    return next((plain[name] for name in wanted if name in plain), None)


def _of_rows(rows: Iterable[dict], columns: dict[str, str | None], length: float) -> Iterator[Clip]:
    found = named = None
    for row in rows:
        if found is None or not found[0] or found[0] not in row:
            found = [_column(row, wanted, columns.get(kind)) for kind, wanted in
                     (("video", VIDEO), ("start", START), ("end", END), ("label", LABEL), ("split", SPLIT))]
            # A list can hold both a name of its own and the link (MSR-VTT's "video0" beside a url): the one YouTube knows.
            if not columns.get("video") and not video_id(row.get(found[0] or "")):
                found[0] = next((name for name, value in row.items() if isinstance(value, str) and video_id(value)), None)
            named = _column(row, OWN, None)
        video, start, end, label, split = (row.get(name) if name else None for name in found)
        own = _words(row.get(named)) if named else ""
        own = "" if video_id(own) else re.sub(r"[^\w.-]+", "_", own)[:100].strip("._")
        if not (known := video_id(video)):
            continue
        if spans := _parts(start):
            pairs = spans if isinstance(spans[0], (list, tuple)) else (
                [spans] if end is None and len(spans) == 2 else list(zip(spans, _parts(end) or [])))
            yield from _clips(known, pairs, label, _words(split))
            continue
        begin, stop = seconds(start), seconds(end)
        if begin is not None and stop is None:
            stop = begin + length
        yield Clip(known, begin or 0.0, stop, _words(label), _words(split), own)


def _of_table(text: str, columns: dict[str, str | None], length: float) -> Iterator[Clip]:
    lines = [line for line in text.splitlines() if line.strip()]
    # AudioSet's heading is a comment, and its own column names stand in the last one.
    comments = [line for line in lines if line.startswith("#")]
    lines = [line for line in lines if not line.startswith("#")]
    if not lines:
        return
    tab = "\t" if "\t" in lines[0] else ","
    # A quoted caption can run over several lines, so the table is read from the text and not from its lines.
    body = text if not comments else "\n".join(lines)
    rows = csv.reader(io.StringIO(body), delimiter=tab, skipinitialspace=True)
    first = next((row for row in rows if row), [])
    # A heading can be as long as an id ("audiocap_id", "aspect_list"): a row that names the video's column is one.
    headed = any(_plain(cell) in VIDEO or cell in columns.values() for cell in first)
    if not headed and any(video_id(cell) for cell in first):  # no heading: the id, its seconds, its words, its split
        named = [name.strip() for name in comments[-1].lstrip("# ").split(tab)] if comments else []
        if len(named) == len(first):
            yield from _of_rows((dict(zip(named, row)) for row in _with(first, rows)), columns, length)
            return
        at = next(number for number, cell in enumerate(first) if video_id(cell))
        for row in _with(first, rows):
            if len(row) <= at or not (video := video_id(row[at])):
                continue
            rest = row[at + 1:]
            times = []
            while rest and len(times) < 2 and (value := seconds(rest[0])) is not None:
                times.append(value)
                rest.pop(0)
            end = times[1] if len(times) == 2 else times[0] + length if times else None
            split = rest.pop() if len(rest) > 1 else ""
            yield Clip(video, times[0] if times else 0.0, end, ", ".join(rest).strip(), split.strip())
        return
    yield from _of_rows((dict(zip(first, row)) for row in rows if row), columns, length)


def _with(first: list[str], rows: Iterable[list[str]]) -> Iterator[list[str]]:
    yield first
    yield from (row for row in rows if row)


def _of_json(data: object, columns: dict[str, str | None], length: float) -> Iterator[Clip]:
    if isinstance(data, dict):
        for inside in ("database", "videos", "annotations", "data", "clips"):  # YouCook2 and ActivityNet; MSR-VTT; others
            if isinstance(data.get(inside), (dict, list)) and not video_id(inside):
                yield from _of_json(data[inside], columns, length)
                return
        for key, value in data.items():
            video = video_id(key)
            if not video or not isinstance(value, dict):
                continue
            split = _words(value.get("subset") or value.get("split"))
            if isinstance(value.get("annotations"), list):
                for part in value["annotations"]:
                    yield from _clips(video, [part.get("segment") or []], part.get("sentence") or part.get("label"), split)
            elif spans := value.get("timestamps"):  # ActivityNet Captions
                yield from _clips(video, spans, value.get("sentences"), split)
            elif isinstance(value.get("start"), list):  # HowTo100M's captions
                yield from _clips(video, list(zip(value["start"], value.get("end") or [])), value.get("text"), split)
            else:
                yield from _of_rows([{**value, "youtube_id": video}], columns, length)
    elif isinstance(data, list):
        yield from _of_rows((row for row in data if isinstance(row, dict)), columns, length)


def parse(text: str, *, columns: dict[str, str | None] | None = None, length: float = 10.0) -> list[Clip]:
    """The clips in a list: CSV, TSV, JSON or a JSON object a line, each clip once and in the list's order.

    columns  what the list calls its columns where that is not recognised: {"video": ..., "start": ..., "end": ...,
             "label": ..., "split": ...}
    length   how long a clip is in a list that says only where it starts (10 seconds in VGGSound)
    """
    told, text = columns or {}, text.lstrip("\ufeff")
    clips: Iterable[Clip]
    if text.lstrip()[:1] in ("{", "["):
        try:
            data = json.loads(text)
        except ValueError:
            data = [json.loads(line) for line in text.splitlines() if line.strip()]
        clips = _of_json(data, told, length)
    else:
        clips = _of_table(text, told, length)
    # The same seconds of a video are one clip, also where the list describes them more than once (AudioCaps, five captions).
    said: dict[Clip, dict[str, None]] = {}
    for clip in clips:
        if clip.end is None or clip.end > clip.start:
            said.setdefault(replace(clip, label=""), {})[clip.label] = None
    kept = [replace(clip, label="; ".join(label for label in labels if label)) for clip, labels in said.items()]
    # A list's own name is a file's name only where it names one clip, not a video with several.
    times = Counter(clip.own for clip in kept if clip.own)
    return [clip if times[clip.own] < 2 else replace(clip, own="") for clip in kept]


def _unpacked(data: bytes) -> list[str]:
    """The lists in a downloaded file, itself or the .csv and .json files in the archive it is."""
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return [archive.read(name).decode("utf-8", "replace") for name in sorted(archive.namelist())
                    if name.endswith((".csv", ".json")) and not name.startswith("__MACOSX") and "_ids" not in name]
    if data[257:262] == b"ustar" or data[:2] == b"\x1f\x8b":  # YouCook2's test list is a plain tar called .tar.gz
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            return [archive.extractfile(item).read().decode("utf-8", "replace")  # type: ignore[union-attr]
                    for item in archive.getmembers() if item.isfile() and item.name.endswith((".csv", ".json"))]
    return [data.decode("utf-8", "replace")]


def _fetch(address: str) -> bytes:
    from . import __version__

    ask = urllib.request.Request(address, headers={"User-Agent": f"youtube-dataset-downloader/{__version__}"})
    with urllib.request.urlopen(ask, timeout=120) as answer:
        return answer.read()


def load(source: str, *, columns: dict[str, str | None] | None = None, length: float = 10.0) -> list[Clip]:
    """The clips of a dataset by its name in DATASETS, of a file, or of a list at a web address."""
    address = DATASETS.get(source) or (source if source.startswith(("http://", "https://")) and not video_id(source) else "")
    if address:
        data = _fetch(address)
    elif os.path.isfile(source):
        with open(source, "rb") as file:
            data = file.read()
    else:
        raise ValueError(f"{source}: no such file, and not one of {', '.join(DATASETS)}")
    clips = [clip for text in _unpacked(data) for clip in parse(text, columns=columns, length=length)]
    if source.startswith("audioset") or any(clip.label.startswith(("/m/", "/t/", "/g/")) for clip in clips[:20]):
        clips = _named(clips)
    return list(dict.fromkeys(clips))


def _named(clips: list[Clip]) -> list[Clip]:
    """AudioSet's labels by name ("Dog") instead of by number ("/m/0bt9lr")."""
    try:
        names = {row["mid"]: row["display_name"] for row in csv.DictReader(io.StringIO(_fetch(_AUDIOSET_NAMES).decode()))}
    except (OSError, KeyError):
        return clips
    return [replace(clip, label="; ".join(names.get(one.strip(), one.strip()) for one in clip.label.split(","))) for clip in clips]
