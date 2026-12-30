"""The lists as the datasets write them, and the downloader against a stand-in for YouTube and for the API: no network, no
key, no credits."""

import csv
import io
import json
import os
import subprocess
import tarfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from bulk_video_downloader.engine import _ffmpeg
from youtube_dataset_downloader import Clip, cli, engine, lists, load, parse

A, B, C, GONE = "aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc", "goneisgone1"


# The lists


def test_audioset_names_its_columns_in_a_comment():
    text = ('# Segments csv created Sun Mar  5 10:54:25 2017\n# num_ytids=2, num_segs=2\n'
            f'# YTID, start_seconds, end_seconds, positive_labels\n{A}, 30.000, 40.000, "/m/068hy,/m/07q6cd_"\n-{B[1:]}, 0.000, 9.000, "/m/09x0r"\n')
    assert parse(text) == [Clip(A, 30, 40, "/m/068hy,/m/07q6cd_"), Clip("-" + B[1:], 0, 9, "/m/09x0r")]


def test_vggsound_has_no_heading_and_names_only_the_start():
    assert parse(f'{A},1,people marching,test\n{B},30,"female speech, woman speaking",train\n') == [
        Clip(A, 1, 11, "people marching", "test"), Clip(B, 30, 40, "female speech, woman speaking", "train")]
    assert parse(f"{A},1,people marching,test", length=5)[0].end == 6


def test_musiccaps_and_audiocaps_have_headings_as_long_as_an_id():
    assert parse(f'ytid,start_s,end_s,audioset_positive_labels,aspect_list,caption\n{A},30,40,"/m/0140xf","[\'low quality\']","A sad ballad, slow."\n') == [
        Clip(A, 30, 40, "A sad ballad, slow.")]
    # AudioCaps says the same ten seconds in up to five captions: one clip, with all of them.
    assert parse(f"audiocap_id,youtube_id,start_time,caption\n1,{A},130,A woman talks\n2,{A},130,Water pours\n3,{B},0,A dog barks\n") == [
        Clip(A, 130, 140, "A woman talks; Water pours"), Clip(B, 0, 10, "A dog barks")]


def test_kinetics_and_its_file_names():
    clip = parse(f"label,youtube_id,time_start,time_end,split,is_cc\nabseiling,{A},417,427,val,0\n")[0]
    assert clip == Clip(A, 417, 427, "abseiling", "val") and clip.name == f"{A}_000417_000427"


def test_youcook2_and_activitynet_hold_several_clips_a_video():
    cooking = {"database": {A: {"subset": "training", "duration": 200, "annotations": [
        {"segment": [90, 102], "id": 0, "sentence": "spread margarine"}, {"segment": [114, 127], "id": 1, "sentence": "add cheese"}]}}}
    assert parse(json.dumps(cooking)) == [Clip(A, 90, 102, "spread margarine", "training"), Clip(A, 114, 127, "add cheese", "training")]
    captions = {"v_" + A: {"duration": 82.73, "timestamps": [[0.83, 19.86], [17.37, 60.81]], "sentences": ["One.", "Two."]}}
    assert [clip.label for clip in parse(json.dumps(captions))] == ["One.", "Two."]
    assert parse(json.dumps(captions))[0].name == f"{A}_000000.83_000019.86"


def test_panda_70m_holds_its_parts_in_one_cell():
    row = f'''videoID,url,timestamp,caption,matching_score\n{A},https://www.youtube.com/watch?v={A},"[['0:00:16.300', '0:00:32.566'], ['0:01:50.000', '0:01:58.833']]","['A dog, sitting.', 'A man']","[0.45, 0.5]"\n'''
    assert parse(row) == [Clip(A, 16.3, 32.566, "A dog, sitting."), Clip(A, 110, 118.833, "A man")]


def test_a_list_with_a_name_of_its_own_beside_the_link():
    row = {"video": "video0", "url": f"https://www.youtube.com/watch?v={A}", "start time": 137.72, "end time": 149.44, "split": "train"}
    clip = parse(json.dumps({"videos": [row], "sentences": [{"video_id": "video0", "caption": "a car"}]}))[0]
    assert clip == Clip(A, 137.72, 149.44, "", "train", "video0") and clip.name == "video0"  # MSR-VTT's files are called that
    two = [row, {**row, "start time": 1, "end time": 2}]
    assert [clip.name for clip in parse(json.dumps(two))] == [f"{A}_000137.72_000149.44", f"{A}_000001_000002"]


def test_howto100m_captions_and_an_object_a_line():
    assert parse(json.dumps({A: {"start": [1, 5], "end": [3, 9], "text": ["a", "b"]}})) == [Clip(A, 1, 3, "a"), Clip(A, 5, 9, "b")]
    lines = f'{{"video_id":"{A}","start":1,"end":2}}\n{{"video_id":"{B}","start":1.5,"end":2}}\n'
    assert parse(lines) == [Clip(A, 1, 2), Clip(B, 1.5, 2)]


