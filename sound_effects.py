"""Pyxelの内蔵シンセサイザーで生成するSE。BGM用の音源は作成しない。"""

import pyxel


# notes, tones, volumes, effects, speed（１tick = 1/120秒）
SOUNDS = {
    "shot": ("c3c2", "p", "53", "f", 3),
    "boss_hit": ("g2c2", "n", "52", "f", 4),
    "clear": ("c3e3g3c4", "t", "6675", "n", 10),
    "gameover": ("g2e2c2c1", "t", "7652", "f", 12),
    "hover": ("c3", "t", "2", "f", 3),
    "select": ("e3g3", "s", "53", "n", 5),
    "back": ("g3e3", "s", "53", "f", 5),
    "error": ("c2rc2", "s", "505", "n", 6),
    "type": ("c4", "t", "2", "f", 2),
    "erase": ("g2", "t", "2", "f", 3),
    "start": ("c3g3c4", "t", "456", "n", 8),
    "countdown": ("c3", "s", "5", "f", 12),
    "go": ("c4g4", "s", "65", "f", 10),
    "confirm": ("g3c4", "t", "54", "n", 7),
    "correct": ("c3e3g3c4", "t", "5565", "n", 8),
    "incorrect": ("g2e2c2", "s", "653", "f", 10),
    "count": ("e3", "t", "3", "f", 3),
    "enter": ("c3g3", "t", "32", "n", 4),
    "exit": ("g3c3", "t", "32", "n", 4),
    "feint": ("c3rd3", "t", "303", "f", 4),
    "damage": ("c2b1g1c1", "n", "7541", "f", 7),
    "score_add": ("e3g3c4", "t", "344", "n", 6),
    "score_merge": ("g3c4e4", "t", "455", "f", 5),
    "record": ("c3e3g3c4e4g4c4", "s", "5566764", "n", 10),
    "score_count": ("e3g3", "t", "33", "n", 6),
}
SOUND_IDS = {name: index for index, name in enumerate(SOUNDS)}


def load_sounds():
    for name, parameters in SOUNDS.items():
        pyxel.sounds[SOUND_IDS[name]].set(*parameters)
