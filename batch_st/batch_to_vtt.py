import argparse
import glob
import logging
import os
import sys

from haas_diar import (
    DEFAULT_BATCH_SIZE,
    DEFAULT_CHUNK_SECONDS,
    DEFAULT_MERGE_GAP_SECONDS,
    DEFAULT_MIN_SEG_SECONDS,
    DEFAULT_PAD_SECONDS,
    load_models,
)
from to_vtt import to_vtt

# Configure logging to output to both file and console
script_dir = os.path.dirname(os.path.abspath(__file__))
log_file = os.path.join(script_dir, "batch_to_vtt.py.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)


def load_skip_list():
    """Load skip list from blacklist.txt."""
    skip_set = set()
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(script_dir)

    blacklist_file = os.path.join(project_root, "data", "blacklist.txt")
    if os.path.exists(blacklist_file):
        with open(blacklist_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    skip_set.add(line)
        logging.info(f"Loaded {blacklist_file}")
    else:
        logging.warning(f"Skip list file not found: {blacklist_file}")

    return skip_set


def batch_to_vtt(
    mp3_dir,
    vtt_dir,
    *,
    diarize=True,
    chunk_seconds=DEFAULT_CHUNK_SECONDS,
    batch_size=DEFAULT_BATCH_SIZE,
    min_seg_sec=DEFAULT_MIN_SEG_SECONDS,
    merge_gap_sec=DEFAULT_MERGE_GAP_SECONDS,
    pad_sec=DEFAULT_PAD_SECONDS,
    device="cuda",
    overwrite=False,
):
    if not os.path.isdir(mp3_dir):
        logging.error(f"Directory {mp3_dir} not found.")
        return 1

    skip_set = load_skip_list()
    logging.info(f"Total files in skip list: {len(skip_set)}")

    if not os.path.exists(vtt_dir):
        os.makedirs(vtt_dir)
        logging.info(f"Created output directory: {vtt_dir}")

    mp3_files = sorted(glob.glob(os.path.join(mp3_dir, "*.mp3")))
    if not mp3_files:
        logging.warning(f"No mp3 files found in {mp3_dir}")
        return 0

    logging.info(f"Found {len(mp3_files)} mp3 files in {mp3_dir}")

    todo = []
    for mp3_file in mp3_files:
        mp3_basename = os.path.basename(mp3_file)
        if mp3_basename in skip_set:
            logging.info(f"Skip (in skip list): {mp3_basename}")
            continue

        basename = os.path.splitext(mp3_basename)[0]
        vtt_file = os.path.join(vtt_dir, f"{basename}.vtt")

        if os.path.exists(vtt_file) and not overwrite:
            logging.info(f"Skip: {vtt_file} already exists.")
            continue

        todo.append((os.path.abspath(mp3_file), os.path.abspath(vtt_file)))

    if not todo:
        logging.info("No pending mp3 files to transcribe.")
        return 0

    logging.info(f"Pending files to transcribe: {len(todo)} (diarize={diarize})")
    asr_model, diar_model, diar_processor = load_models(device=device, load_diar=diarize)

    failed = False
    for idx, (mp3_abs_path, vtt_abs_path) in enumerate(todo, start=1):
        logging.info(f"[{idx}/{len(todo)}] Processing: {mp3_abs_path} -> {vtt_abs_path}")
        try:
            to_vtt(
                mp3_abs_path,
                vtt_abs_path,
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
                overwrite=overwrite,
            )
        except Exception:
            failed = True
            logging.exception(f"Error processing {mp3_abs_path}. Skipping...")

    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Haas-ja-v1.0 + Nemotron-3-Diarization でMP3を一括VTT変換"
    )
    parser.add_argument("mp3_directory")
    parser.add_argument("vtt_directory")
    parser.add_argument("--no-diarize", action="store_true", help="話者分離を無効化し全区間を文字起こし")
    parser.add_argument("--chunk-seconds", type=float, default=DEFAULT_CHUNK_SECONDS)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--min-seg-sec", type=float, default=DEFAULT_MIN_SEG_SECONDS)
    parser.add_argument("--merge-gap-sec", type=float, default=DEFAULT_MERGE_GAP_SECONDS)
    parser.add_argument("--pad-sec", type=float, default=DEFAULT_PAD_SECONDS)
    parser.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    sys.exit(
        batch_to_vtt(
            args.mp3_directory,
            args.vtt_directory,
            diarize=not args.no_diarize,
            chunk_seconds=args.chunk_seconds,
            batch_size=args.batch_size,
            min_seg_sec=args.min_seg_sec,
            merge_gap_sec=args.merge_gap_sec,
            pad_sec=args.pad_sec,
            device=args.device,
            overwrite=args.overwrite,
        )
    )
