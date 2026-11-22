import pyxel
from audio import Audio
from game_select import GameSelectScene, GAME_IDS
from game01 import Game01
from game02 import Game02
from game03 import Game03
from result import ResultScene
from score import ScoreScene
from score_hud import ScoreHUD
from setting import Settings
from settings_scene import SettingsScene
from title import TitleScene
from ui import Button
from player import PlayerProfile, valid_name
from firestore_client import FirestoreClient
from ranking_service import RankingService
from text_input import configure_ime


class App:
    def __init__(self):
        self.fps = 60
        configure_ime()
        pyxel.init(440, 250, title="Minigame Station", fps=self.fps)
        self.settings = Settings()
        self.audio = Audio(self.settings)
        self.player = PlayerProfile()
        self.ranking_service = RankingService(FirestoreClient(self.player))
        self.rankings = self.ranking_service.rankings
        self.name_error = ""
        self.run_player_name = self.player.name
        self.game_score = 0
        self.game_scores = {game_id: {"base": 0, "bonus": 0} for game_id in GAME_IDS}
        self.game_score_events = {game_id: [] for game_id in GAME_IDS}
        self._game_submitted = False
        self.submissions = {}
        self.play_mode = "single"
        self.active_game_id = None
        self.game_cleared = False
        self.score_hud = ScoreHUD(self.audio)
        self._hovered_area = None
        self.attack_finished = False
        self.next_button = None
        self.intro_back_button = Button("タイトルに戻る", (326, 4, 108, 22))
        self.change_scene("Title")
        pyxel.run(self.update, self.draw)

    def change_scene(self, next_scene_id):
        previous_scene = getattr(self, "current_scene_id", None)
        if next_scene_id in ("Attack", "GameSelect", "Retry", "NextGame", *GAME_IDS):
            if not valid_name(self.player.name):
                self.name_error = "名前を入力してからプレイしてください"
                return
        if next_scene_id == "Attack":
            self.play_mode = "attack"
            self.submissions = {}
            self.run_player_name = self.player.name
            self.score_hud.reset()
            self.game_scores = {game_id: {"base": 0, "bonus": 0} for game_id in GAME_IDS}
            self.game_score_events = {game_id: [] for game_id in GAME_IDS}
            next_scene_id = GAME_IDS[0]
        elif next_scene_id == "Retry":
            next_scene_id = self.active_game_id
        elif next_scene_id == "NextGame":
            next_scene_id = GAME_IDS[GAME_IDS.index(self.active_game_id) + 1]
        elif next_scene_id in ("Title", "GameSelect"):
            self.play_mode = "single"

        scenes = {
            "Title": TitleScene, "GameSelect": GameSelectScene,
            "Score": ScoreScene, "Settings": SettingsScene, "Result": ResultScene,
            "Game01": Game01, "Game02": Game02, "Game03": Game03,
        }
        self.current_scene_id = next_scene_id
        if next_scene_id in GAME_IDS:
            if self.play_mode == "single":
                self.submissions = {}
                self.score_hud.reset()
                self.run_player_name = self.player.name
                self.game_scores = {game_id: {"base": 0, "bonus": 0} for game_id in GAME_IDS}
                self.game_score_events = {game_id: [] for game_id in GAME_IDS}
            self.game_score = 0
            self.game_scores[next_scene_id] = {"base": 0, "bonus": 0}
            self.game_score_events[next_scene_id] = []
            self._game_submitted = False
            self.active_game_id = next_scene_id
            self.game_cleared = False
        self.attack_finished = False
        self.next_button = None
        self.audio.set_score_counting(False)
        # 結果SE（ch1）は画面切替で切らず、短いSEとBGMだけ停止する。
        for channel in (0, 2, 3):
            pyxel.stop(channel)
        self.scene = scenes[next_scene_id](self)
        if previous_scene is not None and next_scene_id != "Result":
            self.audio.play("back" if next_scene_id == "Title" else "select")

    def finish_game(self, cleared):
        self.game_cleared = cleared
        if not self._game_submitted:
            self._game_submitted = True
            if self.active_game_id != "Game02":
                self.audio.play("clear" if cleared else "gameover")
            self.submissions[self.active_game_id] = self.ranking_service.submit(
                self.active_game_id, self.player.player_id, self.run_player_name, self.game_score)
            if self.play_mode == "attack" and self.active_game_id == GAME_IDS[-1]:
                self.submissions["Attack"] = self.ranking_service.submit(
                    "Attack", self.player.player_id, self.run_player_name, self.score_hud.value)
        if self.play_mode == "attack":
            # シーンもゲームのオブジェクトも維持し、更新だけを停止する。
            self.attack_finished = True
            last_game = self.active_game_id == GAME_IDS[-1]
            label = "リザルトへ" if last_game else "次のミニゲームへ"
            self.next_button = Button(label, (100, 210, 240, 28))
            pyxel.mouse(True)
            return None
        return "Result"

    def add_score(self, amount, *, bonus=False, kind=None):
        """点数は即時に確定し、表示の加算演出を順番に予約する。"""
        label = kind or ("タイムボーナス" if bonus else "基礎点")
        if label not in ("基礎点", "タイムボーナス", "命中率ボーナス", "ハートボーナス"):
            raise ValueError("Unknown score type")
        addition = self.score_hud.add(amount, label)
        self.game_score += amount
        if self.active_game_id in self.game_scores:
            part = "base" if label == "基礎点" else "bonus"
            self.game_scores[self.active_game_id][part] += amount
            if addition is not None:
                self.game_score_events[self.active_game_id].append(addition)

    def set_player_name(self, name):
        try:
            self.player.set_name(name)
        except ValueError:
            self.name_error = "名前を1〜16文字で入力してください"
            self.audio.play("error")
            return False
        except OSError:
            self.name_error = "名前を保存できませんでした"
            self.audio.play("error")
            return False
        self.name_error = ""
        return True

    def update(self):
        self.ranking_service.poll()
        self.update_ui_sounds()
        if self.current_scene_id != "Result" or self.scene.animation_delay_frames == 0:
            self.score_hud.update()
        if self.is_introduction() and self.intro_back_button.clicked():
            self.change_scene("Title")
            return
        if self.attack_finished:
            if self.next_button.clicked():
                target = "Result" if self.active_game_id == GAME_IDS[-1] else "NextGame"
                self.change_scene(target)
            self.update_score_sound()
            return
        scene = self.scene
        before_text = getattr(scene, "name_text", getattr(scene, "input_text", None))
        next_scene = scene.update()
        after_text = getattr(scene, "name_text", getattr(scene, "input_text", None))
        if before_text is not None and before_text != after_text:
            self.audio.play("erase" if len(after_text) < len(before_text) else "type")
        if next_scene is not None:
            self.change_scene(next_scene)
        self.update_score_sound()

    def update_score_sound(self):
        active = False
        if self.current_scene_id == "Result" and self.scene.animation_delay_frames == 0:
            animation = self.scene.breakdown if self.scene.breakdown is not None else self.score_hud
            active = animation.counting
        self.audio.set_score_counting(active)

    def draw(self):
        self.scene.draw()
        if self.is_introduction():
            self.intro_back_button.draw(self.scene.font10)
        if self.attack_finished:
            self.next_button.draw(self.scene.font10)

    def is_introduction(self):
        return self.current_scene_id in GAME_IDS and self.scene.state == "INTRODUCTION"

    def update_ui_sounds(self):
        if self.attack_finished:
            areas = [self.next_button.area]
        else:
            areas = [button.area for button, _ in getattr(self.scene, "buttons", [])]
            areas.extend(tab.area for tab in getattr(self.scene, "tabs", []))
            for key in ("back", "refresh"):
                button = getattr(self.scene, key, None)
                if button is not None:
                    areas.append(button.area)
            for _, minus, plus in getattr(self.scene, "controls", []):
                areas.extend((minus.area, plus.area))
            if self.is_introduction():
                areas.append(self.intro_back_button.area)
                areas.append(getattr(self.scene, "s_button_area", getattr(self.scene, "start_btn_area", None)))
            elif self.current_scene_id == "Game01" and self.scene.state == "SETUP":
                areas.append(self.scene.start_area)
            elif self.current_scene_id == "Game02" and self.scene.state == "ANSWER":
                areas.append(self.scene.confirm_ans_button_area)
        hovered = next((area for area in areas if area is not None
                        and area[0] <= pyxel.mouse_x < area[0] + area[2]
                        and area[1] <= pyxel.mouse_y < area[1] + area[3]), None)
        marker = (self.current_scene_id, tuple(hovered)) if hovered is not None else None
        clicked = pyxel.btnp(pyxel.MOUSE_BUTTON_LEFT)
        if marker is not None and marker != self._hovered_area and not clicked:
            self.audio.play("hover")
        self._hovered_area = marker
        if hovered is None or not clicked:
            return
        if self.is_introduction() and hovered != self.intro_back_button.area:
            if self.current_scene_id != "Game03":  # COUNTDOWNの最初の音を使用
                self.audio.play("start")
        elif self.current_scene_id == "Game01" and self.scene.state == "SETUP":
            self.audio.play("go")
        elif self.current_scene_id == "Game02" and self.scene.state == "ANSWER":
            self.audio.play("confirm" if self.scene.input_text else "error")
        else:
            self.audio.play("select")


if __name__ == "__main__":
    App()
