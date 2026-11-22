from collections import deque
from dataclasses import dataclass

import pyxel
from module import GameModule


@dataclass(frozen=True)
class ScoreAddition:
    amount: int
    label: str


class ScoreHUD(GameModule):
    """点数の計算はゲーム側で行い、app.add_score(加点値)から演出を予約する。"""

    ENTER_FRAMES = 12
    HOLD_FRAMES = 30
    MERGE_FRAMES = 12
    COUNT_FRAMES = 42
    OVERLAP_FRAMES = 24

    def __init__(self, audio=None):
        super().__init__()
        self.audio = audio
        self.reset()

    def reset(self):
        self.value = 0
        self.display_value = 0
        self.count_from = 0
        self.pending = deque()
        self.amount = None
        self.label = ""
        self.frame = 0
        self.preview_frame = 0

    @property
    def animating(self):
        return self.amount is not None or bool(self.pending)

    @property
    def counting(self):
        count_start = self.ENTER_FRAMES + self.HOLD_FRAMES + self.MERGE_FRAMES
        return (self.amount is not None and self.frame > count_start
                and self.display_value < self.count_from + self.amount)

    def add(self, amount, label="基礎点"):
        if type(amount) is not int or amount < 0:
            raise ValueError("Score addition must be a non-negative integer")
        if amount:
            # 確定スコアは即時反映し、表示の進行とは独立させる。
            self.value += amount
            addition = ScoreAddition(amount, label)
            self.pending.append(addition)
            return addition

    def update(self):
        if self.amount is None:
            if not self.pending:
                return
            addition = self.pending.popleft()
            self.amount, self.label = addition.amount, addition.label
            if self.audio is not None and not self.preview_frame:
                self.audio.play("score_add")
            self.count_from = self.display_value
            self.frame = self.preview_frame
            self.preview_frame = 0
        self.frame += 1
        count_start = self.ENTER_FRAMES + self.HOLD_FRAMES + self.MERGE_FRAMES
        # 次の文字だけ先に登場させ、数値の加算は現在の演出完了を待つ。
        preview_start = count_start + self.COUNT_FRAMES - self.OVERLAP_FRAMES
        if self.pending and self.frame > preview_start:
            self.preview_frame = self.frame - preview_start
        if self.frame > count_start:
            t = min((self.frame - count_start) / self.COUNT_FRAMES, 1)
            # 合流後だけ本体の数値をカウントアップする。
            self.display_value = self.count_from + round(self.amount * (1 - (1 - t) ** 3))
            if t == 1:
                if self.audio is not None:
                    self.audio.play("score_merge")
                self.display_value = self.count_from + self.amount
                self.amount = None

    def bonus_pose(self, frame=None):
        """加点文字の右方向オフセット・下方向オフセット・不透明度。"""
        frame = self.frame if frame is None else frame
        if frame <= self.ENTER_FRAMES:
            t = frame / self.ENTER_FRAMES
            return 24 * (1 - t) ** 3, 14, t
        if frame <= self.ENTER_FRAMES + self.HOLD_FRAMES:
            return 0, 14, 1
        t = min((frame - self.ENTER_FRAMES - self.HOLD_FRAMES) / self.MERGE_FRAMES, 1)
        return 0, 14 * (1 - t * t), 1

    def draw(self, y=110):
        center = pyxel.width // 2
        value = str(self.display_value)
        label = "スコア"
        pyxel.text(center - self.font20.text_width(label) // 2, y - 24, label, 7, self.font20)
        value_width = self.font20.text_width(value)
        pyxel.text(center - value_width // 2, y, value, 10, self.font20)
        addition = None
        frame = self.frame
        if self.preview_frame and self.pending:
            addition = self.pending[0]
            frame = self.preview_frame
        elif self.amount is not None and self.frame <= self.ENTER_FRAMES + self.HOLD_FRAMES + self.MERGE_FRAMES:
            addition = ScoreAddition(self.amount, self.label)
        if addition is not None:
            dx, dy, opacity = self.bonus_pose(frame)
            text = f"+{addition.amount}（{addition.label}）"
            x = center - self.font10.text_width(text) // 2 + dx
            pyxel.dither(opacity)
            pyxel.text(x, y + dy * 2, text, 10, self.font10)
            pyxel.dither(1)
