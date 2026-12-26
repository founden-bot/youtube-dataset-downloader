# Cloud-safe YouTube ML dataset clip downloader (AudioSet, VGGSound, Kinetics, MusicCaps, ActivityNet, Panda-70M).
# Includes FFmpeg, Deno for YouTube JS, yt-dlp, and automatic Suprsonic cloud fallback when YouTube blocks server IPs.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 user \
    && mkdir /datasets && chown user:user /datasets

COPY --from=denoland/deno:bin /deno /usr/bin/deno
COPY dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl && rm /tmp/*.whl

USER user
WORKDIR /datasets
ENTRYPOINT ["youtube-dataset-downloader"]
CMD ["--help"]
