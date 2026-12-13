"""ShopNPCEntity: Entitas NPC Kandidat, Kasir, Tukang Stok, dan Pelanggan Warung.

Dipisahkan dari NPC patroli (Oyen/Kuro/Shiro) agar tidak memicu PRE_BATTLE.
Mendukung sprite sheet 20-frame (_01.._20.png) dan pergerakan A* di grid map toko.
"""

import os
from typing import Any, Dict, List, Optional, Tuple
import pygame

from ..core import config
from ..ai.search import GridManager, AStarAlgorithm, manhattan_distance


class SheetSprite:
    """Animasi sprite sheet berurutan (_01.._20.png) dengan preservasi resolusi HD."""

    def __init__(self, directory: str, target_height: int = config.CHARACTER_HEIGHT):
        self.display_height = int(target_height)
        self.frames: Dict[str, List[pygame.Surface]] = {
            "down": [],
            "left": [],
            "right": [],
            "up": [],
            "idle": [],
        }
        self.idle_frames: Dict[str, pygame.Surface] = {}
        self.dir = "down"
        self.walk_index = 0
        self.timer = 0.0
        self._load_directory(directory)
        self.current_image = self._get_idle_frame()

    @staticmethod
    def _crop_tight(img: pygame.Surface) -> pygame.Surface:
        bbox = img.get_bounding_rect()
        if bbox.width > 0 and bbox.height > 0:
            return img.subsurface(bbox).copy()
        return img

    def _load_directory(self, directory: str) -> None:
        if not directory or not os.path.isdir(directory):
            return
        has_display = pygame.display.get_surface() is not None

        # Dukungan format ekspor PixelLab: Idle/animations/Walking/{south,east,west,north} + Idle/rotations/*.png
        pix_root = os.path.join(directory, "Idle") if os.path.isdir(os.path.join(directory, "Idle")) else directory
        walk_root = os.path.join(pix_root, "animations", "Walking")
        rot_root = os.path.join(pix_root, "rotations")
        if os.path.isdir(walk_root) or os.path.isdir(rot_root):
            dir_map = {"down": "south", "right": "east", "left": "west", "up": "north"}
            any_loaded = False
            for game_dir, pix_dir in dir_map.items():
                idle_img: Optional[pygame.Surface] = None
                rot_p = os.path.join(rot_root, f"{pix_dir}.png")
                if os.path.exists(rot_p):
                    try:
                        raw = pygame.image.load(rot_p)
                        idle_img = self._crop_tight(raw.convert_alpha() if has_display else raw)
                    except Exception:
                        pass

                walk_seq: List[pygame.Surface] = []
                wdir = os.path.join(walk_root, pix_dir)
                if os.path.isdir(wdir):
                    for fn in sorted(f for f in os.listdir(wdir) if f.lower().endswith(".png")):
                        try:
                            raw = pygame.image.load(os.path.join(wdir, fn))
                            cropped = self._crop_tight(raw.convert_alpha() if has_display else raw)
                            walk_seq.append(cropped)
                        except Exception:
                            pass

                if idle_img is not None:
                    self.idle_frames[game_dir] = idle_img
                    any_loaded = True
                if walk_seq:
                    self.frames[game_dir] = walk_seq
                    any_loaded = True
                elif idle_img is not None:
                    self.frames[game_dir] = [idle_img]

            if any_loaded:
                if "down" in self.idle_frames:
                    self.frames["idle"] = [self.idle_frames["down"]]
                else:
                    self.frames["idle"] = list(self.frames["down"])
                return

        files = sorted(f for f in os.listdir(directory) if f.lower().endswith(".png"))
        loaded: List[pygame.Surface] = []
        for fn in files[:20]:
            p = os.path.join(directory, fn)
            try:
                raw = pygame.image.load(p)
                img = raw.convert_alpha() if has_display else raw
                loaded.append(img)
            except Exception:
                pass

        if len(loaded) >= 20:
            self.frames["down"] = loaded[0:4]
            self.frames["right"] = loaded[4:8]
            self.frames["left"] = loaded[8:12]
            self.frames["up"] = loaded[12:16]
            self.frames["idle"] = loaded[16:20]
        elif len(loaded) >= 16:
            self.frames["down"] = loaded[0:4]
            self.frames["right"] = loaded[4:8]
            self.frames["left"] = loaded[8:12]
            self.frames["up"] = loaded[12:16]
            self.frames["idle"] = loaded[0:4]
        elif loaded:
            self.frames["down"] = loaded
            self.frames["right"] = loaded
            self.frames["left"] = loaded
            self.frames["up"] = loaded
            self.frames["idle"] = loaded

        # Perbaiki arah hadap sprite sheet Wizard, Cleric, dan Orc yang baris 'right'-nya menghadap kiri
        dir_low = directory.lower()
        if any(k in dir_low for k in ("wizard", "cleric", "orc")) and self.frames["right"]:
            self.frames["right"] = [pygame.transform.flip(img, True, False) for img in self.frames["right"]]

    def _get_idle_frame(self) -> pygame.Surface:
        if self.dir in self.idle_frames:
            return self.idle_frames[self.dir]
        if "down" in self.idle_frames:
            return self.idle_frames["down"]
        seq = self.frames.get(self.dir) or self.frames.get("down")
        if seq:
            return seq[0]
        surf = pygame.Surface((16, 32), pygame.SRCALPHA)
        pygame.draw.rect(surf, (185, 145, 95), (2, 4, 12, 26), border_radius=4)
        return surf

    def update_direction(self, dx: int, dy: int) -> None:
        if abs(dx) >= abs(dy) and dx != 0:
            self.dir = "right" if dx > 0 else "left"
        elif dy != 0:
            self.dir = "down" if dy > 0 else "up"

    def update(self, dt: float, is_moving: bool) -> None:
        seq = self.frames.get(self.dir) or self.frames.get("down")
        if not seq:
            return
        if is_moving:
            self.timer += dt
            if self.timer >= 0.10:
                self.timer = 0.0
                self.walk_index = (self.walk_index + 1) % len(seq)
            self.current_image = seq[self.walk_index % len(seq)]
        else:
            # Berdiri diam di pose idle (tidak beranimasi jalan di tempat)
            self.walk_index = 0
            self.timer = 0.0
            self.current_image = self._get_idle_frame()


