"""Testy nowych funkcji gry (zoom, aggro, szarża czerwonego kraba, pełny ekran, wejście). Uruchom: python -m unittest discover tests (z katalogu gry), Qt offscreen."""
import math
import os
import sys
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from game import logic  # noqa: E402
from game.logic import AGGRO_RANGE_PX, Enemy, Game, turn_toward, wrap_angle  # noqa: E402

APP = QApplication.instance() or QApplication(sys.argv[:1])
DEFAULT_MAX = math.hypot(960, 540)


def started(zoom):
    game = Game()
    game.begin(300, 1, 60, 3, zoom)
    return game


def enemy_at(game, kind, color, distance):
    """Wróg w zadanej odległości (środek do środka) na prawo od gracza; dla dystansu większego niż plansza pozycja jest poza nią (to tylko test)."""
    enemy = Enemy(game, kind, color)
    p = game.player
    enemy.x = p.x + p.w / 2 + distance - enemy.w / 2
    enemy.y = p.y + p.h / 2 - enemy.h / 2
    return enemy


class AngleTests(unittest.TestCase):
    def test_wrap(self):
        for a, b in [(math.pi + 0.1, -math.pi + 0.1), (-math.pi - 0.1, math.pi - 0.1), (0, 0), (math.pi / 2, math.pi / 2), (-math.pi / 2, -math.pi / 2)]:
            self.assertAlmostEqual(wrap_angle(a), b)

    def test_turn_shortest_way_across_180(self):
        near = math.pi - 0.1
        # 3.04 -> -3.04: różnica 0.2 rad przez 180, nie 6.08 rad przez 0
        self.assertLess(abs(wrap_angle(turn_toward(near, -near) + near)), 0.2 + 1e-9)
        self.assertLess(abs(wrap_angle(turn_toward(-near, near) + near)), 0.2 + 1e-9)

    def test_turn_around_points(self):
        for start in (0.0, math.pi / 2, -math.pi / 2, math.pi - 0.01, -math.pi + 0.01):
            for target in (0.0, math.pi / 2, -math.pi / 2, math.pi - 0.01, -math.pi + 0.01, 3.0, -3.0):
                a = start
                diff = abs(wrap_angle(target - start))
                for _ in range(40):
                    previous = abs(wrap_angle(target - a))
                    a = turn_toward(a, target)
                    self.assertGreaterEqual(a, -math.pi)
                    self.assertLess(a, math.pi)
                    self.assertLessEqual(abs(wrap_angle(target - a)), previous + 1e-9, 'kąt nie może się oddalać od celu')
                self.assertAlmostEqual(abs(wrap_angle(target - a)), 0, places=9, msg=(start, target, diff))

    def test_step_is_limited(self):
        self.assertAlmostEqual(turn_toward(0, 2), logic.TURN_STEP)
        self.assertAlmostEqual(turn_toward(0, -2), -logic.TURN_STEP)
        self.assertAlmostEqual(turn_toward(0, 0.05), 0.05)  # nie przeskakuje celu


