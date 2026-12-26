"""Clips as files (`download`), and which of a dataset's videos YouTube still has (`online`)."""

from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass

import yt_dlp
from bulk_video_downloader.engine import AUDIO_CREDITS, QUALITIES, VIDEO_CREDITS, Budget, _ffmpeg, _params
from yt_dlp.utils import download_range_func

from .lists import Clip

API = "https://suprsonic.ai/v1/video/download"
FORMATS = ("mp4", "wav", "flac", "mp3", "m4a")
# The longest part the API cuts, and the parts of one video that one charge covers.
API_LONGEST, API_PARTS = 180.0, 50
# So many videos refused one after the other, and the site is not asked again for a while: it refuses this machine, not
# these videos, and every further request makes that last longer.
REFUSED_IN_A_ROW, ASK_AGAIN_AFTER = 5, 15 * 60
# The API holds a request while it works and answers within 90 seconds; a long video takes several.
ANSWERS_WITHIN, LONGEST_WAIT = 150, 20 * 60

_COLORS = re.compile(r"\x1b\[[0-9;]*m")


@dataclass
class Result:
    """What came of one clip."""

    clip: Clip
    status: str = "failed"  # done, gone (YouTube has the video no more, or it ends before the clip), or failed
    file: str = ""
    source: str = ""  # "youtube" when YouTube gave it to this machine, "suprsonic" when it came through the API
    credits: int = 0
    # Why it failed: "no_key", "no_credits" and "limit" mean YouTube refused this machine and the API was not used.
    reason: str = ""
    error: str = ""


class Refused(Exception):
    """The API gave no file: `reason` says whether that is about the key, the credits, or this video."""

    def __init__(self, message: str, reason: str = "failed", link: str = ""):
        super().__init__(message)
        self.reason, self.link = reason, link


class Site:
    """Whether YouTube still answers this machine, shared by everything that downloads at the same time."""

    def __init__(self):
        self._refused, self._closed_until, self._lock = 0, 0.0, threading.Lock()

    @property
    def closed(self) -> bool:
        return time.monotonic() < self._closed_until

    def said(self, refused: bool) -> None:
        with self._lock:
            self._refused = self._refused + 1 if refused else 0
            if self._refused >= REFUSED_IN_A_ROW:
                self._closed_until, self._refused = time.monotonic() + ASK_AGAIN_AFTER, REFUSED_IN_A_ROW - 1


# Which videos are still there


def _asked(connection: http.client.HTTPSConnection, video: str) -> int:
    link = f"https%3A//www.youtube.com/watch%3Fv%3D{video}"
    connection.request("GET", f"/oembed?format=json&url={link}", headers={"User-Agent": "Mozilla/5.0"})
    answer = connection.getresponse()
    answer.read()
    return answer.status


def online(videos: Iterable[str], *, workers: int = 4) -> Iterator[tuple[str, str]]:
    """(video, "online" | "private" | "removed" | "unknown") for each id, as YouTube's own preview service answers.

    It is not the service that downloads and does not refuse servers, costs nothing and takes about 20 ms a video.
    "online" says that the video is there for everybody; YouTube can still ask for a sign-in for its age limit."""
    mine = threading.local()

    def one(video: str) -> tuple[str, str]:
        for attempt in range(4):
            try:
                mine.connection = getattr(mine, "connection", None) or http.client.HTTPSConnection("www.youtube.com", timeout=15)
                status = _asked(mine.connection, video)
            except (OSError, http.client.HTTPException):
                mine.connection = None
                time.sleep(attempt + 1)
                continue
            if status == 429 or status >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            # 401: its owner does not let other sites show it. It plays on YouTube and can be downloaded.
            return video, {200: "online", 401: "online", 403: "private", 404: "removed", 400: "removed"}.get(status, "unknown")
        return video, "unknown"

    with ThreadPoolExecutor(max(1, workers)) as pool:
        yield from pool.map(one, dict.fromkeys(videos))


# A clip from YouTube itself


def _run(*command: str) -> None:
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise OSError((done.stderr.strip().splitlines() or ["FFmpeg failed"])[-1][:300])


