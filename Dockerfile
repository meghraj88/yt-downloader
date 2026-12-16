FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 YTDL_HOST=0.0.0.0 YTDL_PUBLIC=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates curl unzip \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL https://deno.land/install.sh | DENO_INSTALL=/usr/local sh \
    && deno --version

RUN pip install --no-cache-dir -U yt-dlp

WORKDIR /app
COPY server.py ./

CMD ["python3", "-u", "server.py"]
