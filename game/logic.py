"""Logika gry: czysty Python, bez Qt. Efekty dla widoku trafiają do Game.events (kolejność jak w grze)."""
import math
import secrets

SPAWN_RANGE = [32, 48, 56, 72, 80, 84, 92, 96, 98, 99, 100, 101]
SPAWN_TABLE = [(32, 0, 0), (48, 1, 0), (56, 2, 0), (72, 0, 1), (80, 1, 1), (84, 2, 1), (92, 0, 2), (96, 1, 2), (98, 2, 2), (99, 0, 3), (100, 1, 3)]
RATIOS = [8 / 11, 1, 8 / 12]  # stosunek szerokości do wysokości: krab, kałamarnica, ośmiornica
STAGE_W, STAGE_H = 960, 540  # świat gry
BASE_SIZE = 30  # bok gracza i szerokość przeciwnika przy zoomie 1.0
BASE_ROW = 4  # przeciwników w rzędzie przy zoomie 1.0
# Zoom (suwak w menu, 50-150 %, domyślnie 100 % = dokładnie dawna gra): mnoży rozmiar gracza, wrogów i pocisków; liczba wrogów rośnie
# odwrotnie proporcjonalnie (koszt wroga w budżecie zagrożenia razy zoom, rząd ma BASE_ROW / zoom wrogów), zasięg aggro skaluje się jak reszta.
ZOOM_MIN, ZOOM_MAX = 0.5, 1.5
# Zasięg aggro: wróg zaczyna atak tylko gdy gracz jest bliżej niż AGGRO_RANGE_SPRITES. Jednostka: rozmiar sprite'a przy zoomie 1.0 (BASE_SIZE = 30 px planszy).
# Wartość = 1.2 x największa odległość na planszy przy zoomie 1.0 (przekątna 960x540 = ok. 36.7 sprite'a), czyli ok. 44 sprite'y = 1322 px planszy.
# Zoom NIE zmienia tego zasięgu: plansza ma stałe 960x540 px, więc przy zoomie 1.0 wróg widzi całą planszę (nic się nie zmienia), a po
# oddaleniu (np. zoom 0.5, sprite'y mają 15 px) te same 1322 px to już 88 małych sprite'ów, czyli wróg nadal widzi 1.2 x dawny maksymalny dystans.
AGGRO_RANGE_SPRITES = 1.2 * math.hypot(STAGE_W, STAGE_H) / BASE_SIZE
AGGRO_RANGE_PX = AGGRO_RANGE_SPRITES * BASE_SIZE  # konwersja jednostek: sprite'y zoomu 1.0 -> px planszy (stała, bez mnożenia przez zoom)
TURN_STEP = 0.23  # o tyle (rad) czerwony krab koryguje kąt szarży na raz


def wrap_angle(a):
    """Kąt do przedziału [-pi, pi)."""
    return (a + math.pi) % (2 * math.pi) - math.pi


def turn_toward(current, target, step=TURN_STEP):
    """Obrót o co najwyżej step radianów od current do target najkrótszą drogą (różnica zawijana na +-pi); wynik w [-pi, pi)."""
    diff = wrap_angle(target - current)
    return wrap_angle(current + max(-step, min(step, diff)))


def touching(a, b):
    """Kolizja AABB."""
    return a.x + a.w > b.x and a.x < b.x + b.w and a.y + a.h > b.y and a.y < b.y + b.h


def format_number(value, digits=2):
    """Liczba bez zbędnych zer: 3.0000000000000003 -> '3', 3.2034 -> '3.2', 3.2382 -> '3.24'."""
    text = f'{round(value, digits):.{digits}f}'.rstrip('0').rstrip('.')
    return '0' if text in ('', '-0') else text