def _finish(file: str, into: str, format: str, rate: int | None, mono: bool) -> None:
    """The downloaded piece as the asked file, put in its place whole: a stopped run never leaves half a clip."""
    if format in ("mp4", "m4a") and not (rate or mono) and file.endswith("." + format):
        shutil.move(file, into)
        return
    ready = f"{file}.ready.{format}"
    codecs = {"wav": ["pcm_s16le"], "flac": ["flac"], "mp3": ["libmp3lame", "-b:a", "192k"], "m4a": ["aac", "-b:a", "160k"]}
    how = ["-c", "copy"] if format == "mp4" else ["-vn", "-c:a", *codecs[format]]
    sound = [*(["-ar", str(rate)] if rate else []), *(["-ac", "1"] if mono else [])] if format != "mp4" else []
    _run(_ffmpeg() or "ffmpeg", "-nostdin", "-y", "-v", "error", "-i", file, *how, *sound, ready)
    shutil.move(ready, into)


def _from_youtube(video: str, clips: list[Clip], folder: str, format: str, quality: str) -> dict[Clip, str]:
    """The clips of one video as YouTube gives them to this machine, cut on the asked second. Raises what yt-dlp raises."""
    params = _params(folder, key=None, mode="never", via="")
    params["outtmpl"] = {"default": os.path.join(folder, "%(section_start|0)s-%(section_end|0)s.%(ext)s")}
    if format == "mp4":
        params.update(format="bv*+ba/b", merge_output_format="mp4", format_sort=[
            *([] if quality == "best" else [f"res:{quality}"]), "vcodec:h264", "acodec:aac"])
    else:
        params.update(format="ba[ext=m4a]/b[ext=mp4]/ba/b")
    spans = [(clip.start, clip.end) for clip in clips if clip.end is not None]
    if spans:
        # Encoded anew, so that a clip starts on the asked picture and not on the key frame before it. Sound that becomes
        # another format next is kept without loss in between.
        codecs = ["-preset", "veryfast", "-crf", "18"] if format == "mp4" else ["-c:a", "aac" if format == "m4a" else "alac"]
        params.update(download_ranges=download_range_func(None, spans), force_keyframes_at_cuts=True,
                      external_downloader_args={"ffmpeg_o": ["-loglevel", "error", "-nostats", *codecs]})
    with yt_dlp.YoutubeDL(params) as ydl:
        info = ydl.extract_info(clips[0].link, download=False) or {}
        length = info.get("duration") or 0
        there = [clip for clip in clips if not length or clip.start < length]
        if not there:
            return {}
        asked = [(clip.start, min(clip.end or 0, length or 10**6)) for clip in there] if spans else []
        if asked:
            ydl.params["download_ranges"] = download_range_func(None, asked)
        info = ydl.process_ie_result(info, download=True)
    files = {}
    for file in info.get("requested_downloads") or []:
        if file.get("filepath") and os.path.exists(file["filepath"]) and os.path.getsize(file["filepath"]):
            files[(file.get("section_start"), file.get("section_end")) if asked else None] = file["filepath"]
    return {clip: files[span] for clip, span in zip(there, asked or [None]) if span in files}


# A clip through the API


