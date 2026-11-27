"""Haas-ja-v1.0 ASR + NVIDIA Nemotron-3-Diarization (dominant speaker) transcription."""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import Callable

import numpy as np

ASR_MODEL_ID = "third-intelligence/Haas-ja-v1.0"
DIAR_MODEL_ID = "nvidia/Nemotron-3-Diarization"
SAMPLE_RATE = 16_000

DEFAULT_CHUNK_SECONDS = 10.0
DEFAULT_BATCH_SIZE = 16
DEFAULT_MIN_SEG_SECONDS = 0.20
DEFAULT_MERGE_GAP_SECONDS = 0.80
DEFAULT_PAD_SECONDS = 0.08


def format_vtt_timestamp(sec: float) -> str:
    ms = max(0, round(sec * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _union_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    merged: list[tuple[float, float]] = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def select_dominant_speaker(
    raw_segments: list[dict],
    min_seg_sec: float = DEFAULT_MIN_SEG_SECONDS,
) -> dict:
    """Select the speaker with the longest total (unioned) speaking duration."""
    by_speaker: dict[int, list[tuple[float, float]]] = {}
    for seg in raw_segments:
        start = float(seg["Start"])
        end = float(seg["End"])
        if end - start < min_seg_sec:
            continue
        spk = int(seg["Speaker"])
        by_speaker.setdefault(spk, []).append((start, end))

    if not by_speaker:
        return {
            "dominant_speaker": None,
            "speaker_seconds": {},
            "share": 0.0,
            "runner_up_ratio": None,
            "num_speakers": 0,
        }

    unioned = {spk: _union_intervals(iv) for spk, iv in by_speaker.items()}
    totals = {spk: sum(e - s for s, e in iv) for spk, iv in unioned.items()}
    ranking = sorted(totals, key=lambda spk: (-totals[spk], spk))

    dominant = ranking[0]
    total_all = sum(totals.values())
    share = totals[dominant] / total_all if total_all > 0 else 0.0
    runner_up = totals[ranking[1]] if len(ranking) > 1 else 0.0
    ratio = totals[dominant] / runner_up if runner_up > 0 else None

    return {
        "dominant_speaker": dominant,
        "speaker_seconds": totals,
        "share": share,
        "runner_up_ratio": ratio,
        "num_speakers": len(ranking),
    }


def build_dominant_chunks(
    audio: np.ndarray,
    raw_segments: list[dict],
    dominant_speaker: int,
    *,
    sr: int = SAMPLE_RATE,
    min_seg_sec: float = DEFAULT_MIN_SEG_SECONDS,
    merge_gap_sec: float = DEFAULT_MERGE_GAP_SECONDS,
    max_chunk_sec: float = DEFAULT_CHUNK_SECONDS,
    pad_sec: float = DEFAULT_PAD_SECONDS,
    split_fn: Callable[..., list[tuple[int, int]]] | None = None,
) -> list[tuple[int, int]]:
    """Build (start_sample, end_sample) chunks for the dominant speaker only."""
    total_samples = len(audio)
    total_sec = total_samples / sr

    segs = [
        (float(s["Start"]), float(s["End"]))
        for s in raw_segments
        if int(s["Speaker"]) == dominant_speaker
        and (float(s["End"]) - float(s["Start"])) >= min_seg_sec
    ]
    segs.sort(key=lambda x: (x[0], x[1]))

    merged: list[tuple[float, float]] = []
    for start, end in segs:
        if (
            merged
            and (start - merged[-1][1]) <= merge_gap_sec
            and (max(merged[-1][1], end) - merged[-1][0]) <= max_chunk_sec
        ):
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    if split_fn is None:
        from haas_asr.longform import split_at_quiet_points

        split_fn = split_at_quiet_points

    chunks: list[tuple[int, int]] = []
    for start, end in merged:
        s_pad = max(0.0, start - pad_sec)
        e_pad = min(total_sec, end + pad_sec)
        s_idx = max(0, int(round(s_pad * sr)))
        e_idx = min(total_samples, int(round(e_pad * sr)))
        if e_idx <= s_idx:
            continue

        dur = (e_idx - s_idx) / sr
        if dur > max_chunk_sec + 2.0:
            sub_bounds = split_fn(audio[s_idx:e_idx], chunk_seconds=max_chunk_sec)
            for sb, eb in sub_bounds:
                if eb > sb:
                    chunks.append((s_idx + sb, s_idx + eb))
        else:
            chunks.append((s_idx, e_idx))

    return chunks


def format_vtt(chunks: list[tuple[int, int]], texts: list[str], sr: int = SAMPLE_RATE) -> str:
    """Format chunk sample ranges and transcribed texts as WebVTT."""
    lines = ["WEBVTT", ""]
    cue_num = 0
    for (s, e), text in zip(chunks, texts, strict=True):
        text = text.strip()
        if not text:
            continue
        cue_num += 1
        lines.extend([
            str(cue_num),
            f"{format_vtt_timestamp(s / sr)} --> {format_vtt_timestamp(e / sr)}",
            text,
            "",
        ])
    return "\n".join(lines)


def load_audio_mono_16k(audio_path: str | Path, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Load audio as mono float32 at 16 kHz, falling back to ffmpeg if soundfile fails."""
    try:
        import haas_asr

        return haas_asr.load_audio(str(audio_path), sample_rate=sr)
    except Exception as exc:
        logging.warning("haas_asr.load_audio failed for %s (%s); falling back to ffmpeg", audio_path, exc)
        with tempfile.TemporaryDirectory() as tmp:
            wav_path = os.path.join(tmp, "decoded.wav")
            subprocess.run(
                [
                    "ffmpeg", "-nostdin", "-v", "error", "-y",
                    "-i", str(audio_path), "-vn",
                    "-ac", "1", "-ar", str(sr), "-c:a", "pcm_s16le", wav_path,
                ],
                check=True,
            )
            with wave.open(wav_path, "rb") as wf:
                raw = wf.readframes(wf.getnframes())
            audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            return np.ascontiguousarray(audio, dtype=np.float32)


def load_models(
    asr_model_id: str = ASR_MODEL_ID,
    diar_model_id: str = DIAR_MODEL_ID,
    device: str = "cuda",
    load_diar: bool = True,
):
    """Load Haas-ja ASR model and (optionally) Nemotron-3-Diarization model."""
    import haas_asr
    import torch

    actual_device = device if (device != "cuda" or torch.cuda.is_available()) else "cpu"
    logging.info("Loading Haas-ja ASR model (%s) on %s...", asr_model_id, actual_device)
    asr_model = haas_asr.load_model(asr_model_id, device=actual_device)
    logging.info("Haas-ja ASR model loaded.")

    diar_model = None
    diar_processor = None
    if load_diar:
        from transformers import AutoModelForAudioFrameClassification, AutoProcessor

        logging.info("Loading diarization model (%s) on %s...", diar_model_id, actual_device)
        dtype = torch.bfloat16 if actual_device == "cuda" else torch.float32
        diar_processor = AutoProcessor.from_pretrained(diar_model_id)
        diar_model = AutoModelForAudioFrameClassification.from_pretrained(
            diar_model_id, dtype=dtype
        ).to(actual_device)
        diar_model.eval()
        logging.info("Nemotron-3-Diarization model loaded.")

    return asr_model, diar_model, diar_processor


def diarize_audio(diar_model, diar_processor, audio: np.ndarray, sr: int = SAMPLE_RATE) -> list[dict]:
    """Run Nemotron-3-Diarization offline pass over full audio."""
    import torch

    inputs = diar_processor(audio, sampling_rate=sr, return_tensors="pt").to(
        diar_model.device, dtype=diar_model.dtype
    )
    with torch.inference_mode():
        logits = diar_model(**inputs).logits
    # Do not call torch.cuda.empty_cache() here: NeMo's TDT CUDA-graph decoder
    # retains device pointers across files, and releasing allocator segments can
    # trigger CUDA_ERROR_ILLEGAL_ADDRESS on subsequent transcribe() calls.
    return diar_processor.extract_speaker_dict(logits, inputs.attention_mask)[0]


def transcribe_to_vtt(
    audio_path: str | Path,
    output_vtt: str | Path,
    *,
    asr_model=None,
    diar_model=None,
    diar_processor=None,
    diarize: bool = True,
    chunk_seconds: float = DEFAULT_CHUNK_SECONDS,
    batch_size: int = DEFAULT_BATCH_SIZE,
    min_seg_sec: float = DEFAULT_MIN_SEG_SECONDS,
    merge_gap_sec: float = DEFAULT_MERGE_GAP_SECONDS,
    pad_sec: float = DEFAULT_PAD_SECONDS,
    device: str = "cuda",
) -> dict:
    """Transcribe an audio file to WebVTT using Haas-ja-v1.0 and Nemotron-3-Diarization."""
    import haas_asr
    from haas_asr.longform import split_at_quiet_points

    audio_path = Path(audio_path)
    output_vtt = Path(output_vtt)
    if not audio_path.exists():
        raise FileNotFoundError(str(audio_path))

    if asr_model is None or (diarize and (diar_model is None or diar_processor is None)):
        loaded_asr, loaded_diar, loaded_proc = load_models(device=device, load_diar=diarize)
        if asr_model is None:
            asr_model = loaded_asr
        if diarize and diar_model is None:
            diar_model = loaded_diar
            diar_processor = loaded_proc

    t0 = time.monotonic()
    audio = load_audio_mono_16k(audio_path, sr=SAMPLE_RATE)
    duration_sec = len(audio) / SAMPLE_RATE

    selection = None
    if diarize:
        raw_segs = diarize_audio(diar_model, diar_processor, audio, sr=SAMPLE_RATE)
        selection = select_dominant_speaker(raw_segs, min_seg_sec=min_seg_sec)
        dominant = selection["dominant_speaker"]
        if dominant is None:
            logging.warning("No speech detected by diarizer in %s", audio_path.name)
            chunks: list[tuple[int, int]] = []
        else:
            logging.info(
                "Dominant speaker for %s: speaker=%d share=%.1f%% (%.1fs, speakers=%d)",
                audio_path.name,
                dominant,
                selection["share"] * 100.0,
                selection["speaker_seconds"][dominant],
                selection["num_speakers"],
            )
            chunks = build_dominant_chunks(
                audio,
                raw_segs,
                dominant,
                sr=SAMPLE_RATE,
                min_seg_sec=min_seg_sec,
                merge_gap_sec=merge_gap_sec,
                max_chunk_sec=chunk_seconds,
                pad_sec=pad_sec,
            )
    else:
        chunks = split_at_quiet_points(audio, chunk_seconds=chunk_seconds)

    if chunks:
        texts = haas_asr.transcribe(
            asr_model,
            [audio[s:e] for s, e in chunks],
            batch_size=batch_size,
        )
    else:
        texts = []

    vtt_content = format_vtt(chunks, texts, sr=SAMPLE_RATE)
    cues = sum(1 for t in texts if t.strip())

    output_vtt.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=output_vtt.parent,
        prefix=".tmp_vtt_",
        suffix=".vtt",
        delete=False,
    ) as tmp:
        tmp_path = tmp.name
        tmp.write(vtt_content)
    try:
        os.replace(tmp_path, output_vtt)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise

    elapsed = time.monotonic() - t0
    return {
        "audio_seconds": duration_sec,
        "elapsed_seconds": elapsed,
        "cues": cues,
        "selection": selection,
    }
