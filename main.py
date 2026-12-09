import json
import math
import os
from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.graphics import Color, Ellipse, Line, PushMatrix, PopMatrix, Rectangle, Rotate, Translate, Triangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.screenmanager import FadeTransition, Screen, ScreenManager


# ==============================================================================
# CONFIGURATION, LEVEL COLOR THEMES & SAVE / SOUND MANAGERS
# ==============================================================================

SAVE_FILE = "hb_the_devil_save.json"
USER_IMAGE_FILE = "hasib.jpg"

PHYSICS_CONFIG = {
    "gravity": -1920.0,
    "move_speed": 320.0,
    "jump_velocity": 760.0,
    "max_fall_speed": -1080.0,
    "fixed_dt": 1.0 / 60.0,
    "max_frame_dt": 0.05,
    "coyote_time": 0.09,
    "jump_buffer": 0.12,
}

SOUND_FILES = {
    "jump": "jump.wav",
    "land": "land.wav",
    "trap": "trap.wav",
    "death": "death.wav",
    "respawn": "respawn.wav",
    "win": "win.wav",
}

LEVEL_THEMES = {
    1: {
        "bg": (0.76, 0.50, 0.04, 1),
        "wall": (0.64, 0.41, 0.03, 1),
        "plat": (0.96, 0.74, 0.28, 1),
        "border": (0.38, 0.22, 0.02, 1),
        "accent": (1.00, 0.88, 0.45, 1),
    },
    2: {
        "bg": (0.58, 0.22, 0.06, 1),
        "wall": (0.44, 0.15, 0.04, 1),
        "plat": (0.95, 0.64, 0.22, 1),
        "border": (0.28, 0.08, 0.02, 1),
        "accent": (1.00, 0.82, 0.34, 1),
    },
    3: {
        "bg": (0.46, 0.15, 0.26, 1),
        "wall": (0.34, 0.10, 0.19, 1),
        "plat": (0.92, 0.52, 0.64, 1),
        "border": (0.20, 0.04, 0.10, 1),
        "accent": (1.00, 0.76, 0.84, 1),
    },
    4: {
        "bg": (0.16, 0.26, 0.54, 1),
        "wall": (0.11, 0.19, 0.40, 1),
        "plat": (0.72, 0.86, 1.00, 1),
        "border": (0.06, 0.10, 0.24, 1),
        "accent": (1.00, 0.88, 0.36, 1),
    },
    5: {
        "bg": (0.36, 0.05, 0.06, 1),
        "wall": (0.24, 0.03, 0.04, 1),
        "plat": (0.90, 0.36, 0.24, 1),
        "border": (0.14, 0.01, 0.02, 1),
        "accent": (1.00, 0.56, 0.34, 1),
    },
}


class SaveManager:
    """Handles local level unlock and completion progress."""

    def __init__(self, filepath=SAVE_FILE):
        self.filepath = filepath
        self.unlocked_level = 1
        self.completed_levels = []
        self.load()

    def load(self):
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.unlocked_level = max(1, min(5, int(data.get("unlocked_level", 1))))
                completed = data.get("completed_levels", [])
                self.completed_levels = sorted(
                    list({int(x) for x in completed if 1 <= int(x) <= 5})
                )
            except Exception:
                self.unlocked_level = 1
                self.completed_levels = []

    def save(self):
        try:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "unlocked_level": self.unlocked_level,
                        "completed_levels": self.completed_levels,
                    },
                    f,
                    indent=2,
                )
        except Exception:
            pass

    def is_unlocked(self, level_num):
        return level_num <= self.unlocked_level

    def complete_level(self, level_num):
        if level_num not in self.completed_levels:
            self.completed_levels.append(level_num)
            self.completed_levels.sort()
        if level_num >= self.unlocked_level and level_num < 5:
            self.unlocked_level = level_num + 1
        self.save()


class SoundManager:
    """Safe optional sound effect manager; never crashes if assets are missing."""

    def __init__(self):
        self.sounds = {}
        self.enabled = True
        for key, filename in SOUND_FILES.items():
            if os.path.exists(filename):
                try:
                    snd = SoundLoader.load(filename)
                    if snd:
                        snd.volume = 0.65
                        self.sounds[key] = snd
                except Exception:
                    pass

    def play(self, key):
        if not self.enabled:
            return
        snd = self.sounds.get(key)
        if snd:
            try:
                snd.stop()
                snd.play()
            except Exception:
                pass
# ==============================================================================
# WORLD ENTITIES: PLATFORM, CHECKPOINT, EXIT DOOR, PARTICLES & CAMERA
# ==============================================================================


class Particle:
    """Lightweight visual particle for jump, land, trap trigger, and death effects."""

    def __init__(self, x, y, vx, vy, size, life, color):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.size = float(size)
        self.life = float(life)
        self.max_life = max(0.01, float(life))
        self.color = color

    def update(self, dt):
        self.life -= dt
        self.vy -= 700.0 * dt
        self.x += self.vx * dt
        self.y += self.vy * dt

    @property
    def alive(self):
        return self.life > 0.0

    @property
    def alpha(self):
        return max(0.0, min(1.0, self.life / self.max_life))


class Platform:
    """Solid or moving geometric platform in world coordinates."""

    def __init__(
        self,
        x,
        y,
        w,
        h,
        kind="solid",
        move_dx=0.0,
        move_dy=0.0,
        move_speed=1.5,
        fall_delay=0.35,
        disappear_time=1.1,
        reappear_time=2.4,
    ):
        self.start_x = float(x)
        self.start_y = float(y)
        self.x = float(x)
        self.y = float(y)
        self.w = float(w)
        self.h = float(h)
        self.vx = 0.0
        self.vy = 0.0
        self.kind = kind
        self.move_dx = float(move_dx)
        self.move_dy = float(move_dy)
        self.move_speed = float(move_speed)
        self.fall_delay = float(fall_delay)
        self.disappear_time = float(disappear_time)
        self.reappear_time = float(reappear_time)

        self.phase = 0.0
        self.triggered = False
        self.timer = 0.0
        self.active_solid = (kind != "fake")
        self.visible = True
        self.falling_now = False

    def reset(self):
        self.x = self.start_x
        self.y = self.start_y
        self.vx = 0.0
        self.vy = 0.0
        self.phase = 0.0
        self.triggered = False
        self.timer = 0.0
        self.active_solid = (self.kind != "fake")
        self.visible = True
        self.falling_now = False

    def on_player_stand(self):
        if self.kind in ("falling", "disappearing") and not self.triggered:
            self.triggered = True
            self.timer = 0.0

    def update(self, dt):
        prev_x, prev_y = self.x, self.y
        if self.kind == "moving":
            self.phase += dt * self.move_speed
            factor = 0.5 - 0.5 * math.cos(self.phase)
            self.x = self.start_x + self.move_dx * factor
            self.y = self.start_y + self.move_dy * factor
        elif self.kind == "falling":
            if self.triggered and not self.falling_now:
                self.timer += dt
                if self.timer >= self.fall_delay:
                    self.falling_now = True
                    self.vy = -130.0
            if self.falling_now:
                self.vy += PHYSICS_CONFIG["gravity"] * 0.7 * dt
                self.y += self.vy * dt
                if self.y < -320:
                    self.active_solid = False
                    self.visible = False
        elif self.kind == "disappearing":
            if self.triggered:
                self.timer += dt
                if self.visible and self.timer >= self.disappear_time:
                    self.visible = False
                    self.active_solid = False
                    self.timer = 0.0
                elif not self.visible and self.timer >= self.reappear_time:
                    self.visible = True
                    self.active_solid = True
                    self.triggered = False
                    self.timer = 0.0

        self.vx = (self.x - prev_x) / dt if dt > 0 else 0.0
        self.vy = (self.y - prev_y) / dt if dt > 0 else 0.0


class Checkpoint:
    def __init__(self, x, y, w=28, h=48):
        self.x = float(x)
        self.y = float(y)
        self.w = float(w)
        self.h = float(h)
        self.activated = False

    def reset(self):
        self.activated = False


class ExitDoor:
    """Archway exit door placed cleanly on open ground/platform."""

    def __init__(self, x, y, w=36, h=48, is_real=True):
        self.x = float(x)
        self.y = float(y)
        self.w = float(w)
        self.h = float(h)
        self.is_real = is_real
        self.pulse = 0.0

    def reset(self):
        self.pulse = 0.0

    def update(self, dt):
        self.pulse += dt * 4.5