def _ask(body: dict, key: str, agent: str) -> dict:
    ask = urllib.request.Request(API, data=json.dumps(body).encode(), headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": agent})
    try:
        with urllib.request.urlopen(ask, timeout=ANSWERS_WITHIN) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        try:
            return json.load(error)
        except ValueError:
            return {}
    except (OSError, ValueError):
        return {}


def _through_api(clip: Clip, folder: str, kind: str, quality: str, key: str, agent: str) -> tuple[str, int]:
    """The clip's file and what it cost. The first clip of a video costs its price; the others of the same day nothing."""
    body: dict = {"url": clip.link, "format": kind, **({"quality": quality} if kind == "mp4" else {})}
    if clip.end is not None:
        body.update(start_seconds=clip.start, end_seconds=clip.end)
    until, silent = time.monotonic() + LONGEST_WAIT, 0
    while True:
        answer = _ask(body, key, agent)
        data, error = answer.get("data") or {}, answer.get("error") or {}
        if answer.get("success") and data.get("status") != "processing":
            break
        if answer.get("success"):
            pause = float(data.get("retry_after_seconds") or 20)
            body = {"job_id": data["job_id"]} if data.get("job_id") else body
        elif error.get("status") == 429:
            pause = float(error.get("retry_after_seconds") or 60)
        elif error:
            said = " ".join(str(error.get("detail") or error.get("title") or "it gave no reason").split())
            raise Refused(said, "no_credits" if error.get("payment_url") else
                          "bad_key" if error.get("status") in (401, 403) else "failed", error.get("payment_url") or "")
        else:
            silent += 1
            pause = 5.0 * silent
            if silent > 3:
                raise Refused("Suprsonic could not be reached")
        if time.monotonic() + pause > until:
            raise Refused("Suprsonic did not have the file ready in time. Run the same command again: it is charged once")
        time.sleep(pause)
    credits, file = int(answer.get("credits_used") or 0), os.path.join(folder, f"api-{clip.name}.{kind}")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(data["download_url"], timeout=120) as came, open(file, "wb") as into:
                shutil.copyfileobj(came, into)
            return file, credits
        except (OSError, KeyError, http.client.HTTPException):
            time.sleep(2 * (attempt + 1))
    raise Refused("Suprsonic made the file and it did not arrive. Run the same command again: it is charged once")


def _cut(whole: str, clip: Clip, folder: str) -> str:
    """One clip of a file that is already here, on the asked second."""
    kind = whole.rpartition(".")[2]
    into = os.path.join(folder, f"cut-{clip.name}.{kind}")
    codecs = ["-vn", "-c:a", "aac", "-b:a", "160k"] if kind == "m4a" else [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k"]
    _run(_ffmpeg() or "ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", f"{clip.start:.3f}", "-i", whole,
         "-t", f"{(clip.end or 0) - clip.start:.3f}", *codecs, into)
    return into


# The clips of one video, and all of them


@dataclass
class _Job:
    """What one run asks for, the same for each of its clips."""

    out: str
    format: str
    quality: str
    rate: int | None
    mono: bool
    by_label: bool
    key: str
    agent: str
    use_api: bool
    api_first: bool
    budget: Budget
    site: Site

    @property
    def api_open(self) -> bool:
        return self.use_api and bool(self.key) and not self.budget.empty

    @property
    def price(self) -> int:
        return VIDEO_CREDITS if self.format == "mp4" else AUDIO_CREDITS

    def place(self, clip: Clip) -> str:
        return place(clip, self.out, self.format, self.by_label)

    def finish(self, file: str, clip: Clip) -> str:
        into = self.place(clip)
        os.makedirs(os.path.dirname(into) or ".", exist_ok=True)
        _finish(file, into, self.format, self.rate, self.mono)
        return into


def place(clip: Clip, out: str, format: str, by_label: bool = False) -> str:
    """Where a clip's file goes: out/id_start_end.mp4, or in a folder named after its first label."""
    folder = re.sub(r"[^\w ,()&+-]+", "_", clip.label.split(";")[0]).strip(" ._")[:80] if by_label else ""
    return os.path.join(out, folder, f"{clip.name}.{format}")


def _why(error: Exception) -> str:
    said = _COLORS.sub("", str(getattr(error, "msg", "") or error))
    return " ".join(re.sub(r"^ERROR: (\[[^\]]+\] )?", "", said).split())[:300]


def _of_video(clips: list[Clip], job: _Job) -> list[Result]:
    """The clips of one video: from YouTube, and what it refuses this machine through the API."""
    done: list[Result] = []
    left, why = list(clips), ""
    with tempfile.TemporaryDirectory(prefix=".part-", dir=job.out) as folder:
        if not (job.site.closed or (job.api_first and job.api_open)):
            try:
                came = _from_youtube(clips[0].video, clips, folder, job.format, job.quality)
                done += [Result(clip, "done", job.finish(file, clip), "youtube") for clip, file in came.items()]
                left = [clip for clip in clips if clip not in came]
                job.site.said(refused=False)
                if left:
                    return done + [Result(clip, "gone", error="The video ends before this clip starts") for clip in left]
            except Exception as error:  # yt-dlp raises its own errors and, for a page it misreads, any other
                why = _why(error)
        state = next(online([clips[0].video]))[1]
        if state in ("private", "removed"):
            return done + [Result(clip, "gone", error=f"The video is {state}") for clip in left]
        if why:
            job.site.said(refused=True)
        why = why or "YouTube refuses this machine"
        held = job.price if job.api_open and job.budget.hold(job.price) else 0
        if not held:
            reason = ("free_only" if not job.use_api else "no_key" if not job.key else
                      "no_credits" if job.budget.empty else "limit")
            return done + [Result(clip, reason=reason, error=why) for clip in left]
        spent = 0
        try:
            kind, whole = "mp4" if job.format == "mp4" else "m4a", ""
            if any(clip.end is not None and clip.end - clip.start > API_LONGEST for clip in left):
                whole, credits = _through_api(Clip(clips[0].video), folder, kind, job.quality, job.key, job.agent)
                spent += credits
            for number, clip in enumerate(left):
                try:
                    if whole:
                        file, credits = whole if clip.end is None else _cut(whole, clip, folder), spent if not number else 0
                    else:
                        file, credits = _through_api(clip, folder, kind, job.quality, job.key, job.agent)
                        spent += credits
                    done.append(Result(clip, "done", job.finish(file, clip), "suprsonic", credits))
                except Refused as error:
                    if error.reason != "failed":
                        raise
                    done.append(Result(clip, error=f"{why}. Suprsonic: {error}"))
                except OSError as error:
                    done.append(Result(clip, error=str(error)))
        except Refused as error:
            if error.reason == "no_credits":
                job.budget.empty, job.budget.link = True, error.link
            had = {result.clip for result in done}
            done += [Result(clip, reason=error.reason, error=why if error.reason == "no_credits" else str(error))
                     for clip in left if clip not in had]
        finally:
            job.budget.settle(held, spent)
    return done


def download(
    clips: Iterable[Clip],
    out: str = "clips",
    format: str = "mp4",
    quality: str = "720",
    *,
    workers: int = 4,
    sample_rate: int | None = None,
    mono: bool = False,
    by_label: bool = False,
    api_key: str | None = None,
    use_api: bool = True,
    api_first: bool = False,
    max_credits: int | None = None,
    budget: Budget | None = None,
    via: str = "",
) -> Iterator[Result]:
    """Save every clip in the folder `out` and give each result as it comes. The clips of one video are taken together,
    so its file is fetched once. A clip that does not arrive is a Result that says why, never an exception.

    Where YouTube refuses this machine and there is no key (or no credit) to go on with, the run ends there instead of
    asking for thousands more: the clips that were not tried are not in the results."""
    from . import __version__

    if format not in FORMATS:
        raise ValueError(f"format is one of {', '.join(FORMATS)}, not {format!r}")
    if str(quality) not in QUALITIES:
        raise ValueError(f"quality is one of {', '.join(QUALITIES)}, not {quality!r}")
    saved = ""
    try:
        from pathlib import Path
        root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        saved = (root / "suprsonic" / "key").read_text(encoding="utf-8").strip()
    except (OSError, ValueError, RuntimeError):
        saved = ""
    job = _Job(out, format, str(quality), sample_rate, mono, by_label,
               (api_key or os.environ.get("SUPRSONIC_API_KEY") or saved).strip(), via or f"youtube-dataset-downloader/{__version__}",
               use_api, api_first, budget or Budget(max_credits), Site())
    videos: dict[tuple[str, bool], list[Clip]] = {}
    for clip in clips:
        videos.setdefault((clip.video, clip.end is None), []).append(clip)
    os.makedirs(out, exist_ok=True)
    waiting = iter(videos.values())
    pool = ThreadPoolExecutor(max(1, workers))
    try:
        running, more = set(), True
        while more or running:
            while more and len(running) < max(1, workers):
                if job.site.closed and not job.api_open or (group := next(waiting, None)) is None:
                    more = False
                else:
                    running.add(pool.submit(_of_video, group, job))
            if not running:
                break
            finished, running = wait(running, return_when=FIRST_COMPLETED)
            for results in finished:
                yield from results.result()
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
