FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 YTDL_HOST=0.0.0.0 YTDL_PUBLIC=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl unzip git ca-certificates \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL https://deno.land/install.sh | DENO_INSTALL=/usr/local sh

RUN pip install --no-cache-dir yt-dlp bgutil-ytdlp-pot-provider

RUN git clone --depth 1 https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git /opt/bgutil-pot \
    && cd /opt/bgutil-pot/server \
    && npm install --silent \
    && npm run build

WORKDIR /app
COPY server.py ./

CMD ["sh", "-c", "(cd /opt/bgutil-pot/server && nohup node build/main.js > /tmp/pot.log 2>&1 &) ; exec python3 -u server.py"]