class Camera:
    """Smooth side-view camera converting world coords to screen coords."""

    def __init__(self, view_w, view_h, world_w, world_h):
        self.view_w = float(view_w)
        self.view_h = float(view_h)
        self.world_w = float(world_w)
        self.world_h = float(world_h)
        self.x = 0.0
        self.y = 0.0
        self.shake_timer = 0.0
        self.shake_mag = 0.0

    def set_viewport(self, view_w, view_h):
        self.view_w = max(1.0, float(view_w))
        self.view_h = max(1.0, float(view_h))

    def add_shake(self, mag=8.0, duration=0.22):
        self.shake_mag = max(self.shake_mag, mag)
        self.shake_timer = max(self.shake_timer, duration)

    def snap_to(self, target_x, target_y=0.0):
        max_x = max(0.0, self.world_w - self.view_w)
        max_y = max(0.0, self.world_h - self.view_h)
        self.x = max(0.0, min(max_x, target_x - self.view_w * 0.35))
        self.y = max(0.0, min(max_y, target_y))

    def update(self, dt, player_x, player_y):
        max_x = max(0.0, self.world_w - self.view_w)
        max_y = max(0.0, self.world_h - self.view_h)
        desired_x = max(0.0, min(max_x, player_x - self.view_w * 0.35))
        desired_y = max(0.0, min(max_y, max(0.0, player_y - self.view_h * 0.35)))
        smooth = 1.0 - math.exp(-8.5 * dt)
        self.x += (desired_x - self.x) * smooth
        self.y += (desired_y - self.y) * smooth

        if self.shake_timer > 0:
            self.shake_timer = max(0.0, self.shake_timer - dt)
            if self.shake_timer == 0:
                self.shake_mag = 0.0

    def world_to_screen(self, wx, wy):
        ox = 0.0
        oy = 0.0
        if self.shake_timer > 0:
            ox = math.sin(self.shake_timer * 65.0) * self.shake_mag
            oy = math.cos(self.shake_timer * 53.0) * self.shake_mag
        return (wx - self.x + ox, wy - self.y + oy)
# ==============================================================================
# TRAP ENGINE (15 DISTINCT TRAP TYPES WITH EXPLICIT STATE & RESET)
# ==============================================================================


class Trap:
    """Base trap with activation condition, delay, visual state, collision state, and reset."""

    def __init__(
        self,
        x,
        y,
        w,
        h,
        condition="proximity",
        trigger_range=140.0,
        delay=0.0,
        lethal_when_active=True,
    ):
        self.start_x = float(x)
        self.start_y = float(y)
        self.x = float(x)
        self.y = float(y)
        self.w = float(w)
        self.h = float(h)
        self.condition = condition
        self.trigger_range = float(trigger_range)
        self.delay = float(delay)
        self.lethal_when_active = lethal_when_active

        self.state = "idle"
        self.timer = 0.0
        self.visible = True
        self.solid = False
        self.lethal = False

    def reset(self):
        self.x = self.start_x
        self.y = self.start_y
        self.state = "idle"
        self.timer = 0.0
        self.visible = True
        self.solid = False
        self.lethal = self.lethal_when_active

    def begin_trigger(self):
        if self.state == "idle":
            if self.delay <= 0.0:
                self._activate()
            else:
                self.state = "pending"
                self.timer = 0.0

    def _activate(self):
        self.state = "active"
        self.visible = True
        self.lethal = self.lethal_when_active

    def evaluate_condition(self, player, world_context):
        if self.state != "idle":
            return
        dx = abs((player.x + player.w * 0.5) - (self.x + self.w * 0.5))
        dy = abs((player.y + player.h * 0.5) - (self.y + self.h * 0.5))
        dist = math.hypot(dx, dy)

        if self.condition == "always":
            self.begin_trigger()
        elif self.condition == "proximity":
            if dist <= self.trigger_range:
                self.begin_trigger()
        elif self.condition == "player_jumped":
            if player.just_jumped and dist <= self.trigger_range * 1.4:
                self.begin_trigger()
        elif self.condition == "player_landed":
            if player.just_landed and dist <= self.trigger_range * 1.3:
                self.begin_trigger()
        elif self.condition == "player_returned":
            furthest_x = world_context.get("furthest_x", 0.0)
            if furthest_x > self.start_x + 110.0 and player.vx < -10.0 and dist <= self.trigger_range * 1.5:
                self.begin_trigger()
        elif self.condition == "floor_stepped":
            if (
                player.on_ground
                and (player.x + player.w) >= self.x - 10
                and player.x <= (self.x + self.w + 10)
                and abs(player.y - (self.y + self.h)) <= 24
            ):
                self.begin_trigger()

    def update(self, dt, player, world_context):
        self.evaluate_condition(player, world_context)
        if self.state == "pending":
            self.timer += dt
            if self.timer >= self.delay:
                self._activate()
        self._on_update(dt, player, world_context)

    def _on_update(self, dt, player, world_context):
        pass

    def get_hitbox(self):
        if not self.lethal:
            return None
        return (self.x + 4, self.y + 2, max(4.0, self.w - 8), max(4.0, self.h - 4))


class StaticSpikeTrap(Trap):
    def __init__(self, x, y, w=34, h=14):
        super().__init__(x, y, w, h, condition="always", delay=0.0, lethal_when_active=True)
        self.state = "active"
        self.lethal = True


class HiddenSpikeTrap(Trap):
    def __init__(self, x, y, w=34, h=16, condition="proximity", trigger_range=95.0):
        super().__init__(x, y, w, h, condition=condition, trigger_range=trigger_range, delay=0.0, lethal_when_active=True)
        self.visible = False
        self.lethal = False

    def reset(self):
        super().reset()
        self.visible = False
        self.lethal = False

    def _activate(self):
        super()._activate()
        self.visible = True
        self.lethal = True


class DelayedSpikeTrap(Trap):
    def __init__(self, x, y, w=34, h=16, trigger_range=150.0, delay=0.35):
        super().__init__(x, y, w, h, condition="proximity", trigger_range=trigger_range, delay=delay, lethal_when_active=True)
        self.visible = True
        self.lethal = False

    def reset(self):
        super().reset()
        self.visible = True
        self.lethal = False

    def _activate(self):
        super()._activate()
        self.lethal = True


class PopUpSpikeTrap(Trap):
    def __init__(self, x, y, w=34, h=18, condition="player_landed", trigger_range=145.0, delay=0.03):
        super().__init__(x, y, w, h, condition=condition, trigger_range=trigger_range, delay=delay, lethal_when_active=True)
        self.pop_offset = -self.h
        self.visible = False
        self.lethal = False

    def reset(self):
        super().reset()
        self.pop_offset = -self.h
        self.visible = False
        self.lethal = False

    def _activate(self):
        super()._activate()
        self.visible = True
        self.lethal = True

    def _on_update(self, dt, player, world_context):
        if self.state == "active" and self.pop_offset < 0.0:
            self.pop_offset = min(0.0, self.pop_offset + dt * 310.0)

    def get_hitbox(self):
        if not self.lethal:
            return None
        current_h = max(4.0, self.h + self.pop_offset)
        return (self.x + 4, self.y, max(4.0, self.w - 8), current_h)


class MovingHazardTrap(Trap):
    def __init__(self, x, y, w=24, h=24, move_dx=120.0, move_dy=0.0, speed=2.6, condition="always", trigger_range=180.0):
        super().__init__(x, y, w, h, condition=condition, trigger_range=trigger_range, delay=0.0, lethal_when_active=True)
        self.move_dx = float(move_dx)
        self.move_dy = float(move_dy)
        self.speed = float(speed)
        self.phase = 0.0
        self.state = "active"
        self.lethal = True

    def reset(self):
        super().reset()
        self.phase = 0.0
        self.state = "active"
        self.lethal = True

    def _on_update(self, dt, player, world_context):
        if self.condition == "always" or self.state == "active":
            self.phase += dt * self.speed
            f = 0.5 - 0.5 * math.cos(self.phase)
            self.x = self.start_x + self.move_dx * f
            self.y = self.start_y + self.move_dy * f


class FallingPlatformTrap(Trap):
    def __init__(self, x, y, w=90, h=22, fall_delay=0.18):
        super().__init__(x, y, w, h, condition="floor_stepped", trigger_range=40.0, delay=fall_delay, lethal_when_active=False)
        self.solid = True
        self.vy = 0.0
        self.dropped = False

    def reset(self):
        super().reset()
        self.solid = True
        self.vy = 0.0
        self.dropped = False

    def _activate(self):
        self.state = "active"
        self.dropped = True
        self.vy = -140.0

    def _on_update(self, dt, player, world_context):
        if self.dropped:
            self.vy += PHYSICS_CONFIG["gravity"] * 0.7 * dt
            self.y += self.vy * dt
            if self.y < self.start_y - 90:
                self.solid = False
            if self.y < -320:
                self.visible = False

    def get_hitbox(self):
        return None


class DisappearingPlatformTrap(Trap):
    def __init__(self, x, y, w=90, h=22, active_duration=0.75, hidden_duration=1.8, condition="proximity", trigger_range=110.0):
        super().__init__(x, y, w, h, condition=condition, trigger_range=trigger_range, delay=0.0, lethal_when_active=False)
        self.solid = True
        self.active_duration = float(active_duration)
        self.hidden_duration = float(hidden_duration)
        self.cycle_timer = 0.0

    def reset(self):
        super().reset()
        self.solid = True
        self.cycle_timer = 0.0

    def _on_update(self, dt, player, world_context):
        if self.state in ("active", "pending"):
            self.cycle_timer += dt
            if self.visible and self.cycle_timer >= self.active_duration:
                self.visible = False
                self.solid = False
                self.cycle_timer = 0.0
            elif not self.visible and self.cycle_timer >= self.hidden_duration:
                self.visible = True
                self.solid = True
                self.cycle_timer = 0.0

    def get_hitbox(self):
        return None


class FakePlatformTrap(Trap):
    def __init__(self, x, y, w=95, h=22):
        super().__init__(x, y, w, h, condition="always", delay=0.0, lethal_when_active=False)
        self.solid = False
        self.visible = True
        self.state = "active"

    def reset(self):
        super().reset()
        self.solid = False
        self.visible = True
        self.state = "active"

    def get_hitbox(self):
        return None


