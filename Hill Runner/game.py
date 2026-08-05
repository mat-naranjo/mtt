import pygame
import math
import random
import os
import time
from collections import deque

# ── Configuración ─────────────────────────────────────────────────────────────
WIDTH, HEIGHT = 960, 540
FPS = 60

SKY_TOP = (30, 120, 200)
SKY_BOTTOM = (160, 210, 255)
DIRT = (120, 80, 40)
DIRT_DARK = (90, 55, 25)
GRASS = (60, 160, 40)
GRASS_DARK = (35, 110, 25)
GRASS_LIGHT = (90, 190, 55)

# Física calibrada estilo Hill Climb Racing
GRAVITY = 0.34
MAX_SPEED = 13.0
MAX_REVERSE = 4.0
ENGINE_FORCE = 0.16
BRAKE_FORCE = 0.24
ROLLING_FRICTION = 0.992
ENGINE_DRAG = 0.997
AIR_ROT_SPEED = 1.6
MAX_AIR_SPIN = 2.2
WHEELBASE = 72
WHEEL_RADIUS = 18
CHASSIS_H = 24          # distancia vertical chasis → eje de ruedas
SUSPENSION_MAX = 14     # despegue si la rueda se separa más de esto del suelo
# Daño por caída: solo caídas realmente fuertes castigan; las suaves son gratis.
LAND_DAMAGE_VY = 10.5   # velocidad vertical de impacto (px/frame) a partir de la cual hay daño
NECK_SNAP_DIFF = 100    # ángulo de aterrizaje casi invertido que rompe el cuello
NECK_SNAP_VY = 10.0     # ...y solo si además el impacto es fuerte
MAX_LAND_DMG = 40       # tope de daño por caída para que nunca mate de un golpe
FLIP_BONUS = 1000
JUMP_POWER = -6.0       # fuerza del salto (negativa = hacia arriba)
JUMP_FUEL_COST = 2.0    # combustible consumido por salto

# ── Niveles y estrellas ───────────────────────────────────────────────────────
TIEMPO_NIVEL = 30        # segundos que hay que sobrevivir por nivel
NUM_ESTRELLAS = 3
POS_ESTRELLAS = [700, 3200, 6200]   # posición X de cada estrella al iniciar el nivel
ALTURA_ESTRELLA = 72     # altura sobre el suelo a la que flotan
TIEMPO_TRANSICION = 2    # segundos de pantalla "¡Nivel superado!"

# Dificultad creciente en cada nivel: más rocas, más relieve y algo más de
# gravedad/consumo, pero siempre con pendientes que se puedan subir.
NIVELES = [
    {"nombre": "Colinas Verdes",   "big": 1.00, "rough": 1.00, "roca": 14, "fase": 5.7,
     "gasto": 0.012, "grav": 0.34, "max": 13.0},
    {"nombre": "Montaña Rocosa",   "big": 1.10, "rough": 1.05, "roca": 26, "fase": 13.5,
     "gasto": 0.014, "grav": 0.35, "max": 13.5},
    {"nombre": "Cumbres Salvajes", "big": 1.20, "rough": 1.10, "roca": 40, "fase": 21.3,
     "gasto": 0.016, "grav": 0.36, "max": 14.0},
]

# Parámetros del nivel actual (se recalculan en iniciar_nivel)
nivel = 1
nivel_big = 1.0
nivel_rough = 1.0
nivel_fase = 0.0
nivel_roca = 14
nivel_gasto = 0.012
nivel_grav = 0.34
nivel_max = 13.0
nivel_consumo = 1.0

# Generación dinámica: radio alrededor del jugador
GEN_RADIUS = 5000       # distancia a la que se generan objetos
CLEANUP_MARGIN = 2000   # distancia más allá de la que se eliminan objetos lejanos

# ── Inicialización ────────────────────────────────────────────────────────────
pygame.init()
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Hill Runner")
clock = pygame.time.Clock()
font_xs = pygame.font.SysFont("Arial", 18)
font_s = pygame.font.SysFont("Arial", 22)
font_m = pygame.font.SysFont("Arial", 28, bold=True)
font_l = pygame.font.SysFont("Arial", 48, bold=True)
font_title = pygame.font.SysFont("Arial", 64, bold=True)


def crear_cielo_prefabricado():
    """Genera el gradiente del cielo una sola vez como Surface."""
    surf = pygame.Surface((WIDTH, HEIGHT))
    for y in range(HEIGHT):
        t = y / HEIGHT
        col = tuple(int(SKY_TOP[i] + (SKY_BOTTOM[i] - SKY_TOP[i]) * t) for i in range(3))
        pygame.draw.line(surf, col, (0, y), (WIDTH, y))
    return surf


CIELO_SUPERFICIE = crear_cielo_prefabricado()


# ── Assets procedurales ───────────────────────────────────────────────────────
def crear_llanta(radio):
    surf = pygame.Surface((radio * 2, radio * 2), pygame.SRCALPHA)
    c = (radio, radio)
    pygame.draw.circle(surf, (25, 25, 25), c, radio)
    for i in range(14):
        a = math.radians(i * (360 / 14))
        pygame.draw.line(surf, (50, 50, 50),
                         (c[0] + (radio - 5) * math.cos(a), c[1] + (radio - 5) * math.sin(a)),
                         (c[0] + radio * math.cos(a), c[1] + radio * math.sin(a)), 3)
    pygame.draw.circle(surf, (170, 170, 170), c, int(radio * 0.62), 3)
    pygame.draw.circle(surf, (35, 35, 35), c, int(radio * 0.58))
    pygame.draw.circle(surf, (210, 210, 210), c, int(radio * 0.16))
    for i in range(5):
        a = math.radians(i * 72)
        pygame.draw.line(surf, (190, 190, 190),
                         (c[0] + int(radio * 0.16) * math.cos(a),
                          c[1] + int(radio * 0.16) * math.sin(a)),
                         (c[0] + int(radio * 0.58) * math.cos(a),
                          c[1] + int(radio * 0.58) * math.sin(a)), 2)
    return surf


