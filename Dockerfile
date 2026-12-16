FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 YTDL_HOST=0.0.0.0 YTDL_PUBLIC=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl unzip \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL https://deno.land/install.sh | DENO_INSTALL=/usr/local sh \
    && ln -sf /usr/local/bin/deno /usr/local/bin/deno

RUN pip install --no-cache-dir yt-dlp

WORKDIR /app
COPY server.py ./

CMD ["python3", "-u", "server.py"]
