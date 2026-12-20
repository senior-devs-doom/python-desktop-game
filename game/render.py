"""Rysowanie: okno, HUD, widoki sprite'ów i dźwięk. Dostaje stan jako argumenty, niczego nie liczy."""
import json
import os

from PyQt5.QtCore import QPoint, QRectF, Qt, QTimer, QUrl
from PyQt5.QtGui import QTransform, QBrush, QColor, QIcon, QIntValidator, QPainter, QPixmap
from PyQt5.QtMultimedia import QMediaContent, QMediaPlayer
from PyQt5.QtSvg import QSvgRenderer, QSvgWidget
from PyQt5.QtWidgets import QStyle, QGraphicsProxyWidget, QGraphicsScene, QGraphicsView, QLabel, QLineEdit, QMainWindow, QPushButton, QRadioButton, QSizePolicy, QSlider, QWidget

STAGE_W, STAGE_H = 960, 540  # logiczny rozmiar świata gry; okno skaluje go z zachowaniem proporcji
SOUNDS = {  # nazwa: (plik, głośność)
    'enemy_death': ('pokemonfaintgen3.wav', 60),
    'player_damaged': ('pokemonbite.wav', None),
    'enemy_shoot': ('space-invader-shoot-arcade-game-fx_120bpm.wav', 20),
    'main_music': ('PopcornRemix_HD_JohnnyBraveOfficial.wav', None),
    'menu_music': ('8bit-loading-pixabay.wav', None),
}
SETTINGS = [  # etykieta, x etykiety, x pola, wartość domyślna, maksimum
    ('Threat: ', 0, 125, '300', 99999), ('Level: ', 240, 365, '1', 12),
    ('Frames: ', 480, 605, '60', 999), ('Lives: ', 720, 860, '3', 99)]
ZOOM_SLIDER = (50, 150, 100)  # suwak zoomu w procentach: min, max, domyślnie (100 = dawna gra; zakres 0.5-1.5, patrz game/logic.py)
BULLET_ART = ['assets/bullet1.svg', 'assets/bullet1.2.svg', 'assets/bullet2.svg']
PLAYER_ART = [None, 'assets/player1.svg', 'assets/player2.svg']


def load_sprites():
    """Sprite'y przeciwników [rodzaj][kolor][klatka: 0, 1, martwy] jako bajty SVG."""
    with open(os.path.join(os.path.dirname(__file__), 'sprites.json'), encoding='utf-8') as f:
        return [[[s.encode() for s in color] for color in kind] for kind in json.load(f)]


class Audio:
    def __init__(self):
        self.players = {}
        for name, (path, volume) in SOUNDS.items():
            player = QMediaPlayer()
            player.setMedia(QMediaContent(QUrl.fromLocalFile('assets/' + path)))
            if volume:
                player.setVolume(volume)
            self.players[name] = player

    def play(self, name):
        self.players[name].play()

    def stop(self, name):
        self.players[name].stop()


class SpriteView(QSvgWidget):
    """Widżet jednego sprite'a; frames to dostępne grafiki (bajty SVG albo ścieżki)."""
    def __init__(self, parent, frames, frame, w, h, x=0, y=0):
        super().__init__(parent)
        self.frames = frames
        self.frame = frame
        self.resize(w, h)
        self.move(x, y)
        self.load(frames[frame])
        self.show()

    def show_frame(self, frame):
        if frame != self.frame:
            self.frame = frame
            self.load(self.frames[frame])


