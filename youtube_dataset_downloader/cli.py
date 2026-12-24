"""youtube-dataset-downloader: the command."""

from __future__ import annotations

import argparse
import csv
import os
import random
import sys
from collections import Counter

from bulk_video_downloader.cli import account, many, wall
from bulk_video_downloader.engine import AUDIO_CREDITS, QUALITIES, VIDEO_CREDITS, Budget, Video

from . import __version__
from .engine import API_PARTS, FORMATS, Result, download, online, place
from .lists import DATASETS, Clip, load

NAME = "youtube-dataset-downloader"
KEY_PAGE = f"https://suprsonic.ai/get-api-key?utm_source={NAME}&utm_medium=cli"
COLUMNS = ("file", "video", "start", "end", "label", "split", "status", "source", "credits", "error")


def options(arguments: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog=NAME, formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Download the clips of a YouTube dataset: only the seconds its list names, as files, with their labels in\n"
                    "clips.csv. Run the same command again and it goes on where it stopped.",
        epilog="datasets it knows by name:\n  " + "\n  ".join(DATASETS) + "\n\n"
               "On a server YouTube refuses, set SUPRSONIC_API_KEY: what it refuses then comes through Suprsonic's API, for\n"
               f"{VIDEO_CREDITS} credits a video ({AUDIO_CREDITS} for its sound) however many of its clips you take. A key comes with 25 free\n"
               f"credits: {KEY_PAGE}")
    parser.add_argument("source", metavar="DATASET", help="a dataset by its name (below), or a list of your own: CSV, TSV or JSON, a file or a link")
    parser.add_argument("-o", "--out", default="clips", help="the folder to save in (clips)")
    parser.add_argument("-f", "--format", choices=FORMATS, default="mp4", help="mp4, or the sound alone as wav, flac, mp3 or m4a (mp4)")
    parser.add_argument("-q", "--quality", choices=QUALITIES, default="720", help="the most lines a video may have (720)")
    parser.add_argument("-w", "--workers", type=int, default=4, metavar="N", help="videos at the same time (4)")
    pick = parser.add_argument_group("which clips")
    pick.add_argument("--label", action="append", metavar="TEXT", help="only clips with this in their label, such as Dog; may be given more than once")
    pick.add_argument("--split", help="only this split, where the list has them: train, test, ...")
    pick.add_argument("--sample", type=int, metavar="N", help="N clips drawn at random, the same ones each time")
    pick.add_argument("-n", "--limit", type=int, metavar="N", help="only the first N clips")
    pick.add_argument("--seconds", type=float, default=10.0, metavar="N", help="how long a clip is in a list that names only its start (10)")
    pick.add_argument("--column", action="append", default=[], metavar="KIND=NAME",
                      help="what your list calls a column it does not find itself: video=, start=, end=, label= or split=")
    sound = parser.add_argument_group("files")
    sound.add_argument("--sample-rate", type=int, metavar="HZ", help="of the sound, such as 16000 (as YouTube has it)")
    sound.add_argument("--mono", action="store_true", help="one sound channel")
    sound.add_argument("--by-label", action="store_true", help="a folder for each label")
    run = parser.add_argument_group("the run")
    run.add_argument("--check", action="store_true", help="download nothing: say which of the videos YouTube still has, in online.csv")
    run.add_argument("--dry-run", action="store_true", help="download nothing: say how many clips and videos it is and the most they can cost")
    run.add_argument("--max-credits", type=int, metavar="N", help="use at most this many Suprsonic credits in this run")
    run.add_argument("--free-only", action="store_true", help="never use the API, so nothing can cost credits")
    run.add_argument("--api-first", action="store_true", help="use the API without asking YouTube first: faster where it always refuses this machine")
    parser.add_argument("--version", action="version", version=__version__)
    return parser.parse_args(arguments)


def chosen(told: argparse.Namespace) -> list[Clip]:
    columns = dict(pair.partition("=")[::2] for pair in told.column)
    if wrong := set(columns) - {"video", "start", "end", "label", "split"}:
        raise ValueError(f"--column takes video=, start=, end=, label= or split=, not {', '.join(wrong)}=")
    clips = load(told.source, columns=columns, length=told.seconds)
    if told.label:
        wanted = [text.casefold() for text in told.label]
        clips = [clip for clip in clips if any(text in clip.label.casefold() for text in wanted)]
    if told.split:
        clips = [clip for clip in clips if clip.split.casefold().startswith(told.split.casefold())]
    if told.sample is not None and told.sample < len(clips):
        clips = random.Random(0).sample(clips, told.sample)
    return clips[:told.limit]


