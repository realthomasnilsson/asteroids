import pygame
import math
import random
import sys

# --- Constants ---
WIDTH, HEIGHT = 800, 600
FPS = 60
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
YELLOW = (255, 255, 0)
RED = (255, 80, 80)
CYAN = (80, 220, 255)
GRAY = (160, 160, 160)

SHIP_ACCEL = 300
SHIP_FRICTION = 0.98
SHIP_ROTATE_SPEED = 220
BULLET_SPEED = 550
BULLET_LIFETIME = 0.85  # seconds
MAX_BULLETS = 8
FIRE_COOLDOWN = 0.2  # seconds

ASTEROID_SIZES = {
    "large": {"radius": 42, "speed": 70, "score": 20, "children": 2, "next": "medium"},
    "medium": {"radius": 22, "speed": 110, "score": 50, "children": 2, "next": "small"},
    "small": {"radius": 10, "speed": 170, "score": 100, "children": 0, "next": None},
}

INITIAL_ASTEROIDS = 4
LEVEL_ASTEROID_INCREMENT = 2

# Asteroid polygon shapes (normalized, radius=1)
ASTEROID_SHAPES = [
    [0, 70, 100, 150, 220, 280, 330],
    [0, 50, 120, 180, 240, 310, 350],
    [0, 80, 130, 200, 260, 300, 340],
]


def wrap(pos):
    x, y = pos
    return pygame.Vector2(x % WIDTH, y % HEIGHT)


def angle_to_vec(angle_deg):
    rad = math.radians(angle_deg)
    return pygame.Vector2(math.cos(rad), -math.sin(rad))


def polygon_points(angles_deg, radius, pos, rot=0):
    pts = []
    for a in angles_deg:
        rad = math.radians(a + rot)
        pts.append((pos.x + radius * math.cos(rad), pos.y - radius * math.sin(rad)))
    return pts


class Ship:
    def __init__(self):
        self.reset()

    def reset(self):
        self.pos = pygame.Vector2(WIDTH / 2, HEIGHT / 2)
        self.vel = pygame.Vector2(0, 0)
        self.angle = 90  # degrees, 90 = up
        self.radius = 14
        self.alive = True
        self.invincible_timer = 3.0  # seconds of spawn protection
        self.invincible_blink = 0.0

    def update(self, dt, keys):
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            self.angle += SHIP_ROTATE_SPEED * dt
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            self.angle -= SHIP_ROTATE_SPEED * dt

        thrusting = keys[pygame.K_UP] or keys[pygame.K_w]
        if thrusting:
            self.vel += angle_to_vec(self.angle) * SHIP_ACCEL * dt

        self.vel *= SHIP_FRICTION
        self.pos = wrap(self.pos + self.vel * dt)

        if self.invincible_timer > 0:
            self.invincible_timer -= dt
            self.invincible_blink += dt

        return thrusting

    def draw(self, surface):
        if self.invincible_timer > 0 and int(self.invincible_blink * 8) % 2 == 0:
            return  # blink while invincible

        a = self.angle
        tip = self.pos + angle_to_vec(a) * 18
        left = self.pos + angle_to_vec(a + 135) * 14
        right = self.pos + angle_to_vec(a - 135) * 14
        back = self.pos + angle_to_vec(a + 180) * 8
        pygame.draw.polygon(surface, WHITE, [tip, left, back, right], 2)

    def draw_thrust(self, surface):
        a = self.angle
        back = self.pos + angle_to_vec(a + 180) * 10
        fl = back + angle_to_vec(a + 150) * 8
        fr = back + angle_to_vec(a - 150) * 8
        flame_tip = back + angle_to_vec(a + 180) * random.uniform(10, 18)
        pygame.draw.polygon(surface, YELLOW, [fl, flame_tip, fr], 0)

    @property
    def is_invincible(self):
        return self.invincible_timer > 0


class Bullet:
    def __init__(self, pos, angle):
        self.pos = pygame.Vector2(pos)
        self.vel = angle_to_vec(angle) * BULLET_SPEED
        self.lifetime = BULLET_LIFETIME
        self.radius = 3

    def update(self, dt):
        self.pos = wrap(self.pos + self.vel * dt)
        self.lifetime -= dt
        return self.lifetime > 0

    def draw(self, surface):
        pygame.draw.circle(surface, YELLOW, (int(self.pos.x), int(self.pos.y)), 3)