class SquidSlider(QSlider):
    """Poziomy suwak, którego uchwytem jest biały kalmar (rodzaj 1, kolor 0); podczas przeciągania macha drugą klatką animacji."""
    HANDLE = 36  # px, większy niż sprite'y wrogów w menu

    def __init__(self, parent, frames):
        super().__init__(Qt.Horizontal, parent)
        self.renderers = [QSvgRenderer(frame) for frame in frames[:2]]
        self.held = False

    def handle_x(self):
        return QStyle.sliderPositionFromValue(self.minimum(), self.maximum(), self.value(), self.width() - self.HANDLE)

    def set_from_mouse(self, x):
        span = max(1, self.width() - self.HANDLE)
        self.setValue(QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), int(x - self.HANDLE / 2), span))

    def mousePressEvent(self, event):
        self.held = True
        self.set_from_mouse(event.pos().x())
        self.update()

    def mouseMoveEvent(self, event):
        if self.held:
            self.set_from_mouse(event.pos().x())

    def mouseReleaseEvent(self, event):
        self.held = False
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(0, self.height() // 2 - 1, self.width(), 2, QColor('white'))
        self.renderers[1 if self.held else 0].render(painter, QRectF(self.handle_x(), (self.height() - self.HANDLE) / 2, self.HANDLE, self.HANDLE))
        painter.end()


class Corpse(SpriteView):
    """Zwłoki znikają po 500 ms."""
    def __init__(self, parent, frames, w, x, y):
        super().__init__(parent, frames, 2, w, w, x, y)
        self.timer = QTimer()
        self.timer.start(500)
        self.timer.timeout.connect(self.expire)

    def expire(self):
        self.timer.stop()
        self.deleteLater()


class PlayerView:
    """Gracz w scenie graficznej (tylko tak da się go obracać)."""
    def __init__(self, parent, stylesheet):
        self.view = QGraphicsView(parent)
        self.view.move(475, 255)
        self.view.setFrameShape(0)  # bez ramki i tła
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.scene = QGraphicsScene(self.view)
        self.view.setScene(self.scene)
        self.svg = QSvgWidget(PLAYER_ART[1])
        self.svg.setStyleSheet(stylesheet)
        self.svg.setObjectName('player')
        self.proxy = QGraphicsProxyWidget()
        self.proxy.setWidget(self.svg)
        self.scene.addItem(self.proxy)
        self.sprite = 1
        self.set_size(30)

    def set_size(self, size):
        """Rozmiar gracza (bok kwadratu) zależny od zoomu."""
        self.view.resize(int(size * 1.41421356237), int(size * 1.41421356237))  # miejsce na obrócony kwadrat
        self.svg.resize(size, size)
        self.proxy.setTransformOriginPoint(self.proxy.boundingRect().center())

    def draw(self, player):
        self.view.move(player.x, player.y)
        self.proxy.setRotation(player.rotation)
        if player.sprite != self.sprite:
            self.sprite = player.sprite
            self.svg.load(PLAYER_ART[player.sprite])
        if player.visible:
            self.svg.show()
        else:
            self.svg.hide()


class MainWindow(QMainWindow):  # nazwa używana w stylesheet.qss
    def __init__(self, stylesheet):
        super().__init__()
        self.setMinimumSize(320, 180)
        self.resize(STAGE_W, STAGE_H)
        self.setWindowIcon(QIcon('assets/player.png'))
        self.setWindowTitle("20 seconds 2 die")
        self.setStyleSheet(stylesheet)
        self.stage = QWidget()  # cały świat gry w stałych współrzędnych 960x540
        self.stage.setFixedSize(STAGE_W, STAGE_H)
        self.stage.setObjectName('stage')
        self.stage.setStyleSheet(stylesheet)
        self.canvas = QGraphicsScene(self)
        background = QPixmap('assets/background.jpg').scaled(STAGE_W, STAGE_H)
        self.canvas.addPixmap(background).setTransformationMode(Qt.SmoothTransformation)
        self.canvas_view = QGraphicsView(self.canvas, self)
        self.canvas_view.setFrameShape(0)
        self.canvas_view.setBackgroundBrush(QBrush(QColor('black')))
        self.canvas_view.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        self.canvas_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.canvas_view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setCentralWidget(self.canvas_view)
        self.player = PlayerView(self.stage, stylesheet)
        self.sprites = load_sprites()
        self.audio = Audio()
        self.views = {}  # element gry -> widżet
        self.game_over = self.add_text(QLabel, 'gameover', 'GAME OVER!', (0, 50, 960, 45), lower=False)
        self.game_over.hide()
        self.lives_label = self.add_text(QLabel, 'livesLabel', 'a' * 33, (0, 500, 120, 25))
        self.lives_label.hide()
        self.time_label = self.add_text(QLabel, 'timeLabel', 'PRESS ENTER TO START', (0, 100, 960, 45))
        self.score = self.add_text(QLabel, 'score', '', (0, 150, 960, 30))
        self.settings = []  # pary (etykieta, pole)
        for text, label_x, edit_x, default, maximum in SETTINGS:
            label = self.add_text(QLabel, 'valLabel', text, (label_x, 480, 120, 25))
            edit = self.add_text(QLineEdit, 'valLabel', default, (edit_x, 480, 80, 25))
            edit.setValidator(QIntValidator(1, maximum, self.stage))
            self.settings += [label, edit]
        self.add_menu_extras()
        self.stage_proxy = self.canvas.addWidget(self.stage)  # dopiero po zbudowaniu sceny, żeby wszystkie dzieci były widoczne

    def add_menu_extras(self):
        """Dolny rząd menu: radio 'Borderless fullscreen' i suwak zoomu. Etykieta zoomu to płaski przycisk, nie QLabel, żeby nie wchodziła
        do śladu harnessu (zbiera QLabel)."""
        self.fullscreen = QRadioButton('Borderless fullscreen', self.stage)
        self.fullscreen.setAutoExclusive(False)  # samotne radio inaczej nie dałoby się odznaczyć
        self.fullscreen.setObjectName('valLabel')
        self.fullscreen.setFocusPolicy(Qt.NoFocus)  # Enter ma dalej startować grę
        self.fullscreen.setGeometry(20, 512, 320, 25)
        self.fullscreen.toggled.connect(self.set_fullscreen)
        low, high, default = ZOOM_SLIDER
        self.zoom_label = QPushButton('Zoom: %d%%' % default, self.stage)
        self.zoom_label.setFlat(True)
        self.zoom_label.setFocusPolicy(Qt.NoFocus)
        self.zoom_label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.zoom_label.setObjectName('valLabel')
        self.zoom_label.setGeometry(480, 512, 150, 25)
        self.zoom_slider = SquidSlider(self.stage, self.sprites[1][0])
        self.zoom_slider.setRange(low, high)
        self.zoom_slider.setValue(default)
        self.zoom_slider.setFocusPolicy(Qt.NoFocus)
        self.zoom_slider.setGeometry(640, 492, 250, 40)
        self.zoom_slider.valueChanged.connect(lambda v: self.zoom_label.setText('Zoom: %d%%' % v))
        self.menu_extras = [self.fullscreen, self.zoom_label, self.zoom_slider]

    def read_zoom(self):
        return self.zoom_slider.value() / 100

    def set_fullscreen(self, on):
        """Okno bez ramki na cały ekran (Qt.FramelessWindowHint + showFullScreen) i powrót do zwykłego okna; skala planszy dopasowuje się sama."""
        self.setWindowFlag(Qt.FramelessWindowHint, on)  # zmiana flag chowa okno, więc pokazujemy je ponownie
        if on:
            self.showFullScreen()
        else:
            self.showNormal()
        self.activateWindow()
        self.setFocus()

    def add_text(self, cls, name, text, geometry, lower=True):
        widget = cls(self.stage)
        widget.move(*geometry[:2])
        widget.resize(*geometry[2:])
        widget.setText(text)
        widget.setAlignment(Qt.AlignCenter)
        widget.setObjectName(name)
        if lower:
            widget.lower()
        return widget

    def read_settings(self):
        """Threat, Level, Frames, Lives z pól ekranu startowego."""
        return [int(edit.text()) for edit in self.settings[1::2]]

    def findChildren(self, *args, **kwargs):
        """Świat gry siedzi w QGraphicsProxyWidget (nie jest dzieckiem okna), więc udostępniamy go jako dzieci okna,
        a techniczny widok skalujący (canvas_view) pomijamy: okno dla zewnątrz wygląda jak plansza 960x540."""
        found = [w for w in super().findChildren(*args, **kwargs) if w is not self.canvas_view]
        return found + [w for w in self.stage.findChildren(*args, **kwargs)] + ([self.stage] if isinstance(self.stage, args[0]) else [])

    def fit_stage(self):
        view = self.canvas_view.viewport()  # własne dopasowanie (fitInView zostawia margines 2 px, więc skala != 1 przy 960x540)
        scale = min(view.width() / STAGE_W, view.height() / STAGE_H)
        self.canvas_view.setSceneRect(0, 0, STAGE_W, STAGE_H)
        self.canvas_view.setTransform(QTransform.fromScale(scale, scale))
        self.canvas_view.centerOn(STAGE_W / 2, STAGE_H / 2)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_stage()

    def showEvent(self, event):
        super().showEvent(event)
        self.fit_stage()

    def stage_point(self, global_x, global_y):
        """Pozycja myszy na ekranie -> współrzędne logiczne świata gry (960x540)."""
        local = self.canvas_view.viewport().mapFromGlobal(QPoint(global_x, global_y))
        scene = self.canvas_view.mapToScene(local)
        return scene.x(), scene.y()

    def draw(self, game, events):
        self.apply(events)
        self.draw_hud(game)
        self.player.draw(game.player)
        for item, view in self.views.items():
            view.move(item.x, item.y)
            view.show_frame(item.sprite)

    def apply(self, events):
        handlers = {'enemy': self.add_enemy, 'bullet': self.add_bullet, 'gone': self.remove_view,
                    'corpse': self.add_corpse, 'sound': self.audio.play, 'stop': self.audio.stop}
        for kind, *args in events:
            handlers[kind](*args)

    def add_enemy(self, enemy):
        frames = self.sprites[enemy.kind][enemy.color]
        self.views[enemy] = SpriteView(self.stage, frames, 0, enemy.w, enemy.h)

    def add_bullet(self, bullet):
        art = 'assets/bulletP.svg' if bullet.friendly else BULLET_ART[min(bullet.type, 2)]
        view = SpriteView(self.stage, [art], 0, bullet.w, bullet.h, bullet.x, bullet.y)
        if bullet.friendly:
            view.lower()
        self.views[bullet] = view

    def remove_view(self, item):
        self.views.pop(item).deleteLater()

    def add_corpse(self, kind, color, x, y, w):
        Corpse(self.stage, self.sprites[kind][color], w, x, y)

    def draw_hud(self, game):
        playing = game.phase == 'play'
        if playing:
            self.time_label.setText(str(game.wave_time))
        else:
            self.time_label.setText("You have survived " + str(round(game.frame / game.fps * 10) / 10) + " seconds!")
        self.score.setText(game.score_text)
        self.lives_label.setText('lives: ' + str(game.player.lives))
        self.lives_label.setVisible(playing)
        self.game_over.setVisible(game.phase == 'over')
        for widget in self.settings + self.menu_extras:
            widget.setVisible(not playing)
