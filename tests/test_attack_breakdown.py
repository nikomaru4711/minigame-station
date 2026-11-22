from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from attack_breakdown import AttackBreakdown
from score_hud import ScoreAddition


class AttackBreakdownTests(unittest.TestCase):
    def setUp(self):
        self.scores = {"Game01": {"base": 200, "bonus": 428},
                       "Game02": {"base": 150, "bonus": 0},
                       "Game03": {"base": 200, "bonus": 25}}
        self.view = AttackBreakdown(self.scores)

    def advance(self, frames):
        for _ in range(frames):
            self.view.update()

    def test_base_and_bonus_animate_separately_in_game_order(self):
        self.assertEqual(self.view.display_total, 0)
        self.advance(self.view.PART_FRAMES // 2)
        self.assertGreater(self.view.shown(0, 0), 0)
        self.assertLess(self.view.shown(0, 0), 200)
        self.assertEqual(self.view.shown(0, 1), 0)
        self.advance(self.view.PART_FRAMES // 2)
        self.assertEqual(self.view.shown(0, 0), 200)
        self.assertEqual(self.view.shown(0, 1), 0)
        self.advance(self.view.PART_FRAMES // 2)
        self.assertGreater(self.view.shown(0, 1), 0)
        self.assertEqual(self.view.shown(1, 0), 0)
        self.advance(self.view.PART_FRAMES // 2)
        self.assertEqual(self.view.display_total, 628)
        self.advance(2 * self.view.PART_FRAMES)
        self.assertEqual(self.view.display_total, 778)
        self.advance(2 * self.view.PART_FRAMES)
        self.assertEqual(self.view.display_total, 1003)

    def test_next_label_enters_early_without_adding_next_score(self):
        self.advance(self.view.PART_FRAMES - self.view.OVERLAP_FRAMES)
        self.assertEqual(self.view.addition_preview()[0].label, "基礎点")
        self.advance(1)
        event, elapsed = self.view.addition_preview()
        self.assertEqual(event, ScoreAddition(428, "タイムボーナス"))
        self.assertEqual(elapsed, 1)
        self.assertEqual(self.view.shown(0, 1), 0)
        self.advance(self.view.OVERLAP_FRAMES - 1)
        self.assertEqual(self.view.addition_preview(), (event, self.view.OVERLAP_FRAMES))
        self.assertEqual(self.view.shown(0, 1), 0)
        self.advance(1)
        self.assertGreater(self.view.shown(0, 1), 0)

    def test_total_is_monotonic_and_final_values_do_not_change(self):
        previous = 0
        for _ in range(self.view.duration_frames + 40):
            self.view.update()
            self.assertGreaterEqual(self.view.display_total, previous)
            self.assertLessEqual(self.view.display_total, 1003)
            previous = self.view.display_total
        self.assertEqual(self.view.frame, self.view.duration_frames)
        self.assertEqual(self.view.display_total, 1003)

    def test_score_snapshot_and_replay_are_independent_from_confirmed_scores(self):
        self.advance(self.view.duration_frames)
        replay = AttackBreakdown(self.scores)
        self.assertEqual(replay.display_total, 0)
        self.scores["Game01"]["base"] = 0
        self.assertEqual(self.view.display_total, 1003)
        self.assertEqual(replay.scores[0], (200, 428))

    def test_all_zero_results_finish_without_negative_values(self):
        view = AttackBreakdown({key: {"base": 0, "bonus": 0} for key in self.scores})
        for _ in range(view.duration_frames):
            view.update()
            self.assertEqual(view.display_total, 0)

    def test_named_time_and_accuracy_bonuses_animate_independently(self):
        self.scores["Game03"]["bonus"] = 325
        events = {
            "Game01": [ScoreAddition(200, "基礎点"), ScoreAddition(428, "タイムボーナス")],
            "Game02": [ScoreAddition(150, "基礎点")],
            "Game03": [ScoreAddition(200, "基礎点"), ScoreAddition(300, "タイムボーナス"),
                       ScoreAddition(25, "命中率ボーナス")],
        }
        view = AttackBreakdown(self.scores, events)
        self.assertEqual([event.label for event in view.events[2]],
                         ["基礎点", "タイムボーナス", "命中率ボーナス"])
        for _ in range(4 * view.PART_FRAMES):
            view.update()
        self.assertEqual(view.display_total, 978)
        self.assertEqual(view.shown(2, 1), 0)
        self.assertEqual(view.shown(2, 2), 0)
        for _ in range(view.PART_FRAMES):
            view.update()
        self.assertEqual(view.display_total, 1278)
        self.assertEqual(view.shown(2, 2), 0)
        for _ in range(view.PART_FRAMES):
            view.update()
        self.assertEqual(view.display_total, 1303)


if __name__ == "__main__":
    unittest.main()