class ShopNPCEntity:
    """NPC non-hostile untuk interaksi LLM (world) dan Multi-Agent Warung (shop)."""

    def __init__(
        self,
        npc_id: str,
        name: str,
        role_label: str,
        map_data: Any,
        spawn_grid: Tuple[int, int],
        sprite_rel_dir: str,
        kind: str = "CANDIDATE",
        wander_enabled: bool = False,
        wander_radius: int = 2,
        roam_anywhere: bool = False,
        shop_door_target: Optional[Tuple[int, int]] = None,
        visit_shop_chance: float = 0.0,
    ):
        import random

        self.npc_id = npc_id
        self.name = name
        self.role_label = role_label
        self.kind = kind  # "CANDIDATE", "CASHIER", "STOCKER", "CUSTOMER"
        self.map = map_data

        full_dir = os.path.join(config.ASSET_DIR, sprite_rel_dir.replace("/", os.sep))
        self.sprite = SheetSprite(full_dir, config.CHARACTER_HEIGHT)

        valid_spawn = map_data.get_valid_spawn_point(tuple(spawn_grid)) if map_data else tuple(spawn_grid)
        self.home_grid: Tuple[int, int] = valid_spawn
        self.grid: Tuple[int, int] = valid_spawn
        self.px, self.py = self.map.world_to_px(self.grid) if self.map else (0.0, 0.0)
        self.moving = False
        self.move_t = 0.0
        self.step_duration = 0.28 if wander_enabled else 0.24
        self.frame_from = (self.px, self.py)
        self.frame_to = (self.px, self.py)

        self.path: List[Tuple[int, int]] = []
        self.last_astar_len: int = 0
        self.speech_bubble: str = ""
        self.speech_timer: float = 0.0
        self.status_badge: str = ""
        self.visible: bool = True

        self.wander_enabled = wander_enabled
        self.wander_radius = max(1, int(wander_radius))
        self.roam_anywhere = roam_anywhere
        self.shop_door_target = tuple(shop_door_target) if shop_door_target else None
        self.visit_shop_chance = float(visit_shop_chance)
        self.heading_to_shop = False
        self.in_shop = False
        self.shop_reentry_cooldown = 0.0
        self.wander_timer = random.uniform(0.6, 3.2)
        self.paused_for_chat = False

    def set_speech(self, text: str, duration: float = 6.5) -> None:
        self.speech_bubble = text
        self.speech_timer = duration

    def set_target_grid(self, target: Tuple[int, int]) -> List[Tuple[int, int]]:
        """Menghitung rute A* (Materi 03) di atas grid peta aktif menuju target."""
        if not self.map:
            return []
        goal = self.map.get_valid_spawn_point(tuple(target))
        if goal == tuple(self.grid):
            self.path = []
            return []
        gm = GridManager(self.map)
        res = AStarAlgorithm.search(tuple(self.grid), goal, gm, manhattan_distance)
        path = res.get("path", [])
        if path and path[0] == tuple(self.grid):
            path = path[1:]
        self.path = path
        self.last_astar_len = len(path)
        return path

    def teleport(self, grid_pos: Tuple[int, int]) -> None:
        pos = self.map.get_valid_spawn_point(tuple(grid_pos)) if self.map else tuple(grid_pos)
        self.grid = pos
        self.px, self.py = self.map.world_to_px(self.grid) if self.map else (0.0, 0.0)
        self.frame_from = (self.px, self.py)
        self.frame_to = (self.px, self.py)
        self.moving = False
        self.path = []

    def _begin_next_step(self) -> bool:
        if not self.path or self.paused_for_chat or not self.map:
            return False
        nxt = self.path.pop(0)
        dx = nxt[0] - self.grid[0]
        dy = nxt[1] - self.grid[1]
        self.sprite.update_direction(dx, dy)
        self.grid = tuple(nxt)
        self.frame_from = (self.px, self.py)
        self.frame_to = self.map.world_to_px(self.grid)
        self.move_t = 0.0
        self.moving = True
        return True

    def update(self, dt: float, shop_is_open: bool = True) -> None:
        if self.shop_reentry_cooldown > 0.0:
            self.shop_reentry_cooldown = max(0.0, self.shop_reentry_cooldown - dt)
        if self.speech_timer > 0.0:
            self.speech_timer = max(0.0, self.speech_timer - dt)
            if self.speech_timer <= 0.0 and self.kind != "CANDIDATE":
                self.speech_bubble = ""

        # Jika toko ditutup saat pelanggan sedang menuju pintu, batalkan agar tidak menumpuk di pintu
        if self.kind == "CUSTOMER" and self.heading_to_shop and not shop_is_open:
            self.heading_to_shop = False
            self.path = []
            self.speech_bubble = ""
            self.shop_reentry_cooldown = 8.0

        # Jika sedang diam dan siap mulai melangkah
        if not self.moving and self.path and not self.paused_for_chat:
            self._begin_next_step()

        if self.moving:
            rem_dt = dt
            while self.moving and rem_dt > 0.0:
                self.move_t += rem_dt / self.step_duration
                if self.move_t >= 1.0:
                    excess_dt = (self.move_t - 1.0) * self.step_duration
                    self.px, self.py = self.frame_to
                    self.moving = False
                    if self.path and not self.paused_for_chat and self._begin_next_step():
                        rem_dt = excess_dt
                        continue
                    rem_dt = 0.0
                else:
                    # Gerak linear mulus antarubin sepanjang jalur A*; smoothstep hanya di langkah terakhir
                    t = self.move_t
                    if not self.path or self.paused_for_chat:
                        t = t * t * (3.0 - 2.0 * t)
                    self.px = self.frame_from[0] + (self.frame_to[0] - self.frame_from[0]) * t
                    self.py = self.frame_from[1] + (self.frame_to[1] - self.frame_from[1]) * t
                    rem_dt = 0.0
        elif self.wander_enabled and not self.paused_for_chat and self.map:
            import random

            self.wander_timer -= dt
            if self.wander_timer <= 0.0:
                self.wander_timer = random.uniform(1.6, 3.8)
                self.heading_to_shop = False

                # Potensi pelanggan berjalan menuju pintu toko hanya saat toko sedang BUKA
                if (
                    shop_is_open
                    and self.kind == "CUSTOMER"
                    and self.shop_reentry_cooldown <= 0.0
                    and self.shop_door_target is not None
                    and self.grid != self.shop_door_target
                    and self.map.is_walkable(self.shop_door_target)
                    and random.random() < self.visit_shop_chance
                ):
                    p = self.set_target_grid(self.shop_door_target)
                    if p:
                        self.heading_to_shop = True
                        self.set_speech("Mampir ke Warung Bolu ah!", 6.0)

                if not self.path:
                    walkable_pool = list(getattr(self.map, "walkable_set", ()))
                    if self.roam_anywhere and walkable_pool:
                        for _ in range(5):
                            target = random.choice(walkable_pool)
                            if target != self.grid:
                                p = self.set_target_grid(target)
                                if p:
                                    break
                    else:
                        hx, hy = self.home_grid
                        cands = [
                            (hx + dx, hy + dy)
                            for dy in range(-self.wander_radius, self.wander_radius + 1)
                            for dx in range(-self.wander_radius, self.wander_radius + 1)
                            if (hx + dx, hy + dy) != self.grid and self.map.is_walkable((hx + dx, hy + dy))
                        ]
                        if cands:
                            self.set_target_grid(random.choice(cands))
            if not self.path and not self.moving:
                self.sprite.dir = "down"

        if not self.moving and (not self.path or self.paused_for_chat):
            self.sprite.dir = "down"

        is_walking = self.moving
        self.sprite.update(dt, is_walking)
