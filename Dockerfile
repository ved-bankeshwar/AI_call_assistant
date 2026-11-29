FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN apt-get update \
    && apt-get install -y --no-install-recommends libportaudio2 \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    "openpyxl>=3.1" \
    "psycopg[binary]>=3.2" \
    "fastembed>=0.4" \
    "typesafe-sdk>=0.7" \
    "requests>=2.32" \
    "aiohttp>=3.10" \
    sounddevice \
    soundfile

COPY app.py decide.py listen.py search.py speak.py store.py talk.py server.py \
     sample_workbook.py calibrate_floor.py schema.sql docker_check.py ./

CMD ["python", "-u", "server.py"]