class ZoomTests(unittest.TestCase):
    def count_spawned(self, zoom, frames=10):
        game = started(zoom)
        game.threat = 10 ** 9
        for _ in range(frames):
            game.advance(type('C', (), dict(up=0, left=0, down=0, right=0, fire=0, mouse_x=0, mouse_y=0))(), (0, 0))
        return len(game.enemies), game

    def test_default_is_unchanged(self):
        n, game = self.count_spawned(1.0)
        self.assertEqual(n, 4)
        self.assertEqual((game.player.w, game.player.h, game.player.x, game.player.y), (30, 30, 475, 255))
        enemy = Enemy(game, 0, 0)
        self.assertEqual((enemy.w, enemy.h, enemy.cost), (30, 21, 15))

    def test_spawn_count_and_sizes(self):
        for zoom, row, side in [(0.5, 8, 15), (0.75, 5, 22), (1.0, 4, 30), (1.5, 3, 45)]:
            n, game = self.count_spawned(zoom)
            self.assertEqual(n, row, zoom)
            self.assertEqual(game.player.w, round(30 * zoom))
            self.assertTrue(all(e.w == round(30 * zoom) for e in game.enemies))
            self.assertEqual(Enemy(game, 1, 0).h, int(30 * zoom))

    def test_bullets_scale(self):
        game = started(0.5)
        logic.Bullet(game, game.player, 0, 0)
        logic.Bullet(game, game.player, 0, 2)
        logic.PlayerBullet(game, True)
        self.assertEqual([b.w for b in game.bullets], [5, 8, 4])

    def test_threat_budget_allows_more_enemies(self):
        def alive(zoom):
            game = started(zoom)
            ctl = type('C', (), dict(up=0, left=0, down=0, right=0, fire=0, mouse_x=0, mouse_y=0))()
            for _ in range(60):
                game.advance(ctl, (0, 0))
            return len(game.enemies)
        self.assertGreater(alive(0.5), 1.7 * alive(1.0))

    def test_player_stays_in_bounds(self):
        game = started(0.5)
        ctl = type('C', (), dict(up=0, left=0, down=1, right=1, fire=0, mouse_x=0, mouse_y=0))()
        for _ in range(400):
            game.advance(ctl, (0, 0))
        self.assertEqual((game.player.x, game.player.y), (960 - 15, 540 - 15))


class AggroTests(unittest.TestCase):
    def test_constants(self):
        self.assertAlmostEqual(AGGRO_RANGE_PX, 1.2 * DEFAULT_MAX)

    def test_default_zoom_covers_whole_map(self):
        game = started(1.0)
        game.player.x, game.player.y = 0, 0
        enemy = Enemy(game, 1, 0)
        enemy.x, enemy.y = 960, 540
        self.assertTrue(enemy.in_aggro_range(game))

    def test_zoom_half_inside_and_outside(self):
        game = started(0.5)
        self.assertTrue(enemy_at(game, 1, 0, 1.2 * DEFAULT_MAX - 1).in_aggro_range(game))
        self.assertFalse(enemy_at(game, 1, 0, 1.3 * DEFAULT_MAX).in_aggro_range(game))

    def test_outside_range_enemy_does_not_attack(self):
        game = started(1.0)
        far = enemy_at(game, 1, 0, 1.3 * DEFAULT_MAX)  # kałamarnica biała: strzela
        near = enemy_at(game, 1, 0, 200)
        far.attack(game)
        near.attack(game)
        self.assertEqual((far.cooldown, near.cooldown > 0), (0, True))

    def test_started_attack_is_finished(self):
        game = started(1.0)
        crab = enemy_at(game, 0, 3, 1.3 * DEFAULT_MAX)
        crab.is_shooting = 5
        crab.is_normal_moving = False
        crab.cooldown = 1
        game.frame = 5
        crab.attack(game)
        self.assertGreater(crab.is_shooting, 5)


class RedCrabTests(unittest.TestCase):
    def test_charge_turns_across_180(self):
        game = started(1.0)
        crab = enemy_at(game, 0, 3, -100)  # wróg po lewej od gracza: aim_at ~ +-180 zależnie od znaku y
        crab.y = game.player.y + 1
        crab.is_normal_moving = False
        crab.is_shooting = 70
        crab.aim_angle = math.pi - 0.05
        game.frame = 100
        target = crab.aim_at(game.player)
        self.assertGreater(abs(target), 3.0)
        crab.steer(target)
        self.assertLess(abs(wrap_angle(target - crab.aim_angle)), 0.1)  # skręcił krótką drogą przez 180, nie wokół koła
        crab.aim_angle = -math.pi + 0.05
        crab.steer(math.pi - 0.05)
        self.assertLess(abs(wrap_angle(math.pi - 0.05 - crab.aim_angle)), 0.1)

    def test_charge_hits_player_from_every_side(self):
        for dx, dy in [(300, 0), (-300, 0), (0, 200), (0, -200), (250, 150), (-250, -150)]:
            game = started(1.0)
            game.player.x, game.player.y = 480, 270
            crab = Enemy(game, 0, 3)
            crab.x, crab.y = 480 + dx, 270 + dy
            crab.is_normal_moving = False
            crab.cooldown = 1
            best = 10 ** 9
            for _ in range(400):
                game.frame += 1
                crab.attack(game)
                best = min(best, math.hypot(crab.x - game.player.x, crab.y - game.player.y))
                crab.x = max(-150, min(1100, crab.x)); crab.y = max(-100, min(600, crab.y))
            self.assertLess(best, 60, (dx, dy))