def test_a_list_of_your_own():
    assert parse(f"{A}\nhttps://youtu.be/{B}?t=3\n") == [Clip(A), Clip(B)] and Clip(A).name == A
    assert parse(f"clip\tfrom\tto\tsays\nhttps://www.youtube.com/shorts/{A}\t0:01\t1:04.5\tyes\n", columns={"label": "says"}) == [Clip(A, 1, 64.5, "yes")]
    with pytest.raises(ValueError, match="no column 'nope'"):
        parse(f"video_id,start,end\n{A},1,2\n", columns={"label": "nope"})
    assert parse("nothing,here\n1,2\n") == [] and parse("") == []
    assert parse(f"video_id,start,end\n{A},5,5\n{A},1,2\n{A},1,2\n") == [Clip(A, 1, 2)]  # no empty clip, none twice


@pytest.mark.parametrize("kind", ["w", "w:gz", "zip"])
def test_a_list_in_an_archive(tmp_path, kind):
    path, inside = str(tmp_path / "list.tar.gz"), json.dumps({A: {"timestamps": [[1, 2]], "sentences": ["One."]}}).encode()
    if kind == "zip":
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("train.json", inside)
            archive.writestr("train_ids.json", json.dumps([A]))
            archive.writestr("readme.txt", "no list")
    else:
        with tarfile.open(path, kind) as archive:
            item = tarfile.TarInfo("train.json")
            item.size = len(inside)
            archive.addfile(item, io.BytesIO(inside))
    assert load(path) == [Clip(A, 1, 2, "One.")]


def test_a_file_that_is_not_there(tmp_path):
    with pytest.raises(ValueError, match="no such file, and not one of audioset-eval"):
        load(str(tmp_path / "nope.csv"))


# The files


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("video") / "whole.mp4")
    subprocess.run([_ffmpeg() or "ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=160x90:r=10:d=20", "-f", "lavfi", "-i",
                    "sine=d=20", "-shortest", path], check=True)
    return path


class Api(BaseHTTPRequestHandler):
    """The API as it answers: a video costs once, its further clips nothing; a clip is first `processing`."""

    asked, paid, credits, started, file = [], set(), 100, set(), b""

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        me = type(self)
        me.asked.append(body)
        status = 200
        if self.headers["Authorization"] != "Bearer omk_test":
            status, answer = 401, {"success": False, "error": {"status": 401, "detail": "Invalid API key."}}
        elif "job_id" not in body and body["url"] not in me.started:
            me.started.add(body["url"])
            answer = {"success": True, "credits_used": 0, "data": {"status": "processing", "job_id": "vdl_" + body["url"], "retry_after_seconds": 0.01}}
        else:
            url = body.get("url") or body["job_id"][4:]
            price = 0 if url in me.paid else 3
            if me.credits < price:
                status, answer = 402, {"success": False, "error": {"status": 402, "detail": "Not enough credits.", "payment_url": "https://suprsonic.ai/buy"}}
            else:
                me.paid.add(url)
                me.credits -= price
                answer = {"success": True, "credits_used": price, "data": {"status": "done", "download_url": f"http://{self.headers['Host']}/f"}}
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.file)

    def log_message(self, *_):
        pass


@pytest.fixture
def world(monkeypatch, video, tmp_path):
    """YouTube gives A, refuses B and C, and has GONE no more."""
    server = HTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with open(video, "rb") as file:
        Api.file = file.read()
    Api.asked, Api.paid, Api.credits, Api.started = [], set(), 100, set()
    asked = []

    def site(name, clips, folder, format, quality):
        asked.append(name)
        if name != A:
            raise OSError("ERROR: [youtube] x: Sign in to confirm you're not a bot")
        return {clip: engine._cut(video, clip, folder) for clip in clips if clip.start < 20}

    monkeypatch.setattr(engine, "API", f"http://127.0.0.1:{server.server_port}/v1/video/download")
    monkeypatch.setattr(engine, "_from_youtube", site)
    monkeypatch.setattr(engine, "online", lambda videos, workers=4: ((v, "removed" if v == GONE else "online") for v in videos))
    monkeypatch.setattr(cli, "account", lambda credits: {})
    monkeypatch.setenv("SUPRSONIC_API_KEY", "omk_test")
    monkeypatch.chdir(tmp_path)
    yield asked
    server.shutdown()


def saved(out="clips"):
    with open(os.path.join(out, "clips.csv"), newline="") as file:
        return list(csv.DictReader(file))


