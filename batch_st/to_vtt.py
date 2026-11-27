import argparse
import logging
import os
import sys

from haas_diar import (
    DEFAULT_BATCH_SIZE,
    DEFAULT_CHUNK_SECONDS,
    DEFAULT_MERGE_GAP_SECONDS,
    DEFAULT_MIN_SEG_SECONDS,
    DEFAULT_PAD_SECONDS,
    transcribe_to_vtt,
)


def to_vtt(
    mp3_file,
    output_file=None,
    *,
    asr_model=None,
    diar_model=None,
    diar_processor=None,
    diarize=True,
    chunk_seconds=DEFAULT_CHUNK_SECONDS,
    batch_size=DEFAULT_BATCH_SIZE,
    min_seg_sec=DEFAULT_MIN_SEG_SECONDS,
    merge_gap_sec=DEFAULT_MERGE_GAP_SECONDS,
    pad_sec=DEFAULT_PAD_SECONDS,
    device="cuda",
    overwrite=False,
):
    if not os.path.exists(mp3_file):
        raise FileNotFoundError(mp3_file)

    if output_file is None:
        basename = os.path.splitext(os.path.basename(mp3_file))[0]
        output_file = f"{basename}.vtt"

    if os.path.exists(output_file) and not overwrite:
        logging.info("Skip: %s (already exists)", output_file)
        return None

    logging.info("Processing: %s -> %s", mp3_file, output_file)
    stats = transcribe_to_vtt(
        mp3_file,
        output_file,
        asr_model=asr_model,
        diar_model=diar_model,
        diar_processor=diar_processor,
        diarize=diarize,
        chunk_seconds=chunk_seconds,
        batch_size=batch_size,
        min_seg_sec=min_seg_sec,
        merge_gap_sec=merge_gap_sec,
        pad_sec=pad_sec,
        device=device,
    )
    logging.info(
        "Done: %s (audio=%.1fs, cues=%d, elapsed=%.1fs)",
        output_file,
        stats["audio_seconds"],
        stats["cues"],
        stats["elapsed_seconds"],
    )
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Haas-ja-v1.0 + Nemotron-3-Diarization で音声をVTTに変換"
    )
    parser.add_argument("mp3_file")
    parser.add_argument("output_file", nargs="?")
    parser.add_argument("--no-diarize", action="store_true", help="話者分離を無効化し全区間を文字起こし")
    parser.add_argument("--chunk-seconds", type=float, default=DEFAULT_CHUNK_SECONDS)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--min-seg-sec", type=float, default=DEFAULT_MIN_SEG_SECONDS)
    parser.add_argument("--merge-gap-sec", type=float, default=DEFAULT_MERGE_GAP_SECONDS)
    parser.add_argument("--pad-sec", type=float, default=DEFAULT_PAD_SECONDS)
    parser.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        to_vtt(
            args.mp3_file,
            args.output_file,
            diarize=not args.no_diarize,
            chunk_seconds=args.chunk_seconds,
            batch_size=args.batch_size,
            min_seg_sec=args.min_seg_sec,
            merge_gap_sec=args.merge_gap_sec,
            pad_sec=args.pad_sec,
            device=args.device,
            overwrite=args.overwrite,
        )
    except Exception:
        logging.exception("VTT generation failed")
        sys.exit(1)