class Report:
    """out/clips.csv: one row a clip, its file, its words and what came of it. A second run goes on from it."""

    def __init__(self, out: str):
        self.out, self.path, self.rows = out, os.path.join(out, "clips.csv"), {}
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8", newline="") as file:
                self.rows = {(row["video"], row["start"], row["end"]): row for row in csv.DictReader(file) if row.get("video")}

    @staticmethod
    def _key(clip: Clip) -> tuple[str, str, str]:
        return clip.video, f"{clip.start:g}", "" if clip.end is None else f"{clip.end:g}"

    def settled(self, clip: Clip, format: str, by_label: bool) -> bool:
        """Whether an earlier run saved this clip, or found that YouTube has its video no more."""
        row = self.rows.get(self._key(clip)) or {}
        return row.get("status") == "gone" or os.path.exists(place(clip, self.out, format, by_label))

    def add(self, result: Result) -> None:
        clip, new = result.clip, not os.path.exists(self.path)
        row = dict(zip(COLUMNS, (os.path.relpath(result.file, self.out) if result.file else "", *self._key(clip), clip.label,
                                 clip.split, result.status, result.source, result.credits, result.error)))
        self.rows[self._key(clip)] = row
        with open(self.path, "a", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, COLUMNS)
            if new:
                writer.writeheader()
            writer.writerow(row)

    def close(self) -> None:
        """One row a clip, the last one said of it."""
        if not self.rows:
            return
        with open(self.path + ".new", "w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(self.rows.values())
        os.replace(self.path + ".new", self.path)


def check(clips: list[Clip], out: str, workers: int, say) -> int:
    """Which of the videos YouTube still has: a row each in online.csv."""
    videos = list(dict.fromkeys(clip.video for clip in clips))
    os.makedirs(out, exist_ok=True)
    path, counted = os.path.join(out, "online.csv"), Counter()
    try:
        with open(path, "w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(("video", "state"))
            for number, (video, state) in enumerate(online(videos, workers=workers), 1):
                counted[state] += 1
                writer.writerow((video, state))
                if number % 1000 == 0:
                    say(f"[{number:,}/{len(videos):,}] {counted['online'] / number:.1%} online")
    except KeyboardInterrupt:
        say("\nStopped.")
    known = sum(counted.values()) - counted["unknown"]
    say(f"{many(known, 'video')} checked: {counted['online']:,} online ({counted['online'] / max(known, 1):.1%}), "
        f"{counted['private']:,} private, {counted['removed']:,} removed"
        + (f"; {counted['unknown']:,} without an answer" if counted["unknown"] else "") + f". The list is in {path}")
    return 0


def most(clips: list[Clip], price: int) -> int:
    """What the clips cost if every one has to come through the API: a video once for each 50 of its clips."""
    return sum(-(-count // API_PARTS) * price for count in Counter(clip.video for clip in clips).values())


def main(arguments: list[str] | None = None) -> int:
    told = options(arguments)
    say = lambda line="": print(line, flush=True)  # noqa: E731
    try:
        clips = chosen(told)
    except (OSError, ValueError) as error:
        say(f"Could not read {told.source}: {error}")
        return 1
    if not clips:
        say("No clips found." if not (told.label or told.split) else "No clip of the list has that label or split.")
        return 1
    if told.check:
        return check(clips, told.out, told.workers, say)
    price = VIDEO_CREDITS if told.format == "mp4" else AUDIO_CREDITS
    videos = len({clip.video for clip in clips})
    if told.dry_run:
        cost = most(clips, price)
        held = {} if told.free_only else account(cost)
        say(f"{many(len(clips), 'clip')} of {many(videos, 'video')}. What YouTube gives this machine is free. At most "
            f"{many(cost, 'credit')} if every video has to come through the API"
            + (f"; your account has {held['credits']:,}." if "credits" in held else "."))
        return 0

    os.makedirs(told.out, exist_ok=True)
    report = Report(told.out)
    left = [clip for clip in clips if not report.settled(clip, told.format, told.by_label)]
    say(f"{many(len(clips), 'clip')} of {many(videos, 'video')}"
        + (f", {len(clips) - len(left):,} settled by an earlier run, {len(left):,} to go" if len(left) < len(clips) else ""))
    counted, sources, credits, at_wall, budget = Counter(), Counter(), 0, {}, Budget(told.max_credits)
    try:
        for number, result in enumerate(download(
                left, told.out, told.format, told.quality, workers=told.workers, sample_rate=told.sample_rate, mono=told.mono,
                by_label=told.by_label, use_api=not told.free_only, api_first=told.api_first, budget=budget), 1):
            report.add(result)
            clip, credits = result.clip, credits + result.credits
            counted[result.status] += 1
            sources[result.source] += 1
            head = f"[{number}/{len(left)}] {os.path.basename(place(clip, '', told.format))}"
            if result.status == "done":
                how = ("free" if result.source == "youtube" else many(result.credits, "credit") if result.credits
                       else "through the API, already paid for")
                say(f"{head}  {how}{'  ' + clip.label[:60] if clip.label else ''}")
            elif result.reason in ("no_key", "no_credits", "limit", "free_only"):
                at_wall.setdefault(clip.video, Video(clip.link, reason=result.reason, error=result.error, help_link=budget.link))
                say(f"{head}  not given by YouTube")
            else:
                say(f"{head}  {result.error}")
    except KeyboardInterrupt:
        say("\nStopped. Run the same command again to go on.")
        return 130
    finally:
        report.close()

    tried = sum(counted.values())
    say(f"\n{many(counted['done'], 'clip')} saved in {told.out} ({sources['youtube']:,} free, {sources['suprsonic']:,} through the API "
        f"for {many(credits, 'credit')}). {counted['gone']:,} gone from YouTube, {counted['failed']:,} failed. The list is in {report.path}")
    if tried < len(left):
        say(f"Stopped there: YouTube refuses this machine, so the other {many(len(left) - tried, 'clip')} were not asked for.")
        # What is left needs the same as what was refused: the offer below is for all of it.
        seen = {row[0] for row in report.rows}
        why = next(iter(at_wall.values()), None)
        for clip in left:
            if why and clip.video not in seen:
                at_wall.setdefault(clip.video, Video(clip.link, reason=why.reason, error=why.error, help_link=budget.link))
    paid_way = [video for video in at_wall.values() if video.reason != "free_only"]
    wall(paid_way, price, told, say, KEY_PAGE,
         "Then export SUPRSONIC_API_KEY=... and run the same command again. It goes on with these.")
    return 0 if counted["done"] + counted["gone"] == len(left) else 1


if __name__ == "__main__":
    sys.exit(main())
