#!/bin/bash

# スクリプトが失敗したら即座に終了する
set -e

POST_ONLY=false
if [ "${1:-}" = "--post-only" ]; then
    POST_ONLY=true
fi

echo "Starting batch process..."

if [ "$POST_ONLY" = "false" ]; then
    # 1. 動画リストの取得と音声変換
    echo "Running conv_audio.py..."
    python batch_st/conv_audio.py

    # 2. 文字起こし (Haas-ja-v1.0 + Nemotron-3-Diarization)
    HAAS_PYTHON="${HAAS_PYTHON:-/home/yazzu709/misc/Haas-ja/Haas-ASR/.venv/bin/python}"
    if [ -x "$HAAS_PYTHON" ]; then
        VTT_PYTHON="$HAAS_PYTHON"
    else
        VTT_PYTHON="python"
    fi
    echo "Running batch_to_vtt.py with $VTT_PYTHON..."
    "$VTT_PYTHON" batch_st/batch_to_vtt.py data/audios data/vtt
fi

echo "Running batch_to_strip.py..."
python batch_st/batch_to_strip.py data/vtt data/vtt_strip
echo "Running batch_generate_content.py..."
python batch_st/batch_generate_content.py data/vtt_strip
echo "Running batch_revert_vtt.py..."
python batch_st/batch_revert_vtt.py data/vtt data/vtt_strip data/vtt_fixed

echo "Backing up VTT files to S3..."
aws s3 sync data/vtt s3://utsulog-s3-bucket/vtt_backup/vtt/ --exclude "*" --include "*.vtt" --only-show-errors
aws s3 sync data/vtt_fixed s3://utsulog-s3-bucket/vtt_backup/vtt_fixed/ --exclude "*" --include "*.vtt" --only-show-errors

echo "Batch process finished successfully."