def crear_chasis():
    surf = pygame.Surface((96, 58), pygame.SRCALPHA)
    pygame.draw.rect(surf, (210, 45, 25), (8, 20, 72, 26), border_radius=5)
    pygame.draw.rect(surf, (170, 30, 15), (8, 20, 72, 26), 2, border_radius=5)
    pygame.draw.polygon(surf, (190, 35, 18), [(16, 20), (28, 8), (58, 8), (72, 20)])
    pygame.draw.polygon(surf, (130, 200, 230), [(22, 18), (30, 10), (40, 10), (40, 18)])
    pygame.draw.polygon(surf, (130, 200, 230), [(44, 18), (44, 10), (54, 10), (66, 18)])
    pygame.draw.circle(surf, (255, 210, 170), (36, 14), 8)
    pygame.draw.circle(surf, (40, 40, 40), (36, 8), 9)
    pygame.draw.circle(surf, (255, 255, 255), (34, 13), 2)
    pygame.draw.circle(surf, (255, 255, 255), (38, 13), 2)
    pygame.draw.arc(surf, (60, 40, 30), (32, 14, 8, 6), 0, math.pi, 1)
    pygame.draw.rect(surf, (255, 60, 40), (12, 26, 8, 7), border_radius=2)
    pygame.draw.rect(surf, (255, 240, 120), (70, 26, 8, 7), border_radius=2)
    pygame.draw.rect(surf, (70, 70, 70), (6, 38, 14, 6), border_radius=2)
    pygame.draw.rect(surf, (70, 70, 70), (68, 38, 14, 6), border_radius=2)
    pygame.draw.rect(surf, (90, 90, 90), (10, 42, 68, 4), border_radius=1)
    return surf


TEXTURA_LLANTA = crear_llanta(WHEEL_RADIUS)
TEXTURA_CHASIS = crear_chasis()


# ── Terreno ───────────────────────────────────────────────────────────────────
def altura_terreno(x):
    """Altura Y del suelo en coordenada X del mundo (según el nivel actual)."""
    b, r, f = nivel_big, nivel_rough, nivel_fase
    # Relieve del nivel
    base = (math.sin(x * 0.0020 + f) * 85 * b
            + math.sin(x * 0.0055 + 1.0) * 45 * b
            + math.sin(x * 0.011 + 0.4) * 22 * r
            + math.sin(x * 0.0028 + 2.5) * 50 * b
            + max(0, math.sin(x * 0.0012 + 1.8 + f)) ** 2 * 55 * b
            + math.sin(x * 0.035) * 3 * r)
    # Zona de salida: pista plana larga que permite coger velocidad antes de
    # que el relieve se funda, así el arranque nunca cae en una pared imposible.
    k = min(1.0, max(0.0, (x - 350) / 1000))
    y = 480.0 + base * k
    # Rampa plana inicial (como HCR)
    if x < 200:
        y -= (200 - x) * 0.18
    return y


def pendiente_terreno(x):
    d = 3.0
    return math.degrees(math.atan2(
        altura_terreno(x - d) - altura_terreno(x + d), d * 2
    ))


def altura_rueda(x):
    return altura_terreno(x) - WHEEL_RADIUS


# ── Partículas ────────────────────────────────────────────────────────────────
class Particle:
    __slots__ = ("mx", "my", "vx", "vy", "color", "life", "max_life", "size", "grav")

    def __init__(self, mx, my, vx, vy, color, life, size=3, grav=0.15):
        self.mx, self.my = mx, my
        self.vx, self.vy = vx, vy
        self.color = color
        self.life = self.max_life = life
        self.size = size
        self.grav = grav

    def update(self):
        self.mx += self.vx
        self.my += self.vy
        self.vy += self.grav
        self.life -= 1

    def draw(self, surf, cx, cy):
        if self.life <= 0:
            return
        t = self.life / self.max_life
        r = max(1, int(self.size * (0.4 + 0.6 * t)))
        col = tuple(min(255, int(c * (0.5 + 0.5 * t))) for c in self.color)
        pygame.draw.circle(surf, col, (int(self.mx - cx), int(self.my - cy)), r)


# ── Coleccionables ────────────────────────────────────────────────────────────
_obj_id_counter = 0

