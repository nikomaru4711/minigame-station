import pyxel
from game_select import GAME_IDS, GAME_NAMES
from score_hud import ScoreAddition


class AttackBreakdown:
    """最終リザルトで各ゲームの名前付き加点を順番に再生する。"""

    PART_FRAMES = 90
    ENTER_FRAMES = 12
    OVERLAP_FRAMES = 24

    def __init__(self, scores, events=None, audio=None):
        self.audio = audio
        self.scores = tuple((scores[game_id]["base"], scores[game_id]["bonus"])
                            for game_id in GAME_IDS)
        rows = []
        for game_id in GAME_IDS:
            if events is None:
                bonus_label = "命中率ボーナス" if game_id == "Game03" else "タイムボーナス"
                rows.append((ScoreAddition(scores[game_id]["base"], "基礎点"),
                             ScoreAddition(scores[game_id]["bonus"], bonus_label)))
            else:
                parts = [ScoreAddition(scores[game_id]["base"], "基礎点")]
                for label in ("タイムボーナス", "命中率ボーナス", "ハートボーナス"):
                    amount = sum(event.amount for event in events[game_id] if event.label == label)
                    if amount:
                        parts.append(ScoreAddition(amount, label))
                rows.append(tuple(parts))
        self.events = tuple(rows)
        self.offsets = tuple(sum(len(row) for row in rows[:i]) for i in range(len(rows)))
        self.duration_frames = sum(len(row) for row in rows) * self.PART_FRAMES
        self.frame = 0

    def update(self):
        if self.frame < self.duration_frames and self.audio is not None:
            if self.frame % self.PART_FRAMES == 0:
                self.audio.play("score_add")
            elif (self.frame + 1) % self.PART_FRAMES == 0:
                self.audio.play("score_merge")
        self.frame = min(self.frame + 1, self.duration_frames)

    def progress(self, row, part):
        start = (self.offsets[row] + part) * self.PART_FRAMES
        return max(0, min(1, (self.frame - start) / self.PART_FRAMES))

    def shown(self, row, part):
        t = self.progress(row, part)
        return round(self.events[row][part].amount * (1 - (1 - t) ** 3))

    @property
    def display_total(self):
        return sum(self.shown(row, part) for row, events in enumerate(self.events)
                   for part in range(len(events)))

    @property
    def counting(self):
        return any(0 < self.progress(row, part) < 1
                   and self.shown(row, part) < event.amount
                   for row, events in enumerate(self.events) for part, event in enumerate(events))

    def addition_preview(self):
        """次の説明を先行表示する。各点数の加算順序は変えない。"""
        events = [event for row in self.events for event in row]
        if not 0 < self.frame < self.duration_frames:
            return None
        index = self.frame // self.PART_FRAMES
        elapsed = self.frame % self.PART_FRAMES
        if index + 1 < len(events) and elapsed > self.PART_FRAMES - self.OVERLAP_FRAMES:
            return events[index + 1], elapsed - (self.PART_FRAMES - self.OVERLAP_FRAMES)
        return events[index], elapsed + (self.OVERLAP_FRAMES if index else 0)

    def draw(self, font10, font20):
        pyxel.text(30, 46, "ミニゲーム", 6, font10)
        pyxel.text(200, 46, "基礎点（＋ボーナス点）", 6, font10)
        for row, name in enumerate(GAME_NAMES):
            y = 64 + row * 32
            pyxel.text(30, y + 5, name, 7, font10)
            base = str(self.shown(row, 0))
            pyxel.text(200, y, base, 7 if self.progress(row, 0) > 0 else 5, font20)
            if any(self.progress(row, part) > 0 for part in range(1, len(self.events[row]))):
                bonus = sum(self.shown(row, part) for part in range(1, len(self.events[row])))
                pyxel.text(254, y, f"（+{bonus}）", 10, font20)
            pyxel.line(30, y + 24, 410, y + 24, 1)
        # 動いている加点の理由を独立した行に表示し、長い文言も読み取れるようにする。
        preview = self.addition_preview()
        if preview is not None:
            event, elapsed = preview
            text = f"+{event.amount}（{event.label}）"
            entrance = min(1, elapsed / self.ENTER_FRAMES)
            x = (pyxel.width - font10.text_width(text)) // 2 + round(16 * (1 - entrance) ** 3)
            pyxel.dither(entrance)
            pyxel.text(x, 154, text, 10, font10)
            pyxel.dither(1)
        total = f"合計スコア {self.display_total}"
        pyxel.text((pyxel.width - font20.text_width(total)) // 2, 170, total, 10, font20)