class FakeExitDoorTrap(Trap):
    def __init__(self, x, y, w=36, h=48, trigger_range=72.0):
        super().__init__(x, y, w, h, condition="proximity", trigger_range=trigger_range, delay=0.03, lethal_when_active=True)
        self.lethal = False

    def reset(self):
        super().reset()
        self.lethal = False

    def _activate(self):
        super()._activate()
        self.lethal = True


class MovingWallTrap(Trap):
    def __init__(self, x, y, w=30, h=100, move_dx=165.0, speed=180.0, condition="proximity", trigger_range=155.0):
        super().__init__(x, y, w, h, condition=condition, trigger_range=trigger_range, delay=0.03, lethal_when_active=True)
        self.move_dx = float(move_dx)
        self.speed = float(speed)
        self.solid = True
        self.lethal = False

    def reset(self):
        super().reset()
        self.solid = True
        self.lethal = False

    def _activate(self):
        super()._activate()
        self.lethal = True

    def _on_update(self, dt, player, world_context):
        if self.state == "active":
            target_x = self.start_x + self.move_dx
            if self.x < target_x:
                self.x = min(target_x, self.x + self.speed * dt)


class TriggeredFloorTrap(Trap):
    def __init__(self, x, y, w=48, h=16, delay=0.09):
        super().__init__(x, y, w, h, condition="floor_stepped", trigger_range=30.0, delay=delay, lethal_when_active=True)
        self.lethal = False

    def reset(self):
        super().reset()
        self.lethal = False

    def _activate(self):
        super()._activate()
        self.lethal = True


class ProximitySurpriseTrap(Trap):
    def __init__(self, x, y, w=24, h=24, trigger_range=180.0, vel_x=-350.0, vel_y=0.0):
        super().__init__(x, y, w, h, condition="proximity", trigger_range=trigger_range, delay=0.0, lethal_when_active=True)
        self.vel_x = float(vel_x)
        self.vel_y = float(vel_y)
        self.lethal = False

    def reset(self):
        super().reset()
        self.lethal = False

    def _activate(self):
        super()._activate()
        self.lethal = True

    def _on_update(self, dt, player, world_context):
        if self.state == "active":
            self.x += self.vel_x * dt
            self.y += self.vel_y * dt


class JumpTriggeredTrap(Trap):
    def __init__(self, x, y, w=34, h=18, trigger_range=185.0, delay=0.03):
        super().__init__(x, y, w, h, condition="player_jumped", trigger_range=trigger_range, delay=delay, lethal_when_active=True)
        self.visible = False
        self.lethal = False

    def reset(self):
        super().reset()
        self.visible = False
        self.lethal = False

    def _activate(self):
        super()._activate()
        self.visible = True
        self.lethal = True


class LandTriggeredTrap(Trap):
    def __init__(self, x, y, w=34, h=18, trigger_range=170.0, delay=0.04):
        super().__init__(x, y, w, h, condition="player_landed", trigger_range=trigger_range, delay=delay, lethal_when_active=True)
        self.visible = False
        self.lethal = False

    def reset(self):
        super().reset()
        self.visible = False
        self.lethal = False

    def _activate(self):
        super()._activate()
        self.visible = True
        self.lethal = True


class ReturnTriggeredTrap(Trap):
    def __init__(self, x, y, w=34, h=18, trigger_range=200.0, delay=0.03):
        super().__init__(x, y, w, h, condition="player_returned", trigger_range=trigger_range, delay=delay, lethal_when_active=True)
        self.visible = False
        self.lethal = False

    def reset(self):
        super().reset()
        self.visible = False
        self.lethal = False

    def _activate(self):
        super()._activate()
        self.visible = True
        self.lethal = True


# ==============================================================================
# PLAYER, PHYSICS ENGINE, COLLISION ENGINE & LEVEL MANAGER (1 EASY, 2-5 BRUTAL)
# ==============================================================================


class Player:
    """Slim dark silhouette 2D character inspired by Level Devil with responsive states."""

    def __init__(self, x, y, w=18, h=30):
        self.spawn_x = float(x)
        self.spawn_y = float(y)
        self.x = float(x)
        self.y = float(y)
        self.w = float(w)
        self.h = float(h)
        self.vx = 0.0
        self.vy = 0.0

        self.move_left = False
        self.move_right = False
        self.jump_requested = False

        self.on_ground = False
        self.facing = 1
        self.coyote_timer = 0.0
        self.jump_buffer_timer = 0.0
        self.just_jumped = False
        self.just_landed = False

        self.alive = True
        self.death_timer = 0.0
        self.death_duration = 0.55
        self.anim_time = 0.0
        self.anim_state = "idle"
        self.trail = []

    def respawn(self, x=None, y=None):
        if x is not None:
            self.spawn_x = float(x)
        if y is not None:
            self.spawn_y = float(y)
        self.x = self.spawn_x
        self.y = self.spawn_y
        self.vx = 0.0
        self.vy = 0.0
        self.on_ground = False
        self.coyote_timer = 0.0
        self.jump_buffer_timer = 0.0
        self.just_jumped = False
        self.just_landed = False
        self.alive = True
        self.death_timer = 0.0
        self.anim_state = "idle"
        self.trail.clear()

    def kill(self):
        if self.alive:
            self.alive = False
            self.death_timer = 0.0
            self.vx = 0.0
            self.vy = 0.0
            self.anim_state = "death"

    def queue_jump(self):
        self.jump_requested = True
        self.jump_buffer_timer = PHYSICS_CONFIG["jump_buffer"]

    def update_animation_state(self, dt):
        self.anim_time += dt
        if abs(self.vx) > 20.0 or abs(self.vy) > 120.0:
            self.trail.append((self.x + self.w * 0.5, self.y + self.h * 0.5, 0.16))
        updated_trail = []
        for tx, ty, tlife in self.trail:
            nlife = tlife - dt
            if nlife > 0:
                updated_trail.append((tx, ty, nlife))
        self.trail = updated_trail[-7:]

        if not self.alive:
            self.anim_state = "death"
            return
        if not self.on_ground:
            self.anim_state = "jump" if self.vy > 0 else "fall"
        elif abs(self.vx) > 15.0:
            self.anim_state = "run"
        else:
            self.anim_state = "idle"


class CollisionEngine:
    """Axis-aligned bounding box collision resolution separating X and Y axes."""

    @staticmethod
    def overlaps(a, b):
        ax, ay, aw, ah = a
        bx, by, bw, bh = b
        return (ax < bx + bw) and (ax + aw > bx) and (ay < by + bh) and (ay + ah > by)

    def get_solid_rects(self, platforms, traps):
        rects = []
        for p in platforms:
            if p.active_solid and p.visible:
                rects.append((p.x, p.y, p.w, p.h, p))
        for t in traps:
            if getattr(t, "solid", False) and t.visible:
                rects.append((t.x, t.y, t.w, t.h, t))
        return rects

    def resolve_x(self, player, platforms, traps):
        solids = self.get_solid_rects(platforms, traps)
        for rx, ry, rw, rh, obj in solids:
            p_box = (player.x, player.y + 2, player.w, player.h - 4)
            r_box = (rx, ry, rw, rh)
            if self.overlaps(p_box, r_box):
                if player.vx > 0:
                    player.x = rx - player.w
                    player.vx = 0.0
                elif player.vx < 0:
                    player.x = rx + rw
                    player.vx = 0.0

    def resolve_y(self, player, platforms, traps, sound_mgr):
        was_on_ground = player.on_ground
        player.on_ground = False
        solids = self.get_solid_rects(platforms, traps)

        for rx, ry, rw, rh, obj in solids:
            p_box = (player.x + 2, player.y, player.w - 4, player.h)
            r_box = (rx, ry, rw, rh)
            if self.overlaps(p_box, r_box):
                if player.vy <= 0:
                    player.y = ry + rh
                    if not was_on_ground and player.vy < -140.0:
                        player.just_landed = True
                        sound_mgr.play("land")
                    player.vy = 0.0
                    player.on_ground = True
                    if isinstance(obj, Platform):
                        obj.on_player_stand()
                    elif isinstance(obj, FallingPlatformTrap):
                        obj.begin_trigger()
                elif player.vy > 0:
                    player.y = ry - player.h
                    player.vy = 0.0


class PhysicsEngine:
    """Frame-rate-independent fixed-timestep physics updater."""

    def __init__(self, collision_engine, sound_mgr):
        self.collision = collision_engine
        self.sound = sound_mgr

    def step(self, dt, player, platforms, traps):
        player.just_jumped = False
        player.just_landed = False

        if not player.alive:
            player.death_timer += dt
            player.update_animation_state(dt)
            return

        dir_x = 0
        if player.move_left:
            dir_x -= 1
        if player.move_right:
            dir_x += 1

        if dir_x != 0:
            player.facing = dir_x
            player.vx = dir_x * PHYSICS_CONFIG["move_speed"]
        else:
            player.vx = 0.0

        if player.on_ground:
            player.coyote_timer = PHYSICS_CONFIG["coyote_time"]
        else:
            player.coyote_timer = max(0.0, player.coyote_timer - dt)

        if player.jump_buffer_timer > 0:
            player.jump_buffer_timer = max(0.0, player.jump_buffer_timer - dt)

        if player.jump_buffer_timer > 0 and player.coyote_timer > 0:
            player.vy = PHYSICS_CONFIG["jump_velocity"]
            player.on_ground = False
            player.coyote_timer = 0.0
            player.jump_buffer_timer = 0.0
            player.just_jumped = True
            self.sound.play("jump")

        player.vy += PHYSICS_CONFIG["gravity"] * dt
        player.vy = max(PHYSICS_CONFIG["max_fall_speed"], player.vy)

        player.x += player.vx * dt
        self.collision.resolve_x(player, platforms, traps)

        player.y += player.vy * dt
        self.collision.resolve_y(player, platforms, traps, self.sound)

        player.update_animation_state(dt)


