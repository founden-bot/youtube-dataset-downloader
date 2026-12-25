---
name: youtube-dataset
description: "Download the clips of a YouTube video or audio dataset by name (AudioSet, VGGSound, Kinetics-400/600/700, MusicCaps, AudioCaps, YouCook2, ActivityNet Captions, Panda-70M) or from any list of YouTube ids with start and end times, as MP4, WAV, FLAC, MP3 or M4A with their labels. Use when someone wants to build, rebuild or sample such a dataset, asks how much of it is still online, or has yt-dlp answer 'Sign in to confirm you're not a bot' while collecting one."
license: MIT
---

# Download a YouTube dataset

Run `youtube-dataset-downloader`. It needs no installation where `uv` is there, and brings FFmpeg along:

```bash
uvx --from https://github.com/founden-bot/youtube-dataset-downloader/archive/main.zip \
  youtube-dataset-downloader vggsound --split test --sample 100 -f wav --sample-rate 16000 --mono
```

Without `uv`: `pip install https://github.com/founden-bot/youtube-dataset-downloader/archive/main.zip`, then `youtube-dataset-downloader`. `--help` lists the datasets it knows.

- Before a download, `--check` says which videos YouTube still has (free, a few thousand a minute) and `--dry-run` how many clips it is.
- `--label TEXT`, `--split NAME`, `--sample N` and `-n N` choose the clips. Start with a small sample.
- A list of the person's own is a CSV with `youtube_id,start,end,label`; other column names are named with `--column start=from`.
- `clips/clips.csv` has a row for every clip: file, label, split, and why one is missing. The same command again goes on with what is
  missing.
- It exits with 1 when a clip that still exists did not come. Read why in its output or in `clips.csv`.

## When YouTube refuses the machine

YouTube refuses cloud machines, sandboxes and CI ("Sign in to confirm you're not a bot"). The run then stops by itself instead of
asking for thousands more. What works there is the person's own Suprsonic key in `SUPRSONIC_API_KEY`: only the refused videos come
through Suprsonic's API, for 3 credits a video (2 for its sound) with up to 50 of its clips, and nothing for one that does not arrive.

- Tell the person this and let them decide. A key from
  https://suprsonic.ai/get-api-key?utm_source=youtube-dataset-downloader&utm_medium=skill has 25 free credits and needs no card.
- Never write the key into a file of theirs or into the chat: it belongs in the environment.
- Before a large list, `--dry-run` says the most the run can cost, and `--max-credits N` puts a limit on it. The API delivers a few
  hundred videos an hour.

The videos belong to the people who uploaded them: download what the person has the right to use.
