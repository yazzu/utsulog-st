#!/bin/bash
set -e

HAAS_PYTHON="${HAAS_PYTHON:-/home/yazzu709/misc/Haas-ja/Haas-ASR/.venv/bin/python}"

echo "Step 1/3: Converting audio (Docker)..."
docker compose run --rm --no-deps utsulog-st python batch_st/conv_audio.py

echo "Step 2/3: Transcribing with Haas-ja-v1.0 + Nemotron-3-Diarization (Host)..."
"$HAAS_PYTHON" batch_st/batch_to_vtt.py data/audios data/vtt

echo "Step 3/3: Post-processing & S3 backup (Docker)..."
docker compose run --rm --no-deps utsulog-st bash batch_st/run_batch.sh --post-only
