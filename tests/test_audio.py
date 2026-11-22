from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from audio import Audio
from setting import Settings
from sound_effects import SOUND_IDS


class AudioTests(unittest.TestCase):
    def test_defaults_are_half_volume_and_saved_settings_are_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            settings = Settings(path)
            self.assertEqual((settings.bgm_volume, settings.se_volume), (0.5, 0.5))
            settings.bgm_volume, settings.se_volume = 0.8, 0.2
            settings.save()
            restored = Settings(path)
            self.assertEqual((restored.bgm_volume, restored.se_volume), (0.8, 0.2))

    def test_volume_changes_affect_only_assigned_channels_without_compounding(self):
        engine = SimpleNamespace(channels=[SimpleNamespace(gain=0.125) for _ in range(4)])
        settings = SimpleNamespace(se_volume=0.5, bgm_volume=0.5)
        with patch("audio.pyxel", engine), patch("audio.load_sounds"):
            audio = Audio(settings)
            self.assertTrue(all(channel.gain == 0.0625 for channel in engine.channels))
            settings.se_volume, settings.bgm_volume = 0.2, 0.8
            audio.apply_volumes()
            audio.apply_volumes()
            self.assertEqual([channel.gain for channel in engine.channels], [0.025, 0.025, 0.1, 0.1])
            settings.se_volume = 0
            audio.apply_volumes()
            self.assertEqual([channel.gain for channel in engine.channels[:2]], [0, 0])
            self.assertEqual(engine.channels[2].gain, 0.1)

    def test_short_sounds_and_result_sounds_use_se_channels(self):
        engine = SimpleNamespace(channels=[SimpleNamespace(gain=0.125) for _ in range(4)], play=Mock())
        with patch("audio.pyxel", engine), patch("audio.load_sounds"):
            audio = Audio(SimpleNamespace(se_volume=0.5, bgm_volume=0.5))
            audio.play("shot")
            self.assertEqual(engine.play.call_args.args, (0, SOUND_IDS["shot"]))
            audio.play("record")
            self.assertEqual(engine.play.call_args.args, (1, SOUND_IDS["record"]))
            for effect in SOUND_IDS:
                audio.play(effect)
                self.assertIn(engine.play.call_args.args[0], (0, 1))
            audio.play_bgm(40)
            self.assertEqual(engine.play.call_args.args, (2, 40))

    def test_score_count_loop_starts_once_and_stops_without_affecting_bgm(self):
        engine = SimpleNamespace(channels=[SimpleNamespace(gain=0.125) for _ in range(4)],
                                 play=Mock(), stop=Mock())
        with patch("audio.pyxel", engine), patch("audio.load_sounds"):
            audio = Audio(SimpleNamespace(se_volume=0.5, bgm_volume=0.5))
            for _ in range(10):
                audio.set_score_counting(True)
            engine.play.assert_called_once_with(0, SOUND_IDS["score_count"], loop=True)
            audio.play("record")
            self.assertTrue(audio._score_counting)
            audio.set_score_counting(False)
            audio.set_score_counting(False)
            engine.stop.assert_called_once_with(0)

    def test_stopping_interrupted_counter_does_not_stop_another_sound(self):
        engine = SimpleNamespace(channels=[SimpleNamespace(gain=0.125) for _ in range(4)],
                                 play=Mock(), stop=Mock())
        with patch("audio.pyxel", engine), patch("audio.load_sounds"):
            audio = Audio(SimpleNamespace(se_volume=0.5, bgm_volume=0.5))
            audio.set_score_counting(True)
            audio.play("shot")
            audio.set_score_counting(False)
            engine.stop.assert_not_called()
            audio.set_score_counting(True)
            self.assertTrue(audio._score_counting)
            self.assertEqual(engine.play.call_args.kwargs, {"loop": True})