def test_free_first_and_what_youtube_refuses_through_the_api(world, capsys):
    with open("list.csv", "w") as file:
        file.write(f"youtube_id,start,end,label\n{A},1,3,one\n{A},50,60,too late\n{B},1,2,two\n{B},4,6,three\n{GONE},1,2,four\n")
    assert cli.main(["list.csv", "-w", "1"]) == 0
    rows = saved()
    assert [(row["video"], row["status"], row["source"], row["credits"]) for row in rows] == [
        (A, "done", "youtube", "0"), (A, "gone", "", "0"), (B, "done", "suprsonic", "3"), (B, "done", "suprsonic", "0"), (GONE, "gone", "", "0")]
    assert all(os.path.getsize(os.path.join("clips", row["file"])) for row in rows if row["file"])
    assert {(body.get("start_seconds"), body.get("end_seconds")) for body in Api.asked if "url" in body} == {(1, 2), (4, 6)}
    assert [name for name in os.listdir("clips") if name.startswith(".")] == []
    assert "3 clips saved in clips (1 free, 2 through the API for 3 credits). 2 gone from YouTube, 0 failed." in capsys.readouterr().out
    before = len(Api.asked), len(world)
    assert cli.main(["list.csv"]) == 0 and (len(Api.asked), len(world)) == before  # nothing is asked twice


def test_the_run_stops_where_youtube_refuses_and_there_is_no_key(world, monkeypatch, capsys):
    monkeypatch.delenv("SUPRSONIC_API_KEY")
    ids = [f"{number:011d}" for number in range(40)]
    with open("list.csv", "w") as file:
        file.write("".join(f"{name},1,2,x\n" for name in ids))
    assert cli.main(["list.csv", "-w", "2"]) == 1
    said = capsys.readouterr().out
    assert len(world) <= 7 and not Api.asked
    assert "YouTube refuses this machine, so the other" in said and "at most 120 credits" in said
    assert "get-api-key?utm_source=youtube-dataset-downloader" in said


def test_the_credits_end_and_the_offer_is_said_once(world, capsys):
    Api.credits = 3
    with open("list.csv", "w") as file:
        file.write(f"{B},1,2,x\n{C},1,2,y\n{A},1,2,z\n")
    assert cli.main(["list.csv", "-w", "1"]) == 1
    assert [row["status"] for row in saved()] == ["done", "failed", "done"]
    said = capsys.readouterr().out
    assert said.count("https://suprsonic.ai/plans") == 1 and "https://suprsonic.ai/buy" not in said


def test_most_a_run_may_use(world, capsys):
    with open("list.csv", "w") as file:
        file.write(f"{B},1,2,x\n{C},1,2,y\n")
    assert cli.main(["list.csv", "-w", "1", "--max-credits", "3"]) == 1
    assert Api.credits == 97 and "This run may use 3 credits" in capsys.readouterr().out


def test_a_long_part_is_cut_here(world):
    clip = Clip(B, 1, 19)
    engine_longest, engine.API_LONGEST = engine.API_LONGEST, 10.0
    try:
        result = next(engine.download([clip], "clips", "wav", sample_rate=16000, mono=True, by_label=True))
    finally:
        engine.API_LONGEST = engine_longest
    assert (result.status, result.credits) == ("done", 3) and "start_seconds" not in Api.asked[0]
    said = subprocess.run([_ffmpeg() or "ffmpeg", "-i", result.file], capture_output=True, text=True).stderr
    assert "00:00:18.0" in said and "16000 Hz, 1 channels" in said.replace("mono", "1 channels")


def test_which_clips(world, monkeypatch, capsys):
    rows = "".join(f"{number:011d},1,{'Dog; Bark' if number % 2 else 'Speech'},{'train' if number < 30 else 'test'}\n" for number in range(40))
    with open("list.csv", "w") as file:
        file.write(rows)
    pick = lambda *more: cli.chosen(cli.options(["list.csv", *more]))  # noqa: E731
    assert len(pick()) == 40 and len(pick("--label", "dog")) == 20 and len(pick("--split", "test")) == 10 and len(pick("-n", "3")) == 3
    assert pick("--sample", "5") == pick("--sample", "5") and len(pick("--sample", "5")) == 5
    assert cli.main(["list.csv", "--dry-run"]) == 0 and "At most 120 credits" in capsys.readouterr().out
    assert cli.most([Clip(A, n, n + 1) for n in range(51)] + [Clip(B)], 3) == 9
    monkeypatch.setattr(cli, "online", engine.online)
    assert cli.main(["list.csv", "--check"]) == 0 and "40 online (100.0%)" in capsys.readouterr().out


def test_audioset_labels_by_name(monkeypatch):
    monkeypatch.setattr(lists, "_fetch", lambda address: b'index,mid,display_name\n0,/m/09x0r,"Speech"\n' if "labels" in address
                        else f'# YTID, start_seconds, end_seconds, positive_labels\n{A}, 0.000, 10.000, "/m/09x0r,/t/dd1"\n'.encode())
    assert load("audioset-eval") == [Clip(A, 0, 10, "Speech; /t/dd1")]
