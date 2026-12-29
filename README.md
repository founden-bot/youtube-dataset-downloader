# YouTube dataset downloader

Download the clips of a YouTube dataset: AudioSet, VGGSound, Kinetics, MusicCaps, AudioCaps, YouCook2, ActivityNet, Panda-70M, or
a list of your own with video ids, start and end times. Only the seconds the list names, as MP4, WAV, FLAC, MP3 or M4A, with every
label in one CSV.

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/founden-bot/youtube-dataset-downloader/blob/main/notebook.ipynb)

```bash
pip install youtube-dataset-downloader
youtube-dataset-downloader audioset-balanced --label dog
```

```
292 clips of 292 videos
[1/292] -QoZQDW4qjU_000030_000040.mp4  The video is private
[2/292] -QVqh513RxQ_000015_000025.mp4  free  Domestic animals, pets; Speech; Dog; Animal; Whimper (dog)
[3/292] -G3Ph35cTy0_000030_000040.mp4  free  Speech; Whimper (dog)
```

- **Knows the lists.** Name a dataset and its official list is fetched and read. Or give a CSV, TSV or JSON of your own.
- **Exact clips.** A clip starts on the second the list names, not on the key frame before it. A video with several clips is asked
  for once.
- **Goes on where it stopped.** Run the same command again and it takes only what is missing. `clips/clips.csv` has a row for every
  clip: its file, label and split, or why there is none (private, removed).