class LevelManager:
    """Builds 5 distinct levels: Level 1 easy, Levels 2-5 very hard and trap-heavy."""

    def build_level(self, level_num):
        if level_num == 1:
            return self._level_1()
        elif level_num == 2:
            return self._level_2()
        elif level_num == 3:
            return self._level_3()
        elif level_num == 4:
               return self._level_4()
        else:
            return self._level_5()

    def _level_1(self):
        return {
            "number": 1,

            "title": "LEVEL 1: FIRST STEP",
            "hint": "Easy: smooth jumps & basic spikes.",
            "world_w": 1460,
            "world_h": 540,
            "spawn": (90, 120),
            "checkpoint": Checkpoint(710, 120),
            "exit": ExitDoor(1330, 120, is_real=True),
            "platforms": [
                Platform(0, 0, 520, 120, "solid"),
                Platform(615, 0, 460, 120, "solid"),
                Platform(1170, 0, 290, 120, "solid"),
            ],
            "traps": [
                StaticSpikeTrap(365, 120, 34, 14),
                StaticSpikeTrap(920, 120, 34, 14),
            ],
        }

    def _level_2(self):
        return {
            "number": 2,
            "title": "LEVEL 2: UNEXPECTED FLOOR",
            "hint": "Very Hard: tricky floor traps & timed jumps!",
            "world_w": 1680,
            "world_h": 580,
            "spawn": (80, 120),
            "checkpoint": Checkpoint(880, 120),
            "exit": ExitDoor(1520, 140, is_real=True),
            "platforms": [
                Platform(0, 0, 320, 120, "solid"),
                Platform(320, 120, 110, 22, "disappearing", disappear_time=0.72, reappear_time=1.8),
                Platform(520, 0, 480, 120, "solid"),
                Platform(1090, 130, 125, 22, "falling", fall_delay=0.18),
                Platform(1300, 0, 380, 140, "solid"),
            ],
            "traps": [
                TriggeredFloorTrap(640, 120, 52, 16, delay=0.08),
                HiddenSpikeTrap(770, 120, 36, 16, condition="proximity", trigger_range=110.0),
                PopUpSpikeTrap(1140, 152, 34, 16, condition="player_landed", trigger_range=125.0),
                DelayedSpikeTrap(1410, 140, 36, 16, trigger_range=150.0, delay=0.28),
            ],
        }

    def _level_3(self):
        return {
            "number": 3,
            "title": "LEVEL 3: DON'T TRUST THE WALL",
            "hint": "Very Hard: crushing walls, hidden spikes & hazards!",
            "world_w": 1880,
            "world_h": 620,
            "spawn": (80, 120),
            "checkpoint": Checkpoint(1150, 200),
            "exit": ExitDoor(1720, 200, is_real=True),
            "platforms": [
                Platform(0, 0, 780, 120, "solid"),
                Platform(400, 220, 150, 22, "solid"),
                Platform(640, 275, 145, 22, "moving", move_dx=170.0, move_dy=0.0, move_speed=2.1),
                Platform(880, 0, 220, 120, "solid"),
                Platform(1100, 0, 350, 200, "solid"),
                Platform(1540, 0, 340, 200, "solid"),
            ],
            "traps": [
                MovingWallTrap(290, 120, 32, 100, move_dx=195.0, speed=195.0, trigger_range=165.0),
                HiddenSpikeTrap(540, 120, 38, 16, condition="proximity", trigger_range=115.0),
                TriggeredFloorTrap(960, 120, 50, 16, delay=0.08),
                JumpTriggeredTrap(1290, 200, 38, 18, trigger_range=185.0),
                MovingHazardTrap(1585, 200, 24, 24, move_dx=95.0, move_dy=0.0, speed=3.1),
            ],
        }

    def _level_4(self):
        return {
            "number": 4,
            "title": "LEVEL 4: THE FALSE EXIT",
            "hint": "Very Hard: deadly fake door & upper aerial route!",
            "world_w": 1980,
            "world_h": 660,
            "spawn": (80, 120),
            "checkpoint": Checkpoint(1040, 120),
            "exit": ExitDoor(1810, 280, is_real=True),
            "platforms": [
                Platform(0, 0, 370, 120, "solid"),
                Platform(465, 135, 110, 22, "disappearing", disappear_time=0.68, reappear_time=1.9),
                Platform(670, 120, 530, 120, "solid"),
                Platform(1120, 230, 145, 22, "solid"),
                Platform(1360, 280, 145, 22, "moving", move_dx=0.0, move_dy=45.0, move_speed=2.2),
                Platform(1610, 0, 370, 280, "solid"),
            ],
            "traps": [
                FakeExitDoorTrap(860, 120, 36, 48, trigger_range=78.0),
                MovingHazardTrap(725, 120, 24, 24, move_dx=245.0, move_dy=0.0, speed=3.2),
                FallingPlatformTrap(1295, 210, 90, 22, fall_delay=0.15),
                DelayedSpikeTrap(1685, 280, 38, 16, trigger_range=155.0, delay=0.28),
                ProximitySurpriseTrap(1760, 305, 22, 22, trigger_range=165.0, vel_x=-290.0),
            ],
        }

    def _level_5(self):
        return {
            "number": 5,
            "title": "LEVEL 5: DEVIL'S NIGHTMARE",
            "hint": "BRUTAL: fake floors, jump/land/return traps & false exit!",
            "world_w": 2240,
            "world_h": 700,
            "spawn": (80, 120),
            "checkpoint": Checkpoint(1120, 180),
            "exit": ExitDoor(2070, 240, is_real=True),
            "platforms": [
                Platform(0, 0, 340, 120, "solid"),
                Platform(430, 140, 110, 22, "fake"),
                Platform(430, 50, 110, 22, "solid"),
                Platform(630, 140, 370, 120, "solid"),
                Platform(1060, 0, 260, 180, "solid"),
                Platform(1410, 180, 440, 120, "solid"),
                Platform(1930, 0, 310, 240, "solid"),
            ],
            "traps": [
                FakePlatformTrap(430, 140, 110, 22),
                JumpTriggeredTrap(745, 260, 36, 18, trigger_range=190.0),
                LandTriggeredTrap(880, 260, 38, 18, trigger_range=175.0),
                ReturnTriggeredTrap(1205, 180, 38, 18, trigger_range=205.0),
                ProximitySurpriseTrap(1775, 300, 24, 24, trigger_range=185.0, vel_x=-365.0, vel_y=0.0),
                FakeExitDoorTrap(1560, 300, 36, 48, trigger_range=78.0),
                PopUpSpikeTrap(1975, 240, 36, 18, condition="proximity", trigger_range=130.0),
                MovingHazardTrap(2000, 240, 24, 24, move_dx=42.0, move_dy=0.0, speed=3.6),
            ],
        }
# ==============================================================================
# GAME WORLD RENDERER WITH THEME COLORS & ANIMATIONS
# ==============================================================================


