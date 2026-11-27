import os
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import batch_to_vtt as batch_mod
import haas_diar
import to_vtt as to_vtt_mod


class HaasDiarUnitTests(unittest.TestCase):
    def test_format_vtt_timestamp_rounds_and_carries(self):
        self.assertEqual(haas_diar.format_vtt_timestamp(0.0), "00:00:00.000")
        self.assertEqual(haas_diar.format_vtt_timestamp(65.1234), "00:01:05.123")
        self.assertEqual(haas_diar.format_vtt_timestamp(3599.9996), "01:00:00.000")

    def test_select_dominant_speaker_uses_unioned_duration(self):
        raw = [
            # Speaker 0 has many short turns totaling 4s
            {"Start": 0.0, "End": 1.0, "Speaker": 0},
            {"Start": 2.0, "End": 3.0, "Speaker": 0},
            {"Start": 4.0, "End": 5.0, "Speaker": 0},
            {"Start": 6.0, "End": 7.0, "Speaker": 0},
            # Speaker 1 has overlapping turns unioning to 12s (not 16s)
            {"Start": 10.0, "End": 18.0, "Speaker": 1},
            {"Start": 14.0, "End": 22.0, "Speaker": 1},
            # Tiny blip ignored
            {"Start": 25.0, "End": 25.05, "Speaker": 2},
        ]
        res = haas_diar.select_dominant_speaker(raw, min_seg_sec=0.2)
        self.assertEqual(res["dominant_speaker"], 1)
        self.assertEqual(res["num_speakers"], 2)
        self.assertAlmostEqual(res["speaker_seconds"][1], 12.0)
        self.assertAlmostEqual(res["speaker_seconds"][0], 4.0)
        self.assertAlmostEqual(res["share"], 0.75)
        self.assertAlmostEqual(res["runner_up_ratio"], 3.0)

    def test_select_dominant_speaker_empty(self):
        res = haas_diar.select_dominant_speaker([])
        self.assertIsNone(res["dominant_speaker"])
        self.assertEqual(res["num_speakers"], 0)

    def test_build_dominant_chunks_filters_merges_and_splits(self):
        sr = 16_000
        audio = np.zeros(sr * 30, dtype=np.float32)
        raw = [
            {"Start": 1.0, "End": 3.0, "Speaker": 0},
            {"Start": 3.5, "End": 5.0, "Speaker": 0},  # merges with previous (gap=0.5 <= 0.8)
            {"Start": 6.0, "End": 8.0, "Speaker": 1},  # non-dominant, excluded
            {"Start": 10.0, "End": 25.0, "Speaker": 0},  # > max_chunk_sec + 2, split via split_fn
        ]
        calls = []

        def fake_split(sub_audio, chunk_seconds=10.0):
            calls.append((len(sub_audio), chunk_seconds))
            mid = len(sub_audio) // 2
            return [(0, mid), (mid, len(sub_audio))]

        chunks = haas_diar.build_dominant_chunks(
            audio,
            raw,
            dominant_speaker=0,
            sr=sr,
            min_seg_sec=0.2,
            merge_gap_sec=0.8,
            max_chunk_sec=10.0,
            pad_sec=0.1,
            split_fn=fake_split,
        )
        # First merged chunk: [0.9, 5.1], second split into 2 chunks covering [9.9, 25.1]
        self.assertEqual(len(chunks), 3)
        self.assertEqual(chunks[0], (int(round(0.9 * sr)), int(round(5.1 * sr))))
        self.assertEqual(len(calls), 1)
        self.assertEqual(chunks[1][0], int(round(9.9 * sr)))
        self.assertEqual(chunks[2][1], int(round(25.1 * sr)))

    def test_format_vtt_skips_empty_texts(self):
        vtt = haas_diar.format_vtt(
            [(0, 16_000), (16_000, 32_000), (32_000, 48_000)],
            ["こんにちは", "   ", "世界"],
            sr=16_000,
        )
        expected = (
            "WEBVTT\n\n"
            "1\n00:00:00.000 --> 00:00:01.000\nこんにちは\n\n"
            "2\n00:00:02.000 --> 00:00:03.000\n世界\n"
        )
        self.assertEqual(vtt, expected)