- **Nothing else to install.** FFmpeg and the JavaScript runtime YouTube needs come with it.
- **Also on a server.** YouTube turns most cloud servers away ("Sign in to confirm you're not a bot"). With a key, the clips it
  refuses come through [Suprsonic's video API](https://suprsonic.ai/youtube-dataset-download?utm_source=youtube-dataset-downloader&utm_medium=readme).
  What YouTube gives your machine stays free, and without a key nothing is ever sent or charged.

## How much of each dataset is still there

These datasets are lists of links, and videos disappear. On 24 and 25 December 2026 we asked YouTube for every video of most of these
lists, and for 1,000 of its videos at random where a list is longer:

| Dataset | Clips | Videos | Asked | Still online | Private | Removed |
|---|---|---|---|---|---|---|
| MusicCaps, all clips | 5,521 | 5,521 | all | 95.9% | 1.5% | 2.6% |
| Panda-70M, training, 2M subset | 2,400,000 | 800,000 | 1,000 | 95.6% | 2.9% | 1.5% |
| Panda-70M, test | 6,000 | 2,000 | all | 94.4% | 3.1% | 2.5% |
| Panda-70M, validation | 6,000 | 2,000 | all | 94.3% | 3.3% | 2.4% |
| AudioCaps, test | 975 | 975 | all | 89.8% | 3.3% | 6.9% |
| Kinetics-700-2020 test | 64,535 | 64,260 | all | 89.7% | 3.8% | 6.5% |
| YouCook2, test | 1,604 | 210 | all | 89.0% | 6.7% | 4.3% |
| Kinetics-700-2020 train | 536,499 | 534,073 | all | 88.7% | 4.8% | 6.5% |
| AudioCaps, train | 49,838 | 49,838 | all | 88.4% | 4.2% | 7.4% |
| AudioCaps, validation | 495 | 495 | all | 87.9% | 5.3% | 6.9% |
| Kinetics-700-2020 validation | 33,966 | 33,914 | all | 87.1% | 4.9% | 8.0% |
| Kinetics-600 train | 371,354 | 370,582 | all | 86.6% | 5.9% | 7.5% |
| YouCook2, train and validation | 13,829 | 1,790 | all | 86.6% | 6.9% | 6.5% |
| Kinetics-600 validation | 28,318 | 28,313 | all | 86.5% | 5.8% | 7.7% |
| VGGSound, train and test | 199,176 | 161,609 | all | 85.4% | 4.5% | 10.1% |
| HowTo100M, all videos | 136 million | 1,238,911 | 1,000 | 84.8% | 7.0% | 8.2% |
| AudioSet, unbalanced train | 2,041,789 | 2,041,789 | 1,000 | 83.0% | 5.2% | 11.8% |
| AudioSet, balanced train | 22,160 | 22,160 | all | 81.8% | 5.3% | 12.9% |
| AudioSet, evaluation | 20,371 | 20,371 | all | 81.7% | 5.4% | 12.8% |
| Kinetics-600 test | 72,924 | 72,924 | all | 81.7% | 5.8% | 12.5% |
| Kinetics-400 validation | 19,906 | 19,906 | all | 80.0% | 7.0% | 13.0% |
| ActivityNet Captions, train and both validation files | 71,952 | 14,926 | all | 80.0% | 7.1% | 12.9% |
| Kinetics-400 train | 246,534 | 246,534 | all | 78.8% | 7.7% | 13.5% |
| Kinetics-400 test | 39,805 | 39,805 | all | 78.4% | 7.3% | 14.3% |
| MSR-VTT, train | 6,513 | 4,668 | 1,000 | 75.0% | 7.1% | 17.9% |
| MSR-VTT, test | 2,990 | 2,151 | all | 70.8% | 8.6% | 20.6% |

A share of 1,000 lies within 3 points of the whole list's, 19 times out of 20. To know it for the clips you want, before you
download anything:

```bash
youtube-dataset-downloader vggsound --split test --check
```

It asks YouTube's preview service, which does not turn servers away: a few thousand videos a minute, free, without a key. The
answer for every video is in `clips/online.csv`. Ours for whole lists are in the folder
[online](https://github.com/founden-bot/youtube-dataset-downloader/tree/main/online), a CSV each. The
[YouTube Dataset Checker](https://huggingface.co/spaces/suprsonic/youtube-dataset-checker) shows them, and checks a list of yours,
in the browser.

## Use it

```bash
youtube-dataset-downloader audioset-eval -f wav --sample-rate 16000 --mono      # sound alone, ready for a model
youtube-dataset-downloader kinetics-700-val --by-label                          # a folder for each action
youtube-dataset-downloader vggsound --split train --sample 5000                 # 5,000 clips at random, the same ones each time
youtube-dataset-downloader kinetics-400-train --label "playing guitar" -n 200   # one class
youtube-dataset-downloader my-clips.csv -q 1080 -o my-dataset                   # your own list
youtube-dataset-downloader my-clips.csv --dry-run                               # how many clips, and the most they can cost
```

| Datasets by name | |
|---|---|
| AudioSet | `audioset-eval`, `audioset-balanced`, `audioset-unbalanced` |
| VGGSound | `vggsound` (`--split train` or `test`) |
| MusicCaps | `musiccaps` |
| AudioCaps | `audiocaps-train`, `audiocaps-val`, `audiocaps-test`; version 2 as the CSV its makers publish |
| Kinetics 400, 600, 700-2020 | `kinetics-400-train`, `-val`, `-test`, and the same for `600` and `700` |
| YouCook2 | `youcook2` (`--split training` or `validation`), `youcook2-test` (its makers leave out the sentences) |
| ActivityNet Captions | `activitynet-captions` |
| Panda-70M | `panda-70m-test`, `panda-70m-val`; a training list as the CSV its makers publish |
| MSR-VTT, HowTo100M | the JSON or CSV their makers publish: `train_val_videodatainfo.json`, `HowTo100M_v1.csv` |

| Option | |
|---|---|
| `-o`, `--out` | The folder to save in. `clips` when left out. |
| `-f`, `--format` | `mp4` (default), or the sound alone as `wav`, `flac`, `mp3` or `m4a`. |
| `-q`, `--quality` | `360`, `480`, `720` (default), `1080` or `best`. |
| `--sample-rate`, `--mono` | For the sound, such as `--sample-rate 16000 --mono`. |
| `--label`, `--split`, `--sample`, `-n` | Which clips. `--label` may be given more than once. |
| `--by-label` | A folder for each label. |
| `-w`, `--workers` | Videos at the same time. 4 when left out. At home, fewer is kinder to your address. |
| `--check` | Download nothing, and say which videos are still online. |
| `--dry-run` | Download nothing, and say how many clips it is and the most they can cost. |
| `--max-credits` | Use at most this many API credits in this run. |
| `--free-only` | Never use the API. |
| `--api-first` | Use the API without asking YouTube first. Faster on a server you know is blocked. |

## A list of your own

A CSV with these columns, and nothing else is needed:

```csv
youtube_id,start,end,label
jNQXAC9IVRw,1,4,elephants
https://www.youtube.com/watch?v=9bZkp7q19f0,1:00,1:10,dancing
```

Ids or links, seconds or `1:02:03.5`. Other column names are found by themselves (`ytid`, `time_start`, `start_seconds`, `caption`,
...), and where they are not, name them: `--column start=from --column label=what`. A list without end times takes `--seconds 10`.
JSON and one JSON object a line work too, with several clips a video. A list of ids alone gives the whole videos. Files are named
`id_start_end` as in Kinetics, or by the name your list gives a clip in a column `clip_id` (MSR-VTT's `video0`).

## In Python

```python
from youtube_dataset_downloader import download, load, online

clips = [clip for clip in load("vggsound") if clip.label == "dog barking"]

for result in download(clips, out="dogs", format="wav", sample_rate=16000, mono=True):
    print(result.clip.name, result.status, result.file or result.error)

still_there = {video for video, state in online(clip.video for clip in clips) if state == "online"}
```

## In Claude Code, Codex or Cursor

```bash
npx skills add founden-bot/youtube-dataset-downloader
```

Then ask for what you want: "get me 200 clips of a dog barking as 16 kHz WAV". Or without the skill, name the command:
`uvx youtube-dataset-downloader`, which
needs no installation.

## On a server YouTube blocks

```bash
export SUPRSONIC_API_KEY=omk_...
youtube-dataset-downloader audioset-eval --label dog
```

Measured on 24 December 2026 on a cloud server (a GitHub Actions runner), with 12 clips of VGGSound picked at random:

| | Clips saved | Credits | Time |
|---|---|---|---|
| From YouTube alone | 0 of 12 | 0 | stopped after 9 seconds, refused |
| With a key | 10 of 12, the other 2 are gone from YouTube | 30 | 101 seconds |

[A key](https://suprsonic.ai/get-api-key?utm_source=youtube-dataset-downloader&utm_medium=readme) comes with 25 free credits and
needs no card.

| | |
|---|---|
| A video YouTube gives your machine | nothing, the API is not asked |
| A video through the API, up to 50 clips of it | 3 credits |
| The same, sound only | 2 credits |
| A video that does not arrive | nothing |

500 credits are $9 once, valid for 12 months: about 166 videos. 9,000 are $99: 3,000 videos, or 4,500 for their sound
([prices](https://suprsonic.ai/plans?utm_source=youtube-dataset-downloader&utm_medium=readme)). A clip is up to 3 minutes through
the API; for a longer one the whole video comes and is cut on your machine, at the same price.

Plan for a few hundred videos an hour through the API, so a few thousand a day. It is made for a class, a split or a sample, not
for all two million clips of AudioSet.

## Good to know

- The lists are published by their makers under their own terms, and each video belongs to who uploaded it. Download what you
  have the right to use; YouTube's terms apply to you.
- A clip whose video ends before the clip starts is marked `gone`, like one whose video is private or removed.
- A list of links without times, or videos of other sites? Take
  [bulk-video-downloader](https://github.com/founden-bot/bulk-video-downloader), which this is built on.
- Built on [yt-dlp](https://github.com/yt-dlp/yt-dlp), and not affiliated with it, with YouTube, or with the makers of the datasets.
  Made by [Suprsonic](https://suprsonic.ai/?utm_source=youtube-dataset-downloader&utm_medium=readme); questions to
  support@suprsonic.ai or the [issues](https://github.com/founden-bot/youtube-dataset-downloader/issues).

MIT license.

## Live Browser Tools, Agent Skills & Hugging Face Spaces

Try Suprsonic capabilities directly in your browser (25 free credits on signup, no card; failed calls cost $0; keyless x402 & Stripe MPP available from `$0.01-$0.18/call`):

- **Video & Audio:** [TikTok Downloader](https://suprsonic.ai/tiktok-video-downloader), [Facebook Downloader](https://suprsonic.ai/facebook-video-downloader), [Video Clipper](https://suprsonic.ai/video-clipper), [SRT/VTT Subtitle Generator](https://suprsonic.ai/subtitle-generator), [Video to Frames](https://suprsonic.ai/video-to-frames), [Audio Transcriber](https://suprsonic.ai/audio-transcriber), [Ad Breakdown](https://suprsonic.ai/ad-breakdown)
- **Web Data & Enrichment:** [Email Verifier](https://suprsonic.ai/email-verifier), [Work Email Finder](https://suprsonic.ai/email-finder), [Phone Validator](https://suprsonic.ai/phone-validator), [Google Maps Scraper](https://suprsonic.ai/google-maps-scraper), [Company Enrichment](https://suprsonic.ai/company-enrichment), [Website Screenshot](https://suprsonic.ai/website-screenshot)
- **Document AI & Media:** [Invoice OCR Parser](https://suprsonic.ai/invoice-parser), [Background Remover](https://suprsonic.ai/background-remover), [File Converter](https://suprsonic.ai/file-converter), [JSON Extractor](https://suprsonic.ai/json-extractor)
- **Ecosystem:** [14 Agent Skills](https://github.com/founden-bot/suprsonic-skills) | [20 Live Hugging Face Spaces](https://huggingface.co/suprsonic) | [n8n Verified Node & 9 Blueprints](https://github.com/founden-bot/n8n-suprsonic-workflows)

## Try Live (Zero Login), Hosted Video MCP & Pricing

- **Zero-login browser playground:** [suprsonic.ai/playground](https://suprsonic.ai/playground?utm_source=github&utm_medium=youtube_dataset_downloader)
- **Hosted Video MCP Server (Claude Code, Cursor, Codex, OpenAI Agents):** `https://suprsonic.ai/v1/mcp/video` (full 29-tool server: `https://suprsonic.ai/v1/mcp`)
- **9-Framework AI Agent Starter Cookbook:** [github.com/founden-bot/suprsonic-mcp-cookbook](https://github.com/founden-bot/suprsonic-mcp-cookbook)
- **Pricing ($0 on failed downloads):** 25 free credits on email confirmation (no card) at [suprsonic.ai/get-api-key](https://suprsonic.ai/get-api-key?utm_source=github&utm_medium=youtube_dataset_downloader), prepaid packs (valid for 12 months) from [$9 Starter Pack (500 credits)](https://suprsonic.ai/get-api-key?buy_pack=starter_500&utm_source=github&utm_medium=youtube_dataset_downloader), Pro $29/mo (7-day / 300-credit free trial) at [suprsonic.ai/plans](https://suprsonic.ai/plans), or [$290 Pro Annual Pass (24,000 credits)](https://suprsonic.ai/get-api-key?buy_pack=annual_pro_290&utm_source=github&utm_medium=youtube_dataset_downloader).

## Run in Docker (`linux/amd64` & `linux/arm64`)

Skip local FFmpeg, Deno, and Python setup with the multi-arch Docker Hub image (rebuilt daily with the latest `yt-dlp`):

```bash
docker run --rm \
  -v "$PWD/datasets:/datasets" \
  -e SUPRSONIC_API_KEY="omk_your_key" \
  suprsonicai/youtube-dataset-downloader musiccaps --limit 50 --out /datasets/musiccaps
```

- **Docker Hub:** `suprsonicai/youtube-dataset-downloader:latest`
- **GHCR:** `ghcr.io/founden-bot/youtube-dataset-downloader:latest`
- **Free API key (25 credits, no card):** [suprsonic.ai/get-api-key](https://suprsonic.ai/get-api-key?utm_source=dockerhub&utm_medium=youtube-dataset-downloader)
- **Prepaid packs & Pro Annual Pass ($290 for 24,000 cr):** [suprsonic.ai/plans](https://suprsonic.ai/plans?utm_source=dockerhub&utm_medium=youtube-dataset-downloader)

## 1-Click Login, Official MCP OCI Containers & Self-Serve Pricing

- **1-click terminal login (saves `~/.config/suprsonic/key`, 25 free credits, no card):** `uvx suprsonic login`
- **Multi-arch Docker & Official MCP Registry OCI:** `docker run --rm suprsonicai/youtube-dataset-downloader` (plus `docker run --rm -i suprsonicai/video-mcp-server` with 1-click in-chat device login)
- **Scale on Stripe (failed calls cost $0):** [Start 7-day Pro trial ($0 today, then $29/mo)](https://suprsonic.ai/app/subscription?plan=pro&sent_by=youtube_dataset_downloader&screen_hint=signup) | [$9 Starter Pack (500 cr)](https://suprsonic.ai/get-api-key?buy_pack=starter_500&utm_source=github&utm_medium=youtube_dataset_downloader) | [$29 Developer Pack (2,500 cr)](https://suprsonic.ai/get-api-key?buy_pack=dev_29&utm_source=github&utm_medium=youtube_dataset_downloader) | [$290 Pro Annual Pass (24,000 cr)](https://suprsonic.ai/get-api-key?buy_pack=annual_pro_290&utm_source=github&utm_medium=youtube_dataset_downloader)