class Player:
    def __init__(self):
        self.x, self.y, self.w, self.h = 475, 255, BASE_SIZE, BASE_SIZE
        self.rotation = 0.0
        self.lives = 3
        self.iframes = 0
        self.death = False
        self.visible = True
        self.sprite = 1

    def scale_to(self, zoom):
        """Rozmiar gracza dla zoomu; środek zostaje tam, gdzie był (przy zoomie 1.0 nic się nie zmienia)."""
        side = round(BASE_SIZE * zoom)
        self.x += (self.w - side) // 2
        self.y += (self.h - side) // 2
        self.w = self.h = side

    def center_on_stage(self):
        self.x, self.y = 475 + (BASE_SIZE - self.w) // 2, 255 + (BASE_SIZE - self.h) // 2

    def take_damage(self, game):
        if not self.iframes:
            game.events.append(('sound', 'player_damaged'))
            self.lives -= 1
            self.iframes = 120
            if self.lives == 0:
                self.death = True


class Enemy:
    def __init__(self, game, kind, color):
        self.kind, self.color = kind, color
        self.x, self.y, self.w = 0, 0, round(BASE_SIZE * game.zoom)
        self.h = int(BASE_SIZE * game.zoom * RATIOS[kind])
        self.is_normal_moving = True
        self.is_shooting = 0
        self.aim_angle = 0
        self.hp = (kind + 1) * ((color + 1) * 50)
        self.speed = 2
        self.cost = ((kind + 1) * 5) + ((color + 1) * 10)
        if game.zoom != 1:
            self.cost *= game.zoom  # mniejszy wróg zajmuje mniej budżetu zagrożenia, więc wchodzi ich więcej
        self.sprite = 0
        self.cooldown = 0
        game.enemies.append(self)
        game.events.append(('enemy', self))
        game.threat -= self.cost

    def delete(self, game):
        game.threat += self.cost
        game.enemies.remove(self)
        game.events.append(('gone', self))
        game.events.append(('corpse', self.kind, self.color, self.x, self.y, self.w))

    def advance(self):
        if self.is_normal_moving:
            self.x += self.speed

    def take_damage(self, bullet, game):
        self.hp -= bullet.dmg
        bullet.delete(game)
        if self.hp <= 0:
            game.events.append(('sound', 'enemy_death'))
            self.delete(game)
            game.threat += self.cost / 20
            game.threatmax += self.cost / 20
            game.refresh_score()

    def drift(self):
        """Ruch w kierunku aim_angle (części ułamkowe odcinane)."""
        self.x += int(-self.speed * math.cos(self.aim_angle))
        self.y += int(self.speed * math.sin(self.aim_angle))

    def aim_at(self, player):
        return math.atan2(player.y - self.y, self.x - player.x)

    def in_aggro_range(self, game):
        player = game.player
        distance = math.hypot(player.x + player.w / 2 - self.x - self.w / 2, player.y + player.h / 2 - self.y - self.h / 2)
        return distance <= AGGRO_RANGE_PX

    def attack(self, game):
        player = game.player
        if self.is_normal_moving and not self.is_shooting and not self.in_aggro_range(game):
            return  # poza zasięgiem aggro wróg tylko idzie; zaczęty atak (szarża, nurkowanie, seria) dokańcza
        if self.kind == 0 and self.color == 0:  # biały krab
            return
        if self.kind == 0 and self.color == 1:  # zielony krab
            self.green_crab(player)
            return
        if not self.is_shooting:
            self.aim_angle = self.aim_at(player)
        if self.kind == 0 and self.color == 2:  # żółty krab
            self.is_normal_moving = 0
            self.drift()
            return
        if self.cooldown == 0:
            self.cooldown += game.frame + 120 + secrets.randbelow(241 if self.color == 3 else 1201)
        elif self.cooldown < game.frame:
            self.fire(game, player)

    def green_crab(self, player):
        if not self.is_normal_moving:
            self.y += 3 * self.aim_angle
            return
        crossed = player.x > self.x if self.speed < 0 else player.x < self.x
        if crossed:
            self.is_normal_moving = False
            self.aim_angle = 1 if player.y > self.y else -1

    def volley(self):
        """Ataki jednoklatkowe: lista (kąt, typ pocisku) albo None."""
        a = self.aim_angle
        shots = {(1, 0): [(a, 0)], (1, 1): [(a, 0), (a + 0.34, 0), (a - 0.34, 0)], (1, 2): [(a, 1)],
                 (2, 1): [(1.256, 2), (2.512, 2), (3.768, 2), (5.024, 2), (6.28, 2)]}
        return shots.get((self.kind, self.color))

    def fire(self, game, player):
        shots = self.volley()
        if shots:
            for angle, type in shots:
                Bullet(game, self, angle, type)
            self.cooldown = 0
            game.events.append(('sound', 'enemy_shoot'))
        elif self.kind == 0 and self.color == 3:
            self.charge(game, player)
        elif self.kind == 1 and self.color == 3:
            self.gatling(game, player)
        elif self.kind == 2 and self.color in (0, 2):
            self.zigzag(game, 3 if self.color == 0 else 4)
        elif self.kind == 2 and self.color == 3:
            self.wall(game)

    def charge(self, game, player):
        """Czerwony krab: szarża z korektą kąta co 20 klatek."""
        self.is_normal_moving = False
        self.is_shooting += 1
        if self.is_shooting == 1:
            self.speed = 0
        if self.is_shooting == 40:
            self.speed = -3
        if self.is_shooting == 60:
            self.speed = 4
        if self.is_shooting > 65 and game.frame % 20 == 0:
            self.speed += 3
            self.steer(self.aim_at(player))
        self.drift()

    def steer(self, current):
        self.aim_angle = turn_toward(self.aim_angle, current)

    def gatling(self, game, player):
        """Czerwona kałamarnica: seria z losowym rozrzutem."""
        self.aim_angle = self.aim_at(player)
        if not self.is_shooting:
            self.is_shooting += 1
            game.events.append(('sound', 'enemy_shoot'))
        self.speed = 0
        if game.frame % 12 == 0:
            direction = 1 if secrets.randbelow(2) else -1
            Bullet(game, self, self.aim_angle + direction * (secrets.randbelow(35) / 100), 0)

    def zigzag(self, game, type):
        """Biała i żółta ośmiornica: 5 pocisków co 4 klatki."""
        if not self.is_shooting:
            game.events.append(('sound', 'enemy_shoot'))
        if game.frame % 4 == 0:
            if self.is_shooting >= 5:
                self.cooldown = 0
                self.is_shooting = 0
            else:
                Bullet(game, self, self.aim_angle, type)
                self.is_shooting += 1

    def wall(self, game):
        """Czerwona ośmiornica: ściana pocisków."""
        if not self.is_shooting:
            game.events.append(('sound', 'enemy_shoot'))
        self.speed = 0
        if game.frame % 12 == 0:
            Bullet(game, self, self.aim_angle, 3)
            self.is_shooting += 1


