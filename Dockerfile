# Cloud-safe YouTube ML dataset clip downloader (AudioSet, VGGSound, Kinetics, MusicCaps, ActivityNet, Panda-70M).
# Includes FFmpeg, Deno for YouTube JS, yt-dlp, and automatic Suprsonic cloud fallback when YouTube blocks server IPs.
FROM alpine:3.23

RUN apk add --no-cache deno ffmpeg python3 py3-pip \
    && adduser -D -u 1000 user \
    && mkdir /datasets && chown user /datasets
COPY dist/*.whl /tmp/
RUN pip install --no-cache-dir --break-system-packages /tmp/*.whl && rm /tmp/*.whl

USER user
WORKDIR /datasets
ENTRYPOINT ["youtube-dataset-downloader"]
CMD ["--help"]
