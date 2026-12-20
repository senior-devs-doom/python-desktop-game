import os
import sys

from PyQt5.QtGui import QFontDatabase
from PyQt5.QtWidgets import QApplication

from game.app import GameApp


def main():
    # assets are loaded by relative path: run from the folder holding them (bundled dir when frozen)
    os.chdir(getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__))))
    app = QApplication(sys.argv)
    QFontDatabase.addApplicationFont("assets/VerminVibes1989.ttf")
    game = GameApp(open('assets/stylesheet.qss').read())
    game.window.show()
    game.start_menu_music()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
