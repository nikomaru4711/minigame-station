import pyxel
from ui import MenuScene
from game_select import GAME_IDS
from attack_breakdown import AttackBreakdown


class ResultScene(MenuScene):
    """加点演出中も操作できる終了メニュー。"""

    def __init__(self, app):
        attack = app.play_mode == "attack"
        has_next = attack and app.active_game_id != GAME_IDS[-1]
        if attack:
            if has_next:
                heading = "CLEAR!!" if app.game_cleared else "ゲーム終了"
                choices = [("次のミニゲームへ", "NextGame")]
            else:
                heading = "リザルト"
                choices = [("タイトルに戻る", "Title")]
        elif not app.game_cleared:
            heading = "GAMEOVER..."
            choices = [("もう一度プレイ", "Retry"), ("タイトルに戻る", "Title")]
        else:
            heading = "クリア！"
            choices = [("タイトルに戻る", "Title")]
        super().__init__(app, heading, choices)
        self.breakdown = AttackBreakdown(app.game_scores, app.game_score_events, app.audio) if attack else None
        self.animation_delay_frames = app.fps
        category = "Attack" if attack else app.active_game_id
        self.submission = app.submissions.get(category)
        self.record_animation_frame = 0
        self.result_frames = 0
        self.score_completed_frame = None
        self.new_record_delay_frames = round(app.fps * 0.8)
        self.record_sound_played = False
        for i, (button, _) in enumerate(self.buttons):
            button.area = (100, 210 - (len(self.buttons) - 1 - i) * 36, 240, 28)

    def update(self):
        self.record_animation_frame += 1
        self.result_frames += 1
        if self.animation_delay_frames > 0:
            self.animation_delay_frames -= 1
        elif self.breakdown is not None:
            self.breakdown.update()
        complete = self.animation_delay_frames == 0 and (
            self.breakdown.frame == self.breakdown.duration_frames if self.breakdown is not None
            else not self.app.score_hud.animating)
        if complete:
            if self.score_completed_frame is None:
                self.score_completed_frame = self.result_frames
        else:
            self.score_completed_frame = None
        if self.new_record_visible and not self.record_sound_played:
            self.app.audio.play("record")
            self.record_sound_played = True
        return super().update()

    @property
    def new_record_visible(self):
        return (self.submission is not None and self.submission.is_new_record is True
                and self.score_completed_frame is not None
                and self.result_frames - self.score_completed_frame >= self.new_record_delay_frames)

    def draw(self):
        super().draw()
        if self.new_record_visible:
            self.draw_new_record()
        if self.breakdown is not None:
            self.breakdown.draw(self.font10, self.font20)
        else:
            self.app.score_hud.draw()
        category = "Attack" if self.app.play_mode == "attack" else self.app.active_game_id
        status = self.app.ranking_service.status.get(category, "")
        if status:
            pyxel.text(30, 192 if self.breakdown is not None else 151, status, 6, self.font10)

    def draw_new_record(self):
        # 見出しだけを組み替え、内訳（y=46以降）やボタンを隠さない。
        pyxel.rect(0, 0, pyxel.width, 44, 0)
        pyxel.text((pyxel.width - self.font10.text_width(self.heading)) // 2,
                   3, self.heading, 7, self.font10)
        label = "NEW RECORD!!!"
        x = (pyxel.width - self.font20.text_width(label)) // 2
        pyxel.text(x + 1, 21, label, 5, self.font20)
        colors = (10, 7, 12, 8, 9, 11)
        phase = self.record_animation_frame // 5
        pyxel.text(x, 20, label, colors[phase % len(colors)], self.font20)
