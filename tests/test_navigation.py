import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pyxel
from main import App
from game03 import Bullet
from setting import Settings
from player import PlayerProfile
from firestore_client import FirestoreClient


class NavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pyxel.init(440, 250, title="Navigation tests", fps=60)

    def setUp(self):
        playback = patch.object(pyxel, "play")
        self.playback = playback.start()
        self.addCleanup(playback.stop)
        for i in range(4):
            pyxel.channels[i].gain = 0.125
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.settings = Settings(Path(self.temporary.name) / "settings.json")
        self.player = PlayerProfile(Path(self.temporary.name) / "player.json")
        self.player.set_name("テスト")
        with patch("main.Settings", return_value=self.settings), \
                patch("main.PlayerProfile", return_value=self.player), \
                patch("main.FirestoreClient", return_value=FirestoreClient(self.player, "", "")), \
                patch.object(pyxel, "init"), patch.object(pyxel, "run"):
            self.app = App()

    def click(self, button):
        x, y, _, _ = button.area
        with patch.object(pyxel, "mouse_x", x + 1), \
                patch.object(pyxel, "mouse_y", y + 1), \
                patch.object(pyxel, "btnp", return_value=True):
            self.app.update()

    def finish(self, success):
        target = self.app.finish_game(success)
        if target is not None:
            self.app.change_scene(target)

    def test_title_rejects_empty_or_whitespace_names_and_blocks_direct_start(self):
        self.player.name = ""
        for name in ("", "   ", "　　"):
            self.app.change_scene("Title")
            self.app.scene.name_text = name
            self.click(self.app.scene.buttons[0][0])
            self.assertEqual(self.app.current_scene_id, "Title")
            self.assertTrue(self.app.name_error)
            self.click(self.app.scene.buttons[1][0])
            self.assertEqual(self.app.current_scene_id, "Title")
        self.app.change_scene("Game01")
        self.assertEqual(self.app.current_scene_id, "Title")
        self.click(self.app.scene.buttons[2][0])
        self.assertEqual(self.app.current_scene_id, "Score")

    def test_title_accepts_text_input_and_persists_trimmed_name(self):
        self.player.name = ""
        self.app.change_scene("Title")
        with patch.object(pyxel, "input_text", "　プレイヤー "), \
                patch.object(pyxel, "btnp", return_value=False):
            self.app.update()
        self.click(self.app.scene.buttons[0][0])
        self.assertEqual(self.app.current_scene_id, "Game01")
        self.assertEqual(self.player.name, "プレイヤー")
        self.assertEqual(PlayerProfile(self.player.path).name, "プレイヤー")

    def test_title_accepts_fullwidth_then_halfwidth_without_losing_focus(self):
        self.player.name = ""
        self.app.change_scene("Title")
        for committed in ("abc", "", "１２", "名前", "def"):
            with patch.object(pyxel, "input_text", committed), \
                    patch.object(pyxel, "btnp", return_value=False):
                self.app.update()
        self.assertEqual(self.app.scene.name_text, "abc１２名前def")
        self.assertTrue(self.app.scene.focused)
        with patch.object(pyxel, "input_text", ""), \
                patch.object(pyxel, "btnp", side_effect=lambda key, **kw: key == pyxel.KEY_BACKSPACE), \
                patch("title.ime_composing", return_value=True):
            self.app.update()
        self.assertEqual(self.app.scene.name_text, "abc１２名前def")

    def test_counting_committed_digits_do_not_duplicate_raw_key_events(self):
        self.app.change_scene("Game02")
        game = self.app.scene
        game.state = "ANSWER"
        for committed in ("１", "2", "３"):
            with patch.object(pyxel, "input_text", committed), \
                    patch.object(pyxel, "btnp", side_effect=lambda key, **kw: key == pyxel.KEY_2):
                self.app.update()
        self.assertEqual(game.input_text, "123")
        with patch.object(pyxel, "input_text", ""), \
                patch.object(pyxel, "btnp", side_effect=lambda key, **kw: key == pyxel.KEY_BACKSPACE), \
                patch("game02.ime_composing", return_value=True):
            self.app.update()
        self.assertEqual(game.input_text, "123")
        with patch.object(pyxel, "input_text", ""), \
                patch.object(pyxel, "btnp", side_effect=lambda key, **kw: key == pyxel.KEY_BACKSPACE), \
                patch("game02.ime_composing", return_value=False):
            self.app.update()
        self.assertEqual(game.input_text, "12")
        x, y, _, _ = game.confirm_ans_button_area
        with patch.object(pyxel, "input_text", ""), \
                patch.object(pyxel, "mouse_x", x + 1), patch.object(pyxel, "mouse_y", y + 1), \
                patch.object(pyxel, "btnp", side_effect=lambda key, **kw: key == pyxel.MOUSE_BUTTON_LEFT):
            self.app.update()
        self.assertEqual(game.user_answer, 12)
        self.assertEqual(game.state, "RESULT")

    def test_finished_games_submit_individual_scores_and_attack_total_once(self):
        self.app.change_scene("Attack")
        player_name = self.app.run_player_name
        self.player.set_name("新しい名前")
        with patch.object(self.app.ranking_service, "submit") as submit:
            for game_id, score in (("Game01", 500), ("Game02", 150), ("Game03", 225)):
                self.assertEqual(self.app.current_scene_id, game_id)
                self.app.add_score(score)
                self.finish(False)
                self.finish(False)
                self.click(self.app.next_button)
        self.assertEqual([call.args for call in submit.call_args_list], [
            ("Game01", self.player.player_id, player_name, 500),
            ("Game02", self.player.player_id, player_name, 150),
            ("Game03", self.player.player_id, player_name, 225),
            ("Attack", self.player.player_id, player_name, 875),
        ])

    def test_title_buttons_and_individual_game(self):
        self.assertEqual(len(self.app.scene.buttons), 4)
        self.click(self.app.scene.buttons[1][0])
        self.assertEqual(self.app.current_scene_id, "GameSelect")
        self.click(self.app.scene.buttons[2][0])
        self.assertEqual(self.app.current_scene_id, "Game03")
        self.assertEqual(self.app.play_mode, "single")
        self.finish(True)
        self.assertEqual([target for _, target in self.app.scene.buttons], ["Title"])
        self.click(self.app.scene.buttons[0][0])
        self.assertEqual(self.app.current_scene_id, "Title")

    def test_all_game_introductions_can_return_to_title(self):
        for mode in ("single", "attack"):
            for game_id in ("Game01", "Game02", "Game03"):
                with self.subTest(mode=mode, game_id=game_id):
                    self.app.change_scene("Title")
                    if mode == "attack":
                        self.app.change_scene("Attack")
                    self.app.change_scene(game_id)
                    self.assertTrue(self.app.is_introduction())
                    with patch.object(self.app.intro_back_button, "draw") as draw:
                        self.app.draw()
                        draw.assert_called_once()
                    with patch.object(self.app.ranking_service, "submit") as submit:
                        self.click(self.app.intro_back_button)
                        submit.assert_not_called()
                    self.assertEqual(self.app.current_scene_id, "Title")
                    self.assertEqual(self.app.play_mode, "single")

    def test_countdown_sounds_once_for_each_number_then_start(self):
        self.app.change_scene("Game03")
        with patch.object(self.app.audio, "play") as sound:
            with patch.object(pyxel, "btnp", side_effect=lambda key, **kw: key == pyxel.KEY_RETURN):
                self.app.update()
            for _ in range(3 * self.app.fps):
                self.app.update()
        self.assertEqual([call.args[0] for call in sound.call_args_list],
                         ["countdown", "countdown", "countdown", "go"])

    def test_record_sound_plays_once_after_banner_delay(self):
        self.app.change_scene("Game01")
        self.finish(True)
        result = self.app.scene
        result.submission.is_new_record = True
        with patch.object(self.app.audio, "play") as sound:
            for _ in range(self.app.fps + result.new_record_delay_frames + 20):
                self.app.update()
        self.assertEqual(sum(call.args[0] == "record" for call in sound.call_args_list), 1)

    def test_score_counter_loop_matches_visible_animation_and_stops_on_exit(self):
        for mode in ("single", "attack"):
            with self.subTest(mode=mode):
                self.app.change_scene("Title")
                self.app.change_scene("Game01" if mode == "single" else "Attack")
                if mode == "attack":
                    self.app.change_scene("Game03")
                self.app.add_score(200)
                self.finish(True)
                if mode == "attack":
                    self.click(self.app.next_button)
                self.assertFalse(self.app.audio._score_counting)
                animation = self.app.scene.breakdown or self.app.score_hud
                for _ in range(1000):
                    self.app.update()
                    if animation.counting:
                        break
                else:
                    self.fail("Score animation did not enter counting phase")
                self.assertTrue(self.app.audio._score_counting)
                self.click(self.app.scene.buttons[0][0])
                self.assertEqual(self.app.current_scene_id, "Title")
                self.assertFalse(self.app.audio._score_counting)

    def test_score_counter_loop_stops_at_end_of_visible_count(self):
        self.app.change_scene("Game01")
        self.app.add_score(200)
        self.finish(True)
        hud = self.app.score_hud
        for _ in range(1000):
            self.app.update()
            if hud.counting:
                break
        self.assertTrue(self.app.audio._score_counting)
        while hud.animating:
            self.app.update()
        self.assertEqual(hud.display_value, 200)
        self.assertFalse(self.app.audio._score_counting)

    def test_result_animations_wait_one_second_without_blocking_buttons(self):
        for mode in ("single", "attack"):
            self.app.change_scene("Title")
            self.app.change_scene("Game01" if mode == "single" else "Attack")
            if mode == "attack":
                self.app.change_scene("Game03")
            self.app.add_score(200)
            self.app.add_score(50, bonus=True)
            self.finish(True)
            if mode == "attack":
                self.click(self.app.next_button)
            result = self.app.scene
            hud = self.app.score_hud
            # アタックではリザルトへ進むクリック時に１フレーム進んでいる。
            frame, shown = hud.frame, hud.display_value
            for _ in range(self.app.fps):
                self.app.update()
                self.assertEqual(hud.frame, frame)
                self.assertEqual(hud.display_value, shown)
                self.assertTrue(result.buttons_enabled)
                if result.breakdown:
                    self.assertEqual(result.breakdown.frame, 0)
            self.assertEqual(hud.value, 250)
            self.app.update()
            self.assertEqual(hud.frame, frame + 1)
            if result.breakdown:
                self.assertEqual(result.breakdown.frame, 1)
            # １秒待機中でもタイトルに戻れる。
            self.app.change_scene("Result")
            self.click(self.app.scene.buttons[0][0])
            self.assertEqual(self.app.current_scene_id, "Title")

    def test_attack_advances_after_failure_or_success(self):
        for success in (False, True):
            with self.subTest(success=success):
                self.click(self.app.scene.buttons[0][0])
                for game_id in ("Game01", "Game02", "Game03"):
                    self.assertEqual(self.app.current_scene_id, game_id)
                    self.assertEqual(self.app.play_mode, "attack")
                    game = self.app.scene
                    self.finish(success)
                    self.assertIs(self.app.scene, game)
                    self.assertEqual(self.app.current_scene_id, game_id)
                    self.assertTrue(self.app.attack_finished)
                    with patch.object(game, "update") as update:
                        self.app.update()
                        update.assert_not_called()
                    self.assertEqual(self.app.next_button.area[1], 210)
                    if game_id == "Game03":
                        self.assertEqual(self.app.next_button.label, "リザルトへ")
                    self.click(self.app.next_button)
                self.assertEqual(self.app.current_scene_id, "Result")
                self.assertEqual(self.app.play_mode, "attack")
                self.assertEqual(self.app.scene.heading, "リザルト")
                self.assertEqual([target for _, target in self.app.scene.buttons], ["Title"])
                self.app.draw()
                self.click(self.app.scene.buttons[0][0])
                self.assertEqual(self.app.current_scene_id, "Title")
                self.assertEqual(self.app.play_mode, "single")

    def test_attack_terminal_states_keep_game_scene_and_enable_button(self):
        self.app.change_scene("Attack")
        for game_id in ("Game01", "Game03"):
            for state in ("GAMEOVER", "CLEAR"):
                self.app.change_scene(game_id)
                game = self.app.scene
                game.state = state
                self.app.update()
                self.assertIs(self.app.scene, game)
                self.assertEqual(self.app.current_scene_id, game_id)
                self.assertTrue(self.app.attack_finished)
                self.assertEqual(self.app.game_cleared, state == "CLEAR")
                with patch.object(pyxel, "text") as text:
                    self.app.draw()
                labels = [call.args[2] for call in text.call_args_list]
                if game_id == "Game01" and state == "GAMEOVER":
                    notice = next(call for call in text.call_args_list if call.args[2] == "GAMEOVER")
                    self.assertGreaterEqual(notice.args[1], 0)
                    self.assertLessEqual(notice.args[1] + 20, game.maze_area[0][1])
                    self.assertEqual(notice.args[3], 8)
                    self.assertIs(notice.args[4], game.font20)
                else:
                    self.assertNotIn("GAMEOVER", labels)
                self.assertNotIn("GAME OVER", labels)
                if game_id == "Game01" and state == "CLEAR":
                    notice = next(call for call in text.call_args_list if call.args[2] == "CLEAR!")
                    self.assertGreaterEqual(notice.args[1], 0)
                    self.assertLessEqual(notice.args[1] + 20, game.maze_area[0][1])
                    self.assertEqual(notice.args[3], 10)
                    self.assertIs(notice.args[4], game.font20)
                else:
                    self.assertNotIn("CLEAR!", labels)

    def test_new_record_banner_appears_on_confirmation_and_cycles_colors(self):
        self.app.change_scene("Game01")
        self.app.add_score(300)
        self.finish(True)
        result = self.app.scene
        receipt = result.submission
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        self.assertFalse(any(call.args[2] == "NEW RECORD!!!" for call in text.call_args_list))
        receipt.updated = receipt.confirmed = receipt.is_new_record = True
        while result.animation_delay_frames or self.app.score_hud.animating:
            self.app.update()
            self.assertFalse(result.new_record_visible)
        self.assertIsNotNone(result.score_completed_frame)
        for _ in range(result.new_record_delay_frames - 1):
            self.app.update()
            self.assertFalse(result.new_record_visible)
        self.app.update()
        self.assertTrue(result.new_record_visible)
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        self.assertTrue(any(call.args[2] == "NEW RECORD!!!" for call in text.call_args_list))
        first = [call.args[3] for call in text.call_args_list
                 if call.args[1] == 20 and call.args[2] == "NEW RECORD!!!"]
        self.assertEqual(len(set(first)), 1)
        for _ in range(5):
            self.app.update()
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        second = [call.args[3] for call in text.call_args_list
                  if call.args[1] == 20 and call.args[2] == "NEW RECORD!!!"]
        self.assertNotEqual(first, second)
        self.click(result.buttons[0][0])
        self.assertEqual(self.app.current_scene_id, "Title")

    def test_previous_play_cannot_trigger_new_record_for_current_result(self):
        self.app.change_scene("Game01")
        self.finish(True)
        old = self.app.scene.submission
        self.app.change_scene("Title")
        self.app.change_scene("Game01")
        self.finish(True)
        current = self.app.scene.submission
        self.assertIsNot(old, current)
        old.is_new_record = True
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        self.assertFalse(any(call.args[2] == "NEW RECORD!!!" for call in text.call_args_list))

    def test_attack_result_uses_attack_record_instead_of_individual_record(self):
        self.app.change_scene("Attack")
        self.app.change_scene("Game03")
        self.finish(True)
        game_record = self.app.submissions["Game03"]
        attack_record = self.app.submissions["Attack"]
        self.click(self.app.next_button)
        self.assertIs(self.app.scene.submission, attack_record)
        game_record.is_new_record = True
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        self.assertFalse(any(call.args[2] == "NEW RECORD!!!" for call in text.call_args_list))
        attack_record.is_new_record = True
        result = self.app.scene
        for _ in range(result.animation_delay_frames + result.breakdown.duration_frames):
            self.app.update()
            self.assertFalse(result.new_record_visible)
        for _ in range(result.new_record_delay_frames - 1):
            self.app.update()
            self.assertFalse(result.new_record_visible)
        self.app.update()
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        self.assertTrue(any(call.args[2] == "NEW RECORD!!!" for call in text.call_args_list))

    def test_late_record_confirmation_appears_after_animation_delay_without_extra_wait(self):
        self.app.change_scene("Game01")
        self.finish(True)
        result = self.app.scene
        for _ in range(self.app.fps + result.new_record_delay_frames):
            self.app.update()
        self.assertFalse(result.new_record_visible)
        result.submission.is_new_record = True
        self.assertTrue(result.new_record_visible)
        self.click(result.buttons[0][0])
        self.assertEqual(self.app.current_scene_id, "Title")

    def test_attack_game02_keeps_completed_answer_on_screen(self):
        self.app.change_scene("Attack")
        self.app.change_scene("Game02")
        game = self.app.scene
        game.state = "RESULT"
        game.current_house_pos = (220, -84)
        game.answer_count = 0
        game.user_answer = 1
        game.time = 180
        self.app.update()
        self.assertIs(self.app.scene, game)
        self.assertTrue(self.app.attack_finished)
        time = game.time
        for _ in range(5):
            self.app.update()
            self.app.draw()
        self.assertEqual(game.time, time)
        self.click(self.app.next_button)
        self.assertEqual(self.app.current_scene_id, "Game03")

    def test_attack_can_advance_and_keep_playing_during_score_animation(self):
        self.app.change_scene("Attack")
        self.app.add_score(120)
        self.finish(False)
        self.click(self.app.next_button)
        self.assertEqual(self.app.current_scene_id, "Game02")
        self.assertTrue(self.app.score_hud.animating)
        self.assertEqual(self.app.score_hud.value, 120)
        game = self.app.scene
        game.state = "PLAY"
        game.max_events = 0
        time_left = game.time_limit
        animation_frame = self.app.score_hud.frame
        for _ in range(5):
            self.app.update()
        self.assertEqual(game.time_limit, time_left - 5)
        self.assertEqual(self.app.score_hud.frame, animation_frame + 5)
        self.finish(True)
        self.click(self.app.next_button)
        self.assertEqual(self.app.current_scene_id, "Game03")
        self.finish(False)
        self.click(self.app.next_button)
        self.assertEqual(self.app.current_scene_id, "Result")
        self.assertTrue(self.app.score_hud.animating)
        self.assertEqual(self.app.score_hud.value, 120)
        self.assertFalse(self.app.attack_finished)
        self.click(self.app.scene.buttons[0][0])
        self.assertEqual(self.app.current_scene_id, "Title")
        self.assertEqual(self.app.score_hud.value, 120)
        self.app.change_scene("Attack")
        self.assertEqual(self.app.score_hud.value, 0)
        self.assertEqual(self.app.score_hud.display_value, 0)
        self.assertFalse(self.app.score_hud.animating)

    def test_score_fades_in_then_merges_then_counts_up_in_order(self):
        hud = self.app.score_hud
        self.assertEqual(hud.display_value, 0)
        self.app.add_score(100)
        self.app.add_score(25)
        self.assertEqual(hud.value, 125)
        self.assertEqual(hud.display_value, 0)
        for _ in range(hud.ENTER_FRAMES // 2):
            hud.update()
        dx, dy, opacity = hud.bonus_pose()
        self.assertGreater(dx, 0)
        self.assertGreater(dy, 0)
        self.assertGreater(opacity, 0)
        self.assertLess(opacity, 1)
        for _ in range(hud.ENTER_FRAMES // 2):
            hud.update()
        self.assertEqual(hud.bonus_pose(), (0, 14, 1))
        for _ in range(hud.HOLD_FRAMES + hud.MERGE_FRAMES):
            hud.update()
        self.assertEqual(hud.bonus_pose(), (0, 0, 1))
        self.assertEqual(hud.display_value, 0)
        hud.update()
        self.assertGreater(hud.display_value, 0)
        self.assertLess(hud.display_value, 100)
        previous = hud.display_value
        while hud.animating:
            hud.update()
            self.assertGreaterEqual(hud.display_value, previous)
            previous = hud.display_value
        self.assertEqual(hud.value, 125)
        self.assertEqual(hud.display_value, 125)

    def test_score_is_hidden_in_game_and_centered_in_result(self):
        self.app.change_scene("Game03")
        self.app.scene.state = "PLAY"
        self.app.add_score(10)
        self.app.score_hud.update()
        frame = self.app.score_hud.frame
        with patch.object(pyxel, "text") as text:
            self.app.draw()
            self.app.draw()
        self.assertFalse(any(call.args[2] == "スコア" for call in text.call_args_list))
        self.finish(False)
        with patch.object(pyxel, "text") as text:
            self.app.draw()
            self.app.draw()
        scores = [call for call in text.call_args_list if call.args[2] == "スコア"]
        self.assertEqual(len(scores), 2)
        hud = self.app.score_hud
        self.assertTrue(all(call.args[0] == 220 - hud.font20.text_width("スコア") // 2
                            and call.args[1] == 86 and call.args[4] is hud.font20 for call in scores))
        values = [call for call in text.call_args_list if call.args[2] == "0"]
        self.assertEqual(len(values), 2)
        self.assertTrue(all(call.args[0] == 220 - hud.font20.text_width("0") // 2
                            and call.args[1] == 110 for call in values))
        self.assertEqual(self.app.score_hud.frame, frame)
        self.app.change_scene("Game01")
        self.assertEqual(self.app.score_hud.value, 0)

    def test_single_game_can_retry_after_failure(self):
        for game_id in ("Game01", "Game02", "Game03"):
            with self.subTest(game_id=game_id):
                self.app.change_scene(game_id)
                old_game = self.app.scene
                self.finish(False)
                self.assertEqual([target for _, target in self.app.scene.buttons], ["Retry", "Title"])
                self.click(self.app.scene.buttons[0][0])
                self.assertEqual(self.app.current_scene_id, game_id)
                self.assertIsNot(self.app.scene, old_game)
                self.assertEqual(self.app.play_mode, "single")

    def test_game01_and_game03_report_clear_and_failure(self):
        for game_id in ("Game01", "Game03"):
            for state in ("CLEAR", "GAMEOVER"):
                self.app.change_scene(game_id)
                self.app.scene.state = state
                self.app.update()
                self.assertEqual(self.app.current_scene_id, "Result")
                self.assertEqual(self.app.game_cleared, state == "CLEAR")

    def test_maze_scores_only_play_time_and_floors_bonus(self):
        self.app.change_scene("Game01")
        game = self.app.scene
        with patch.object(pyxel, "btnp", return_value=False):
            for _ in range(90):
                self.app.update()
        self.assertEqual(game.elapsed_frames, 0)
        game.state = "SETUP"
        x, y, _, _ = game.start_area
        with patch.object(pyxel, "mouse_x", x + 1), \
                patch.object(pyxel, "mouse_y", y + 1), \
                patch.object(pyxel, "btnp", return_value=True), \
                patch.object(pyxel, "pget", return_value=0):
            self.app.update()
            self.assertEqual(game.elapsed_frames, 0)
            for _ in range(419):
                self.app.update()
        x, y, _, _ = game.goal_area
        with patch.object(pyxel, "mouse_x", x + 1), \
                patch.object(pyxel, "mouse_y", y + 1), \
                patch.object(pyxel, "pget", return_value=0):
            self.app.update()
        self.assertEqual(game.elapsed_frames, 420)  # 7秒 → floor(3000 / 7) = 428
        self.assertEqual(game.state, "CLEAR")
        self.app.update()
        self.assertEqual([event.amount for event in self.app.score_hud.pending], [200, 428])
        # 終了通知が繰り返されても基本点・ボーナスは一度だけ。
        game.update()
        self.assertEqual([event.amount for event in self.app.score_hud.pending], [200, 428])

    def test_maze_wall_collision_does_not_award_points(self):
        self.app.change_scene("Game01")
        game = self.app.scene
        game.state = "PLAY"
        with patch.object(pyxel, "pget", return_value=game.stage_color):
            self.app.update()
        self.assertEqual(game.state, "GAMEOVER")
        self.app.update()
        self.assertEqual(self.app.score_hud.value, 0)
        self.assertFalse(self.app.score_hud.animating)

    def test_counting_awards_partial_credit_in_both_directions(self):
        for error in range(-4, 5):
            self.app.change_scene("Game02")
            game = self.app.scene
            game.state = "RESULT"
            game.current_house_pos = (220, -84)
            game.answer_count = 5
            game.user_answer = 5 + error
            game.wotu_list = [
                {"timer": 20, "delay": 0, "duration": 20,
                 "sx": 200, "sy": 120, "tx": 40, "ty": 140,
                 "x": 40, "y": 140} for _ in range(5)
            ]
            game.time = 180
            self.app.update()
            base = {0: 200, 1: 150, 2: 100, 3: 100}.get(abs(error), 0)
            expected = [base] if base else []
            self.assertEqual(self.app.score_hud.value, base)
            self.assertEqual(self.app.game_cleared, error == 0)
            self.assertEqual([event.amount for event in self.app.score_hud.pending], expected)
            game.update()
            self.assertEqual([event.amount for event in self.app.score_hud.pending], expected)

    def test_shooter_counts_fired_and_hit_bullets_and_keeps_kill(self):
        self.app.change_scene("Game03")
        game = self.app.scene
        game.state = "PLAY"
        with patch.object(pyxel, "btn", return_value=True):
            game._update_player()
            game._update_player()  # クールダウン中は発射数を増やさない。
            self.assertEqual(game.shots_fired, 1)
            game.shoot_cooldown = 0
            game._update_player()
        self.assertEqual(game.shots_fired, 2)
        game.boss.hp = 2
        game.player_bullets[0].x = game.boss.center_x
        game.player_bullets[0].y = game.boss.center_y
        game.player_bullets[1].x = 0
        game.enemy_bullets = [Bullet(game.player_x + 5, game.player_y + 4, 0, 0, 8)]
        game._check_collisions()
        self.assertEqual(game.state, "CLEAR")
        self.assertEqual(game.shots_hit, 1)
        game.elapsed_frames = 600
        self.app.update()
        # 命中率50%、10秒 → 25 + 300 = 325
        self.assertEqual([event.amount for event in self.app.score_hud.pending], [200, 300, 25, 100])
        game.update()
        self.assertEqual([event.amount for event in self.app.score_hud.pending], [200, 300, 25, 100])

    def test_shooter_bonus_rounding_maximum_and_no_shots(self):
        for fired, hit, frames, expected in ((3, 2, 600, [200, 300, 44, 100]), (5, 5, 600, [200, 300, 100, 100]),
                                             (0, 0, 600, [200, 300, 100]), (3, 2, 420, [200, 428, 44, 100])):
            with self.subTest(fired=fired, hit=hit):
                self.app.change_scene("Game03")
                game = self.app.scene
                game.state = "CLEAR"
                game.shots_fired, game.shots_hit = fired, hit
                game.elapsed_frames = frames
                self.app.update()
                self.assertEqual([event.amount for event in self.app.score_hud.pending], expected)
                labels = [event.label for event in self.app.score_hud.pending]
                self.assertEqual(labels, ["基礎点", "タイムボーナス", "命中率ボーナス", "ハートボーナス"]
                                 if hit else ["基礎点", "タイムボーナス", "ハートボーナス"])

    def test_shooter_elapsed_time_is_top_right_only_during_play(self):
        self.app.change_scene("Game03")
        game = self.app.scene
        game.state = "PLAY"
        game.elapsed_frames = 750
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        clock = next(call for call in text.call_args_list if call.args[2].startswith("経過時間"))
        self.assertEqual(clock.args[2], "経過時間 12.5秒")
        self.assertEqual(clock.args[0] + game.font10.text_width(clock.args[2]), 432)
        self.assertEqual(clock.args[1], 24)
        game.state = "COUNTDOWN"
        game.countdown_frames = 180
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        self.assertFalse(any(call.args[2].startswith("経過時間") for call in text.call_args_list))

    def test_single_result_additions_show_score_reason_and_hold_for_reading(self):
        self.app.change_scene("Game03")
        game = self.app.scene
        game.state = "CLEAR"
        game.shots_hit, game.shots_fired, game.elapsed_frames = 1, 2, 600
        self.app.update()
        hud = self.app.score_hud
        labels = []
        for expected in ("+200（基礎点）", "+300（タイムボーナス）", "+25（命中率ボーナス）", "+100（ハートボーナス）"):
            while hud.amount is None:
                self.app.update()
            while hud.frame < hud.ENTER_FRAMES:
                self.app.update()
            with patch.object(pyxel, "text") as text:
                self.app.draw()
            labels.extend(call.args[2] for call in text.call_args_list if call.args[2] == expected)
            # 後続の文字は前のカウント中から表示され、停止時間の一部も先に進む。
            for _ in range(hud.ENTER_FRAMES + hud.HOLD_FRAMES - hud.frame):
                self.app.update()
                self.assertEqual(hud.bonus_pose(), (0, 14, 1))
            while hud.amount is not None:
                self.app.update()
        self.assertEqual(labels, ["+200（基礎点）", "+300（タイムボーナス）", "+25（命中率ボーナス）", "+100（ハートボーナス）"])
        self.assertEqual(hud.value, 625)
        self.assertEqual(hud.display_value, 625)

    def test_shooter_timer_counts_only_play_until_defeat_of_boss(self):
        self.app.change_scene("Game03")
        game = self.app.scene
        with patch.object(pyxel, "btnp", return_value=False):
            for _ in range(15):
                self.app.update()
        self.assertEqual(game.elapsed_frames, 0)
        with patch.object(pyxel, "btnp", side_effect=lambda key, **kw: key == pyxel.KEY_RETURN):
            self.app.update()
        self.assertEqual(game.state, "COUNTDOWN")
        boss_x = game.boss.x
        for remaining in range(3 * self.app.fps - 1, -1, -1):
            self.app.update()
            self.assertEqual(game.countdown_frames, remaining)
            self.assertEqual(game.elapsed_frames, 0)
            self.assertEqual(game.shots_fired, 0)
            self.assertEqual(game.boss.x, boss_x)
        self.assertEqual(game.state, "PLAY")
        self.assertEqual(game.elapsed_frames, 0)
        with patch.object(game, "_update_player"), patch.object(game, "_update_boss"), \
                patch.object(game, "_update_bullets"), patch.object(game, "_check_collisions"):
            for _ in range(420):
                self.app.update()
        game.shots_hit, game.shots_fired = 2, 4
        game.state = "CLEAR"
        self.app.update()
        self.assertEqual(game.elapsed_frames, 420)
        self.assertEqual([event.amount for event in self.app.score_hud.pending], [200, 428, 25, 100])
        game.reset_game()
        self.assertEqual(game.elapsed_frames, 0)

    def test_shooter_failure_awards_damage_points_without_accuracy_bonus(self):
        for maximum, remaining, expected in ((100, 100, 0), (100, 75, 50),
                                               (100, 50, 100), (100, 1, 198),
                                               (300, 199, 67)):
            with self.subTest(maximum=maximum, remaining=remaining):
                self.app.change_scene("Game03")
                game = self.app.scene
                game.state = "GAMEOVER"
                game.boss.max_hp, game.boss.hp = maximum, remaining
                # 命中率100%でも敗北時には命中率ボーナスを付けない。
                game.shots_fired = game.shots_hit = 10
                self.app.update()
                self.assertEqual(self.app.score_hud.value, expected)
                self.assertFalse(self.app.game_cleared)
                queue = [expected] if expected else []
                self.assertEqual([event.amount for event in self.app.score_hud.pending], queue)
                game.update()
                self.assertEqual(self.app.score_hud.value, expected)
                self.assertEqual([event.amount for event in self.app.score_hud.pending], queue)

    def test_shooter_loses_one_heart_per_hit_with_one_second_invulnerability(self):
        self.app.change_scene("Game03")
        game = self.app.scene
        game.state = "PLAY"
        self.assertEqual(game.player_hp, 3)
        game.enemy_bullets = [Bullet(game.player_x + 5, game.player_y + 4, 0, 0, 8)
                              for _ in range(3)]
        game._check_collisions()
        self.assertEqual(game.player_hp, 2)
        self.assertEqual(game.state, "PLAY")
        self.assertFalse(game.enemy_bullets[0].is_alive)
        game._check_collisions()
        self.assertEqual(game.player_hp, 2)
        with patch.object(game, "_update_player"), patch.object(game, "_update_boss"), \
                patch.object(game, "_update_bullets"):
            for _ in range(self.app.fps - 1):
                self.app.update()
                self.assertEqual(game.player_hp, 2)
            self.app.update()
            self.assertEqual(game.player_hp, 1)
            self.assertEqual(game.state, "PLAY")
            for _ in range(self.app.fps):
                self.app.update()
        self.assertEqual(game.player_hp, 0)
        self.assertEqual(game.state, "GAMEOVER")
        self.app.update()
        self.assertEqual(self.app.current_scene_id, "Result")
        self.assertEqual(self.app.score_hud.value, 0)

    def test_shooter_heart_images_switch_and_retry_restores_health(self):
        self.app.change_scene("Game03")
        game = self.app.scene
        game.state = "PLAY"
        for hp in (3, 2, 1, 0):
            game.player_hp = hp
            with patch.object(pyxel, "blt") as blt:
                self.app.draw()
            hearts = [call for call in blt.call_args_list if call.args[2] == 1]
            self.assertEqual(len(hearts), 3)
            self.assertEqual([call.args[3] for call in hearts], [0] * hp + [32] * (3 - hp))
        game.invincible_frames = 30
        game.reset_game()
        self.assertEqual(game.player_hp, 3)
        self.assertEqual(game.invincible_frames, 0)

    def test_shooter_awards_heart_bonus_only_on_clear_and_only_once(self):
        for hp, expected in ((1, 30), (2, 60), (3, 100)):
            for state in ("CLEAR", "GAMEOVER"):
                with self.subTest(hp=hp, state=state):
                    self.app.change_scene("Game03")
                    game = self.app.scene
                    game.player_hp = hp
                    game.state = state
                    game.elapsed_frames = 600
                    self.app.update()
                    additions = [event for event in self.app.score_hud.pending
                                 if event.label == "ハートボーナス"]
                    self.assertEqual([event.amount for event in additions], [expected] if state == "CLEAR" else [])
                    total = self.app.score_hud.value
                    game.update()
                    self.assertEqual(self.app.score_hud.value, total)

    def test_attack_carries_partial_credit_to_final_result(self):
        self.app.change_scene("Attack")
        self.app.scene.state = "GAMEOVER"
        self.app.update()
        self.click(self.app.next_button)
        game = self.app.scene
        game.state = "RESULT"
        game.current_house_pos = (220, -84)
        game.answer_count, game.user_answer = 0, 1
        game.time = 180
        self.app.update()
        self.assertEqual(self.app.score_hud.value, 150)
        self.click(self.app.next_button)
        game = self.app.scene
        game.state = "GAMEOVER"
        game.boss.hp = 50
        self.app.update()
        self.assertEqual(self.app.score_hud.value, 250)
        self.click(self.app.next_button)
        self.assertEqual(self.app.current_scene_id, "Result")
        self.assertEqual(self.app.score_hud.value, 250)

    def test_next_score_label_enters_before_previous_count_finishes(self):
        hud = self.app.score_hud
        hud.reset()
        hud.add(200, "基礎点")
        hud.add(428, "タイムボーナス")
        duration = hud.ENTER_FRAMES + hud.HOLD_FRAMES + hud.MERGE_FRAMES + hud.COUNT_FRAMES
        for _ in range(duration - hud.OVERLAP_FRAMES):
            hud.update()
        self.assertEqual(hud.preview_frame, 0)
        hud.update()
        self.assertTrue(hud.counting)
        self.assertEqual(hud.preview_frame, 1)
        with patch.object(pyxel, "text") as text:
            hud.draw()
        self.assertIn("+428（タイムボーナス）", [call.args[2] for call in text.call_args_list])
        for _ in range(hud.OVERLAP_FRAMES - 1):
            hud.update()
        self.assertEqual(hud.display_value, 200)
        self.assertEqual(hud.preview_frame, hud.OVERLAP_FRAMES)
        hud.update()
        self.assertEqual(hud.amount, 428)
        self.assertEqual(hud.frame, hud.OVERLAP_FRAMES + 1)
        self.assertEqual(hud.display_value, 200)
        while hud.animating:
            hud.update()
        self.assertEqual(hud.display_value, 628)

    def test_base_and_bonus_animate_separately_with_total_already_committed(self):
        self.app.change_scene("Game01")
        game = self.app.scene
        game.state = "CLEAR"
        game.elapsed_frames = 420
        self.app.update()
        result = self.app.scene
        self.assertTrue(result.buttons_enabled)
        hud = self.app.score_hud
        self.assertEqual(hud.value, 628)
        self.assertEqual(hud.display_value, 0)
        for _ in range(self.app.fps + hud.ENTER_FRAMES + hud.HOLD_FRAMES + hud.MERGE_FRAMES + hud.COUNT_FRAMES):
            self.app.update()
        self.assertEqual(hud.value, 628)
        self.assertEqual(hud.display_value, 200)
        self.assertEqual([event.amount for event in hud.pending], [428])
        self.assertTrue(result.buttons_enabled)
        self.app.update()
        self.assertEqual(hud.amount, 428)
        self.assertEqual(hud.display_value, 200)
        while hud.animating:
            self.app.update()
        self.assertEqual(hud.value, 628)
        self.assertTrue(result.buttons_enabled)
        self.click(result.buttons[0][0])
        self.assertEqual(self.app.current_scene_id, "Title")

    def test_single_game_can_leave_result_during_animation_without_losing_total(self):
        self.app.change_scene("Game01")
        self.app.scene.state = "CLEAR"
        self.app.scene.elapsed_frames = 420
        self.app.update()
        hud = self.app.score_hud
        self.assertTrue(hud.animating)
        self.assertEqual(hud.value, 628)
        self.click(self.app.scene.buttons[0][0])
        self.assertEqual(self.app.current_scene_id, "Title")
        self.assertEqual(hud.value, 628)
        while hud.animating:
            self.app.update()
        self.assertEqual(hud.display_value, 628)
        self.app.change_scene("Game02")
        self.assertEqual(hud.value, 0)
        self.assertEqual(hud.display_value, 0)

    def test_awards_during_active_animation_update_total_without_display_jumps(self):
        hud = self.app.score_hud
        self.app.add_score(200)
        for _ in range(hud.ENTER_FRAMES + hud.HOLD_FRAMES + hud.MERGE_FRAMES + 1):
            hud.update()
        shown = hud.display_value
        self.app.add_score(428)
        self.assertEqual(hud.value, 628)
        self.assertEqual(hud.display_value, shown)
        previous = shown
        while hud.animating:
            hud.update()
            self.assertGreaterEqual(hud.display_value, previous)
            self.assertLessEqual(hud.display_value, hud.value)
            previous = hud.display_value
        self.assertEqual(hud.display_value, 628)

    def test_attack_sums_actual_scores_from_all_games(self):
        self.app.change_scene("Attack")
        self.app.scene.state = "CLEAR"
        self.app.scene.elapsed_frames = 600  # 10秒: 200 + 300
        for game_id, expected in (("Game01", 500), ("Game02", 700), ("Game03", 1344)):
            self.assertEqual(self.app.current_scene_id, game_id)
            game = self.app.scene
            if game_id == "Game02":
                game.state = "RESULT"
                game.current_house_pos = (220, -84)
                game.answer_count = game.user_answer = 0
                game.time = 180
            elif game_id == "Game03":
                game.state = "CLEAR"
                game.shots_hit, game.shots_fired = 2, 3
                game.elapsed_frames = 600
            self.app.update()
            while self.app.score_hud.animating:
                self.app.update()
            self.assertEqual(self.app.score_hud.value, expected)
            self.click(self.app.next_button)
        self.assertEqual(self.app.current_scene_id, "Result")
        self.assertEqual(self.app.score_hud.value, 1344)
        self.assertEqual(self.app.game_scores, {
            "Game01": {"base": 200, "bonus": 300},
            "Game02": {"base": 200, "bonus": 0},
            "Game03": {"base": 200, "bonus": 444},
        })
        view = self.app.scene.breakdown
        self.assertEqual(view.display_total, 0)
        # 途中の加点演出が完了済みでも、最終リザルトで内訳を再生する。
        for _ in range(self.app.fps + view.duration_frames):
            self.app.update()
        self.assertEqual(view.display_total, 1344)
        self.assertEqual(self.app.score_hud.value, 1344)
        self.app.change_scene("Title")
        self.app.change_scene("Attack")
        self.assertTrue(all(parts == {"base": 0, "bonus": 0}
                            for parts in self.app.game_scores.values()))

    def test_game02_waits_for_answer_animation_including_zero(self):
        for correct in (False, True):
            self.app.change_scene("Game02")
            game = self.app.scene
            game.state = "RESULT"
            game.current_house_pos = (220, -84)
            game.answer_count = 0
            game.user_answer = 0 if correct else 1
            game.time = 0
            for _ in range(180):
                self.app.update()
            self.assertEqual(self.app.current_scene_id, "Game02")
            self.app.update()
            self.assertEqual(self.app.current_scene_id, "Result")
            self.assertEqual(self.app.game_cleared, correct)

    def test_game02_waits_until_last_character_and_drawing_does_not_advance_timer(self):
        self.app.change_scene("Game02")
        game = self.app.scene
        game.state = "RESULT"
        game.current_house_pos = (220, -84)
        game.answer_count = game.user_answer = 1
        game.wotu_list = [{"timer": 0, "delay": 4, "duration": 20,
                           "sx": 200, "sy": 120, "tx": 40, "ty": 140,
                           "x": 200, "y": 120}]
        for _ in range(4):
            self.app.update()
        self.assertEqual(game.time, 0)
        for _ in range(180):
            self.app.update()
            self.app.draw()
            self.app.draw()
        self.assertEqual(game.time, 180)
        self.assertEqual(self.app.current_scene_id, "Game02")
        self.app.update()
        self.assertEqual(self.app.current_scene_id, "Result")
        self.assertTrue(self.app.game_cleared)

    def test_rankings_top_five_and_placeholders(self):
        self.app.change_scene("Score")
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        self.assertEqual(sum(call.args[2] == "---" for call in text.call_args_list), 10)
        self.app.rankings["Attack"] = [
            {"name": f"User{i}", "score": i * 10} for i in range(7)
        ]
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        names = [call.args[2] for call in text.call_args_list if call.args[0] == 105]
        self.assertEqual(names, ["User6", "User5", "User4", "User3", "User2"])
        self.app.rankings["Attack"] = self.app.rankings["Attack"][:2]
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        self.assertEqual(sum(call.args[2] == "---" for call in text.call_args_list), 6)
        for expected in (3, 1, 0, 2, 2, 0):
            self.click(self.app.scene.tabs[expected])
            self.assertEqual(self.app.scene.category, expected)
            with patch.object(pyxel, "text") as text:
                self.app.draw()
            names = [call.args[2] for call in text.call_args_list if call.args[0] == 105]
            self.assertEqual(names, ["User1", "User0", "---", "---", "---"]
                             if expected == 0 else ["---"] * 5)

    def test_settings_save_reload_and_independent_channel_gains(self):
        self.app.change_scene("Settings")
        self.assertEqual([key for key, _, _ in self.app.scene.controls], ["se_volume"])
        se_minus = self.app.scene.controls[0][1]
        with patch.object(pyxel, "text") as text:
            self.app.draw()
        labels = [call.args[2] for call in text.call_args_list]
        self.assertIn("SE 音量", labels)
        self.assertFalse(any("BGM" in label for label in labels))
        self.assertEqual(self.settings.se_volume, 0.5)
        bgm_gain = pyxel.channels[2].gain
        self.assertGreater(pyxel.channels[0].gain, 0)
        self.click(se_minus)
        self.assertEqual(pyxel.channels[2].gain, bgm_gain)
        reloaded = Settings(self.settings.path)
        self.assertEqual(reloaded.se_volume, 0.4)
        self.click(self.app.scene.back)
        self.assertEqual(self.app.current_scene_id, "Title")

    def test_bad_settings_fall_back_to_defaults(self):
        for contents in ("{", "[]", json.dumps({"bgm_volume": -1, "se_volume": "bad"})):
            self.settings.path.write_text(contents, encoding="utf-8")
            settings = Settings(self.settings.path)
            self.assertEqual((settings.bgm_volume, settings.se_volume), (0.5, 0.5))

    def test_settings_save_error_keeps_screen_open(self):
        self.app.change_scene("Settings")
        with patch.object(self.settings, "save", side_effect=OSError("read only")):
            self.click(self.app.scene.back)
        self.assertEqual(self.app.current_scene_id, "Settings")
        self.assertTrue(self.app.scene.error)


if __name__ == "__main__":
    unittest.main()