class Objeto:
    __slots__ = ("id", "tipo", "mx", "my", "activo", "rot", "bob")

    def __init__(self, tipo, mx):
        global _obj_id_counter
        self.id = _obj_id_counter
        _obj_id_counter += 1
        self.tipo = tipo
        self.mx = mx
        self.my = altura_terreno(mx)
        self.activo = True
        self.rot = random.randint(0, 360)
        self.bob = random.uniform(0, math.tau)

    def update(self, car, parts):
        if not self.activo:
            return
        radio = 58 if self.tipo == "estrella" else 48
        if math.hypot(self.mx - car.x, self.my - car.y) < radio:
            self.activo = False
            if self.tipo == "gas":
                car.fuel = min(100, car.fuel + 35)
                car.msg("¡GASOLINA!", 50)
                parts += [Particle(self.mx, self.my - 20,
                                   random.uniform(-2, 2), random.uniform(-4, -1),
                                   (255, 200, 50), 28, 4, 0.08) for _ in range(8)]
            elif self.tipo == "roca":
                car.hp -= 22
                car.speed *= 0.3
                car.shake = 10
                parts += [Particle(self.mx, self.my,
                                   random.uniform(-5, 5), random.uniform(-7, -1),
                                   (120, 100, 80), 25, 5) for _ in range(12)]
            elif self.tipo == "moneda":
                car.coins += 1
                car.score += 100
                car.msg("+100", 35)
                parts += [Particle(self.mx, self.my - 20,
                                   random.uniform(-3, 3), random.uniform(-5, -2),
                                   (255, 220, 50), 22, 3, 0.05) for _ in range(6)]
            elif self.tipo == "estrella":
                car.estrellas += 1
                car.score += 500
                car.msg(f"¡ESTRELLA {car.estrellas}/{NUM_ESTRELLAS}!", 55)
                parts += [Particle(self.mx, self.my,
                                   random.uniform(-3, 3), random.uniform(-4, -1),
                                   (255, 220, 60), 26, 4, 0.06) for _ in range(14)]

    def draw(self, surf, cx, cy, t):
        if not self.activo:
            return
        px, py = self.mx - cx, self.my - cy
        if not (-80 < px < WIDTH + 80):
            return
        bob = math.sin(t * 0.05 + self.bob) * 3
        if self.tipo == "gas":
            gy = py - 28 + bob
            pygame.draw.rect(surf, (200, 40, 40), (px - 14, gy - 26, 28, 32), border_radius=4)
            pygame.draw.rect(surf, (255, 220, 60), (px - 10, gy - 18, 20, 10), border_radius=2)
            pygame.draw.rect(surf, (255, 255, 255), (px - 3, gy - 12, 6, 12))
            txt = font_xs.render("G", True, (255, 255, 255))
            surf.blit(txt, (px - txt.get_width() // 2, gy - 16))
        elif self.tipo == "roca":
            pygame.draw.ellipse(surf, (130, 120, 110), (px - 18, py - 28, 36, 28))
            pygame.draw.ellipse(surf, (80, 70, 60), (px - 18, py - 28, 36, 28), 2)
        elif self.tipo == "moneda":
            self.rot += 5
            sc = abs(math.sin(math.radians(self.rot)))
            w = max(4, 22 * sc)
            cy2 = py - 22 + bob
            pygame.draw.ellipse(surf, (255, 200, 0), (px - w / 2, cy2 - 11, w, 22))
            if sc > 0.4 and w > 10:
                surf.blit(font_xs.render("$", True, (180, 120, 0)), (px - 4, cy2 - 8))
        elif self.tipo == "estrella":
            dibujar_estrella(surf, px, py + bob, 13, t, self.rot)


def dibujar_estrella(surf, cx, cy, radio_ext, t=0, rot=0,
                     color=(255, 215, 40), borde=(200, 150, 0)):
    """Estrella de 5 puntas centrada en (cx, cy) con un pulso suave."""
    r = radio_ext * (1 + 0.08 * math.sin(t * 0.08 + rot))
    pts = []
    for i in range(10):
        a = math.radians(i * 36 - 90 + rot)
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    pygame.draw.polygon(surf, color, pts)
    pygame.draw.polygon(surf, borde, pts, 2)


# ── Vehículo ─────────────────────────────────────────────────────────────────
class Car:
    """
    Física basada en ruedas (estilo Hill Climb Racing):
    - En suelo: el ángulo lo definen las dos ruedas sobre el terreno.
    - En suelo: acelerar/frenar NO rota el coche.
    - En aire: gas/freno inclinan el coche.
    - Salto: impulsa hacia arriba consumiendo combustible.
    """

    def __init__(self):
        self.x = 0.0
        self.y = altura_terreno(0) - CHASSIS_H
        self.speed = 0.0
        self.vx = 0.0
        self.vy = 0.0
        self.angle = 0.0
        self.spin = 0.0
        self.airborne = False
        self.fuel = 100.0
        self.hp = 100.0
        self.score = 0
        self.dist_m = 0
        self.coins = 0
        self.estrellas = 0
        self.flip_accum = 0.0
        self.message = ""
        self.msg_timer = 0
        self.wheel_spin = 0.0
        self.air_time = 0
        self.shake = 0
        self.exhaust = 0
        # Ruedas (posición mundo)
        self.fwx = WHEELBASE / 2
        self.fwy = altura_rueda(WHEELBASE / 2)
        self.rwx = -WHEELBASE / 2
        self.rwy = altura_rueda(-WHEELBASE / 2)
        self._snap_wheels()

    def msg(self, text, frames):
        self.message = text
        self.msg_timer = frames

    # ── helpers ──
    @staticmethod
    def _norm_angle(a):
        while a > 180:
            a -= 360
        while a < -180:
            a += 360
        return a

    def _wheel_world(self, angle):
        """Posición de ruedas en el mundo dado centro y ángulo."""
        rad = math.radians(angle)
        ca, sa = math.cos(rad), math.sin(rad)
        h = WHEELBASE / 2
        return (self.x + h * ca, self.x - h * ca,
                self.y + h * sa, self.y - h * sa)

    def _snap_wheels(self):
        """
        Resuelve posición: ruedas pegadas al terreno, ángulo = línea entre ruedas.
        Iteración corta para converger (como HCR).
        """
        angle = self.angle
        for _ in range(4):
            rad = math.radians(angle)
            ca = math.cos(rad)
            h = WHEELBASE / 2
            fwx = self.x + h * ca
            rwx = self.x - h * ca
            fwy = altura_rueda(fwx)
            rwy = altura_rueda(rwx)
            # Vector trasera → delantera define inclinación y sentido de marcha
            new_angle = math.degrees(math.atan2(fwy - rwy, fwx - rwx))
            angle += self._norm_angle(new_angle - angle) * 0.85

        rad = math.radians(angle)
        ca, sa = math.cos(rad), math.sin(rad)
        h = WHEELBASE / 2
        self.fwx = self.x + h * ca
        self.rwx = self.x - h * ca
        self.fwy = altura_rueda(self.fwx)
        self.rwy = altura_rueda(self.rwx)
        delta = self._norm_angle(angle - self.angle)
        delta = max(-3.0, min(3.0, delta))
        self.angle += delta

        mid_y = (self.fwy + self.rwy) / 2
        self.y = mid_y - CHASSIS_H * math.cos(rad)
        self.fwy = altura_rueda(self.fwx)
        self.rwy = altura_rueda(self.rwx)

    def _slope_angle(self):
        """Ángulo de la pendiente en sentido de marcha (trasera → delantera)."""
        return math.degrees(math.atan2(self.fwy - self.rwy, self.fwx - self.rwx))

    def _launch(self, slope_rad):
        self.airborne = True
        self.vx = self.speed * math.cos(slope_rad)
        self.vy = self.speed * math.sin(slope_rad)
        if self.vy > -0.5:
            self.vy -= 0.8
        self.spin = 0.0
        self.flip_accum = 0.0
        self.air_time = 0

    def _jump(self, parts):
        """Realiza un salto hacia arriba desde el suelo, manteniendo el momento horizontal."""
        self.airborne = True
        rad = math.radians(self.angle)
        slope = math.radians(self._slope_angle())
        # Mantener la velocidad horizontal según la pendiente
        self.vx = self.speed * math.cos(slope)
        # Salto vertical: combina la fuerza base con una parte de la velocidad actual
        speed_bonus = min(abs(self.speed) * 0.3, 2.0)  # bonus pequeño por velocidad
        self.vy = JUMP_POWER - speed_bonus
        # Rotación inicial suave según la velocidad
        self.spin = 0.0
        self.flip_accum = 0.0
        self.air_time = 0
        self.fuel = max(0, self.fuel - JUMP_FUEL_COST * nivel_consumo)
        # Polvo en las ruedas
        for wx, wy in ((self.rwx, self.rwy), (self.fwx, self.fwy)):
            parts += [Particle(wx, wy,
                               random.uniform(-2, 2), random.uniform(-1, 0),
                               (140, 120, 90), 12, 3) for _ in range(4)]

    def _land(self, parts):
        self.fwy = altura_rueda(self.fwx)
        self.rwy = altura_rueda(self.rwx)
        slope = math.radians(self._slope_angle())
        diff = abs(self._norm_angle(self.angle - math.degrees(slope)))
        impact = self.vy  # velocidad vertical del impacto (positiva = hacia abajo)

        # Aterrizaje catastrófico: casi invertido Y con una caída fuerte
        if diff > NECK_SNAP_DIFF and impact > NECK_SNAP_VY:
            self.hp = 0
            self.msg("¡CUELLO ROTO!", 999)
        else:
            # Daño proporcional: las caídas suaves son gratis, solo las fuertes castigan
            if impact > LAND_DAMAGE_VY:
                dmg = (impact - LAND_DAMAGE_VY) * 1.5
                dmg *= 1.0 + diff / 400.0   # aterrizar torcido empeora el golpe
                dmg = min(MAX_LAND_DMG, int(dmg))
                self.hp -= dmg
                self.shake = min(14, dmg)
                if dmg > 8:
                    self.msg("¡Aterrizaje duro!", 40)
                elif dmg > 0:
                    self.msg("¡Cae con cuidado!", 25)
            elif self.air_time > 45:
                self.msg("¡Buen aterrizaje!", 25)

        self.airborne = False
        self.spin = 0.0
        self.speed = self.vx * math.cos(slope) + self.vy * math.sin(slope)
        self.speed = max(-MAX_REVERSE, min(self.speed, nivel_max))
        self._snap_wheels()
        mid = (self.fwy + self.rwy) / 2
        parts += [Particle(self.x, mid + WHEEL_RADIUS,
                           random.uniform(-3, 3), random.uniform(-4, 0),
                           (140, 120, 90), 18, 4) for _ in range(8)]

    def update(self, gas, brake, jump, parts):
        if not self.airborne:
            self._update_ground(gas, brake, jump, parts)
        else:
            self._update_air(gas, brake, parts)

        self.fuel -= nivel_gasto
        if self.msg_timer > 0:
            self.msg_timer -= 1
        if self.shake > 0:
            self.shake -= 1
        if self.exhaust > 0:
            self.exhaust -= 1
            if gas and random.random() < 0.45:
                rad = math.radians(self.angle)
                parts.append(Particle(
                    self.rwx - 8 * math.cos(rad), self.rwy - 8 * math.sin(rad),
                    random.uniform(-2.5, -0.5), random.uniform(-1.5, 0.5),
                    (90, 90, 90), 14, 3, 0.04))

        vel = math.hypot(self.vx, self.vy) if self.airborne else abs(self.speed)
        self.wheel_spin += vel * 0.38
        self.dist_m = max(self.dist_m, int(max(0, self.x) / 10))
        self.score = max(self.score, self.dist_m * 10 + self.coins * 100)

    def _update_ground(self, gas, brake, jump, parts):
        # Si se pulsa salto, despegar inmediatamente
        if jump:
            self._jump(parts)
            return

        slope_deg = self._slope_angle()
        slope_rad = math.radians(slope_deg)

        # Gravedad: acelera cuesta abajo en sentido de marcha
        self.speed += nivel_grav * math.sin(slope_rad)

        if gas and self.fuel > 0:
            grip = max(0.35, 1.0 - abs(slope_deg) / 80)
            self.speed += ENGINE_FORCE * grip
            self.fuel -= 0.055 * nivel_consumo
            self.exhaust = 3
        if brake:
            if self.speed > 0.3:
                self.speed -= BRAKE_FORCE
            elif self.speed < -0.3:
                self.speed += BRAKE_FORCE * 0.5
            else:
                self.speed = 0.0
            self.fuel -= 0.015 * nivel_consumo

        self.speed *= ENGINE_DRAG if gas else ROLLING_FRICTION
        self.speed = max(-MAX_REVERSE, min(self.speed, nivel_max))

        self.x += self.speed * math.cos(slope_rad)
        self._snap_wheels()

        # Despegue: el terreno cae bajo la rueda delantera
        ahead = self.fwx + 12 * math.cos(slope_rad)
        drop = self.fwy - altura_rueda(ahead)
        if drop > SUSPENSION_MAX and self.speed > 3.0:
            self._launch(slope_rad)
            return

        # Despegue: rueda trasera pierde contacto en bajada brusca
        rear_ahead = self.rwx + 12 * math.cos(slope_rad)
        rear_drop = self.rwy - altura_rueda(rear_ahead)
        if rear_drop > SUSPENSION_MAX + 6 and self.speed > 5.0 and slope_deg < -15:
            self._launch(slope_rad)
            return

        if gas and abs(self.speed) > 1.5 and random.random() < 0.22:
            parts.append(Particle(
                self.rwx, self.rwy + WHEEL_RADIUS,
                random.uniform(-1, 1), random.uniform(-3, -1),
                (160, 140, 100), 16, 3))

    def _update_air(self, gas, brake, parts):
        # Gravedad con pequeño boost al inicio del salto para sensación "snappy"
        gravity_mult = 0.6 if self.air_time < 8 else 1.0
        self.vy += nivel_grav * gravity_mult
        self.x += self.vx
        self.y += self.vy
        self.air_time += 1
        # Fricción horizontal mínima en el aire
        self.vx *= 0.998

        if gas:
            self.spin -= AIR_ROT_SPEED
            self.fuel -= 0.035 * nivel_consumo
        elif brake:
            self.spin += AIR_ROT_SPEED
            self.fuel -= 0.015 * nivel_consumo
        else:
            self.spin *= 0.90

        self.spin = max(-MAX_AIR_SPIN, min(self.spin, MAX_AIR_SPIN))
        self.angle += self.spin
        self.flip_accum += self.spin * 0.1

        if self.flip_accum <= -340:
            self.msg(f"¡BACKFLIP! +{FLIP_BONUS}", 80)
            self.score += FLIP_BONUS
            self.flip_accum = 0
        elif self.flip_accum >= 340:
            self.msg(f"¡FRONTFLIP! +{FLIP_BONUS}", 80)
            self.score += FLIP_BONUS
            self.flip_accum = 0

        if self.air_time == 90:
            self.score += 200
            self.msg("¡Buen salto! +200", 50)

        # Ruedas cuelgan del eje
        rad = math.radians(self.angle)
        ca, sa = math.cos(rad), math.sin(rad)
        h = WHEELBASE / 2
        self.fwx = self.x + h * ca
        self.fwy = self.y + h * sa
        self.rwx = self.x - h * ca
        self.rwy = self.y - h * sa

        # Aterrizaje
        if self.vy >= 0:
            fg = altura_rueda(self.fwx)
            rg = altura_rueda(self.rwx)
            if self.fwy >= fg - 2 or self.rwy >= rg - 2:
                self._land(parts)

    def draw(self, surf, cx, cy):
        px, py = int(self.x - cx), int(self.y - cy)
        rad = math.radians(self.angle)
        ca, sa = math.cos(rad), math.sin(rad)

        fwx, fwy = int(self.fwx - cx), int(self.fwy - cy)
        rwx, rwy = int(self.rwx - cx), int(self.rwy - cy)

        # Sombra
        sy = int(altura_terreno(self.x) - cy)
        sw = 88 if not self.airborne else 62
        shadow = pygame.Surface((sw, 12), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (0, 0, 0, 70), (0, 0, sw, 12))
        surf.blit(shadow, (px - sw // 2, sy - 4))

        # Amortiguadores
        h = WHEELBASE / 2 - 14
        afx, afy = px + h * ca, py + h * sa
        arx, ary = px - h * ca, py - h * sa
        for ax, ay, wx, wy in ((arx, ary, rwx, rwy), (afx, afy, fwx, fwy)):
            pygame.draw.line(surf, (65, 65, 65), (ax, ay), (wx, wy), 5)
            pygame.draw.circle(surf, (110, 110, 110), ((ax + wx) // 2, (ay + wy) // 2), 3)

        # Llantas
        tire = pygame.transform.rotate(TEXTURA_LLANTA, -math.degrees(self.wheel_spin))
        for wx, wy in ((rwx, rwy), (fwx, fwy)):
            surf.blit(tire, tire.get_rect(center=(wx, wy)))

        # Chasis
        body = pygame.transform.rotate(TEXTURA_CHASIS, -self.angle)
        surf.blit(body, body.get_rect(center=(px, py - 10)))


# ── Mundo (generación dinámica) ───────────────────────────────────────────────
def _generar_objeto_en(x_base):
    """Genera uno o dos objetos alrededor de x_base (más rocas en niveles altos)."""
    objs = []
    objs.append(Objeto(random.choices(["gas", "roca", "moneda"], [22, nivel_roca, 64])[0],
                       x_base + random.randint(-40, 40)))
    if random.random() < 0.28:
        objs.append(Objeto("moneda", x_base + random.randint(40, 90)))
    return objs


def _generar_decoracion_en(x_base):
    """Genera una decoración en x_base."""
    return {"tipo": random.choice(["arbol", "arbol", "arbol", "roca", "poste"]),
            "x": x_base + random.randint(-70, 70)}


class GeneradorMundo:
    """Genera objetos y decoraciones dinámicamente alrededor del jugador."""
    __slots__ = ("_ultima_x_obj", "_ultima_x_dec")

    def __init__(self):
        self._ultima_x_obj = 500.0
        self._ultima_x_dec = 200.0

    def actualizar(self, player_x, objs, decs):
        """Genera contenido nuevo y elimina el que queda muy lejos."""
        fin = player_x + GEN_RADIUS
        # Objetos
        while self._ultima_x_obj < fin:
            self._ultima_x_obj += random.randint(280, 480)
            objs.extend(_generar_objeto_en(self._ultima_x_obj))
        # Decoraciones
        while self._ultima_x_dec < fin:
            self._ultima_x_dec += 200
            decs.append(_generar_decoracion_en(self._ultima_x_dec))
        # Limpiar objetos lejanos
        limpieza = player_x - CLEANUP_MARGIN
        objs[:] = [o for o in objs if o.mx > limpieza]
        decs[:] = [d for d in decs if d["x"] > limpieza]


NUBES = [(random.randint(0, 4000), random.randint(50, 150), random.randint(45, 85))
         for _ in range(16)]


# ── Render ────────────────────────────────────────────────────────────────────
def dibujar_cielo(surf, cx, cy):
    surf.blit(CIELO_SUPERFICIE, (0, 0))
    pygame.draw.circle(surf, (255, 240, 100), (WIDTH - 90, 75), 32)
    pygame.draw.circle(surf, (255, 255, 190), (WIDTH - 90, 75), 24)
    for nx, ny, nw in NUBES:
        px = (nx - cx * 0.07) % (WIDTH + 220) - 110
        py = ny - cy * 0.04
        for dx, dy, r in ((0, 0, nw // 2), (-nw // 3, 4, nw // 3), (nw // 3, 2, nw // 2)):
            pygame.draw.ellipse(surf, (255, 255, 255),
                                (px + dx - r, py + dy - r // 2, r * 2, r))


def dibujar_montanas(surf, cx, cy):
    for i, (fac, col, base) in enumerate([
        (0.10, (45, 78, 48), 130),
        (0.20, (55, 92, 55), 100),
        (0.32, (65, 108, 62), 75),
    ]):
        off = cx * fac
        pts = [(0, HEIGHT)]
        for px in range(0, WIDTH + 20, 14):
            mx = px + off + i * 400
            h = base + 55 * math.sin(mx * 0.0035) * math.cos(mx * 0.0018 + i)
            pts.append((px, int(HEIGHT - h - cy * fac * 0.4)))
        pts.append((WIDTH, HEIGHT))
        pygame.draw.polygon(surf, col, pts)


def dibujar_terreno(surf, cx, cy):
    pts = [(0, HEIGHT)]
    for px in range(-5, WIDTH + 15, 6):
        pts.append((px, altura_terreno(px + cx) - cy))
    pts.append((WIDTH, HEIGHT))
    inner = [(p[0], p[1] + 14) for p in pts[1:-1]]
    if inner:
        pygame.draw.polygon(surf, DIRT_DARK, [(0, HEIGHT)] + inner + [(WIDTH, HEIGHT)])
    pygame.draw.polygon(surf, DIRT, pts)
    grass = pts[1:-1]
    if len(grass) > 1:
        pygame.draw.lines(surf, GRASS, False, grass, 7)
        for i in range(0, len(grass), 4):
            x, y = grass[i]
            pygame.draw.line(surf, GRASS_DARK, (x, y - 2), (x - 3, y - 11), 2)
            pygame.draw.line(surf, GRASS_LIGHT, (x, y - 2), (x + 3, y - 11), 2)


def dibujar_decoraciones(surf, cx, cy, decs):
    for d in decs:
        px = d["x"] - cx
        if not (-70 < px < WIDTH + 70):
            continue
        py = altura_terreno(d["x"]) - cy
        if d["tipo"] == "arbol":
            pygame.draw.rect(surf, (90, 55, 25), (px - 4, py - 34, 8, 34))
            pygame.draw.circle(surf, (30, 120, 40), (px, py - 44), 17)
            pygame.draw.circle(surf, (45, 145, 50), (px - 7, py - 40), 11)
            pygame.draw.circle(surf, (45, 145, 50), (px + 7, py - 42), 11)
        elif d["tipo"] == "roca":
            pygame.draw.ellipse(surf, (110, 100, 90), (px - 10, py - 13, 20, 13))
        elif d["tipo"] == "poste":
            pygame.draw.rect(surf, (100, 100, 100), (px - 2, py - 38, 4, 38))
            pygame.draw.rect(surf, (220, 50, 50), (px - 11, py - 36, 22, 13), border_radius=2)


def dibujar_hud(surf, car, game_over):
    panel = pygame.Surface((WIDTH, 50), pygame.SRCALPHA)
    panel.fill((0, 0, 0, 110))
    surf.blit(panel, (0, 0))

    # Nivel actual
    cfg = NIVELES[nivel - 1]
    lv = font_s.render(f"NIVEL {nivel}  ·  {cfg['nombre']}", True, (255, 255, 255))
    surf.blit(lv, (12, 13))

    # Estrellas
    for i in range(NUM_ESTRELLAS):
        sx = WIDTH - 178 + i * 28
        if i < car.estrellas:
            dibujar_estrella(surf, sx, 26, 10, frame)
        else:
            dibujar_estrella(surf, sx, 26, 10, 0, color=(50, 50, 55), borde=(95, 95, 100))

    # Monedas
    pygame.draw.circle(surf, (255, 200, 0), (WIDTH - 44, 26), 11)
    surf.blit(font_m.render(f" {car.coins}", True, (255, 220, 50)), (WIDTH - 30, 11))

    # Barra de tiempo del nivel
    bar_w = 180
    bx = WIDTH // 2 - bar_w // 2
    frac = min(1.0, tiempo_nivel / (TIEMPO_NIVEL * FPS))
    pygame.draw.rect(surf, (30, 30, 30), (bx, 8, bar_w, 16), border_radius=3)
    tc = (0, 200, 80) if frac < 1 else (255, 215, 40)
    pygame.draw.rect(surf, tc, (bx + 2, 10, max(2, int((bar_w - 4) * frac)), 12), border_radius=2)
    tl = font_xs.render(f"TIEMPO {int(min(TIEMPO_NIVEL, tiempo_nivel / FPS))}/{TIEMPO_NIVEL}s",
                        True, (255, 255, 255))
    surf.blit(tl, (WIDTH // 2 - tl.get_width() // 2, 26))

    dist = font_s.render(f"{car.dist_m} m", True, (255, 255, 255))
    surf.blit(dist, (WIDTH // 2 - dist.get_width() // 2, 42))

    # Velocidad
    mx = WIDTH - 170
    vel = math.hypot(car.vx, car.vy) if car.airborne else abs(car.speed)
    vkm = int(vel * 11)
    pygame.draw.rect(surf, (30, 30, 30), (mx, 56, 155, 18), border_radius=3)
    vc = (0, 210, 210) if vkm < 90 else (255, 180, 0) if vkm < 120 else (255, 60, 60)
    pygame.draw.rect(surf, vc, (mx + 2, 58, min(151, int(vkm * 1.1)), 14), border_radius=2)
    surf.blit(font_xs.render(f"{vkm} km/h", True, (255, 255, 255)), (mx + 48, 57))

    for i, (label, val, col_fn) in enumerate([
        ("GAS", car.fuel, lambda v: (0, 200, 70) if v > 30 else (255, 180, 0) if v > 12 else (220, 50, 50)),
        ("HP", car.hp, lambda v: (0, 200, 60) if v > 60 else (255, 200, 0) if v > 30 else (255, 80, 50)),
    ]):
        y = 80 + i * 24
        pygame.draw.rect(surf, (30, 30, 30), (mx, y, 155, 16), border_radius=3)
        pygame.draw.rect(surf, col_fn(val), (mx + 2, y + 2, int(max(0, val) * 1.51), 12), border_radius=2)
        surf.blit(font_xs.render(label, True, (200, 200, 200)), (mx - 36, y))

    if car.msg_timer > 0:
        m = font_l.render(car.message, True, (255, 160, 30))
        s = font_l.render(car.message, True, (0, 0, 0))
        surf.blit(s, (WIDTH // 2 - m.get_width() // 2 + 2, 78))
        surf.blit(m, (WIDTH // 2 - m.get_width() // 2, 76))

    # Pedales
    keys = pygame.key.get_pressed()
    gas_on = keys[pygame.K_RIGHT] or keys[pygame.K_d]
    brk_on = keys[pygame.K_LEFT] or keys[pygame.K_a]
    jump_on = keys[pygame.K_UP] or keys[pygame.K_w]
    py2 = HEIGHT - 82
    pygame.draw.rect(surf, (200, 50, 50) if brk_on else (140, 35, 35),
                     (18, py2, 78, 68), border_radius=10)
    pygame.draw.rect(surf, (40, 180, 50) if gas_on else (28, 120, 38),
                     (WIDTH - 96, py2, 78, 68), border_radius=10)
    surf.blit(font_m.render("FRENO", True, (255, 255, 255)), (30, py2 + 20))
    surf.blit(font_m.render("GAS", True, (255, 255, 255)), (WIDTH - 72, py2 + 20))
    # Indicador de salto
    if jump_on and not car.airborne:
        pygame.draw.circle(surf, (255, 255, 100), (WIDTH // 2, HEIGHT - 80), 28)
        surf.blit(font_m.render("SALTO", True, (0, 0, 0)), (WIDTH // 2 - 30, HEIGHT - 95))

    if car.airborne:
        surf.blit(font_s.render(f"AIRE {car.air_time / 60:.1f}s", True, (255, 255, 100)), (18, 58))

    if game_over:
        ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 175))
        surf.blit(ov, (0, 0))
        go = font_l.render("GAME OVER", True, (255, 55, 55))
        surf.blit(go, (WIDTH // 2 - go.get_width() // 2, HEIGHT // 2 - 72))
        surf.blit(font_m.render(car.message, True, (255, 200, 100)),
                  (WIDTH // 2 - font_m.render(car.message, True, (255, 200, 100)).get_width() // 2,
                   HEIGHT // 2 - 18))
        st = font_s.render(
            f"Nivel {nivel}   Distancia: {car.dist_m} m   Monedas: {car.coins}   Estrellas: {car.estrellas}/3",
            True, (215, 215, 215))
        surf.blit(st, (WIDTH // 2 - st.get_width() // 2, HEIGHT // 2 + 22))
        surf.blit(font_s.render("R = reintentar nivel   ESC = menú", True, (175, 175, 175)),
                  (WIDTH // 2 - font_s.render("R = reintentar nivel   ESC = menú", True, (175, 175, 175)).get_width() // 2,
                   HEIGHT // 2 + 58))


def dibujar_overlay_transicion(surf):
    ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    ov.fill((0, 0, 0, 165))
    surf.blit(ov, (0, 0))
    ti = font_l.render(f"¡NIVEL {nivel} SUPERADO!", True, (60, 220, 90))
    surf.blit(ti, (WIDTH // 2 - ti.get_width() // 2, HEIGHT // 2 - 90))
    for i in range(NUM_ESTRELLAS):
        sx = WIDTH // 2 - 70 + i * 70
        dibujar_estrella(surf, sx, HEIGHT // 2 - 20, 26, frame)
    if nivel < 3:
        nxt = font_s.render(f"Siguiente: NIVEL {nivel + 1} · {NIVELES[nivel]['nombre']}",
                            True, (235, 235, 235))
    else:
        nxt = font_s.render("¡Último nivel completado!", True, (235, 235, 235))
    surf.blit(nxt, (WIDTH // 2 - nxt.get_width() // 2, HEIGHT // 2 + 40))


def dibujar_overlay_victoria(surf, car):
    ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    ov.fill((0, 0, 0, 190))
    surf.blit(ov, (0, 0))
    vi = font_title.render("¡HAS GANADO!", True, (255, 215, 40))
    surf.blit(vi, (WIDTH // 2 - vi.get_width() // 2, HEIGHT // 2 - 90))
    for i in range(NUM_ESTRELLAS):
        sx = WIDTH // 2 - 70 + i * 70
        dibujar_estrella(surf, sx, HEIGHT // 2 - 10, 26, frame)
    stats = font_s.render(f"Monedas: {car.coins}   Puntos: {car.score}", True, (235, 235, 235))
    surf.blit(stats, (WIDTH // 2 - stats.get_width() // 2, HEIGHT // 2 + 40))
    rp = font_s.render("R = volver a jugar   ESC = menú", True, (175, 175, 175))
    surf.blit(rp, (WIDTH // 2 - rp.get_width() // 2, HEIGHT // 2 + 78))


def dibujar_menu(surf, t):
    dibujar_cielo(surf, t * 1.5, 0)
    dibujar_montanas(surf, t * 1.5, 0)
    title = font_title.render("HILL RUNNER", True, (255, 100, 30))
    sh = font_title.render("HILL RUNNER", True, (0, 0, 0))
    surf.blit(sh, (WIDTH // 2 - title.get_width() // 2 + 3, 98))
    surf.blit(title, (WIDTH // 2 - title.get_width() // 2, 95))
    sub = font_m.render("3 niveles · ¡recoge las estrellas y sobrevive!", True, (255, 255, 255))
    surf.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 168))
    if (t // 30) % 2 == 0:
        s = font_l.render("ESPACIO para jugar", True, (255, 220, 50))
        surf.blit(s, (WIDTH // 2 - s.get_width() // 2, 255))
    for i, line in enumerate([
        "→ / D  =  Acelerar", "← / A  =  Frenar / Inclinar en el aire",
        "↑ / W  =  Saltar",
        "Objetivo: recoge las 3 estrellas y aguanta 30 segundos sin morir",
        "Niveles: Colinas Verdes → Montaña Rocosa → Cumbres Salvajes",
    ]):
        txt = font_s.render(line, True, (225, 235, 245))
        surf.blit(txt, (WIDTH // 2 - txt.get_width() // 2, 335 + i * 32))


# ── Estado del juego ──────────────────────────────────────────────────────────
def nivel_completado():
    """¿Se ha cumplido la condición para pasar de nivel? (3 estrellas + tiempo)."""
    return (car.estrellas >= NUM_ESTRELLAS
            and tiempo_nivel >= TIEMPO_NIVEL * FPS)


def iniciar_nivel(n, conservar_monedas=False):
    """Arranca el nivel n: reinicia el coche, el terreno y coloca las estrellas."""
    global car, objetos, decoraciones, particles, game_over, cam_x, cam_y, generador
    global nivel, nivel_big, nivel_rough, nivel_fase, nivel_roca, nivel_gasto
    global nivel_grav, nivel_max, nivel_consumo, tiempo_nivel, transicion, victoria
    global monedas_guardadas
    cfg = NIVELES[n - 1]
    nivel = n
    nivel_big = cfg["big"]
    nivel_rough = cfg["rough"]
    nivel_fase = cfg["fase"]
    nivel_roca = cfg["roca"]
    nivel_gasto = cfg["gasto"]
    nivel_grav = cfg["grav"]
    nivel_max = cfg["max"]
    # El consumo activo apenas cambia entre niveles: la dificultad está en el
    # terreno y las rocas, no en que la gasolina desaparezca de golpe.
    nivel_consumo = min(cfg["gasto"] / NIVELES[0]["gasto"], 1.1)

    if not conservar_monedas:
        monedas_guardadas = 0

    car = Car()
    car.coins = monedas_guardadas

    objetos = []
    for sx in POS_ESTRELLAS:
        o = Objeto("estrella", sx)
        o.my = altura_terreno(sx) - ALTURA_ESTRELLA
        objetos.append(o)

    decoraciones = []
    generador = GeneradorMundo()
    generador.actualizar(0, objetos, decoraciones)
    particles = []
    game_over = False
    transicion = False
    victoria = False
    cam_x = cam_y = 0.0
    tiempo_nivel = 0
    pygame.display.set_caption(f"Hill Runner — Nivel {nivel}")


car = Car()
objetos = []
decoraciones = []
generador = GeneradorMundo()
generador.actualizar(0, objetos, decoraciones)
particles = []
game_over = False
in_menu = True
transicion = False
victoria = False
running = True
cam_x = cam_y = 0.0
frame = 0
tiempo_nivel = 0
tiempo_transicion = 0
monedas_guardadas = 0


# ── Bucle principal ───────────────────────────────────────────────────────────
def main(segundos_prueba=0):
    global running, in_menu, game_over, transicion, victoria, frame
    global cam_x, cam_y, tiempo_nivel, tiempo_transicion, monedas_guardadas
    global particles

    if segundos_prueba:
        # Modo de prueba headless: entra directo al nivel 1 para ejercitar la física
        in_menu = False
        iniciar_nivel(1)

    tope = time.time() + segundos_prueba if segundos_prueba else None

    while running and (tope is None or time.time() < tope):
        clock.tick(FPS)
        frame += 1

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_q, pygame.K_ESCAPE):
                    if in_menu:
                        running = False
                    else:
                        in_menu = True
                        pygame.display.set_caption("Hill Runner — Menú")
                elif ev.key == pygame.K_SPACE and in_menu:
                    in_menu = False
                    iniciar_nivel(1)
                elif ev.key == pygame.K_r and game_over:
                    iniciar_nivel(nivel, conservar_monedas=True)
                elif ev.key == pygame.K_r and victoria:
                    iniciar_nivel(1)

        if in_menu:
            dibujar_menu(screen, frame)
            pygame.display.flip()
            continue

        keys = pygame.key.get_pressed()
        gas = keys[pygame.K_RIGHT] or keys[pygame.K_d]
        brake = keys[pygame.K_LEFT] or keys[pygame.K_a]
        jump = keys[pygame.K_UP] or keys[pygame.K_w]

        if not game_over and not transicion and not victoria:
            tiempo_nivel += 1
            new_parts = []
            car.update(gas, brake, jump, new_parts)
            for obj in objetos:
                obj.update(car, new_parts)
            particles.extend(new_parts)
            for p in particles:
                p.update()
            particles = [p for p in particles if p.life > 0]
            generador.actualizar(car.x, objetos, decoraciones)

            if car.fuel <= 0 or car.hp <= 0:
                game_over = True
                if car.hp <= 0 and "CUELLO" not in car.message:
                    car.msg("¡DESTRUIDO!", 999)
                elif car.fuel <= 0:
                    car.msg("¡SIN GASOLINA!", 999)

            # ¿Nivel completado? → 3 estrellas Y sobrevivir los segundos requeridos
            if nivel_completado():
                transicion = True
                tiempo_transicion = 0
                monedas_guardadas = car.coins

        if transicion:
            tiempo_transicion += 1
            if tiempo_transicion >= TIEMPO_TRANSICION * FPS:
                if nivel < len(NIVELES):
                    iniciar_nivel(nivel + 1, conservar_monedas=True)
                else:
                    victoria = True
                    transicion = False

        # Cámara suave
        tx = car.x - WIDTH * 0.30
        ty = car.y - HEIGHT * 0.60
        cam_x += (tx - cam_x) * 0.10
        cam_y += (ty - cam_y) * 0.07
        sx = random.randint(-car.shake, car.shake) if car.shake else 0
        sy = random.randint(-car.shake // 2, car.shake // 2) if car.shake else 0
        cx, cy = cam_x + sx, cam_y + sy

        dibujar_cielo(screen, cx, cy)
        dibujar_montanas(screen, cx, cy)
        dibujar_terreno(screen, cx, cy)
        dibujar_decoraciones(screen, cx, cy, decoraciones)
        for obj in objetos:
            obj.draw(screen, cx, cy, frame)
        for p in particles:
            p.draw(screen, cx, cy)
        car.draw(screen, cx, cy)
        dibujar_hud(screen, car, game_over)
        if transicion:
            dibujar_overlay_transicion(screen)
        if victoria:
            dibujar_overlay_victoria(screen, car)
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    if os.environ.get("HILLRUNNER_SIM"):
        main(segundos_prueba=5)
    else:
        main()