class Bullet:
    """Pocisk wroga (położenie dokładne w float, położenie widoku zaokrąglone)."""
    friendly = False
    sprite = 0

    def __init__(self, game, owner, direction, type=0):
        self.angle = direction
        self.type = type
        self.w = self.h = max(1, round(10 * game.zoom))
        if type == 0:
            self.speed = 5
        if type == 1:
            self.speed = 4
            self.bounce_count = 3
        if type >= 2:
            self.speed = 3
            self.w = self.h = max(1, round(15 * game.zoom))
            self.special = 5
        self.px = owner.x + 10 * game.zoom
        self.py = owner.y + 10 * game.zoom
        self.x, self.y = round(self.px), round(self.py)
        self.speed_x = -self.speed * math.cos(direction)
        self.speed_y = self.speed * math.sin(direction)
        game.bullets.append(self)
        game.events.append(('bullet', self))

    def bounce(self):
        if self.bounce_count:
            limit_x, limit_y = STAGE_W - self.w, STAGE_H - self.h
            if self.x < 0:
                self.speed_x *= -1
                self.bounce_count -= 1
                self.x = 1
            if self.x > limit_x:
                self.speed_x *= -1
                self.bounce_count -= 1
            if self.y < 0:
                self.speed_y *= -1
                self.bounce_count -= 1
                self.y = 1
            if self.y > limit_y:
                self.speed_y *= -1
                self.bounce_count -= 1

    def advance(self):
        self.px += self.speed_x
        self.py += self.speed_y
        if self.type == 3:  # ośmiornica: zygzak
            sign = -2 if self.special <= 10 else 2
            self.px += math.cos(self.angle + 1.5707) * sign
            self.py += math.sin(self.angle + 1.5707) * -sign
            self.special += 1
            if self.special >= 22:
                self.special = 0
        if self.type == 4:  # ośmiornica: skoki
            circle = self.special * 3.14 / 20
            self.px += math.cos(self.angle + circle) * -2
            self.py += math.sin(self.angle + circle) * 2
            self.special += 1
        self.x, self.y = round(self.px), round(self.py)

    def delete(self, game):
        game.bullets.remove(self)
        game.events.append(('gone', self))