class WindowTests(unittest.TestCase):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.app = self.win = None

    def run(self, result=None):
        from game.app import GameApp
        with open('assets/stylesheet.qss') as f:
            self.app = GameApp(f.read())
        self.win = self.app.window
        self.win.show()
        APP.processEvents()
        try:
            return super().run(result)
        finally:
            self.win.close()

    def test_fullscreen_toggle(self):
        self.win.fullscreen.setChecked(True)
        APP.processEvents()
        self.assertTrue(self.win.windowState() & Qt.WindowFullScreen)
        self.assertTrue(self.win.windowFlags() & Qt.FramelessWindowHint)
        self.assertTrue(self.win.isVisible())
        self.assertGreater(self.win.canvas_view.transform().m11(), 0)
        self.win.fullscreen.setChecked(False)
        APP.processEvents()
        self.assertFalse(self.win.windowState() & Qt.WindowFullScreen)
        self.assertFalse(self.win.windowFlags() & Qt.FramelessWindowHint)

    def test_resize_keeps_proportions(self):
        for w, h in [(960, 540), (1920, 1080), (500, 900)]:
            self.win.resize(w, h)
            APP.processEvents()
            view = self.win.canvas_view.viewport()
            scale = min(view.width() / 960, view.height() / 540)
            self.assertAlmostEqual(self.win.canvas_view.transform().m11(), scale, places=6)
            self.assertAlmostEqual(self.win.canvas_view.transform().m22(), scale, places=6)
            center = self.win.canvas_view.viewport().mapToGlobal(view.rect().center())
            sx, sy = self.win.stage_point(center.x(), center.y())
            self.assertAlmostEqual(sx, 480, delta=3)
            self.assertAlmostEqual(sy, 270, delta=3)

    def test_zoom_slider_starts_game_with_zoom(self):
        self.win.zoom_slider.setValue(50)
        self.assertEqual(self.win.zoom_label.text(), 'Zoom: 50%')
        self.app.timer.start = lambda *a: None
        self.app.start_game()
        self.assertEqual(self.app.game.zoom, 0.5)
        self.assertEqual((self.win.player.svg.width(), self.win.player.svg.height()), (15, 15))

    def test_menu_default_zoom(self):
        self.assertEqual(self.win.read_zoom(), 1.0)


class InputTests(unittest.TestCase):
    def test_qt_button_state_is_used_and_mouse_lib_is_fallback(self):
        import mouse
        from PyQt5.QtGui import QGuiApplication
        import importlib
        inp = importlib.import_module("game.input")
        original = (mouse.is_pressed, QGuiApplication.mouseButtons)
        try:
            mouse.is_pressed = lambda button='left': False  # biblioteka mouse gubi 2. wciśnięcie (DOUBLE) -> False
            QGuiApplication.mouseButtons = staticmethod(lambda: Qt.LeftButton)
            self.assertTrue(inp.left_button_down())
            QGuiApplication.mouseButtons = staticmethod(lambda: Qt.NoButton)
            self.assertFalse(inp.left_button_down())
            mouse.is_pressed = lambda button='left': True
            self.assertTrue(inp.left_button_down())
        finally:
            mouse.is_pressed, QGuiApplication.mouseButtons = original


if __name__ == '__main__':
    unittest.main()


class FormatNumberTest(unittest.TestCase):
    def test_trims_and_rounds(self):
        from game.logic import format_number
        self.assertEqual(format_number(3.0000000000000003), '3')
        self.assertEqual(format_number(3.20343434), '3.2')
        self.assertEqual(format_number(3.23823432423532), '3.24')
        self.assertEqual(format_number(300), '300')
        self.assertEqual(format_number(-0.0001), '0')