class Asteroid:
    _shape_cache = {}

    def __init__(self, size, pos=None, vel=None):
        self.size = size
        info = ASTEROID_SIZES[size]
        self.radius = info["radius"]
        self.score = info["score"]

        if pos is None:
            # Spawn away from centre
            while True:
                p = pygame.Vector2(random.uniform(0, WIDTH), random.uniform(0, HEIGHT))
                if (p - pygame.Vector2(WIDTH / 2, HEIGHT / 2)).length() > 120:
                    break
            self.pos = p
        else:
            self.pos = pygame.Vector2(pos)

        if vel is None:
            angle = random.uniform(0, 360)
            speed = info["speed"] * random.uniform(0.6, 1.4)
            self.vel = angle_to_vec(angle) * speed
        else:
            # Scatter children
            scatter = random.uniform(-50, 50)
            speed = info["speed"] * random.uniform(0.7, 1.3)
            self.vel = vel.normalize() * speed + angle_to_vec(random.uniform(0, 360)) * scatter * 0.3

        self.rot = random.uniform(0, 360)
        self.rot_speed = random.uniform(-60, 60)
        # Pick a shape
        shape_idx = random.randint(0, len(ASTEROID_SHAPES) - 1)
        self._angles = ASTEROID_SHAPES[shape_idx]

    def update(self, dt):
        self.pos = wrap(self.pos + self.vel * dt)
        self.rot = (self.rot + self.rot_speed * dt) % 360

    def draw(self, surface):
        pts = polygon_points(self._angles, self.radius, self.pos, self.rot)
        pygame.draw.polygon(surface, GRAY, pts, 2)

    def split(self):
        """Return child asteroids when destroyed."""
        info = ASTEROID_SIZES[self.size]
        if info["next"] is None:
            return []
        return [
            Asteroid(info["next"], pos=self.pos, vel=self.vel)
            for _ in range(info["children"])
        ]


class Particle:
    def __init__(self, pos, vel, lifetime, color=WHITE):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(vel)
        self.lifetime = lifetime
        self.max_lifetime = lifetime
        self.color = color

    def update(self, dt):
        self.pos = wrap(self.pos + self.vel * dt)
        self.lifetime -= dt
        return self.lifetime > 0

    def draw(self, surface):
        alpha = self.lifetime / self.max_lifetime
        r = max(1, int(2 * alpha))
        c = tuple(int(v * alpha) for v in self.color)
        pygame.draw.circle(surface, c, (int(self.pos.x), int(self.pos.y)), r)


def explode(pos, vel, count=18, color=WHITE):
    particles = []
    for _ in range(count):
        angle = random.uniform(0, 360)
        speed = random.uniform(40, 180)
        pvel = angle_to_vec(angle) * speed + vel * 0.3
        lifetime = random.uniform(0.4, 1.0)
        particles.append(Particle(pos, pvel, lifetime, color))
    return particles