class BatchAndWorkflowTests(unittest.TestCase):
    def test_to_vtt_skips_existing_without_calling_transcribe(self):
        with tempfile.TemporaryDirectory() as tmp:
            mp3 = os.path.join(tmp, "a.mp3")
            vtt = os.path.join(tmp, "a.vtt")
            open(mp3, "wb").close()
            with open(vtt, "w", encoding="utf-8") as f:
                f.write("WEBVTT\n\nexisting\n")

            with patch("to_vtt.transcribe_to_vtt", side_effect=AssertionError("should skip")):
                res = to_vtt_mod.to_vtt(mp3, vtt)
            self.assertIsNone(res)

    def test_batch_loads_models_once_and_continues_after_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            mp3_dir = os.path.join(tmp, "audios")
            vtt_dir = os.path.join(tmp, "vtt")
            os.makedirs(mp3_dir)
            for name in ("a.mp3", "b.mp3", "blocked.mp3", "done.mp3"):
                open(os.path.join(mp3_dir, name), "wb").close()
            os.makedirs(vtt_dir)
            open(os.path.join(vtt_dir, "done.vtt"), "w", encoding="utf-8").close()

            fake_models = (object(), object(), object())
            calls = []

            def fake_to_vtt(mp3_path, vtt_path, **kwargs):
                calls.append((os.path.basename(mp3_path), kwargs["asr_model"], kwargs["diar_model"]))
                if os.path.basename(mp3_path) == "a.mp3":
                    raise RuntimeError("boom")
                return {"audio_seconds": 1.0, "cues": 1, "elapsed_seconds": 0.1}

            with patch("batch_to_vtt.load_skip_list", return_value={"blocked.mp3"}), \
                    patch("batch_to_vtt.load_models", return_value=fake_models) as load_mock, \
                    patch("batch_to_vtt.to_vtt", side_effect=fake_to_vtt):
                rc = batch_mod.batch_to_vtt(mp3_dir, vtt_dir)

            self.assertEqual(rc, 1)
            load_mock.assert_called_once()
            self.assertEqual([c[0] for c in calls], ["a.mp3", "b.mp3"])
            self.assertIs(calls[0][1], fake_models[0])
            self.assertIs(calls[1][2], fake_models[1])

    def test_batch_does_not_load_models_when_nothing_todo(self):
        with tempfile.TemporaryDirectory() as tmp:
            mp3_dir = os.path.join(tmp, "audios")
            vtt_dir = os.path.join(tmp, "vtt")
            os.makedirs(mp3_dir)
            os.makedirs(vtt_dir)
            open(os.path.join(mp3_dir, "a.mp3"), "wb").close()
            open(os.path.join(vtt_dir, "a.vtt"), "w", encoding="utf-8").close()

            with patch("batch_to_vtt.load_skip_list", return_value=set()), \
                    patch("batch_to_vtt.load_models", side_effect=AssertionError("should not load")):
                rc = batch_mod.batch_to_vtt(mp3_dir, vtt_dir)
            self.assertEqual(rc, 0)

    def test_load_skip_list_excludes_multispeaker_list(self):
        skip_set = batch_mod.load_skip_list()
        ms_path = os.path.join(os.path.dirname(__file__), "..", "..", "data", "multispeaker_list.txt")
        if os.path.exists(ms_path):
            with open(ms_path, encoding="utf-8") as f:
                ms_entries = {line.strip() for line in f if line.strip()}
            bl_path = os.path.join(os.path.dirname(__file__), "..", "..", "data", "blacklist.txt")
            bl_entries = set()
            if os.path.exists(bl_path):
                with open(bl_path, encoding="utf-8") as f:
                    bl_entries = {line.strip() for line in f if line.strip()}
            only_ms = ms_entries - bl_entries
            self.assertTrue(only_ms.isdisjoint(skip_set))


if __name__ == "__main__":
    unittest.main()
