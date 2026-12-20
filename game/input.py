"""Wejście: klawiatura i mysz (przez moduły keyboard/mouse, bo test je podmienia)."""
from collections import namedtuple

import keyboard
import mouse
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QGuiApplication

Controls = namedtuple('Controls', 'up left down right fire mouse_x mouse_y')


def left_button_down():
    """Lewy przycisk myszy. Biblioteka mouse traktuje zdarzenie DOUBLE (drugie wciśnięcie w oknie podwójnego kliknięcia Windows) jak puszczenie
    przycisku (mouse/__init__.py: `event_type in (UP, DOUBLE)` -> discard), więc co drugie szybkie kliknięcie było niewidoczne, a ciągłe
    klikanie 'zacinało' strzał do końca okna podwójnego kliknięcia. Stan przycisku bierzemy więc z Qt (zdarzenia okna), a mouse zostaje
    zapasem (np. kliknięcie, gdy okno nie ma fokusu)."""
    app = QGuiApplication.instance()
    if app is not None and QGuiApplication.mouseButtons() & Qt.LeftButton:
        return True
    return mouse.is_pressed(button='left')


def read_controls():
    mouse_x, mouse_y = mouse.get_position()
    return Controls(
        up=keyboard.is_pressed('w') or keyboard.is_pressed('up'),
        left=keyboard.is_pressed('a') or keyboard.is_pressed('left'),
        down=keyboard.is_pressed('s') or keyboard.is_pressed('down'),
        right=keyboard.is_pressed('d') or keyboard.is_pressed('right'),
        fire=left_button_down(),
        mouse_x=mouse_x, mouse_y=mouse_y)

