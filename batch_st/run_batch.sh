#!/bin/bash

# スクリプトが失敗したら即座に終了する
set -e

echo "Starting batch process..."

# 1. 動画リストの取得とS3へのアップロード
echo "Running conv_audio.py..."
python batch_st/conv_audio.py
echo "Running batch_to_vtt.py..."
python batch_st/batch_to_vtt.py data/audios data/vtt
echo "Running batch_to_strip.py..."
python batch_st/batch_to_strip.py data/vtt data/vtt_strip
echo "Running batch_generate_content.py..."
python batch_st/batch_generate_content.py data/vtt_strip
echo "Running batch_revert_vtt.py..."
python batch_st/batch_revert_vtt.py data/vtt data/vtt_strip data/vtt_fixed

echo "Batch process finished successfully."
