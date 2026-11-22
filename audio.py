import pyxel
from sound_effects import SOUND_IDS, load_sounds


class Audio:
    """短いSEは0、通知・結果SEは1、BGMは2・3チャンネルを使用する。"""

    def __init__(self, settings):
        self.settings = settings
        self._score_counting = False
        load_sounds()
        self.base_gains = [pyxel.channels[i].gain for i in range(4)]
        self.apply_volumes()

    def apply_volumes(self):
        for i, gain in enumerate(self.base_gains):
            volume = self.settings.se_volume if i < 2 else self.settings.bgm_volume
            pyxel.channels[i].gain = gain * volume

    def play_se(self, channel, sound):
        if channel not in (0, 1):
            raise ValueError("SE channel must be 0 or 1")
        if channel == 0:
            self._score_counting = False
        pyxel.play(channel, sound)

    def set_score_counting(self, active):
        if active and not self._score_counting:
            pyxel.play(0, SOUND_IDS["score_count"], loop=True)
            self._score_counting = True
        elif not active and self._score_counting:
            pyxel.stop(0)
            self._score_counting = False

    def play(self, name):
        channel = 0 if name in ("shot", "boss_hit", "hover", "type", "erase",
                               "enter", "exit", "feint", "count", "score_add") else 1
        self.play_se(channel, SOUND_IDS[name])

    def play_bgm(self, sound, channel=2, loop=True):
        if channel not in (2, 3):
            raise ValueError("BGM channel must be 2 or 3")
        pyxel.play(channel, sound, loop=loop)