class GameWorld(FloatLayout):
    """Simulates and renders the active level, player, platforms, traps, particles, and camera."""

    def __init__(self, save_mgr, sound_mgr, on_level_complete, **kwargs):
        super().__init__(**kwargs)
        self.save_mgr = save_mgr
        self.sound_mgr = sound_mgr
        self.on_level_complete = on_level_complete

        self.collision = CollisionEngine()
        self.physics = PhysicsEngine(self.collision, self.sound_mgr)
        self.level_mgr = LevelManager()

        self.camera = Camera(1280, 720, 1600, 600)
        self.accumulator = 0.0
        self.furthest_x = 0.0
        self.active_checkpoint_pos = None
        self.level_completed = False
        self.completion_timer = 0.0
        self.current_level_num = 1
        self.theme = LEVEL_THEMES[1]
        self.particles = []
        self.anim_clock = 0.0

        self.platforms = []
        self.traps = []
        self.checkpoint = None
        self.exit_door = None
        self.player = Player(90, 120)

        self.bind(size=self._on_size)
        self.load_level(1)

    def _on_size(self, instance, value):
        self.camera.set_viewport(self.width, self.height)

    def _spawn_burst(self, wx, wy, count, color, speed=140.0):
        for i in range(count):
            ang = (2.0 * math.pi * i) / max(1, count)
            spd = speed * (0.5 + 0.5 * ((i % 3) / 2.0))
            self.particles.append(
                Particle(wx, wy, math.cos(ang) * spd, abs(math.sin(ang)) * spd + 50.0, 6.0, 0.35, color)
            )

    def load_level(self, level_num):
        self.current_level_num = level_num
        self.theme = LEVEL_THEMES.get(level_num, LEVEL_THEMES[1])
        data = self.level_mgr.build_level(level_num)

        self.camera = Camera(self.width or 1280, self.height or 720, data["world_w"], data["world_h"])
        sx, sy = data["spawn"]
        self.player = Player(sx, sy)
        self.active_checkpoint_pos = (sx, sy)
        self.furthest_x = sx
        self.level_completed = False
        self.completion_timer = 0.0
        self.accumulator = 0.0
        self.particles.clear()

        self.platforms = data["platforms"]
        self.traps = data["traps"]
        self.checkpoint = data["checkpoint"]
        self.exit_door = data["exit"]

        for p in self.platforms:
            p.reset()
        for t in self.traps:
            t.reset()
        if self.checkpoint:
            self.checkpoint.reset()
        if self.exit_door:
            self.exit_door.reset()

        self.camera.snap_to(self.player.x, self.player.y)
        self.render()
        return data["title"], data["hint"]

    def restart_from_beginning(self):
        return self.load_level(self.current_level_num)

    def _respawn_player(self):
        rx, ry = self.active_checkpoint_pos or (self.player.spawn_x, self.player.spawn_y)
        self.player.respawn(rx, ry)
        self._spawn_burst(rx + 9, ry + 15, 10, self.theme["accent"], 120.0)
        for p in self.platforms:
            if p.kind in ("falling", "disappearing"):
                p.reset()
        for t in self.traps:
            t.reset()
        self.camera.snap_to(self.player.x, self.player.y)
        self.sound_mgr.play("respawn")

    def _trigger_death(self):
        if self.player.alive and not self.level_completed:
            self.player.kill()
            self._spawn_burst(self.player.x + 9, self.player.y + 15, 16, (1.0, 0.22, 0.22, 1), 190.0)
            self.camera.add_shake(11.0, 0.26)
            self.sound_mgr.play("death")

    def update(self, dt):
        clamped_dt = min(dt, PHYSICS_CONFIG["max_frame_dt"])
        self.accumulator += clamped_dt
        fixed_dt = PHYSICS_CONFIG["fixed_dt"]

        while self.accumulator >= fixed_dt:
            self._fixed_update(fixed_dt)
            self.accumulator -= fixed_dt

        self.render()

    def _fixed_update(self, dt):
        self.anim_clock += dt

        alive_particles = []
        for pt in self.particles:
            pt.update(dt)
            if pt.alive:
                alive_particles.append(pt)
        self.particles = alive_particles

        if self.exit_door:
            self.exit_door.update(dt)

        if self.level_completed:
            self.completion_timer += dt
            if self.completion_timer >= 0.75:
                self.level_completed = False
                self.on_level_complete(self.current_level_num)
            return

        if not self.player.alive:
            self.physics.step(dt, self.player, self.platforms, self.traps)
            if self.player.death_timer >= self.player.death_duration:
                self._respawn_player()
            self.camera.update(dt, self.player.x, self.player.y)
            return

        for p in self.platforms:
            p.update(dt)

        world_ctx = {"furthest_x": self.furthest_x}
        for t in self.traps:
            prev_state = t.state
            t.update(dt, self.player, world_ctx)
            if prev_state != "active" and t.state == "active":
                self._spawn_burst(t.x + t.w * 0.5, t.y + t.h * 0.5, 7, self.theme["accent"], 110.0)
                self.sound_mgr.play("trap")

        self.physics.step(dt, self.player, self.platforms, self.traps)

        if self.player.just_jumped:
            self._spawn_burst(self.player.x + 9, self.player.y, 6, self.theme["accent"], 85.0)
        elif self.player.just_landed:
            self._spawn_burst(self.player.x + 9, self.player.y, 6, self.theme["accent"], 90.0)

        if self.player.x > self.furthest_x:
            self.furthest_x = self.player.x

        if self.player.y < -80:
            self._trigger_death()
            return

        if self.checkpoint and not self.checkpoint.activated:
            p_box = (self.player.x, self.player.y, self.player.w, self.player.h)
            c_box = (self.checkpoint.x, self.checkpoint.y, self.checkpoint.w, self.checkpoint.h)
            if self.collision.overlaps(p_box, c_box):
                self.checkpoint.activated = True
                self.active_checkpoint_pos = (self.checkpoint.x + 4, self.checkpoint.y + 4)
                self._spawn_burst(self.checkpoint.x + 14, self.checkpoint.y + 32, 10, (0.2, 0.75, 1.0, 1), 120.0)

        p_box = (self.player.x + 2, self.player.y + 2, self.player.w - 4, self.player.h - 4)
        for t in self.traps:
            hb = t.get_hitbox()
            if hb and self.collision.overlaps(p_box, hb):
                self._trigger_death()
                return

        if self.exit_door:
            d_box = (self.exit_door.x, self.exit_door.y, self.exit_door.w, self.exit_door.h)
            if self.collision.overlaps(p_box, d_box):
                if self.exit_door.is_real:
                    self.level_completed = True
                    self.completion_timer = 0.0
                    self.save_mgr.complete_level(self.current_level_num)
                    self._spawn_burst(self.exit_door.x + 18, self.exit_door.y + 24, 18, self.theme["accent"], 170.0)
                    self.sound_mgr.play("win")
                    return
                else:
                    self._trigger_death()
                    return

        self.camera.update(dt, self.player.x, self.player.y)

    def render(self):
        self.canvas.clear()
        bg_c = self.theme["bg"]
        wl_c = self.theme["wall"]
        pl_c = self.theme["plat"]
        bd_c = self.theme["border"]
        ac_c = self.theme["accent"]

        with self.canvas:
            Color(*bg_c)
            Rectangle(pos=(0, 0), size=(self.width, self.height))

            side_w = max(24.0, self.width * 0.06)
            Color(*wl_c)
            Rectangle(pos=(0, 0), size=(side_w, self.height))
            Rectangle(pos=(self.width - side_w, 0), size=(side_w, self.height))

            Color(wl_c[0], wl_c[1], wl_c[2], 0.45)
            bar_w = 96.0
            offset = -(self.camera.x * 0.2 + self.anim_clock * 10.0) % (bar_w * 2.4)
            x_cur = side_w + offset - bar_w * 2.4
            while x_cur < self.width - side_w:
                Rectangle(pos=(x_cur, 0), size=(bar_w, self.height))
                x_cur += bar_w * 2.4

            for p in self.platforms:
                if not p.visible:
                    continue
                sx, sy = self.camera.world_to_screen(p.x, p.y)
                if p.kind == "fake":
                    Color(pl_c[0], pl_c[1], pl_c[2], 0.72)
                elif p.kind == "falling":
                    Color(min(1.0, pl_c[0] + 0.08), min(1.0, pl_c[1] + 0.08), 0.25, 1)
                elif p.kind == "disappearing":
                    alpha = 0.55 + 0.45 * math.sin(self.anim_clock * 10.0)
                    Color(ac_c[0], ac_c[1], ac_c[2], alpha)
                elif p.kind == "moving":
                    Color(min(1.0, pl_c[0] + 0.05), min(1.0, pl_c[1] + 0.05), min(1.0, pl_c[2] + 0.08), 1)
                else:
                    Color(*pl_c)
                Rectangle(pos=(sx, sy), size=(p.w, p.h))

                Color(*bd_c)
                Line(rectangle=(sx, sy, p.w, p.h), width=2.0)

            if self.checkpoint:
                cx, cy = self.camera.world_to_screen(self.checkpoint.x, self.checkpoint.y)
                Color(0.12, 0.09, 0.07, 1)
                Rectangle(pos=(cx, cy), size=(5, self.checkpoint.h))
                flag_wave = math.sin(self.anim_clock * 8.0) * 2.5 if self.checkpoint.activated else 0.0
                Color(0.20, 0.75, 1.0, 1) if self.checkpoint.activated else Color(*ac_c)
                Rectangle(pos=(cx + 5, cy + self.checkpoint.h - 18 + flag_wave * 0.4), size=(20, 13))

            if self.exit_door:
                ex, ey = self.camera.world_to_screen(self.exit_door.x, self.exit_door.y)
                glow = 2.0 + 1.2 * math.sin(self.exit_door.pulse)
                Color(*ac_c)
                Line(rectangle=(ex - 2, ey - 2, self.exit_door.w + 4, self.exit_door.h + 4), width=glow)
                Color(*bd_c)
                Rectangle(pos=(ex, ey), size=(self.exit_door.w, self.exit_door.h))
                Color(0.72, 0.74, 0.78, 1)
                Rectangle(pos=(ex + 5, ey), size=(self.exit_door.w - 10, self.exit_door.h - 6))
                Ellipse(pos=(ex + 5, ey + self.exit_door.h - 14), size=(self.exit_door.w - 10, 14))

            for t in self.traps:
                if not t.visible:
                    continue
                tx, ty = self.camera.world_to_screen(t.x, t.y)
                if isinstance(t, FallingPlatformTrap):
                    Color(min(1.0, pl_c[0] + 0.06), min(1.0, pl_c[1] + 0.06), 0.24, 1)
                    Rectangle(pos=(tx, ty), size=(t.w, t.h))
                    Color(*bd_c)
                    Line(rectangle=(tx, ty, t.w, t.h), width=1.8)
                elif isinstance(t, DisappearingPlatformTrap):
                    Color(ac_c[0], ac_c[1], ac_c[2], 0.9)
                    Rectangle(pos=(tx, ty), size=(t.w, t.h))
                elif isinstance(t, FakePlatformTrap):
                    Color(pl_c[0], pl_c[1], pl_c[2], 0.72)
                    Rectangle(pos=(tx, ty), size=(t.w, t.h))
                elif isinstance(t, MovingWallTrap):
                    Color(*bd_c)
                    Rectangle(pos=(tx, ty), size=(t.w, t.h))
                    Color(0.95, 0.22, 0.22, 1)
                    Line(rectangle=(tx, ty, t.w, t.h), width=2.2)
                elif isinstance(t, FakeExitDoorTrap):
                    Color(*bd_c)
                    Rectangle(pos=(tx, ty), size=(t.w, t.h))
                    Color(0.62, 0.64, 0.68, 1)
                    Rectangle(pos=(tx + 5, ty), size=(t.w - 10, t.h - 6))
                    if t.lethal:
                        Color(0.95, 0.18, 0.20, 1)
                        Line(points=[tx + 5, ty + 5, tx + t.w - 5, ty + t.h - 5], width=2.5)
                        Line(points=[tx + t.w - 5, ty + 5, tx + 5, ty + t.h - 5], width=2.5)
                else:
                    Color(*bd_c)
                    if isinstance(
                        t,
                        (
                            StaticSpikeTrap,
                            HiddenSpikeTrap,
                            DelayedSpikeTrap,
                            PopUpSpikeTrap,
                            TriggeredFloorTrap,
                            JumpTriggeredTrap,
                            LandTriggeredTrap,
                            ReturnTriggeredTrap,
                        ),
                    ):
                        h_draw = max(6.0, t.h + getattr(t, "pop_offset", 0.0))
                        step = 12.0
                        x_s = tx
                        while x_s < tx + t.w - 2:
                            x_e = min(tx + t.w, x_s + step)
                            x_m = (x_s + x_e) * 0.5
                            Triangle(points=[x_s, ty, x_e, ty, x_m, ty + h_draw])
                            x_s += step
                    else:
                        Rectangle(pos=(tx, ty), size=(t.w, t.h))
                        Color(0.95, 0.22, 0.22, 1)
                        Ellipse(pos=(tx + 4, ty + 4), size=(max(6, t.w - 8), max(6, t.h - 8)))

            for idx_t, (trx, try_y, tlife) in enumerate(self.player.trail):
                tsx, tsy = self.camera.world_to_screen(trx, try_y)
                a = max(0.05, min(0.4, tlife * 2.0))
                Color(0.08, 0.08, 0.10, a)
                r = 4.0 + idx_t * 0.9
                Ellipse(pos=(tsx - r * 0.5, tsy - r * 0.5), size=(r, r))

            for pt in self.particles:
                psx, psy = self.camera.world_to_screen(pt.x, pt.y)
                Color(pt.color[0], pt.color[1], pt.color[2], pt.alpha)
                Rectangle(pos=(psx - pt.size * 0.5, psy - pt.size * 0.5), size=(pt.size, pt.size))

            px, py = self.camera.world_to_screen(self.player.x, self.player.y)
            cx = px + self.player.w * 0.5
            cy = py + self.player.h * 0.5

            PushMatrix()
            Translate(cx, cy)
            if not self.player.alive:
                angle = -min(90.0, self.player.death_timer * 180.0)
                Rotate(angle=angle)
            elif self.player.anim_state == "run":
                tilt = -6.0 * self.player.facing * math.sin(self.player.anim_time * 18.0)
                Rotate(angle=tilt)
            elif self.player.anim_state == "jump":
                Rotate(angle=5.0 * self.player.facing)
            elif self.player.anim_state == "fall":
                Rotate(angle=-5.0 * self.player.facing)

            char_col = (0.85, 0.15, 0.18, 1) if not self.player.alive else (0.06, 0.06, 0.08, 1)
            Color(*char_col)
            Rectangle(pos=(-5, self.player.h * 0.5 - 9), size=(10, 9))
            Rectangle(pos=(-6, -3), size=(12, 12))
            if self.player.anim_state == "run":
                swing = math.sin(self.player.anim_time * 18.0) * 5.5
                Rectangle(pos=(-5.5, -self.player.h * 0.5 + swing * 0.4), size=(4.5, 12))
                Rectangle(pos=(1.0, -self.player.h * 0.5 - swing * 0.4), size=(4.5, 12))
            elif self.player.anim_state in ("jump", "fall"):
                Rectangle(pos=(-5.5, -self.player.h * 0.5 + 2), size=(4.5, 10))
                Rectangle(pos=(1.0, -self.player.h * 0.5 + 1), size=(4.5, 10))
            else:
                Rectangle(pos=(-5.5, -self.player.h * 0.5), size=(4.5, 12))
                Rectangle(pos=(1.0, -self.player.h * 0.5), size=(4.5, 12))

            PopMatrix()
