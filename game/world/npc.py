"""NPC (kucing pengejar): port dari Scripts/npc/npc.gd.

Menghitung ulang rute setiap kali player berpindah ubin atau algoritma
diganti, lalu mengejar player selangkah demi selangkah selama mode chase.
"""

import os
from ..core import config
from ..core.animation import AnimatedSprite
from ..ai.search import AStarAlgorithm, UCS, GridManager, HEURISTICS

ALGO_TO_SEARCH = None


def _build_dispatch():
    def ucs(start, target, gm, _h):
        return UCS.search(start, target, gm)

    def astar(hname):
        h = HEURISTICS[hname]

        def run(start, target, gm, _h):
            return AStarAlgorithm.search(start, target, gm, h)

        return run

    return {
        "UCS": ucs,
        "A_STAR_MANHATTAN": astar("MANHATTAN"),
        "A_STAR_EUCLIDEAN": astar("EUCLIDEAN"),
        "A_STAR_CHEBYSHEV": astar("CHEBYSHEV"),
    }


class NPC:
    def __init__(
        self,
        map_data,
        events,
        player,
        name="Oyen",
        tint_color=None,
        is_patrol=False,
        waypoints=None,
        sprite_dir=None,
    ):
        self.map = map_data
        self.events = events
        self.player = player
        self.name = name
        self.tint_color = tint_color
        self.is_patrol = is_patrol
        self.waypoints = waypoints or []
        self.current_waypoint_idx = 0
        self.patrol_timer = 0.0

        self.algorithm = "A_STAR_MANHATTAN"
        self.dispatch = _build_dispatch()
        self.grid_manager = GridManager(map_data)

        self.chasing = False
        self.forced_chase_timer = 0.0
        self.is_returning_to_patrol = False
        self.grid = (0, 0)
        self.px = 0.0
        self.py = 0.0
        self.moving = False
        self.move_t = 0.0
        self.frame_from = (0.0, 0.0)
        self.frame_to = (0.0, 0.0)

        self.chase_timer = 0.0
        self.current_path = []

        # Fitur Investigasi Suara Siulan & Balon Dialog (plan_dev.md)
        self.speech_bubble = None
        self.speech_timer = 0.0
        self.investigating = False
        self.investigate_timer = 0.0
        self.investigate_target = None

        # Deteksi otomatis aset sprite kustom terdedikasi
        effective_dir = config.OYEN_DIR
        effective_tint = self.tint_color
        if sprite_dir and os.path.isdir(sprite_dir):
            png_files = [f for f in os.listdir(sprite_dir) if f.lower().endswith(".png")]
            if png_files:
                effective_dir = sprite_dir
                # Ketika aset asli kustom sudah tersedia, nonaktifkan tint warna agar visual asli keluar
                effective_tint = None

        # 1 siklus walk (4 frame) pas 1 langkah ubin NPC
        self.sprite = AnimatedSprite(
            effective_dir,
            target_height=config.CHARACTER_HEIGHT,
            frame_duration=config.NPC_WALK_FRAME_DURATION,
            tint_color=effective_tint,
        )

        self._spawn()
        if not self.is_patrol:
            self.find_path(self.player.grid)

    # ------------------------------------------------------------------ #
    def _spawn(self):
        if self.waypoints:
            self.grid = self.map.get_valid_spawn_point(self.waypoints[0])
        else:
            target_preferred = (
                self.player.grid[0] + 4,
                self.player.grid[1] + 4,
            )
            self.grid = self.map.get_valid_spawn_point(target_preferred)
        self.px, self.py = self.map.world_to_px(self.grid)
        self.frame_from = (self.px, self.py)
        self.frame_to = (self.px, self.py)

    # ------------------------------------------------------------------ #
    def update(self, dt):
        if self.moving:
            self.move_t += dt / config.NPC_STEP_DURATION
            if self.move_t >= 1.0:
                self.move_t = 1.0
                self.moving = False
            ease = self.move_t * self.move_t * (3.0 - 2.0 * self.move_t)
            self.px = self.frame_from[0] + (self.frame_to[0] - self.frame_from[0]) * ease
            self.py = self.frame_from[1] + (self.frame_to[1] - self.frame_from[1]) * ease
            if not self.moving:
                self.px, self.py = self.frame_to
                self._on_movement_finished()

        self.sprite.update(dt, self.moving)

        if self.forced_chase_timer > 0.0:
            self.forced_chase_timer = max(0.0, self.forced_chase_timer - dt)

        if self.speech_timer > 0.0:
            self.speech_timer = max(0.0, self.speech_timer - dt)
            if self.speech_timer <= 0.0:
                self.speech_bubble = None

        if self.investigating and not self.moving:
            moved_step = False
            if self.investigate_target and self.grid != self.investigate_target:
                moved_step = self._patrol_step_towards(self.investigate_target)
            if not moved_step:
                self.investigate_timer -= dt
                if self.investigate_timer <= 0.0:
                    self.investigating = False
                    self.investigate_target = None
                    self.speech_bubble = "Hanya suara angin..."
                    self.speech_timer = 2.0
                    if self.is_patrol and self.waypoints:
                        self.is_returning_to_patrol = True
        elif self.chasing and not self.moving:
            if self.forced_chase_timer <= 0.0 and not self.can_detect_player(self.player):
                self.chasing = False
                self.speech_bubble = "Kehilangan jejak..."
                self.speech_timer = 2.0
                if self.is_patrol and self.waypoints:
                    self.is_returning_to_patrol = True
            else:
                self.chase_timer += dt
                if self.chase_timer >= config.NPC_CHASE_INTERVAL:
                    self.chase_timer = 0.0
                    self.move_one_step_towards(self.player.grid)
        elif self.is_returning_to_patrol and not self.moving and self.waypoints:
            self.patrol_timer += dt
            closest_wp = min(self.waypoints, key=lambda wp: abs(self.grid[0] - wp[0]) + abs(self.grid[1] - wp[1]))
            step_delay = 0.85 if (self.grid == closest_wp or self.grid in self.waypoints) else 0.04
            if self.patrol_timer >= step_delay:
                self.patrol_timer = 0.0
                if self.grid == closest_wp or self.grid in self.waypoints:
                    self.is_returning_to_patrol = False
                    self.speech_bubble = "Kembali ke pos!"
                    self.speech_timer = 1.5
                else:
                    if not self._patrol_step_towards(closest_wp):
                        # Target waypoint tak terjangkau (misal jembatan putus) -> hentikan loop macet
                        self.is_returning_to_patrol = False
        elif self.is_patrol and not self.moving and self.waypoints:
            self.patrol_timer += dt
            target_wp = self.waypoints[self.current_waypoint_idx]
            step_delay = 0.85 if self.grid == target_wp else 0.04
            if self.patrol_timer >= step_delay:
                self.patrol_timer = 0.0
                if self.grid == target_wp:
                    self.current_waypoint_idx = (self.current_waypoint_idx + 1) % len(self.waypoints)
                    target_wp = self.waypoints[self.current_waypoint_idx]
                self._patrol_step_towards(target_wp)

    def can_detect_player(self, player) -> bool:
        """Sensor penglihatan NPC dengan dukungan mekanik stealth semak (plan_dev.md)."""
        dist = abs(self.grid[0] - player.grid[0]) + abs(self.grid[1] - player.grid[1])
        if getattr(player, "is_hidden", False):
            # Pemain di semak hanya terdeteksi jika kontak fisik bersebelahan (dist <= 1)
            return dist <= 1
        max_dist = 9 if self.chasing else 5
        return dist <= max_dist

    def on_noise_heard(self, noise_pos: tuple) -> bool:
        """Merespons stimulus suara siulan [SPASI] (plan_dev.md Section 4.2)."""
        dist = abs(self.grid[0] - noise_pos[0]) + abs(self.grid[1] - noise_pos[1])
        if dist <= config.WHISTLE_RADIUS:
            self.investigating = True
            self.investigate_timer = 5.0
            self.investigate_target = tuple(noise_pos)
            self.chasing = False
            self.speech_bubble = "Ada suara apa?!"
            self.speech_timer = 2.5
            self.find_path(self.investigate_target)
            return True
        return False

    def _patrol_step_towards(self, target_grid) -> bool:
        if self.moving or self.grid == tuple(target_grid):
            return False
        run = self.dispatch.get(self.algorithm, self.dispatch["A_STAR_MANHATTAN"])
        result = run(self.grid, tuple(target_grid), self.grid_manager, None)
        path = result.get("path", [])
        if len(path) > 1:
            self.move_to_grid(path[1])
            return True
        return False

    def _is_search_focused(self) -> bool:
        """Cek apakah NPC ini yang menjadi fokus visualisasi pathfinding & metrik Tab Search."""
        getter = getattr(self.events, "get_focused_npc", None) if self.events else None
        if callable(getter):
            return getter() is self
        return getattr(self, "name", "") == "Oyen" or not self.is_patrol

    def _on_movement_finished(self):
        if self.chasing and self.grid != self.player.grid:
            if self.forced_chase_timer <= 0.0 and not self.can_detect_player(self.player):
                self.chasing = False
                self.speech_bubble = "Kehilangan jejak..."
                self.speech_timer = 2.0
                if self.is_patrol and self.waypoints:
                    self.is_returning_to_patrol = True
            else:
                self.move_one_step_towards(self.player.grid)
        elif self._is_search_focused() and hasattr(self, "events") and self.events:
            target = self.investigate_target if (self.investigating and self.investigate_target) else self.player.grid
            self.find_path(target)

    # ------------------------------------------------------------------ #
    def toggle_chase(self):
        self.chasing = not self.chasing
        if self.chasing:
            self.chase_timer = 0.0
            self.move_one_step_towards(self.player.grid)

    def set_algorithm(self, algo_name):
        self.algorithm = algo_name
        if self._is_search_focused():
            target = self.investigate_target if (self.investigating and self.investigate_target) else self.player.grid
            self.find_path(target)

    def on_player_moved(self, player_grid):
        # Saat Bolu berada di dalam interior Warung/Toko, hentikan persepsi kejar NPC patroli world map
        if getattr(self.events, "suppress_world_npc_percepts", False):
            return
        # Jika pemain berada di radius pandang dan tidak sembunyi di semak, picu kejar
        if not self.chasing and not getattr(self.player, "is_hidden", False) and self.can_detect_player(self.player):
            self.chasing = True
            self.is_returning_to_patrol = False
            self.speech_bubble = "Ada penyusup!"
            self.speech_timer = 2.0

        if self.chasing and self.forced_chase_timer <= 0.0 and not self.can_detect_player(self.player):
            self.chasing = False
            self.speech_bubble = "Kehilangan jejak..."
            self.speech_timer = 2.0
            if self.is_patrol and self.waypoints:
                self.is_returning_to_patrol = True

        result = self.find_path(player_grid)
        if self.chasing and not self.moving:
            path = result.get("path", [])
            if len(path) > 1:
                self.move_to_grid(path[1])

    # ------------------------------------------------------------------ #
    def find_path(self, target_pos):
        target_pos = tuple(target_pos)
        run = self.dispatch.get(self.algorithm, self.dispatch["A_STAR_MANHATTAN"])
        result = run(self.grid, target_pos, self.grid_manager, None)

        path = result.get("path", [])
        self.current_path = path

        if self._is_search_focused():
            self.events.path_calculated(
                path,
                result.get("visited_nodes", []),
                result.get("execution_time_ms", 0.0),
                self.grid,
            )

            # --- Hitung perbandingan UCS vs algoritma terpilih untuk NPC fokus ---
            selected_key = self.algorithm
            selected_label = ""
            selected_heuristic = "—"
            for key, label in config.ALGORITHMS:
                if key == selected_key:
                    selected_label = label
                    break

            if "MANHATTAN" in selected_key:
                selected_heuristic = "Manhattan: |Δx| + |Δy|"
            elif "EUCLIDEAN" in selected_key:
                selected_heuristic = "Euclidean: √(Δx² + Δy²)"
            elif "CHEBYSHEV" in selected_key:
                selected_heuristic = "Chebyshev: max(|Δx|, |Δy|)"

            # Jalankan UCS sebagai baseline jika algoritma terpilih bukan UCS
            if selected_key != "UCS":
                ucs_result = UCS.search(self.grid, target_pos, self.grid_manager)
                ucs_expanded = ucs_result.get("total_expanded", 0)
                ucs_time = ucs_result.get("execution_time_ms", 0.0)
                ucs_path = ucs_result.get("path", [])
                ucs_steps = max(0, len(ucs_path) - 1)
                ucs_cost = ucs_result.get("total_cost", 0.0)
            else:
                ucs_expanded = result.get("total_expanded", 0)
                ucs_time = result.get("execution_time_ms", 0.0)
                ucs_steps = max(0, len(path) - 1)
                ucs_cost = result.get("total_cost", 0.0)

            comparison = {
                "ucs_expanded": ucs_expanded,
                "ucs_time_ms": ucs_time,
                "ucs_path_len": ucs_steps,
                "ucs_cost": ucs_cost,
                "cur_expanded": result.get("total_expanded", 0),
                "cur_time_ms": result.get("execution_time_ms", 0.0),
                "cur_path_len": max(0, len(path) - 1),
                "cur_cost": result.get("total_cost", 0.0),
                "cur_label": selected_label,
                "cur_heuristic": selected_heuristic,
            }

            # Kirim data ke overlay melalui events
            overlay = getattr(self.events, "debug_overlay", None)
            if overlay:
                overlay.set_comparison_data(comparison)
                overlay.update_stats(
                    result.get("total_expanded", 0),
                    result.get("execution_time_ms", 0.0),
                )

        return result

    def move_one_step_towards(self, target_grid_pos):
        if self.moving or self.grid == tuple(target_grid_pos):
            return
        result = self.find_path(target_grid_pos)
        path = result.get("path", [])
        if len(path) > 1:
            self.move_to_grid(path[1])

    def move_to_grid(self, target_grid):
        target_grid = tuple(target_grid)
        self.grid = target_grid
        target_px, target_py = self.map.world_to_px(target_grid)
        # Facing mengikuti arah langkah; delta diagonal tidak ada di game ini.
        self.sprite.update_direction(
            (target_px > self.px) - (target_px < self.px),
            (target_py > self.py) - (target_py < self.py),
        )
        self.frame_from = (self.px, self.py)
        self.frame_to = (target_px, target_py)
        self.move_t = 0.0
        self.moving = True