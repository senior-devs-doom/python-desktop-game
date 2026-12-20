"""Orkiestrator: sterowanie -> logika -> rysowanie."""
from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import QShortcut

from game.input import read_controls
from game.logic import Game
from game.render import MainWindow


class GameApp:
    def __init__(self, stylesheet):
        self.game = Game()
        self.window = MainWindow(stylesheet)
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        QShortcut(QKeySequence(Qt.Key_Return), self.window, self.start_game)
        QShortcut(QKeySequence(Qt.Key_Escape), self.window, lambda: self.window.fullscreen.setChecked(False))

    def start_menu_music(self):
        self.window.audio.play('menu_music')

    def press_key(self, code):
        if code == Qt.Key_Return:
            self.start_game()

    def start_game(self):
        if self.game.phase != 'play':
            self.game.begin(*self.window.read_settings(), self.window.read_zoom())
            self.window.player.set_size(self.game.player.w)
            self.timer.setInterval(int(1000 / self.game.fps))
            self.timer.start()
            self.window.draw(self.game, self.game.drain_events())

    def tick(self):
        ctl = read_controls()
        mouse_x, mouse_y = self.window.stage_point(ctl.mouse_x, ctl.mouse_y)
        self.game.advance(ctl._replace(mouse_x=mouse_x, mouse_y=mouse_y), (0, 0))
        if self.game.phase == 'over':
            self.timer.stop()
        self.window.draw(self.game, self.game.drain_events())