# ==============================================================================
# CARTOON ARCADE LOBBY, LEVEL SELECT, ABOUT US & GAMEPLAY SCREENS
# ==============================================================================


class CartoonButton(Button):
    """Playful cartoon game button with thick dark ink border and bright highlight."""

    def __init__(
        self,
        fill_color=(1.0, 0.78, 0.20, 1),
        border_color=(0.14, 0.10, 0.18, 1),
        text_color=(0.12, 0.09, 0.16, 1),
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.fill_color = fill_color
        self.border_color = border_color
        self.text_color = text_color
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.color = text_color
        self.bold = True

        with self.canvas.before:
            self._shd_c = Color(0.10, 0.08, 0.14, 0.95)
            self._shd_r = Rectangle(pos=(self.x, self.y - 4), size=(self.width, self.height))
            self._fill_c = Color(*fill_color)
            self._fill_r = Rectangle(pos=self.pos, size=self.size)
            self._bdr_c = Color(*border_color)
            self._bdr_l = Line(rectangle=(self.x, self.y, self.width, self.height), width=3.0)

        self.bind(pos=self._sync_gfx, size=self._sync_gfx, state=self._sync_state)

    def _sync_gfx(self, *args):
        self._shd_r.pos = (self.x + 2, self.y - 4)
        self._shd_r.size = (self.width, self.height)
        self._fill_r.pos = self.pos
        self._fill_r.size = self.size
        self._bdr_l.rectangle = (self.x + 1, self.y + 1, max(2, self.width - 2), max(2, self.height - 2))

    def _sync_state(self, *args):
        if self.state == "down":
            self._fill_r.pos = (self.x, self.y - 2)
            self._fill_c.rgba = (
                min(1.0, self.fill_color[0] * 0.9 + 0.05),
                min(1.0, self.fill_color[1] * 0.9 + 0.05),
                min(1.0, self.fill_color[2] * 0.9 + 0.05),
                self.fill_color[3],
            )
        else:
            self._fill_r.pos = self.pos
            self._fill_c.rgba = self.fill_color


class LobbyScreen(Screen):
    """Colorful cartoon game lobby with PLAY, LEVEL SELECT, ABOUT US & hasib.jpg."""

    def __init__(self, save_mgr, on_play, on_level_select, on_about_us, **kwargs):
        super().__init__(**kwargs)
        self.save_mgr = save_mgr
        self.on_play = on_play
        self.on_level_select = on_level_select
        self.on_about_us = on_about_us
        self.bg_phase = 0.0

        root = FloatLayout()
        with root.canvas.before:
            Color(0.24, 0.72, 0.96, 1)
            self.bg_rect = Rectangle(pos=root.pos, size=root.size)
            Color(0.32, 0.80, 0.36, 1)
            self.hill_l = Ellipse(pos=(-80, -140), size=(620, 260))
            self.hill_r = Ellipse(pos=(420, -160), size=(760, 290))
            Color(1.0, 1.0, 1.0, 0.92)
            self.cloud_1 = Ellipse(pos=(80, 320), size=(150, 56))
            self.cloud_2 = Ellipse(pos=(520, 360), size=(180, 62))
            Color(1.0, 0.86, 0.18, 1)
            self.star_orb = Ellipse(pos=(820, 300), size=(44, 44))

        root.bind(size=self._update_bg, pos=self._update_bg)

        layout = BoxLayout(
            orientation="vertical",
            padding=[18, 12, 18, 14],
            spacing=10,
            size_hint=(0.95, 0.95),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )

        top_box = BoxLayout(orientation="horizontal", spacing=12, size_hint_y=0.36)

        avatar_holder = FloatLayout(size_hint=(None, None), size=(84, 84), pos_hint={"center_y": 0.5})
        with avatar_holder.canvas.before:
            Color(1.0, 0.88, 0.25, 1)
            self._av_bg = Rectangle(pos=avatar_holder.pos, size=avatar_holder.size)
            Color(0.14, 0.10, 0.18, 1)
            self._av_bdr = Line(rectangle=(0, 0, 84, 84), width=3.0)
        avatar_holder.bind(pos=self._sync_av, size=self._sync_av)

        if os.path.exists(USER_IMAGE_FILE):
            avatar = Image(
                source=USER_IMAGE_FILE,
                allow_stretch=True,
                keep_ratio=True,
                size_hint=(0.88, 0.88),
                pos_hint={"center_x": 0.5, "center_y": 0.5},
            )
            avatar_holder.add_widget(avatar)
        else:
            avatar_holder.add_widget(Label(text="HB", bold=True, font_size="24sp", color=(0.14, 0.10, 0.18, 1)))

        title_box = BoxLayout(orientation="vertical", spacing=2)
        title_lbl = Label(
            text="HB THE DEVIL",
            font_size="30sp",
            bold=True,
            color=(1.0, 0.96, 0.30, 1),
            halign="left",
            valign="middle",
            size_hint_y=0.58,
        )
        title_lbl.bind(size=title_lbl.setter("text_size"))

        creator_lbl = Label(
            text="CREATED BY HASIB • CARTOON TRAP QUEST",
            font_size="13sp",
            bold=True,
            color=(0.12, 0.12, 0.22, 1),
            halign="left",
            valign="top",
            size_hint_y=0.42,
        )
        creator_lbl.bind(size=creator_lbl.setter("text_size"))

        title_box.add_widget(title_lbl)
        title_box.add_widget(creator_lbl)

        top_box.add_widget(avatar_holder)
        top_box.add_widget(title_box)

        self.btn_box = BoxLayout(orientation="horizontal", spacing=12, size_hint_y=0.46)

        self.play_btn = CartoonButton(
            text="PLAY",
            font_size="21sp",
            fill_color=(1.0, 0.34, 0.30, 1),
            border_color=(0.14, 0.10, 0.18, 1),
            text_color=(1, 1, 1, 1),
        )
        self.play_btn.bind(on_release=lambda *_: self.on_play(self.save_mgr.unlocked_level))

        self.lvl_btn = CartoonButton(
            text="LEVEL SELECT",
            font_size="18sp",
            fill_color=(1.0, 0.82, 0.22, 1),
            border_color=(0.14, 0.10, 0.18, 1),
            text_color=(0.14, 0.10, 0.18, 1),
        )
        self.lvl_btn.bind(on_release=lambda *_: self.on_level_select())

        self.about_btn = CartoonButton(
            text="ABOUT US",
            font_size="18sp",
            fill_color=(0.45, 0.90, 0.45, 1),
            border_color=(0.14, 0.10, 0.18, 1),
            text_color=(0.14, 0.10, 0.18, 1),
        )
        self.about_btn.bind(on_release=lambda *_: self.on_about_us())

        self.btn_box.add_widget(self.play_btn)
        self.btn_box.add_widget(self.lvl_btn)
        self.btn_box.add_widget(self.about_btn)

        footer_lbl = Label(
            text="LVL 1 EASY • LVL 2-5 BRUTAL TRAPS!",
            font_size="12sp",
            bold=True,
            color=(0.12, 0.14, 0.24, 1),
            size_hint_y=0.12,
        )

        layout.add_widget(top_box)
        layout.add_widget(self.btn_box)
        layout.add_widget(footer_lbl)
        root.add_widget(layout)
        self.add_widget(root)

    def _sync_av(self, instance, value):
        self._av_bg.pos = instance.pos
        self._av_bg.size = instance.size
        self._av_bdr.rectangle = (instance.x, instance.y, instance.width, instance.height)

    def _update_bg(self, *args):
        self.bg_rect.pos = self.pos
        self.bg_rect.size = self.size
        self.hill_l.pos = (-self.width * 0.08, -self.height * 0.35)
        self.hill_l.size = (self.width * 0.65, self.height * 0.62)
        self.hill_r.pos = (self.width * 0.38, -self.height * 0.40)
        self.hill_r.size = (self.width * 0.75, self.height * 0.68)
        self.cloud_1.size = (max(110.0, self.width * 0.16), max(42.0, self.height * 0.14))
        self.cloud_2.size = (max(130.0, self.width * 0.19), max(48.0, self.height * 0.16))
        self.star_orb.pos = (self.width * 0.82, self.height * 0.68)
        self.btn_box.orientation = "horizontal" if self.width > 580 else "vertical"

    def animate_bg(self, dt):
        self.bg_phase += dt * 28.0
        w = max(320.0, self.width)
        h = max(240.0, self.height)
        c1_x = ((self.bg_phase * 1.1) % (w + 180.0)) - 140.0
        c2_x = (((self.bg_phase * 0.8) + w * 0.5) % (w + 200.0)) - 160.0
        bob = math.sin(self.bg_phase * 0.14) * 5.0
        self.cloud_1.pos = (c1_x, h * 0.68 + bob)
        self.cloud_2.pos = (c2_x, h * 0.76 - bob)
        self.star_orb.pos = (w * 0.82, h * 0.68 + bob * 1.3)


class AboutUsScreen(Screen):
    """Displays Owner and Game Developer / Software Engineer credits."""

    def __init__(self, on_back, **kwargs):
        super().__init__(**kwargs)
        root = FloatLayout()
        with root.canvas.before:
            Color(0.24, 0.72, 0.96, 1)
            self.bg_rect = Rectangle(pos=root.pos, size=root.size)
            Color(1.0, 0.92, 0.52, 1)
            self.card_bg = Rectangle(pos=(60, 50), size=(600, 300))
            Color(0.14, 0.10, 0.18, 1)
            self.card_bdr = Line(rectangle=(60, 50, 600, 300), width=3.5)
        root.bind(size=self._upd_gfx, pos=self._upd_gfx)

        box = BoxLayout(
            orientation="vertical",
            padding=[24, 18, 24, 18],
            spacing=12,
            size_hint=(0.88, 0.86),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )

        header = Label(
            text="ABOUT US",
            font_size="28sp",
            bold=True,
            color=(1.0, 0.30, 0.26, 1),
            size_hint_y=0.24,
        )

        credits_lbl = Label(
            text="Owner: Tanvir Makhon\n\nGame developer and software engineer : MD Hasib (HB)",
            font_size="20sp",
            bold=True,
            halign="center",
            valign="middle",
            color=(0.12, 0.09, 0.16, 1),
            size_hint_y=0.52,
        )
        credits_lbl.bind(size=credits_lbl.setter("text_size"))

        back_btn = CartoonButton(
            text="< BACK TO LOBBY",
            font_size="18sp",
            size_hint_y=0.22,
            fill_color=(1.0, 0.82, 0.22, 1),
            border_color=(0.14, 0.10, 0.18, 1),
            text_color=(0.14, 0.10, 0.18, 1),
        )
        back_btn.bind(on_release=lambda *_: on_back())

        box.add_widget(header)
        box.add_widget(credits_lbl)
        box.add_widget(back_btn)
        root.add_widget(box)
        self.add_widget(root)

    def _upd_gfx(self, *args):
        self.bg_rect.pos = self.pos
        self.bg_rect.size = self.size
        cx = self.width * 0.06
        cy = self.height * 0.07
        cw = self.width * 0.88
        ch = self.height * 0.86
        self.card_bg.pos = (cx, cy)
        self.card_bg.size = (cw, ch)
        self.card_bdr.rectangle = (cx, cy, cw, ch)


class LevelSelectScreen(Screen):
    """Colorful cartoon stage map selection screen for levels 1 to 5."""

    def __init__(self, save_mgr, on_select_level, on_back, **kwargs):
        super().__init__(**kwargs)
        self.save_mgr = save_mgr
        self.on_select_level = on_select_level
        self.on_back = on_back

        root = BoxLayout(orientation="vertical", padding=14, spacing=10)
        with root.canvas.before:
            Color(0.22, 0.68, 0.94, 1)
            self.rect = Rectangle(pos=root.pos, size=root.size)
        root.bind(size=self._upd_rect, pos=self._upd_rect)

        header = Label(
            text="CHOOSE YOUR STAGE (1 - 5)",
            font_size="24sp",
            bold=True,
            size_hint_y=0.15,
            color=(1.0, 0.96, 0.30, 1),
        )
        self.grid = GridLayout(cols=5, spacing=10, size_hint_y=0.67)

        back_btn = CartoonButton(
            text="< BACK TO LOBBY",
            font_size="17sp",
            size_hint_y=0.16,
            fill_color=(1.0, 0.82, 0.22, 1),
            border_color=(0.14, 0.10, 0.18, 1),
            text_color=(0.14, 0.10, 0.18, 1),
        )
        back_btn.bind(on_release=lambda *_: self.on_back())

        root.add_widget(header)
        root.add_widget(self.grid)
        root.add_widget(back_btn)
        self.add_widget(root)

    def _upd_rect(self, *args):
        self.rect.pos = self.pos
        self.rect.size = self.size
        self.grid.cols = 5 if self.width > 640 else (3 if self.width > 420 else 2)

    def refresh_levels(self):
        self.grid.clear_widgets()
        self.grid.cols = 5 if self.width > 640 else (3 if self.width > 420 else 2)
        stage_meta = [
            ("1\nFIRST STEP", "EASY", (0.45, 0.90, 0.45, 1)),
            ("2\nUNEXPECTED", "BRUTAL", (1.0, 0.72, 0.24, 1)),
            ("3\nTRUST WALL", "BRUTAL", (1.0, 0.56, 0.58, 1)),
            ("4\nFALSE EXIT", "BRUTAL", (0.66, 0.84, 1.0, 1)),
            ("5\nDEVIL", "EXTREME", (1.0, 0.36, 0.32, 1)),
        ]
        for idx in range(1, 6):
            unlocked = self.save_mgr.is_unlocked(idx)
            done = idx in self.save_mgr.completed_levels
            label_name, diff_tag, cart_col = stage_meta[idx - 1]

            if not unlocked:
                status = "LOCKED"
                fill = (0.72, 0.76, 0.82, 0.9)
                tcol = (0.35, 0.38, 0.44, 1)
            else:
                status = "DONE" if done else diff_tag
                fill = cart_col
                tcol = (0.12, 0.09, 0.16, 1)

            btn = CartoonButton(
                text=f"{label_name}\n[{status}]",
                font_size="13sp",
                disabled=not unlocked,
                fill_color=fill,
                border_color=(0.14, 0.10, 0.18, 1),
                text_color=tcol,
            )
            if unlocked:
                btn.bind(on_release=lambda _, lvl=idx: self.on_select_level(lvl))
            self.grid.add_widget(btn)
class GameScreen(Screen):
    """Main gameplay screen with top-left controls, stage progress pips, and bottom touch controls."""

    def __init__(self, save_mgr, sound_mgr, on_exit_to_lobby, on_all_levels_done, **kwargs):
        super().__init__(**kwargs)
        self.save_mgr = save_mgr
        self.sound_mgr = sound_mgr
        self.on_exit_to_lobby = on_exit_to_lobby
        self.on_all_levels_done = on_all_levels_done

        root = FloatLayout()
        self.world = GameWorld(
            save_mgr=self.save_mgr,
            sound_mgr=self.sound_mgr,
            on_level_complete=self._handle_level_complete,
        )
        root.add_widget(self.world)

        top_hud = BoxLayout(
            orientation="horizontal",
            size_hint=(1, None),
            height=46,
            pos_hint={"top": 1},
            padding=[10, 6, 10, 4],
            spacing=8,
        )

        restart_btn = CartoonButton(
            text="RETRY",
            size_hint_x=None,
            width=74,
            font_size="12sp",
            fill_color=(1.0, 0.82, 0.22, 1),
            border_color=(0.14, 0.10, 0.18, 1),
            text_color=(0.14, 0.10, 0.18, 1),
        )
        restart_btn.bind(on_release=lambda *_: self._restart_level())

        lobby_btn = CartoonButton(
            text="LOBBY",
            size_hint_x=None,
            width=74,
            font_size="12sp",
            fill_color=(1.0, 0.42, 0.36, 1),
            border_color=(0.14, 0.10, 0.18, 1),
            text_color=(1, 1, 1, 1),
        )
        lobby_btn.bind(on_release=lambda *_: self.on_exit_to_lobby())

        self.lvl_label = Label(
            text="LVL 1",
            font_size="13sp",
            bold=True,
            color=(1, 1, 1, 1),
            halign="right",
            valign="middle",
            shorten=True,
            shorten_from="left",
        )
        self.lvl_label.bind(size=self.lvl_label.setter("text_size"))

        top_hud.add_widget(restart_btn)
        top_hud.add_widget(lobby_btn)
        top_hud.add_widget(self.lvl_label)
        root.add_widget(top_hud)

        ctrl_bar = BoxLayout(
            orientation="horizontal",
            size_hint=(1, None),
            height=86,
            pos_hint={"x": 0, "y": 0},
            padding=[14, 8, 14, 10],
            spacing=12,
        )

        left_btn = CartoonButton(
            text="<",
            font_size="24sp",
            size_hint_x=0.22,
            fill_color=(1.0, 0.86, 0.32, 0.88),
            border_color=(0.14, 0.10, 0.18, 1),
            text_color=(0.14, 0.10, 0.18, 1),
        )
        right_btn = CartoonButton(
            text=">",
            font_size="24sp",
            size_hint_x=0.22,
            fill_color=(1.0, 0.86, 0.32, 0.88),
            border_color=(0.14, 0.10, 0.18, 1),
            text_color=(0.14, 0.10, 0.18, 1),
        )
        spacer = Label(text="", size_hint_x=0.28)
        jump_btn = CartoonButton(
            text="^ JUMP",
            font_size="18sp",
            size_hint_x=0.28,
            fill_color=(1.0, 0.36, 0.32, 0.94),
            border_color=(0.14, 0.10, 0.18, 1),
            text_color=(1, 1, 1, 1),
        )

        left_btn.bind(on_press=lambda *_: self._set_move("left", True))
        left_btn.bind(on_release=lambda *_: self._set_move("left", False))

        right_btn.bind(on_press=lambda *_: self._set_move("right", True))
        right_btn.bind(on_release=lambda *_: self._set_move("right", False))

        jump_btn.bind(on_press=lambda *_: self._press_jump())

        ctrl_bar.add_widget(left_btn)
        ctrl_bar.add_widget(right_btn)
        ctrl_bar.add_widget(spacer)
        ctrl_bar.add_widget(jump_btn)
        root.add_widget(ctrl_bar)

        self.add_widget(root)
        self._tick_ev = None

    def start_level(self, level_num):
        self._clear_inputs()
        title, hint = self.world.load_level(level_num)
        pips = "".join(["■" if i <= level_num else "□" for i in range(1, 6)])
        self.lvl_label.text = f"{pips}  {title} | {hint}"
        if not self._tick_ev:
            self._tick_ev = Clock.schedule_interval(self.world.update, 1.0 / 60.0)

    def stop_loop(self):
        self._clear_inputs()
        if self._tick_ev:
            self._tick_ev.cancel()
            self._tick_ev = None

    def _clear_inputs(self):
        self.world.player.move_left = False
        self.world.player.move_right = False
        self.world.player.jump_requested = False

    def _restart_level(self):
        self._clear_inputs()
        title, hint = self.world.restart_from_beginning()
        pips = "".join(["■" if i <= self.world.current_level_num else "□" for i in range(1, 6)])
        self.lvl_label.text = f"{pips}  {title} | {hint}"

    def _set_move(self, direction, pressed):
        if direction == "left":
            self.world.player.move_left = pressed
        elif direction == "right":
            self.world.player.move_right = pressed

    def _press_jump(self):
        if self.world.player.alive:
            self.world.player.queue_jump()

    def _handle_level_complete(self, completed_num):
        self._clear_inputs()
        if completed_num < 5:
            self.start_level(completed_num + 1)
        else:
            self.stop_loop()
            self.on_all_levels_done()


class CompletionScreen(Screen):
    """Clear completion screen when all 5 levels are cleared."""

    def __init__(self, on_lobby, on_level_select, **kwargs):
        super().__init__(**kwargs)
        box = BoxLayout(orientation="vertical", padding=24, spacing=16)
        with box.canvas.before:
            Color(0.24, 0.72, 0.96, 1)
            self.rect = Rectangle(pos=box.pos, size=box.size)
        box.bind(size=self._upd, pos=self._upd)

        msg = Label(
            text="VICTORY! ALL 5 STAGES CLEARED!\nHB THE DEVIL — CREATED BY HASIB",
            font_size="22sp",
            bold=True,
            halign="center",
            color=(1.0, 0.96, 0.30, 1),
        )
        btns = BoxLayout(orientation="horizontal", spacing=14, size_hint_y=0.36)
        b1 = CartoonButton(text="LEVEL SELECT", font_size="18sp", fill_color=(1.0, 0.82, 0.22, 1))
        b2 = CartoonButton(text="LOBBY", font_size="18sp", fill_color=(0.45, 0.90, 0.45, 1))
        b1.bind(on_release=lambda *_: on_level_select())
        b2.bind(on_release=lambda *_: on_lobby())
        btns.add_widget(b1)
        btns.add_widget(b2)

        box.add_widget(msg)
        box.add_widget(btns)
        self.add_widget(box)

    def _upd(self, *args):
        self.rect.pos = self.pos
        self.rect.size = self.size


class HBTheDevilApp(App):
    """Main Kivy application for HB THE DEVIL."""

    def build(self):
        self.title = "HB THE DEVIL"
        self.save_mgr = SaveManager()
        self.sound_mgr = SoundManager()

        self.sm = ScreenManager(transition=FadeTransition(duration=0.15))
        self.lobby_screen = LobbyScreen(
            name="lobby",
            save_mgr=self.save_mgr,
            on_play=self.open_game,
            on_level_select=self.open_level_select,
            on_about_us=self.open_about_us,
        )
        self.level_select_screen = LevelSelectScreen(
            name="levels",
            save_mgr=self.save_mgr,
            on_select_level=self.open_game,
            on_back=self.open_lobby,
        )
        self.about_us_screen = AboutUsScreen(
            name="about",
            on_back=self.open_lobby,
        )
        self.game_screen = GameScreen(
            name="game",
            save_mgr=self.save_mgr,
            sound_mgr=self.sound_mgr,
            on_exit_to_lobby=self.open_lobby,
            on_all_levels_done=self.open_completion,
        )
        self.completion_screen = CompletionScreen(
            name="complete",
            on_lobby=self.open_lobby,
            on_level_select=self.open_level_select,
        )

        self.sm.add_widget(self.lobby_screen)
        self.sm.add_widget(self.level_select_screen)
        self.sm.add_widget(self.about_us_screen)
        self.sm.add_widget(self.game_screen)
        self.sm.add_widget(self.completion_screen)

        Clock.schedule_interval(self.lobby_screen.animate_bg, 1.0 / 30.0)
        return self.sm

    def open_lobby(self):
        self.game_screen.stop_loop()
        self.sm.current = "lobby"

    def open_level_select(self):
        self.game_screen.stop_loop()
        self.level_select_screen.refresh_levels()
        self.sm.current = "levels"

    def open_about_us(self):
        self.game_screen.stop_loop()
        self.sm.current = "about"

    def open_game(self, level_num):
        self.sm.current = "game"
        self.game_screen.start_level(level_num)

    def open_completion(self):
        self.sm.current = "complete"

    def on_stop(self):
        self.game_screen.stop_loop()
        self.save_mgr.save()


if __name__ == "__main__":
    HBTheDevilApp().run()


    
       