class Game:
    def __init__(self, screen):
        self.screen = screen
        self.font_large = pygame.font.SysFont("monospace", 48, bold=True)
        self.font_med = pygame.font.SysFont("monospace", 28)
        self.font_small = pygame.font.SysFont("monospace", 18)
        self.reset()

    def reset(self):
        self.ship = Ship()
        self.bullets = []
        self.asteroids = []
        self.particles = []
        self.score = 0
        self.lives = 3
        self.level = 1
        self.fire_cooldown = 0.0
        self.respawn_timer = 0.0
        self.state = "playing"  # playing | dead | level_up | game_over
        self.level_timer = 0.0
        self._spawn_asteroids()

    def _spawn_asteroids(self):
        n = INITIAL_ASTEROIDS + (self.level - 1) * LEVEL_ASTEROID_INCREMENT
        for _ in range(n):
            self.asteroids.append(Asteroid("large"))

    def _check_collisions(self):
        # Bullets vs asteroids
        bullets_to_remove = set()
        asteroids_to_remove = set()
        new_asteroids = []
        new_particles = []

        for bi, bullet in enumerate(self.bullets):
            for ai, asteroid in enumerate(self.asteroids):
                if (bullet.pos - asteroid.pos).length() < asteroid.radius:
                    bullets_to_remove.add(bi)
                    asteroids_to_remove.add(ai)
                    self.score += asteroid.score
                    new_asteroids.extend(asteroid.split())
                    new_particles.extend(explode(asteroid.pos, asteroid.vel, 14, GRAY))

        self.bullets = [b for i, b in enumerate(self.bullets) if i not in bullets_to_remove]
        self.asteroids = [a for i, a in enumerate(self.asteroids) if i not in asteroids_to_remove]
        self.asteroids.extend(new_asteroids)
        self.particles.extend(new_particles)

        # Ship vs asteroids
        if self.ship.alive and not self.ship.is_invincible:
            for asteroid in self.asteroids:
                if (self.ship.pos - asteroid.pos).length() < asteroid.radius + self.ship.radius - 4:
                    self._kill_ship()
                    break

    def _kill_ship(self):
        self.particles.extend(explode(self.ship.pos, self.ship.vel, 30, RED))
        self.ship.alive = False
        self.lives -= 1
        if self.lives <= 0:
            self.state = "game_over"
        else:
            self.respawn_timer = 2.0
            self.state = "dead"

    def update(self, dt):
        keys = pygame.key.get_pressed()

        if self.state == "playing":
            thrusting = self.ship.update(dt, keys)
            if thrusting:
                self.ship.draw_thrust(self.screen)

            self.fire_cooldown = max(0, self.fire_cooldown - dt)

            if (keys[pygame.K_SPACE] or keys[pygame.K_LCTRL]) and self.fire_cooldown == 0:
                if len(self.bullets) < MAX_BULLETS:
                    tip = self.ship.pos + angle_to_vec(self.ship.angle) * 18
                    self.bullets.append(Bullet(tip, self.ship.angle))
                    self.fire_cooldown = FIRE_COOLDOWN

            self.bullets = [b for b in self.bullets if b.update(dt)]
            for a in self.asteroids:
                a.update(dt)

            self._check_collisions()

            if not self.asteroids and self.state == "playing":
                self.state = "level_up"
                self.level_timer = 2.5

        elif self.state == "dead":
            self.respawn_timer -= dt
            for a in self.asteroids:
                a.update(dt)
            if self.respawn_timer <= 0:
                self.ship.reset()
                self.state = "playing"

        elif self.state == "level_up":
            self.level_timer -= dt
            for a in self.asteroids:
                a.update(dt)
            if self.level_timer <= 0:
                self.level += 1
                self._spawn_asteroids()
                self.ship.reset()
                self.state = "playing"

        self.particles = [p for p in self.particles if p.update(dt)]

    def draw(self):
        self.screen.fill(BLACK)

        for p in self.particles:
            p.draw(self.screen)
        for a in self.asteroids:
            a.draw(self.screen)
        for b in self.bullets:
            b.draw(self.screen)

        if self.ship.alive or self.state == "dead":
            keys = pygame.key.get_pressed()
            thrusting = (keys[pygame.K_UP] or keys[pygame.K_w]) and self.state == "playing"
            if thrusting:
                self.ship.draw_thrust(self.screen)
            self.ship.draw(self.screen)

        # HUD
        score_surf = self.font_med.render(f"{self.score:06d}", True, WHITE)
        self.screen.blit(score_surf, (16, 12))

        level_surf = self.font_small.render(f"LEVEL {self.level}", True, GRAY)
        self.screen.blit(level_surf, (WIDTH // 2 - level_surf.get_width() // 2, 14))

        # Lives (drawn as small ships)
        for i in range(self.lives):
            cx = WIDTH - 30 - i * 28
            cy = 24
            pos = pygame.Vector2(cx, cy)
            tip = pos + angle_to_vec(90) * 10
            left = pos + angle_to_vec(225) * 8
            right = pos + angle_to_vec(-45) * 8
            back = pos + angle_to_vec(270) * 5
            pygame.draw.polygon(self.screen, WHITE, [tip, left, back, right], 1)

        # Overlays
        if self.state == "level_up":
            self._draw_centered(f"LEVEL {self.level + 1}", self.font_large, CYAN, HEIGHT // 2 - 30)
            self._draw_centered("GET READY", self.font_med, WHITE, HEIGHT // 2 + 20)

        if self.state == "game_over":
            self._draw_centered("GAME OVER", self.font_large, RED, HEIGHT // 2 - 40)
            self._draw_centered(f"SCORE  {self.score}", self.font_med, WHITE, HEIGHT // 2 + 10)
            self._draw_centered("PRESS R TO RESTART", self.font_small, GRAY, HEIGHT // 2 + 52)

    def _draw_centered(self, text, font, color, y):
        surf = font.render(text, True, color)
        self.screen.blit(surf, (WIDTH // 2 - surf.get_width() // 2, y))

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_r and self.state == "game_over":
                self.reset()


def title_screen(screen):
    font_title = pygame.font.SysFont("monospace", 64, bold=True)
    font_sub = pygame.font.SysFont("monospace", 24)
    font_small = pygame.font.SysFont("monospace", 18)
    clock = pygame.time.Clock()
    t = 0.0

    # Decorative asteroids for title
    asteroids = [Asteroid("large") for _ in range(5)]
    asteroids += [Asteroid("medium") for _ in range(4)]

    while True:
        dt = clock.tick(FPS) / 1000.0
        t += dt
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_SPACE, pygame.K_RETURN):
                return

        for a in asteroids:
            a.update(dt)

        screen.fill(BLACK)
        for a in asteroids:
            a.draw(screen)

        title_surf = font_title.render("ASTEROIDS", True, WHITE)
        screen.blit(title_surf, (WIDTH // 2 - title_surf.get_width() // 2, HEIGHT // 2 - 90))

        blink = int(t * 2) % 2 == 0
        if blink:
            sub = font_sub.render("PRESS SPACE TO START", True, CYAN)
            screen.blit(sub, (WIDTH // 2 - sub.get_width() // 2, HEIGHT // 2 + 10))

        controls = [
            "W / UP    Thrust",
            "A / LEFT  Rotate left",
            "D / RIGHT Rotate right",
            "SPACE     Fire",
        ]
        for i, line in enumerate(controls):
            s = font_small.render(line, True, GRAY)
            screen.blit(s, (WIDTH // 2 - s.get_width() // 2, HEIGHT // 2 + 70 + i * 22))

        pygame.display.flip()


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("ASTEROIDS")
    clock = pygame.time.Clock()

    title_screen(screen)

    game = Game(screen)

    while True:
        dt = clock.tick(FPS) / 1000.0

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                pygame.quit()
                sys.exit()
            game.handle_event(event)

        game.update(dt)
        game.draw()
        pygame.display.flip()


if __name__ == "__main__":
    main()