class PlayerBullet:
    friendly = True
    sprite = 0

    def __init__(self, game, side):
        player = game.player
        self.speed, self.dmg = 10, 50
        self.w = self.h = max(1, round(7 * game.zoom))
        angle = math.radians(player.rotation + 90)
        self.px = player.x + player.w / 2
        self.py = player.y + player.h / 2
        sign = (-11 if side else 11) * game.zoom
        self.px += math.sin(angle) * sign
        self.py += math.cos(angle) * -sign
        self.x, self.y = round(self.px), round(self.py)
        self.speed_x = -self.speed * math.cos(angle)
        self.speed_y = -self.speed * math.sin(angle)
        game.bullets.append(self)
        game.events.append(('bullet', self))

    def advance(self):
        self.px += self.speed_x
        self.py += self.speed_y
        self.x, self.y = round(self.px), round(self.py)

    def delete(self, game):
        game.bullets.remove(self)
        game.events.append(('gone', self))


class Game:
    def __init__(self):
        self.player = Player()
        self.enemies = []
        self.bullets = []
        self.events = []
        self.phase = 'menu'  # menu (przed pierwszą grą), play, over
        self.threatmax = 0
        self.threat = 0
        self.score_text = ''
        self.wave_time = 60
        self.level = 1
        self.frame = 0
        self.fps = 0
        self.player_side = True  # strona, z której strzela gracz
        self.flashing = True
        self.is_wave = True
        self.anim_flag = True
        self.zoom = 1.0

    def drain_events(self):
        events, self.events = self.events, []
        return events

    def begin(self, threat, level, fps, lives, zoom=1.0):
        self.zoom = min(max(zoom, ZOOM_MIN), ZOOM_MAX)
        self.player.scale_to(self.zoom)
        self.wave_time = 20
        self.frame = 0
        self.player.death = False
        self.threatmax = threat
        self.threat = threat
        self.refresh_score()
        self.level = level
        self.fps = fps
        self.player.lives = lives
        self.phase = 'play'
        self.events.append(('stop', 'menu_music'))
        self.events.append(('sound', 'main_music'))

    def refresh_score(self):
        self.score_text = format_number(self.threatmax)

    def clear_field(self):
        while len(self.enemies):
            self.enemies[0].delete(self)
        while len(self.bullets):
            self.bullets[0].delete(self)

    def advance(self, ctl, origin):
        """Jedna klatka gry. ctl: sterowanie, origin: przesunięcie myszy względem świata gry (okno przelicza na 960x540, więc (0, 0))."""
        self.frame += 1
        self.run_clock()
        self.move_player(ctl)
        for enemy in self.enemies:
            enemy.advance()
        for bullet in self.bullets:
            bullet.advance()
        self.animate()
        self.aim_player(ctl, origin)
        if ctl.fire and self.frame % 15 == 0:
            self.player_side = not self.player_side
            PlayerBullet(self, self.player_side)
        if self.threat > 0 and self.frame % 10 == 0 and self.is_wave:
            self.spawn_row(max(1, round(BASE_ROW / self.zoom)))
        self.collide()
        self.cull()
        self.run_iframes()
        if self.player.death:
            self.finish()

    def run_clock(self):
        if self.frame % 60 == 0:
            self.wave_time -= 1
            if self.wave_time == 0:
                if self.is_wave:  # koniec fali
                    self.clear_field()
                    self.wave_time = 5
                    self.is_wave = False
                    self.threatmax += 50
                    self.refresh_score()
                else:  # początek fali
                    self.wave_time = 20
                    self.is_wave = True
                    self.level += 1

    def move_player(self, ctl):
        p = self.player
        x, y = p.x, p.y
        if ctl.up:
            y -= 3
        if ctl.left:
            x -= 3
        if ctl.down:
            y += 3
        if ctl.right:
            x += 3
        p.x = min(max(x, 0), STAGE_W - p.w)
        p.y = min(max(y, 0), STAGE_H - p.h)

    def animate(self):
        if self.frame % 30 == 0:  # co pół sekundy zmiana sprite'a
            for enemy in self.enemies:
                enemy.sprite = 0 if self.anim_flag else 1
            self.player.sprite = 1 if self.anim_flag else 2
            self.anim_flag = not self.anim_flag

    def aim_player(self, ctl, origin):
        p = self.player
        x = ctl.mouse_x - (origin[0] + p.x) - p.w / 2
        y = origin[1] + p.y - ctl.mouse_y + p.h / 2
        if not x:  # atan2 z x=0 dałoby inny kąt
            x = 0.001
        p.rotation = 90 - math.degrees(math.atan2(y, x))

    def collide(self):
        for enemy in self.enemies:
            if touching(enemy, self.player):
                self.player.take_damage(self)
            enemy.attack(self)
        for bullet in self.bullets:
            if bullet.friendly:
                for enemy in self.enemies:
                    if touching(enemy, bullet):
                        enemy.take_damage(bullet, self)  # usuwa pocisk, więc break
                        break
            else:
                if bullet.type == 1:
                    bullet.bounce()
                if touching(bullet, self.player):
                    self.player.take_damage(self)
                    bullet.delete(self)

    def cull(self):
        for group in (self.enemies, self.bullets):
            for item in group:
                if item.x < -200 or item.x > 1160 or item.y < 0 or item.y > 640:
                    item.delete(self)

    def run_iframes(self):
        p = self.player
        if p.iframes > 0:
            p.iframes -= 1
            p.visible = self.flashing
            self.flashing = not self.flashing
        else:
            p.visible = True

    def finish(self):
        self.clear_field()
        self.player.center_on_stage()
        self.player.rotation = 0
        self.score_text = 'final score: ' + self.score_text  # powtarzane przy każdym kolejnym ticku po śmierci, jak w oryginale
        self.phase = 'over'

    def spawn_row(self, length):
        first = self.spawn_enemy()
        direction = 1 if first.speed > 0 else -1
        for i in range(length - 1):
            enemy = self.spawn_enemy()
            enemy.x, enemy.y = first.x - ((i + 1) * first.w * direction), first.y
            enemy.speed = first.speed

    def spawn_enemy(self):
        kind, color = self.random_kind()
        enemy = Enemy(self, kind, color)
        if secrets.randbelow(2):
            enemy.x = STAGE_W
            enemy.speed *= -1
        else:
            enemy.x = -enemy.w
        enemy.y = secrets.randbelow(STAGE_H - enemy.w)
        return enemy

    def random_kind(self):
        roll = secrets.randbelow(SPAWN_RANGE[min(self.level, 12) - 1] + 1)
        for limit, kind, color in SPAWN_TABLE:
            if roll <= limit:
                return kind, color
        return 2, 3
