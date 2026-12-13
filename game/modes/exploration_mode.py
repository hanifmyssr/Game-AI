"""ExplorationModeMixin: Peta, foliage, ayam, peti & gacha, stealth, peluit, portal, dan HUD eksplorasi."""

import math
import os
import random
from typing import Optional, Dict, Any, List, Tuple
import pygame

from ..core import config
from ..core.item_catalog import (
    get_full_item_catalog,
    pick_random_loot_item_id,
    get_item_meta,
    apply_item_effect_to_player,
)
from ..ui.components import draw_card
from ..battle.npc_squad import NPCSquad
from ..ai.battle_ai import ACTION_ATTACK, ACTION_HEAVY, ACTION_DEFEND, ACTION_POTION
from ..planning.domain_world_patrol import create_world_patrol_problem
from ..planning.domain_battle_tactics import create_battle_tactics_problem

SRCALPHA = getattr(pygame, "SRCALPHA", 0x00010000)
BLEND_RGBA_SUB = getattr(pygame, "BLEND_RGBA_SUB", 0)


class ExplorationModeMixin:
    """Mixin method mode Eksplorasi untuk App."""

    def _load_visual_effects(self):
        try:
            biom_path = os.path.join(config.ASSET_DIR, "tilesets", "sprout", "Basic_Grass_Biom_things.png")
            biom_sheet = pygame.image.load(biom_path).convert_alpha()
            # Tree canopy: kanopi hijau 2x1 di kolom 1..2, baris 0 (16, 0, 32, 16)
            self.foliage_tree_canopy = biom_sheet.subsurface((16, 0, 32, 16))
            # Tree canopy pink: kanopi pink di kolom 3..4, baris 0 (48, 0, 32, 16)
            self.foliage_tree_canopy_pink = biom_sheet.subsurface((48, 0, 32, 16))
            # Tree canopy small: kanopi pohon ramping di kolom 0, baris 0 (0, 0, 16, 16)
            self.foliage_tree_small = biom_sheet.subsurface((0, 0, 16, 16))
            # Ambush: semak hijau di kolom 1, baris 3 (16, 48, 16, 16)
            self.foliage_ambush_green = biom_sheet.subsurface((16, 48, 16, 16))
            # Ambush: semak berry di kolom 0, baris 3 (0, 48, 16, 16)
            self.foliage_ambush_berry = biom_sheet.subsurface((0, 48, 16, 16))
            # Sunflower: kepala bunga matahari di kolom 8, baris 2 (128, 32, 16, 16)
            self.foliage_sunflower = biom_sheet.subsurface((128, 32, 16, 16))
            # Flower liar: ubin bunga di kolom 7, baris 3 (112, 48, 16, 16)
            self.foliage_flower = biom_sheet.subsurface((112, 48, 16, 16))
            # Flower kuning: ubin bunga kuning di kolom 6, baris 2 (96, 32, 16, 16)
            self.foliage_flower_yellow = biom_sheet.subsurface((96, 32, 16, 16))
        except Exception as e:
            self.foliage_tree_canopy = None
            self.foliage_tree_canopy_pink = None
            self.foliage_tree_small = None
            self.foliage_ambush_green = None
            self.foliage_ambush_berry = None
            self.foliage_sunflower = None
            self.foliage_flower = None
            self.foliage_flower_yellow = None

        try:
            grass_path = os.path.join(config.ASSET_DIR, "tilesets", "sprout", "Grass.png")
            grass_sheet = pygame.image.load(grass_path).convert_alpha()
            self.foliage_grass_flower1 = grass_sheet.subsurface((112, 80, 16, 16))
            self.foliage_grass_flower2 = grass_sheet.subsurface((112, 96, 16, 16))
            self.foliage_grass_tuft = grass_sheet.subsurface((144, 80, 16, 16))
        except Exception as e:
            self.foliage_grass_flower1 = None
            self.foliage_grass_flower2 = None
            self.foliage_grass_tuft = None

        # Ayam / Chicken Animation Frames
        try:
            ch_path = os.path.join(config.ASSET_DIR, "tilesets", "sprout", "Free Chicken Sprites.png")
            if not os.path.exists(ch_path):
                ch_path = os.path.join(config.ASSET_DIR, "tilesets", "sprout_lands_pack", "Sprout Lands - Sprites - Basic pack", "Characters", "Free Chicken Sprites.png")
            ch_sheet = pygame.image.load(ch_path).convert_alpha()
            self.chicken_frames = [
                ch_sheet.subsurface((0, 0, 16, 16)),    # 0: idle 1
                ch_sheet.subsurface((16, 0, 16, 16)),   # 1: idle 2
                ch_sheet.subsurface((32, 0, 16, 16)),   # 2: walk 1
                ch_sheet.subsurface((48, 0, 16, 16)),   # 3: walk 2
                ch_sheet.subsurface((0, 16, 16, 16)),   # 4: peck 1
                ch_sheet.subsurface((16, 16, 16, 16)),  # 5: peck 2 (ground)
                ch_sheet.subsurface((32, 16, 16, 16)),  # 6: peck 3 (chew)
                ch_sheet.subsurface((48, 16, 16, 16)),  # 7: peck 4 (head up)
            ]
        except Exception as e:
            self.chicken_frames = []

        try:
            dust_path = os.path.join(config.ASSET_DIR, "tilesets", "sprout", "Dust_particles.png")
            dust_sheet = pygame.image.load(dust_path).convert_alpha()
            self.dust_frames = [dust_sheet.subsurface((i * 16, 0, 16, 16)) for i in range(4)]
        except Exception as e:
            self.dust_frames = []

        # Peti Harta (Chest _01.png)
        try:
            chest_path = os.path.join(config.ASSET_DIR, "tilesets", "shining_fields", "Shining Fields_free_v1.1", "Sprites", "Objects", "Chest _01.png")
            if not os.path.exists(chest_path):
                chest_path = os.path.join(config.ASSET_DIR, "tilesets", "tubes", "Chest.png")
            chest_sheet = pygame.image.load(chest_path).convert_alpha()
            self.chest_closed_surf = chest_sheet.subsurface((0, 0, 16, 16))
            self.chest_opened_surf = chest_sheet.subsurface((48, 0, 16, 16))
        except Exception as e:
            self.chest_closed_surf = None
            self.chest_opened_surf = None

        self._foliage_slice_cache = {}
        self._foliage_sheets = {}

    def _get_foliage_slice(self, src, ax, ay):
        cache_key = (src, ax, ay)
        if cache_key in self._foliage_slice_cache:
            return self._foliage_slice_cache[cache_key]
        sheet = self._foliage_sheets.get(src)
        if sheet is None:
            full_path = os.path.join(config.ASSET_DIR, src.replace("/", os.sep))
            if os.path.exists(full_path):
                try:
                    sheet = pygame.image.load(full_path).convert_alpha()
                    self._foliage_sheets[src] = sheet
                except Exception:
                    self._foliage_sheets[src] = False
            else:
                self._foliage_sheets[src] = False
        if sheet:
            px = ax * 16
            py = ay * 16
            if px + 16 <= sheet.get_width() and py + 16 <= sheet.get_height():
                surf = sheet.subsurface((px, py, 16, 16)).copy()
                # Jika berasal dari Grass.png Sprout Lands, ubah background hijau (192, 212, 112) menjadi transparan
                # agar hanya helai rumput, bunga, dan tanda rumput yang bergoyang di atas peta
                if "grass" in src.lower() and "biom" not in src.lower():
                    surf.set_colorkey((192, 212, 112))
                self._foliage_slice_cache[cache_key] = surf
                return surf
        return None

    def _refresh_scaled_foliage(self):
        zoom = self.camera.zoom
        self._scaled_foliage = {}
        if getattr(self, "foliage_tree_canopy", None):
            tw = max(1, int(round(32 * zoom)))
            th = max(1, int(round(16 * zoom)))
            self._scaled_foliage["tree"] = pygame.transform.scale(self.foliage_tree_canopy, (tw, th))
        if getattr(self, "foliage_tree_canopy_pink", None):
            tw = max(1, int(round(32 * zoom)))
            th = max(1, int(round(16 * zoom)))
            self._scaled_foliage["tree_pink"] = pygame.transform.scale(self.foliage_tree_canopy_pink, (tw, th))
        if getattr(self, "foliage_tree_small", None):
            sw = max(1, int(round(16 * zoom)))
            sh = max(1, int(round(16 * zoom)))
            self._scaled_foliage["tree_small"] = pygame.transform.scale(self.foliage_tree_small, (sw, sh))
        if getattr(self, "foliage_ambush_green", None):
            bw = max(1, int(round(16 * zoom)))
            bh = max(1, int(round(16 * zoom)))
            self._scaled_foliage["ambush_green"] = pygame.transform.scale(self.foliage_ambush_green, (bw, bh))
        if getattr(self, "foliage_ambush_berry", None):
            bw = max(1, int(round(16 * zoom)))
            bh = max(1, int(round(16 * zoom)))
            self._scaled_foliage["ambush_berry"] = pygame.transform.scale(self.foliage_ambush_berry, (bw, bh))
        if getattr(self, "foliage_flower", None):
            fw = max(1, int(round(16 * zoom)))
            fh = max(1, int(round(16 * zoom)))
            self._scaled_foliage["flower"] = pygame.transform.scale(self.foliage_flower, (fw, fh))
        if getattr(self, "foliage_flower_yellow", None):
            fw = max(1, int(round(16 * zoom)))
            fh = max(1, int(round(16 * zoom)))
            self._scaled_foliage["flower_yellow"] = pygame.transform.scale(self.foliage_flower_yellow, (fw, fh))
        if getattr(self, "foliage_sunflower", None):
            sw = max(1, int(round(16 * zoom)))
            sh = max(1, int(round(16 * zoom)))
            self._scaled_foliage["sunflower"] = pygame.transform.scale(self.foliage_sunflower, (sw, sh))
        if getattr(self, "foliage_grass_flower1", None):
            gw = max(1, int(round(16 * zoom)))
            gh = max(1, int(round(16 * zoom)))
            self._scaled_foliage["grass_flower1"] = pygame.transform.scale(self.foliage_grass_flower1, (gw, gh))
        if getattr(self, "foliage_grass_flower2", None):
            gw = max(1, int(round(16 * zoom)))
            gh = max(1, int(round(16 * zoom)))
            self._scaled_foliage["grass_flower2"] = pygame.transform.scale(self.foliage_grass_flower2, (gw, gh))
        if getattr(self, "foliage_grass_tuft", None):
            gw = max(1, int(round(16 * zoom)))
            gh = max(1, int(round(16 * zoom)))
            self._scaled_foliage["grass_tuft"] = pygame.transform.scale(self.foliage_grass_tuft, (gw, gh))
        if getattr(self, "chicken_frames", None):
            cw = max(1, int(round(16 * zoom)))
            ch = max(1, int(round(16 * zoom)))
            self._scaled_foliage["chickens"] = [
                pygame.transform.scale(f, (cw, ch)) for f in self.chicken_frames
            ]
        if self.dust_frames:
            dw = max(1, int(round(16 * zoom)))
            dh = max(1, int(round(16 * zoom)))
            self._scaled_foliage["dust"] = [
                pygame.transform.scale(f, (dw, dh)) for f in self.dust_frames
            ]
        if getattr(self, "chest_closed_surf", None):
            cw = max(1, int(round(16 * zoom)))
            ch = max(1, int(round(16 * zoom)))
            self._scaled_foliage["chest_closed"] = pygame.transform.scale(self.chest_closed_surf, (cw, ch))
        if getattr(self, "chest_opened_surf", None):
            cw = max(1, int(round(16 * zoom)))
            ch = max(1, int(round(16 * zoom)))
            self._scaled_foliage["chest_opened"] = pygame.transform.scale(self.chest_opened_surf, (cw, ch))

        # Pre-scale dynamic foliage tiles dari map data
        self._scaled_foliage_tiles = {}
        tw = max(1, int(round(16 * zoom)))
        th = max(1, int(round(16 * zoom)))
        fol = getattr(self.map, "foliage", {})
        all_fol_items = fol.get("grass_tufts", []) + fol.get("flowers", []) + fol.get("ambushes", [])
        for item in all_fol_items:
            if isinstance(item, dict):
                src = item.get("src")
                ax = item.get("atlas_x")
                ay = item.get("atlas_y")
                if src and ax is not None and ay is not None:
                    k = (src, ax, ay)
                    if k not in self._scaled_foliage_tiles:
                        surf = self._get_foliage_slice(src, ax, ay)
                        if surf:
                            self._scaled_foliage_tiles[k] = pygame.transform.scale(surf, (tw, th))

    def _refresh_scaled_map(self):
        # Pre-scale 4 frame animasi air sungai dengan Nearest-Neighbor scale (anti-burik)
        self.scaled_maps = []
        target_w = max(1, int(self.map_w * self.camera.zoom))
        target_h = max(1, int(self.map_h * self.camera.zoom))
        target_sz = (target_w, target_h)
        for f in range(4):
            base_surf = self.map.get_ground_surface(f).copy()
            if self.map.obstacle_surface is not None:
                base_surf.blit(self.map.obstacle_surface, (0, 0))
            # Nearest-Neighbor scaling: menjaga grafis 16x16 pixel-perfect tajam dan bebas burik
            scaled = pygame.transform.scale(base_surf, target_sz)
            self.scaled_maps.append(scaled)
        self.scaled_map = self.scaled_maps[self.water_frame % len(self.scaled_maps)]
        self.map_surface = self.map.ground_surface
        self._refresh_scaled_foliage()

    def _on_player_moved_sound(self, pos):
        if self.game_mode == "EXPLORATION":
            surface = self.map.get_surface_type(pos)
            self.audio.play_step(surface)

    def _process_continuous_player_movement(self):
        keys = pygame.key.get_pressed()
        if keys[pygame.K_UP] or keys[pygame.K_w]:
            if self.player.try_move((0, -1)):
                return
        if keys[pygame.K_DOWN] or keys[pygame.K_s]:
            if self.player.try_move((0, 1)):
                return
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            if self.player.try_move((-1, 0)):
                return
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            if self.player.try_move((1, 0)):
                return

    def _draw_guide_pill_button(self):
        """Merender tombol cepat Pause [V] dan Buku Panduan [H] di pojok kanan atas area peta eksplorasi."""
        sw = self.screen.get_width()
        font_sm = self.fonts.get("tiny", self.fonts["sm"])
        mouse_pos = pygame.mouse.get_pos()

        lbl = "[H] Buku Panduan"
        t_surf = font_sm.render(lbl, True, (115, 62, 16))
        bw = t_surf.get_width() + 26
        bh = 30
        bx = sw - bw - 14
        by = 14
        self.btn_guide_pill = pygame.Rect(bx, by, bw, bh)

        hov = self.btn_guide_pill.collidepoint(mouse_pos)
        bg_col = (255, 252, 244, 245) if hov else (248, 242, 228, 232)
        bd_col = (205, 135, 25) if hov else (196, 174, 144)

        pill = pygame.Surface((bw, bh), SRCALPHA)
        pygame.draw.rect(pill, bg_col, pill.get_rect(), border_radius=8)
        pygame.draw.rect(pill, bd_col, pill.get_rect(), 1, border_radius=8)
        self.screen.blit(pill, self.btn_guide_pill.topleft)
        self.screen.blit(t_surf, t_surf.get_rect(center=self.btn_guide_pill.center))

        # Tombol Pause Demo [V] di sebelah kiri tombol Buku Panduan
        manual_paused = getattr(self, "demo_paused", False)
        auto_paused = (not manual_paused) and self._is_world_paused()
        if manual_paused:
            p_lbl = "PAUSED • [V] Lanjut"
            p_txt_col = (146, 64, 14)
        elif auto_paused:
            p_lbl = "AUTO-PAUSE • [V] Kunci"
            p_txt_col = (12, 74, 110)
        else:
            p_lbl = "[V] Pause"
            p_txt_col = (115, 62, 16)

        p_surf = font_sm.render(p_lbl, True, p_txt_col)
        pw = p_surf.get_width() + 24
        px = bx - pw - 8
        self.btn_pause_pill = pygame.Rect(px, by, pw, bh)
        p_hov = self.btn_pause_pill.collidepoint(mouse_pos)
        if manual_paused:
            p_bg = (255, 246, 214, 250) if p_hov else (254, 240, 199, 242)
            p_bd = (217, 119, 6)
        elif auto_paused:
            p_bg = (236, 248, 255, 250) if p_hov else (224, 242, 254, 240)
            p_bd = (56, 189, 248)
        else:
            p_bg = (255, 252, 244, 245) if p_hov else (248, 242, 228, 232)
            p_bd = (205, 135, 25) if p_hov else (196, 174, 144)

        p_pill = pygame.Surface((pw, bh), SRCALPHA)
        pygame.draw.rect(p_pill, p_bg, p_pill.get_rect(), border_radius=8)
        pygame.draw.rect(p_pill, p_bd, p_pill.get_rect(), 1, border_radius=8)
        self.screen.blit(p_pill, self.btn_pause_pill.topleft)
        self.screen.blit(p_surf, p_surf.get_rect(center=self.btn_pause_pill.center))

        # Indikator jelas di tengah agak bawah layar saat game dalam mode Pause
        if manual_paused or auto_paused:
            sc = float(getattr(config, "UI_SCALE", 1.0))
            sh = self.screen.get_height()
            vp_left = getattr(self.camera, "left_panel_w", 0)
            vp_cx = vp_left + (sw - vp_left) // 2
            banner_txt = (
                "GAME DIJEDA (PAUSED)  •  Tekan [V] untuk Lanjut"
                if manual_paused
                else "GAME DIJEDA OTOMATIS  •  Tutup Overlay atau Tekan [V]"
            )
            f_pause = self.fonts.get("sm", font_sm)
            b_surf = f_pause.render(
                banner_txt,
                True,
                (120, 53, 15) if manual_paused else (12, 74, 110),
            )
            bw_p = b_surf.get_width() + 28
            bh_p = max(32, b_surf.get_height() + 12)
            by_p = sh - int(round(146 * sc))
            bx_p = vp_cx - bw_p // 2
            banner_rect = pygame.Rect(bx_p, by_p, bw_p, bh_p)
            banner_bg = pygame.Surface((bw_p, bh_p), SRCALPHA)
            bg_c = (254, 243, 199, 240) if manual_paused else (224, 242, 254, 240)
            bd_c = (217, 119, 6) if manual_paused else (56, 189, 248)
            pygame.draw.rect(banner_bg, bg_c, banner_bg.get_rect(), border_radius=10)
            pygame.draw.rect(banner_bg, bd_c, banner_bg.get_rect(), 2, border_radius=10)
            self.screen.blit(banner_bg, banner_rect.topleft)
            self.screen.blit(b_surf, b_surf.get_rect(center=banner_rect.center))

    def _draw_npc_offscreen_indicator(self):
        # Batas area viewport kamera (sebelah kanan sidebar debug)
        panel_w = self.camera.left_panel_w
        margin = 32
        min_x = panel_w + margin
        max_x = self.screen.get_width() - margin
        min_y = margin
        max_y = self.screen.get_height() - margin
        center_x = (min_x + max_x) / 2.0
        center_y = (min_y + max_y) / 2.0
        viewport_rect = pygame.Rect(min_x, min_y, max_x - min_x, max_y - min_y)

        # Efek denyut (pulsing animation) & font seragam untuk seluruh NPC
        pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() * 0.008)
        radius = int(18 + pulse * 3)
        font = self.fonts.get("bubble", self.fonts["sm"])
        placed_badges = []

        for npc in (getattr(self, "npc", None), getattr(self, "npc_kuro", None), getattr(self, "npc_shiro", None)):
            if not npc:
                continue

            npc_sx, npc_sy = self.camera.world_to_screen(npc.px, npc.py)
            is_offscreen = (
                npc_sx < min_x or npc_sx > max_x or
                npc_sy < min_y or npc_sy > max_y
            )
            if not is_offscreen:
                continue

            edge_x = max(min_x, min(max_x, npc_sx))
            edge_y = max(min_y, min(max_y, npc_sy))
            angle = math.atan2(npc_sy - center_y, npc_sx - center_x)
            dist_grid = abs(self.player.grid[0] - npc.grid[0]) + abs(self.player.grid[1] - npc.grid[1])

            # Glow surface transparan
            glow_surf = pygame.Surface((radius * 2 + 16, radius * 2 + 16), SRCALPHA)
            glow_center = (glow_surf.get_width() // 2, glow_surf.get_height() // 2)

            pygame.draw.circle(glow_surf, (255, 140, 0, int(80 + pulse * 60)), glow_center, radius + 5)
            pygame.draw.circle(glow_surf, (255, 120, 0, 230), glow_center, radius)
            pygame.draw.circle(glow_surf, (255, 230, 110, 240), glow_center, radius, width=2)
            self.screen.blit(glow_surf, glow_surf.get_rect(center=(int(edge_x), int(edge_y))))

            # Segitiga panah penunjuk arah NPC
            arrow_len = 12
            p1 = (
                int(edge_x + math.cos(angle) * (radius + arrow_len)),
                int(edge_y + math.sin(angle) * (radius + arrow_len)),
            )
            p2 = (
                int(edge_x + math.cos(angle + 2.5) * radius),
                int(edge_y + math.sin(angle + 2.5) * radius),
            )
            p3 = (
                int(edge_x + math.cos(angle - 2.5) * radius),
                int(edge_y + math.sin(angle - 2.5) * radius),
            )
            pygame.draw.polygon(self.screen, (255, 225, 50), [p1, p2, p3])
            pygame.draw.polygon(self.screen, (210, 80, 0), [p1, p2, p3], 1)

            # Label Teks Badge "Nama (X meter)"
            txt_surf = font.render(f"{npc.name} ({dist_grid} meter)", True, (150, 75, 15))
            txt_x = int(edge_x)
            txt_y = int(edge_y + radius + 16)
            if txt_y > max_y - 10:
                txt_y = int(edge_y - radius - 16)

            bg_rect = txt_surf.get_rect(center=(txt_x, txt_y))
            bg_rect.clamp_ip(viewport_rect)
            for prev in placed_badges:
                if bg_rect.colliderect(prev.inflate(6, 6)):
                    shift = prev.height + 10
                    bg_rect.y = prev.y - shift if bg_rect.centery > max_y // 2 else prev.bottom + 8
                    bg_rect.clamp_ip(viewport_rect)
            placed_badges.append(bg_rect)

            card_bg = pygame.Surface((bg_rect.width + 12, bg_rect.height + 6), SRCALPHA)
            pygame.draw.rect(card_bg, (255, 253, 248, 245), card_bg.get_rect(), border_radius=5)
            pygame.draw.rect(card_bg, (215, 140, 30), card_bg.get_rect(), 1, border_radius=5)
            self.screen.blit(card_bg, card_bg.get_rect(center=bg_rect.center))
            self.screen.blit(txt_surf, bg_rect)

    def _draw_chests(self):
        sf = getattr(self, "_scaled_foliage", {})
        closed_surf = sf.get("chest_closed")
        opened_surf = sf.get("chest_opened")
        sz = int(self.map.cell_size * self.camera.zoom)

        for chest in self.chests:
            cx, cy = self.map.world_to_px(chest["pos"])
            sx, sy = self.camera.world_to_screen(cx, cy)
            rect = pygame.Rect(int(sx - sz // 2), int(sy - sz // 2), sz, sz)

            if chest["opened"]:
                if opened_surf:
                    self.screen.blit(opened_surf, (rect.x, rect.y))
                else:
                    pygame.draw.rect(self.screen, (85, 75, 65), rect, border_radius=4)
                    pygame.draw.rect(self.screen, (120, 110, 100), rect, width=1, border_radius=4)
            else:
                if closed_surf:
                    self.screen.blit(closed_surf, (rect.x, rect.y))
                else:
                    pygame.draw.rect(self.screen, (160, 95, 25), rect, border_radius=4)
                    pygame.draw.rect(self.screen, (245, 200, 60), rect, width=max(1, int(2 * self.camera.zoom)), border_radius=4)

                dx = abs(self.player.grid[0] - chest["pos"][0])
                dy = abs(self.player.grid[1] - chest["pos"][1])
                if max(dx, dy) <= 1:
                    prompt = self.fonts.get("bubble", self.fonts["sm"]).render("[E] Buka Peti", True, (150, 75, 15))
                    p_box = prompt.get_rect(center=(rect.centerx, rect.top - 16))
                    card = pygame.Surface((p_box.width + 12, p_box.height + 6), SRCALPHA)
                    pygame.draw.rect(card, (255, 253, 248, 245), card.get_rect(), border_radius=4)
                    pygame.draw.rect(card, (212, 186, 150), card.get_rect(), 1, border_radius=4)
                    self.screen.blit(card, card.get_rect(center=p_box.center))
                    self.screen.blit(prompt, p_box)

    def _draw_obtained_items_hud(self):
        """Menampilkan panel HUD item yang didapat di bagian bawah kiri layar map (mode searching)."""
        w, h = self.screen.get_size()
        panel_w = self.camera.left_panel_w
        sc = getattr(config, "UI_SCALE", 1.0)
        hud_x = panel_w + int(round(14 * sc))
        hud_h = int(round(88 * sc))

        font_tiny = self.fonts.get("tiny", self.fonts.get("sm"))
        font_sm = self.fonts.get("sm", font_tiny)
        font_bubble = self.fonts.get("bubble", font_sm)

        rune_keys_owned = set(getattr(self.player, "rune_keys", []) or [])
        rune_key_imgs = getattr(self, "rune_key_images", {}) or {}

        rune_key_defs = [
            {
                "key": "Kunci Rune A",
                "short": "A",
                "name": "Kunci Rune A (Zamrud)",
                "badge": "Kunci Peti A",
                "desc_owned": "Kunci zamrud dari Peti A (Tebing Utara) untuk membuka Portal Menara.",
                "desc_locked": "Buka Peti A di Sektor Utara (dijaga Shiro) untuk mendapatkan kunci ini.",
                "color": (45, 165, 95),
            },
            {
                "key": "Kunci Rune B",
                "short": "B",
                "name": "Kunci Rune B (Emas)",
                "badge": "Kunci Peti B",
                "desc_owned": "Kunci emas dari Peti B (Sektor Selatan) untuk membuka Portal Menara.",
                "desc_locked": "Buka Peti B di Sektor Barat-Selatan (dijaga Oyen) untuk mendapatkan kunci ini.",
                "color": (215, 155, 35),
            },
            {
                "key": "Kunci Rune C",
                "short": "C",
                "name": "Kunci Rune C (Safir)",
                "badge": "Kunci Peti C",
                "desc_owned": "Kunci safir dari Peti C (Sektor Timur) untuk membuka Portal Menara.",
                "desc_locked": "Buka Peti C di Sektor Timur (dijaga Kuro) untuk mendapatkan kunci ini.",
                "color": (55, 135, 225),
            },
        ]

        slot_count = 3
        slot_w = int(round(48 * sc))
        slot_h = int(round(48 * sc))
        slot_gap = int(round(10 * sc))
        pad_x = int(round(14 * sc))
        pad_y = int(round(10 * sc))

        # Hitung kebutuhan lebar header
        rune_count = sum(1 for kd in rune_key_defs if kd["key"] in rune_keys_owned)
        if rune_count >= 3:
            title_text = "PORTAL MENARA AKTIF!"
            count_text = f"({rune_count}/3 Kunci) Menuju Menara!"
            t_col = (130, 40, 195)
            c_col = (175, 60, 230)
        else:
            title_text = "KUNCI MENARA"
            count_text = f"({rune_count}/3 Kunci)"
            t_col = (42, 32, 25)
            c_col = (145, 120, 95)
        t_surf = font_bubble.render(title_text, True, t_col)
        c_surf = font_sm.render(count_text, True, c_col)

        bonuses = []
        if self.player.atk_bonus > 0:
            bonuses.append(f"ATK +{self.player.atk_bonus}")
        if self.player.def_bonus > 0:
            bonuses.append(f"DEF +{self.player.def_bonus}")
        b_surf = font_tiny.render(" • ".join(bonuses), True, (185, 110, 18)) if bonuses else None

        header_req_w = t_surf.get_width() + c_surf.get_width() + int(round(16 * sc))
        if b_surf:
            header_req_w += b_surf.get_width() + int(round(20 * sc))

        slots_total_w = slot_count * slot_w + (slot_count - 1) * slot_gap
        min_hud_w = int(round(280 * sc))
        hud_w = max(min_hud_w, slots_total_w + pad_x * 2, header_req_w + pad_x * 2)
        hud_y = h - hud_h - int(round(14 * sc))

        # 1. Background Container Card (Cozy Adventurer Journal Tone)
        shadow_surf = pygame.Surface((hud_w, hud_h), SRCALPHA)
        pygame.draw.rect(shadow_surf, (0, 0, 0, 30), (0, 0, hud_w, hud_h), border_radius=10)
        self.screen.blit(shadow_surf, (hud_x + 2, hud_y + 2))

        card_surf = pygame.Surface((hud_w, hud_h), SRCALPHA)
        pygame.draw.rect(card_surf, (255, 253, 248, 242), card_surf.get_rect(), border_radius=10)
        pygame.draw.rect(card_surf, (215, 202, 184), card_surf.get_rect(), 1, border_radius=10)
        pygame.draw.line(card_surf, (255, 255, 255, 220), (8, 1), (hud_w - 8, 1), 1)
        self.screen.blit(card_surf, (hud_x, hud_y))

        # 2. Header Bar
        self.screen.blit(t_surf, (hud_x + pad_x, hud_y + 6))
        self.screen.blit(c_surf, (hud_x + pad_x + t_surf.get_width() + 6, hud_y + 6))
        if b_surf:
            self.screen.blit(b_surf, (hud_x + hud_w - pad_x - b_surf.get_width(), hud_y + 8))

        # 3. 3 Slot Kunci Menara (Kunci Rune A, B, C)
        sy = hud_y + int(round(30 * sc))
        mouse_pos = pygame.mouse.get_pos()
        hovered_meta = None
        hovered_rect = None

        for i, kd in enumerate(rune_key_defs):
            sx = hud_x + pad_x + i * (slot_w + slot_gap)
            slot_rect = pygame.Rect(sx, sy, slot_w, slot_h)
            owned = kd["key"] in rune_keys_owned
            slot_col = kd["color"]

            if owned:
                # Slot Kunci Terisi (Krem Hangat + Border Warna Kunci)
                s_bg = pygame.Surface((slot_w, slot_h), SRCALPHA)
                pygame.draw.rect(s_bg, (248, 243, 233, 235), s_bg.get_rect(), border_radius=6)
                self.screen.blit(s_bg, (sx, sy))
                pygame.draw.rect(self.screen, slot_col, slot_rect, 2, border_radius=6)

                # Gambar Kunci Rune
                key_img = rune_key_imgs.get(kd["key"])
                if key_img is not None:
                    icon_sz = int(round(36 * sc))
                    icon = pygame.transform.smoothscale(key_img, (icon_sz, icon_sz))
                    ix = sx + (slot_w - icon_sz) // 2
                    iy = sy + (slot_h - icon_sz) // 2
                    self.screen.blit(icon, (ix, iy))

                # Mini badge label (A / B / C)
                m_surf = font_tiny.render(kd["short"], True, (255, 255, 255))
                m_pad = 4
                mw = m_surf.get_width() + m_pad * 2
                mh = m_surf.get_height() + 1
                m_rect = pygame.Rect(slot_rect.right - mw - 2, slot_rect.bottom - mh - 2, mw, mh)
                pygame.draw.rect(self.screen, (55, 42, 32, 225), m_rect, border_radius=3)
                pygame.draw.rect(self.screen, slot_col, m_rect, 1, border_radius=3)
                self.screen.blit(m_surf, (m_rect.x + m_pad, m_rect.y))
            else:
                # Slot Kunci Belum Didapat (Kosong dengan Label A/B/C)
                s_bg = pygame.Surface((slot_w, slot_h), SRCALPHA)
                pygame.draw.rect(s_bg, (242, 236, 225, 180), s_bg.get_rect(), border_radius=6)
                self.screen.blit(s_bg, (sx, sy))
                pygame.draw.rect(self.screen, (218, 205, 188), slot_rect, 1, border_radius=6)
                q_surf = font_sm.render(kd["short"], True, (175, 160, 140))
                self.screen.blit(q_surf, (slot_rect.centerx - q_surf.get_width() // 2, slot_rect.centery - q_surf.get_height() // 2))

            # Cek hover untuk tooltip kunci
            if not self.gacha_active and not getattr(self, "gacha_showcase", None):
                if slot_rect.collidepoint(mouse_pos):
                    hovered_meta = {
                        "name": kd["name"],
                        "badge": "Diperoleh" if owned else "Belum Didapat",
                        "desc": kd["desc_owned"] if owned else kd["desc_locked"],
                    }
                    hovered_rect = slot_rect

        # Petunjuk di samping slot kunci jika belum lengkap 3 kunci
        if rune_count < 3:
            hint_surf = font_tiny.render("Buka Peti [E] di Map", True, (150, 135, 115))
            hint_x = hud_x + pad_x + slot_count * (slot_w + slot_gap) + 8
            if hint_x + hint_surf.get_width() <= hud_x + hud_w - pad_x:
                self.screen.blit(hint_surf, (hint_x, sy + (slot_h - hint_surf.get_height()) // 2))

        # 4. Tooltip saat mouse hover di atas slot
        if hovered_meta and hovered_rect:
            tt_title = font_bubble.render(hovered_meta["name"], True, (38, 30, 24))
            tt_badge = font_tiny.render(f"• {hovered_meta['badge']}", True, (185, 110, 15))
            tt_desc = font_tiny.render(hovered_meta["desc"], True, (95, 80, 70))

            tt_w = max(tt_title.get_width() + tt_badge.get_width() + 30, tt_desc.get_width() + 20)
            tt_h = 44
            tt_x = max(hud_x, min(w - tt_w - 10, hovered_rect.centerx - tt_w // 2))
            tt_y = hud_y - tt_h - 8

            tt_shadow = pygame.Surface((tt_w, tt_h), SRCALPHA)
            pygame.draw.rect(tt_shadow, (0, 0, 0, 30), (0, 0, tt_w, tt_h), border_radius=6)
            self.screen.blit(tt_shadow, (tt_x + 2, tt_y + 2))

            tt_surf = pygame.Surface((tt_w, tt_h), SRCALPHA)
            tt_surf.fill((255, 252, 246, 250))
            pygame.draw.rect(tt_surf, (215, 195, 170), tt_surf.get_rect(), 1, border_radius=6)
            self.screen.blit(tt_surf, (tt_x, tt_y))

            self.screen.blit(tt_title, (tt_x + 8, tt_y + 5))
            self.screen.blit(tt_badge, (tt_x + 14 + tt_title.get_width(), tt_y + 6))
            self.screen.blit(tt_desc, (tt_x + 8, tt_y + 24))

    def _draw_gacha_popup(self):
        w, h = self.screen.get_size()
        is_dock_open = getattr(self.overlay.dock, "is_open", False) if hasattr(self, "overlay") and hasattr(self.overlay, "dock") else False
        panel_w = self.overlay.dock.rect.right if is_dock_open else config.TOTAL_COLLAPSED_WIDTH
        min_x = panel_w + 14
        max_x = w - 14

        # Dapatkan posisi target chest yang sedang dibuka
        chest = getattr(self, "active_gacha_chest", None)
        if chest and "pos" in chest:
            wx, wy = self.map.world_to_px(chest["pos"])
            chest_sx, chest_sy = self.camera.world_to_screen(wx, wy)
            sz = int(self.map.cell_size * self.camera.zoom)
        else:
            chest_sx, chest_sy = self.camera.world_to_screen(self.player.px, self.player.py)
            sz = int(self.map.cell_size * self.camera.zoom)

        chest_top_sy = chest_sy - sz // 2
        chest_bot_sy = chest_sy + sz // 2

        if self.gacha_active:
            # -----------------------------------------------------------------
            # 1. Animasi Pembukaan Peti (Roulette Putar Item) di Atas Chest
            # -----------------------------------------------------------------
            pop_w, pop_h = 270, 114
            arrow_h = 8

            target_y = chest_top_sy - arrow_h - 4
            pop_y = target_y - pop_h
            arrow_points_down = True

            if pop_y < 12:
                pop_y = chest_bot_sy + arrow_h + 4
                arrow_points_down = False

            pop_x = chest_sx - pop_w // 2
            pop_x = max(min_x, min(max_x - pop_w, pop_x))
            pop_rect = pygame.Rect(pop_x, pop_y, pop_w, pop_h)

            # Drop Shadow
            shadow_surf = pygame.Surface((pop_w, pop_h), SRCALPHA)
            pygame.draw.rect(shadow_surf, (0, 0, 0, 35), (0, 0, pop_w, pop_h), border_radius=12)
            self.screen.blit(shadow_surf, (pop_x + 3, pop_y + 3))

            # Body Card (Cozy Warm Ivory)
            card = pygame.Surface((pop_w, pop_h), SRCALPHA)
            card.fill((255, 253, 248, 248))
            pygame.draw.rect(card, (215, 202, 184), (0, 0, pop_w, pop_h), 2, border_radius=12)
            pygame.draw.line(card, (255, 255, 255), (8, 1), (pop_w - 8, 1), 1)
            self.screen.blit(card, pop_rect)

            # Segitiga Pointer (Speech Bubble Arrow ke Chest)
            tip_x = max(pop_rect.left + 16, min(pop_rect.right - 16, chest_sx))
            if arrow_points_down:
                tip_y = pop_rect.bottom + arrow_h
                pts = [(tip_x - 8, pop_rect.bottom), (tip_x + 8, pop_rect.bottom), (tip_x, tip_y)]
            else:
                tip_y = pop_rect.top - arrow_h
                pts = [(tip_x - 8, pop_rect.top), (tip_x + 8, pop_rect.top), (tip_x, tip_y)]

            pygame.draw.polygon(self.screen, (255, 253, 248), pts)
            pygame.draw.line(self.screen, (215, 202, 184), pts[0], pts[2], 2)
            pygame.draw.line(self.screen, (215, 202, 184), pts[1], pts[2], 2)

            # Header Roulette
            title = self.fonts.get("bubble", self.fonts["sm"]).render("✨ MEMBUKA PETI...", True, (185, 120, 20))
            self.screen.blit(title, (pop_rect.centerx - title.get_width() // 2, pop_rect.y + 10))

            # Pedestal Lingkaran Preview Item Roulette
            ped_cx = pop_rect.centerx
            ped_cy = pop_rect.y + 54
            ped_rad = 22
            pygame.draw.circle(self.screen, (246, 238, 224), (ped_cx, ped_cy), ped_rad)
            pygame.draw.circle(self.screen, (218, 190, 140), (ped_cx, ped_cy), ped_rad, width=2)

            cur_item = self.gacha_current_item
            if cur_item and cur_item in self.item_images:
                img = pygame.transform.smoothscale(self.item_images[cur_item], (32, 32))
                self.screen.blit(img, img.get_rect(center=(ped_cx, ped_cy)))

            sub = self.fonts.get("tiny", self.fonts["sm"]).render("Memutar takdir keberuntungan...", True, (120, 105, 90))
            self.screen.blit(sub, (pop_rect.centerx - sub.get_width() // 2, pop_rect.bottom - 22))

        elif getattr(self, "gacha_showcase", None):
            # -----------------------------------------------------------------
            # 2. Pesan Item Didapat Melayang Tepat di Atas Chest (Cozy Card)
            # -----------------------------------------------------------------
            showcase = self.gacha_showcase
            item_key = showcase["item_key"]
            item_name = showcase["name"]
            item_badge = showcase["badge"]
            item_desc = showcase["desc"]
            item_col = showcase.get("color", (215, 160, 45))
            anim_t = showcase.get("anim_time", 0.0)

            pop_w, pop_h = 310, 166
            arrow_h = 8

            target_y = chest_top_sy - arrow_h - 4
            pop_y = target_y - pop_h
            arrow_points_down = True

            if pop_y < 12:
                pop_y = chest_bot_sy + arrow_h + 4
                arrow_points_down = False

            pop_x = chest_sx - pop_w // 2
            pop_x = max(min_x, min(max_x - pop_w, pop_x))
            pop_rect = pygame.Rect(pop_x, pop_y, pop_w, pop_h)

            # Drop Shadow
            shadow_surf = pygame.Surface((pop_w, pop_h), SRCALPHA)
            pygame.draw.rect(shadow_surf, (0, 0, 0, 35), (0, 0, pop_w, pop_h), border_radius=12)
            self.screen.blit(shadow_surf, (pop_x + 3, pop_y + 3))

            # Body Card (Cozy Warm Ivory)
            card = pygame.Surface((pop_w, pop_h), SRCALPHA)
            card.fill((255, 253, 248, 250))
            pygame.draw.rect(card, (215, 202, 184), (0, 0, pop_w, pop_h), 2, border_radius=12)
            pygame.draw.line(card, (255, 255, 255), (8, 1), (pop_w - 8, 1), 1)
            self.screen.blit(card, pop_rect)

            # Segitiga Pointer (Arrow ke Chest)
            tip_x = max(pop_rect.left + 16, min(pop_rect.right - 16, chest_sx))
            if arrow_points_down:
                tip_y = pop_rect.bottom + arrow_h
                pts = [(tip_x - 8, pop_rect.bottom), (tip_x + 8, pop_rect.bottom), (tip_x, tip_y)]
            else:
                tip_y = pop_rect.top - arrow_h
                pts = [(tip_x - 8, pop_rect.top), (tip_x + 8, pop_rect.top), (tip_x, tip_y)]

            pygame.draw.polygon(self.screen, (255, 253, 248), pts)
            pygame.draw.line(self.screen, (215, 202, 184), pts[0], pts[2], 2)
            pygame.draw.line(self.screen, (215, 202, 184), pts[1], pts[2], 2)

            font_bubble = self.fonts.get("bubble", self.fonts["sm"])
            font_sm = self.fonts["sm"]
            font_tiny = self.fonts.get("tiny", self.fonts["sm"])

            # Header Top Pill: ✦ PETI TERBUKA!
            hdr_w, hdr_h = 160, 22
            hdr_rect = pygame.Rect(pop_x + 10, pop_y + 8, hdr_w, hdr_h)
            hdr_bg = pygame.Surface((hdr_w, hdr_h), SRCALPHA)
            hdr_bg.fill((246, 238, 224, 220))
            pygame.draw.rect(hdr_bg, (218, 190, 150), (0, 0, hdr_w, hdr_h), 1, border_radius=11)
            self.screen.blit(hdr_bg, hdr_rect)

            hdr_lbl = font_tiny.render("✦ PETI TERBUKA!", True, (175, 110, 15))
            self.screen.blit(hdr_lbl, hdr_lbl.get_rect(center=hdr_rect.center))

            # Tombol [✕] di sudut kanan atas
            close_lbl = font_tiny.render("✕", True, (150, 130, 115))
            self.screen.blit(close_lbl, (pop_rect.right - 22, pop_rect.y + 10))

            # Pedestal Lingkaran dengan radial glow lembut
            ped_cx = pop_x + 44
            ped_cy = pop_y + 68
            ped_radius = 28

            pulse = 0.5 + 0.5 * math.sin(anim_t * 4.0)
            glow_surf = pygame.Surface((ped_radius * 2 + 16, ped_radius * 2 + 16), SRCALPHA)
            glow_col = (*item_col[:3], int(40 + pulse * 45))
            pygame.draw.circle(glow_surf, glow_col, (ped_radius + 8, ped_radius + 8), int(ped_radius + 2 + pulse * 3))
            self.screen.blit(glow_surf, glow_surf.get_rect(center=(ped_cx, ped_cy)))

            pygame.draw.circle(self.screen, (246, 240, 228), (ped_cx, ped_cy), ped_radius)
            pygame.draw.circle(self.screen, (215, 195, 160), (ped_cx, ped_cy), ped_radius, width=2)

            # Gambar Item
            item_img = None
            if item_key in self.item_images:
                item_img = self.item_images[item_key]
            elif item_key in self.item_images_large:
                item_img = pygame.transform.smoothscale(self.item_images_large[item_key], (44, 44))

            if item_img:
                scale_pulse = 1.0 + 0.05 * math.sin(anim_t * 4.0)
                isz = int(40 * scale_pulse)
                rendered_img = pygame.transform.smoothscale(item_img, (isz, isz))
                self.screen.blit(rendered_img, rendered_img.get_rect(center=(ped_cx, ped_cy)))

            # Sisi Kanan: Nama Item, Stat Badge, Deskripsi
            tx = pop_x + 82
            max_tw = pop_w - 92

            name_lbl = font_bubble.render(item_name, True, (38, 30, 24))
            self.screen.blit(name_lbl, (tx, pop_y + 36))

            # Pill Badge Efek / Stat Bonus
            stat_lbl = font_tiny.render(f"✦ {item_badge}", True, (35, 130, 60))
            bw = stat_lbl.get_width() + 10
            bh = 18
            b_rect = pygame.Rect(tx, pop_y + 58, bw, bh)
            b_bg = pygame.Surface((bw, bh), SRCALPHA)
            b_bg.fill((236, 246, 238, 220))
            pygame.draw.rect(b_bg, (180, 220, 190), (0, 0, bw, bh), 1, border_radius=4)
            self.screen.blit(b_bg, b_rect)
            self.screen.blit(stat_lbl, (tx + 5, pop_y + 59))

            # Deskripsi Efek Item (Wrap)
            words = item_desc.split(" ")
            lines = []
            cur_line = []
            for w_str in words:
                test_str = " ".join(cur_line + [w_str])
                if font_tiny.size(test_str)[0] <= max_tw:
                    cur_line.append(w_str)
                else:
                    if cur_line:
                        lines.append(" ".join(cur_line))
                    cur_line = [w_str]
            if cur_line:
                lines.append(" ".join(cur_line))

            desc_y = pop_y + 80
            for l_idx, line_str in enumerate(lines[:2]):
                desc_lbl = font_tiny.render(line_str, True, (95, 80, 70))
                self.screen.blit(desc_lbl, (tx, desc_y + l_idx * 14))

            # Tombol Interaktif / Petunjuk di Bawah
            btn_w, btn_h = pop_w - 20, 26
            btn_rect = pygame.Rect(pop_x + 10, pop_rect.bottom - btn_h - 8, btn_w, btn_h)
            btn_bg = pygame.Surface((btn_w, btn_h), SRCALPHA)
            btn_bg.fill((246, 240, 230, 240))
            pygame.draw.rect(btn_bg, (215, 195, 170), (0, 0, btn_w, btn_h), 1, border_radius=6)
            self.screen.blit(btn_bg, btn_rect)

            prompt_str = "Simpan ke Tas [E] / [Klik]"
            p_txt = font_tiny.render(prompt_str, True, (140, 95, 20))
            self.screen.blit(p_txt, p_txt.get_rect(center=btn_rect.center))

        elif self.gacha_message_timer > 0:
            alpha = min(255, int(255 * (self.gacha_message_timer / 0.5))) if self.gacha_message_timer < 0.5 else 255
            txt = self.fonts.get("bubble", self.fonts["sm"]).render(self.gacha_message, True, (38, 30, 24))
            toast_w = txt.get_width() + 24
            toast_h = txt.get_height() + 10
            toast_x = max(min_x, min(max_x - toast_w, chest_sx - toast_w // 2))
            toast_y = max(12, chest_top_sy - toast_h - 10)
            toast_rect = pygame.Rect(toast_x, toast_y, toast_w, toast_h)
            card = pygame.Surface((toast_w, toast_h), SRCALPHA)
            card.fill((255, 253, 248, int(245 * (alpha / 255.0))))
            pygame.draw.rect(card, (215, 195, 170, alpha), card.get_rect(), 1, border_radius=6)
            self.screen.blit(card, toast_rect)
            self.screen.blit(txt, txt.get_rect(center=toast_rect.center))

    def _load_item_images(self):
        items = {}
        for item_id, meta in get_full_item_catalog().items():
            rel = meta.get("icon_path", "")
            if not rel:
                continue
            path = os.path.join(config.ASSET_DIR, *rel.split("/"))
            if os.path.exists(path):
                try:
                    img = pygame.image.load(path).convert_alpha()
                    items[item_id] = pygame.transform.smoothscale(img, (48, 48))
                except Exception:
                    pass

        # Muat 3 gambar Kunci Rune Menara (Kunci Rune A, B, C)
        self.rune_key_images = {}
        key_files = {
            "Kunci Rune A": "rune_key_a.png",
            "Kunci Rune B": "rune_key_b.png",
            "Kunci Rune C": "rune_key_c.png",
        }
        for k_name, fn in key_files.items():
            kpath = os.path.join(config.ASSET_DIR, "ui", "keys", fn)
            if os.path.exists(kpath):
                try:
                    kimg = pygame.image.load(kpath).convert_alpha()
                    self.rune_key_images[k_name] = pygame.transform.smoothscale(kimg, (48, 48))
                except Exception:
                    pass

        return items

    def _load_item_images_large(self):
        items_large = {}
        for item_id, meta in get_full_item_catalog().items():
            rel = meta.get("icon_path", "")
            if not rel:
                continue
            path = os.path.join(config.ASSET_DIR, *rel.split("/"))
            if os.path.exists(path):
                try:
                    img = pygame.image.load(path).convert_alpha()
                    items_large[item_id] = pygame.transform.smoothscale(img, (96, 96))
                except Exception:
                    pass
        return items_large

    def _load_battle_sprites(self):
        b_sprites = {}
        files = {
            "player": "battle_bolu.png",
            "warrior": "battle_warrior.png",
            "tank": "battle_tank.png",
            "ranger": "battle_ranger.png",
            "assassin": "battle_assassin.png",
            "mage": "battle_mage.png",
            "shiro": "battle_shiro.png",
            "kage": "battle_kage.png",
            "boss": "battle_boss.png",
        }
        for key, fn in files.items():
            path = os.path.join(config.ASSET_DIR, "characters", "battle_sprites", fn)
            if os.path.exists(path):
                try:
                    img = pygame.image.load(path).convert_alpha()
                    b_sprites[key] = img
                except Exception:
                    pass
        return b_sprites

    def _open_chest(self, chest):
        if chest.get("opened", False) or self.gacha_active or getattr(self, "gacha_showcase", None):
            return
        chest["opened"] = True
        self.active_gacha_chest = chest
        self.gacha_active = True
        self.gacha_timer = 1.0
        # Pilih item acak dari seluruh pool (assets/ui/items + assets/Icons)
        random_item = pick_random_loot_item_id()
        chest["item"] = random_item
        self.gacha_reward_item = random_item
        self.gacha_showcase = None
        if hasattr(self, "overlay") and hasattr(self.overlay, "nav_rail"):
            self.overlay.nav_rail.set_badge(4, active=True)
            self.overlay.nav_rail.set_badge(5, active=True)

        # 1. Trigger InterNPCManager (Materi 07: Logic KB & Resolution Refutation)
        chest_idx = 0
        if chest in self.chests:
            chest_idx = self.chests.index(chest)
        chest_tag = "A" if chest_idx == 0 else ("B" if chest_idx == 1 else ("C" if chest_idx == 2 else "D"))

        # Tambahkan Kunci Rune ke pemain & Basis Pengetahuan
        key_name = f"Kunci Rune {chest_tag}"
        if key_name not in self.player.rune_keys:
            self.player.rune_keys.append(key_name)

        if hasattr(self, "inter_npc_manager") and self.inter_npc_manager:
            self.inter_npc_manager.on_chest_opened(chest_idx, chest.get("item", "health_potion"))

        # Banner Ticker AI Logic Percept
        rune_count = len(self.player.rune_keys)
        self.ai_ticker_info = {
            "title": f"[KB PERCEPT] Peti {chest_tag} Terbuka -> {key_name} Diperoleh ({rune_count}/3)!",
            "detail": f"Status FOL: ChestOpened({chest_tag}) & HasKey_{chest_tag} aktif. Koordinasi penjaga dipicu!",
            "timer": 4.5,
        }

        # 2. Trigger Automated Planning (Materi 08: Classical Planning STRIPS)
        if hasattr(self, "forward_planner") and self.forward_planner:
            s0_p, goal_p, actions_p = create_world_patrol_problem(chest_tag)
            use_backward = getattr(self, "selected_planning_engine", "FORWARD_A_STAR") == "BACKWARD_REGRESSION"
            planner = self.backward_planner if (use_backward and getattr(self, "backward_planner", None)) else self.forward_planner
            self.latest_plan_result = planner.plan(s0_p, goal_p, actions_p)
            if hasattr(self, "task_executor") and self.task_executor:
                self.task_executor.set_plan(self.latest_plan_result)

    def _award_gacha_reward(self):
        item = self.gacha_reward_item or pick_random_loot_item_id()
        meta = get_item_meta(item)

        # Coba masukkan item ke tas inventaris pemain (hormati batas kapasitas tas)
        if hasattr(self.player, "add_inventory_item"):
            added = self.player.add_inventory_item(meta["id"])
        else:
            max_s = getattr(self.player, "max_inventory_slots", 7)
            if len(self.player.inventory) < max_s:
                self.player.inventory.append(meta["id"])
                added = True
            else:
                added = False

        if added:
            apply_item_effect_to_player(self.player, meta["id"])
            self.gacha_showcase = {
                "item_key": meta["id"],
                "name": meta["name"],
                "badge": meta.get("badge", "Item Baru"),
                "desc": meta.get("desc", "Item berhasil disimpan di tas inventaris."),
                "color": meta.get("color", (255, 215, 80)),
                "timer": 5.0,
                "max_timer": 5.0,
                "anim_time": 0.0,
                "chest": getattr(self, "active_gacha_chest", None),
            }
            self.gacha_message = f"Mendapatkan {meta['name']}!"
            self.gacha_message_timer = 0.0
            self.audio.play_chest_win()
        else:
            max_s = getattr(self.player, "max_inventory_slots", 7)
            self.gacha_showcase = {
                "item_key": meta["id"],
                "name": f"Tas Penuh! ({len(self.player.inventory)}/{max_s})",
                "badge": "Item Tidak Masuk",
                "desc": f"{meta['name']} tidak bisa dimasukkan karena slot tas penuh. Upgrade tas pakai koin di Tab 1!",
                "color": (195, 55, 55),
                "timer": 5.0,
                "max_timer": 5.0,
                "anim_time": 0.0,
                "chest": getattr(self, "active_gacha_chest", None),
            }
            self.gacha_message = f"Tas Penuh! {meta['name']} gagal dimasukkan."
            self.gacha_message_timer = 0.0

    def _draw_sparkles(self):
        for sp in self.sparkles:
            sx, sy = self.camera.world_to_screen(sp["wx"], sp["wy"])
            progress = sp["t"] / max(0.01, sp["max_t"])
            alpha_factor = math.sin(progress * math.pi)
            r = int(sp["size"] * self.camera.zoom * alpha_factor)
            if r >= 2:
                pygame.draw.line(self.screen, (255, 255, 240), (sx, sy - r), (sx, sy + r), 1)
                pygame.draw.line(self.screen, (255, 255, 240), (sx - r, sy), (sx + r, sy), 1)
                if r >= 4:
                    pygame.draw.circle(self.screen, (255, 240, 180), (int(sx), int(sy)), max(1, r // 3))

    def _draw_dust_particles(self):
        scaled_dust = getattr(self, "_scaled_foliage", {}).get("dust")
        if not scaled_dust:
            return
        for dp in self.dust_particles:
            f_idx = min(len(scaled_dust) - 1, int((dp["t"] / max(0.01, dp["max_t"])) * len(scaled_dust)))
            surf = scaled_dust[f_idx]
            sx, sy = self.camera.world_to_screen(dp["wx"], dp["wy"])
            rect = surf.get_rect(center=(int(sx), int(sy)))
            self.screen.blit(surf, rect)

    def _draw_swaying_ground_foliage(self):
        """Menggambar rumput, bunga, dan semak yang bergoyang lembut tertiup angin (dengan Grid Frustum Culling)."""
        fol = getattr(self.map, "foliage", {})
        zoom = self.camera.zoom
        sf = getattr(self, "_scaled_foliage", {})
        tile_cache = getattr(self, "_scaled_foliage_tiles", {})

        win_w, win_h = self.screen.get_size()
        pad_px = 32.0
        min_gx = int(((self.camera.left_panel_w - self.camera.offset_x) / zoom - pad_px) // 16)
        max_gx = int(((win_w - self.camera.offset_x) / zoom + pad_px) // 16) + 1
        min_gy = int(((0.0 - self.camera.offset_y) / zoom - pad_px) // 16)
        max_gy = int(((win_h - self.camera.offset_y) / zoom + pad_px) // 16) + 1

        # 1. Grass Tufts & Hiasan Rumput (termasuk tile biom_things & grass.tsx)
        scaled_tuft_default = sf.get("grass_tuft")
        for gt in fol.get("grass_tufts", []):
            if isinstance(gt, dict):
                gx, gy = gt["x"], gt["y"]
                src, ax, ay = gt.get("src"), gt.get("atlas_x"), gt.get("atlas_y")
                img = tile_cache.get((src, ax, ay)) if (src and ax is not None and ay is not None) else None
                if not img:
                    img = scaled_tuft_default
            else:
                gx, gy = gt[0], gt[1]
                img = scaled_tuft_default
            if img:
                if not (min_gx <= gx <= max_gx and min_gy <= gy <= max_gy):
                    continue
                sway_x = math.sin(self.wind_timer * 3.2 + gx * 0.7 + gy * 0.5) * (0.8 * zoom)
                wx, wy = gx * 16, gy * 16
                sx, sy = self.camera.world_to_screen(wx, wy)
                self.screen.blit(img, (int(sx + sway_x), int(sy)))

        # 2. Bunga padang rumput
        scaled_fl1 = sf.get("grass_flower1")
        scaled_fl2 = sf.get("grass_flower2")
        scaled_fl = sf.get("flower")
        for fl in fol.get("flowers", []):
            if isinstance(fl, dict):
                fx, fy = fl["x"], fl["y"]
                src, ax, ay = fl.get("src"), fl.get("atlas_x"), fl.get("atlas_y")
                img = tile_cache.get((src, ax, ay)) if (src and ax is not None and ay is not None) else None
                if not img:
                    img = scaled_fl1 if (fx + fy) % 2 == 0 else (scaled_fl2 or scaled_fl)
            else:
                fx, fy = fl[0], fl[1]
                img = scaled_fl1 if (fx + fy) % 2 == 0 else (scaled_fl2 or scaled_fl)
            if img:
                if not (min_gx <= fx <= max_gx and min_gy <= fy <= max_gy):
                    continue
                sway_x = math.sin(self.wind_timer * 3.4 + fx * 1.1 + fy * 0.4) * (1.0 * zoom)
                wx, wy = fx * 16, fy * 16
                sx, sy = self.camera.world_to_screen(wx, wy)
                self.screen.blit(img, (int(sx + sway_x), int(sy)))

        # 3. Kepala Bunga Matahari
        scaled_sunflower = sf.get("sunflower")
        if scaled_sunflower:
            for sx_grid, sy_grid in fol.get("sunflowers", []):
                if not (min_gx <= sx_grid <= max_gx and min_gy <= sy_grid <= max_gy):
                    continue
                sway_x = math.sin(self.wind_timer * 2.5 + sx_grid * 0.8) * (1.3 * zoom)
                wx, wy = sx_grid * 16, sy_grid * 16
                sx, sy = self.camera.world_to_screen(wx, wy)
                self.screen.blit(scaled_sunflower, (int(sx + sway_x), int(sy)))

        # 4. Ambush (Semak-semak lebat berdaun hijau, ada berry, atau semak lebar)
        scaled_amb_green = sf.get("ambush_green")
        scaled_amb_berry = sf.get("ambush_berry")
        for amb in fol.get("ambushes", []):
            if isinstance(amb, dict):
                ax_grid, ay_grid = amb["x"], amb["y"]
                src, ax, ay = amb.get("src"), amb.get("atlas_x"), amb.get("atlas_y")
                atype = amb.get("type", "green")
                img = tile_cache.get((src, ax, ay)) if (src and ax is not None and ay is not None) else None
                if not img:
                    img = scaled_amb_berry if atype == "berry" else scaled_amb_green
            else:
                ax_grid, ay_grid = amb[0], amb[1]
                img = scaled_amb_green
            if img:
                if not (min_gx <= ax_grid <= max_gx and min_gy <= ay_grid <= max_gy):
                    continue
                sway_x = math.sin(self.wind_timer * 2.8 + ax_grid * 0.9 + ay_grid * 0.5) * (1.2 * zoom)
                wx, wy = ax_grid * 16, ay_grid * 16
                sx, sy = self.camera.world_to_screen(wx, wy)
                self.screen.blit(img, (int(sx + sway_x), int(sy)))

        # 5. Semak bulat (kompatibilitas map lama jika ada)
        scaled_bush = sf.get("bush")
        if scaled_bush:
            for bx, by in fol.get("bushes", []):
                if not (min_gx <= bx <= max_gx and min_gy <= by <= max_gy):
                    continue
                sway_x = math.sin(self.wind_timer * 2.8 + bx * 0.9) * (1.0 * zoom)
                wx, wy = bx * 16, by * 16
                sx, sy = self.camera.world_to_screen(wx, wy)
                self.screen.blit(scaled_bush, (int(sx + sway_x), int(sy)))

    def _draw_swaying_tree_canopies(self):
        """Menggambar kanopi daun pohon yang melambai tertiup angin (di atas batang pohon & karakter)."""
        fol = getattr(self.map, "foliage", {})
        zoom = self.camera.zoom
        sf = getattr(self, "_scaled_foliage", {})

        win_w, win_h = self.screen.get_size()
        pad_px = 48.0
        min_gx = int(((self.camera.left_panel_w - self.camera.offset_x) / zoom - pad_px) // 16)
        max_gx = int(((win_w - self.camera.offset_x) / zoom + pad_px) // 16) + 1
        min_gy = int(((0.0 - self.camera.offset_y) / zoom - pad_px) // 16)
        max_gy = int(((win_h - self.camera.offset_y) / zoom + pad_px) // 16) + 1

        scaled_green = sf.get("tree")
        scaled_pink = sf.get("tree_pink") or scaled_green
        scaled_small = sf.get("tree_small")

        if scaled_green:
            for tx, ty in fol.get("trees", []):
                if not (min_gx <= tx <= max_gx and min_gy <= ty <= max_gy):
                    continue
                sway_x = math.sin(self.wind_timer * 2.2 + tx * 0.6) * (1.5 * zoom)
                wx = tx * 16
                wy = ty * 16
                sx, sy = self.camera.world_to_screen(wx, wy)
                self.screen.blit(scaled_green, (int(sx + sway_x), int(sy)))

        if scaled_pink:
            for tx, ty in fol.get("trees_pink", []):
                if not (min_gx <= tx <= max_gx and min_gy <= ty <= max_gy):
                    continue
                sway_x = math.sin(self.wind_timer * 2.2 + tx * 0.6) * (1.5 * zoom)
                wx = tx * 16
                wy = ty * 16
                sx, sy = self.camera.world_to_screen(wx, wy)
                self.screen.blit(scaled_pink, (int(sx + sway_x), int(sy)))

        if scaled_small:
            for tx, ty in fol.get("trees_small", []):
                if not (min_gx <= tx <= max_gx and min_gy <= ty <= max_gy):
                    continue
                sway_x = math.sin(self.wind_timer * 2.4 + tx * 0.8) * (1.2 * zoom)
                wx = tx * 16
                wy = ty * 16
                sx, sy = self.camera.world_to_screen(wx, wy)
                self.screen.blit(scaled_small, (int(sx + sway_x), int(sy)))

    def _init_chickens(self):
        """Inisialisasi entitas ayam dengan status pergerakan lokal dan animasi masing-masing."""
        chickens_raw = getattr(self.map, "chickens", [])
        self.chicken_entities = []
        import random
        for ch in chickens_raw:
            cx = ch.get("x", 0) if isinstance(ch, dict) else ch[0]
            cy = ch.get("y", 0) if isinstance(ch, dict) else ch[1]
            ox = float(cx * 16)
            oy = float(cy * 16)
            self.chicken_entities.append({
                "origin_x": ox,
                "origin_y": oy,
                "x": ox,
                "y": oy,
                "target_x": ox,
                "target_y": oy,
                "state": random.choice(["idle", "peck"]),
                "timer": random.uniform(1.0, 3.0),
                "anim_timer": random.uniform(0.0, 1.5),
                "facing_left": random.choice([True, False]),
                "frame_idx": 0,
                "hop": 0,
                "speed": random.uniform(10.0, 14.0),
            })

    def _update_chickens(self, dt):
        """Memperbarui pergerakan lokal (wander kecil) dan state animasi ayam."""
        if not hasattr(self, "chicken_entities") or not self.chicken_entities:
            self._init_chickens()
            if not self.chicken_entities:
                return

        # Batasi delta time agar ayam tidak loncat saat FPS drop atau window drag
        dt = min(dt, 0.05)
        import math, random
        for ch in self.chicken_entities:
            ch["anim_timer"] += dt

            if ch["state"] == "walk":
                dx = ch["target_x"] - ch["x"]
                dy = ch["target_y"] - ch["y"]
                dist = math.hypot(dx, dy)
                step = ch["speed"] * dt
                if dist <= step or dist < 0.5:
                    ch["x"] = ch["target_x"]
                    ch["y"] = ch["target_y"]
                    ch["hop"] = 0
                    ch["state"] = random.choice(["idle", "peck"])
                    ch["timer"] = random.uniform(1.5, 3.2) if ch["state"] == "idle" else 1.8
                    ch["anim_timer"] = 0.0
                else:
                    ch["x"] += (dx / dist) * step
                    ch["y"] += (dy / dist) * step
                    ch["facing_left"] = (dx < 0)
                    # Di Free Chicken Sprites, frame 0 & 1 adalah animasi gerak/waddle
                    # (Frame 2 & 3 kosong/transparan, jangan dipakai agar ayam tidak hilang)
                    step_idx = int(ch["anim_timer"] / 0.14) % 2
                    ch["frame_idx"] = step_idx
                    ch["hop"] = -1 if step_idx == 1 else 0

            elif ch["state"] == "idle":
                ch["timer"] -= dt
                ch["hop"] = 0
                ch["frame_idx"] = 0 if ((ch["anim_timer"] % 1.6) < 1.3) else 1
                if ch["timer"] <= 0:
                    action = random.choice(["walk", "peck", "idle"])
                    if action == "walk":
                        ch["state"] = "walk"
                        angle = random.uniform(0, 2 * math.pi)
                        rad = random.uniform(4.0, 10.0)
                        ch["target_x"] = ch["origin_x"] + rad * math.cos(angle)
                        ch["target_y"] = ch["origin_y"] + rad * math.sin(angle)
                    elif action == "peck":
                        ch["state"] = "peck"
                        ch["timer"] = 1.8
                        ch["anim_timer"] = 0.0
                    else:
                        ch["timer"] = random.uniform(1.0, 2.5)

            elif ch["state"] == "peck":
                ch["timer"] -= dt
                ch["hop"] = 0
                peck_seq = [4, 5, 5, 6, 5, 7]
                step_idx = int(ch["anim_timer"] / 0.3) % len(peck_seq)
                ch["frame_idx"] = peck_seq[step_idx]
                if ch["timer"] <= 0:
                    ch["state"] = random.choice(["idle", "walk"])
                    if ch["state"] == "walk":
                        angle = random.uniform(0, 2 * math.pi)
                        rad = random.uniform(4.0, 10.0)
                        ch["target_x"] = ch["origin_x"] + rad * math.cos(angle)
                        ch["target_y"] = ch["origin_y"] + rad * math.sin(angle)
                    else:
                        ch["timer"] = random.uniform(1.5, 3.0)
                    ch["anim_timer"] = 0.0

            # Batasi agar jarak absolut ayam tidak pernah melebihi 12px dari sarang/asalnya
            d_origin = math.hypot(ch["x"] - ch["origin_x"], ch["y"] - ch["origin_y"])
            if d_origin > 12.0:
                ch["x"] = ch["origin_x"] + (ch["x"] - ch["origin_x"]) / d_origin * 12.0
                ch["y"] = ch["origin_y"] + (ch["y"] - ch["origin_y"]) / d_origin * 12.0

    def _draw_chickens(self):
        """Menggambar ayam-ayam yang beranimasi makan / mematuk tanah dan berjalan lokal di peta."""
        if not hasattr(self, "chicken_entities") or not self.chicken_entities:
            self._init_chickens()
            if not self.chicken_entities:
                return

        sf = getattr(self, "_scaled_foliage", {})
        c_frames = sf.get("chickens", [])
        if not c_frames:
            return

        for ch in self.chicken_entities:
            f_idx = min(len(c_frames) - 1, max(0, ch["frame_idx"]))
            frame_surf = c_frames[f_idx]

            if ch["facing_left"]:
                frame_surf = pygame.transform.flip(frame_surf, True, False)

            hop = ch.get("hop", 0) * self.camera.zoom
            sx, sy = self.camera.world_to_screen(ch["x"], ch["y"] + hop)
            self.screen.blit(frame_surf, (int(sx), int(sy)))

    def _draw_sprite(self, sprite, wx, wy, alpha: int = 255, display_height: Optional[int] = None):
        sx, sy = self.camera.world_to_screen(wx, wy)
        cell_scale = float(getattr(self.map, "cell_size", 16)) / 16.0
        if display_height is not None:
            nh = max(1, int(round(display_height * cell_scale * self.camera.zoom)))
            aspect = sprite.get_width() / float(max(1, sprite.get_height()))
            nw = max(1, int(round(nh * aspect)))
            cache = getattr(self, "_hd_sprite_cache", None)
            if cache is None:
                cache = {}
                self._hd_sprite_cache = cache
            ck = (id(sprite), nw, nh)
            scaled = cache.get(ck)
            if scaled is None:
                if len(cache) > 512:
                    cache.clear()
                scaled = pygame.transform.smoothscale(sprite, (nw, nh))
                cache[ck] = scaled
        else:
            nw = max(1, int(round(sprite.get_width() * cell_scale * self.camera.zoom)))
            nh = max(1, int(round(sprite.get_height() * cell_scale * self.camera.zoom)))
            # Nearest-Neighbor scaling untuk sprite pixel-art asli (bebas burik & tajam)
            scaled = pygame.transform.scale(sprite, (nw, nh))
        if alpha < 255:
            scaled = scaled.copy()
            scaled.set_alpha(alpha)
        # Anchor kaki tepat di batas bawah ubin (midbottom) agar karakter berdiri pas di dalam ubinnya
        tile_bottom_sy = sy + (self.map.cell_size * self.camera.zoom) / 2.0
        rect = scaled.get_rect(midbottom=(int(round(sx)), int(round(tile_bottom_sy))))
        self.screen.blit(scaled, rect)

    def enter_shop(self):
        """Berpindah ke map interior Warung Bolu saat menginjak pintu toko."""
        if not getattr(self, "shop_map", None) or getattr(self, "active_map_id", "world") == "shop":
            return False
        self.world_player_grid = tuple(self.player.grid)
        self.active_map_id = "shop"
        self.events.suppress_world_npc_percepts = True
        for wn in (getattr(self, "npc", None), getattr(self, "npc_kuro", None), getattr(self, "npc_shiro", None)):
            if wn:
                wn.chasing = False
                wn.investigating = False
                wn.speech_bubble = None
                wn.speech_timer = 0.0
                wn.moving = False
        self.map = self.shop_map
        self.map_w, self.map_h = self.map.map_px_size()
        self.player.map = self.map
        poi = getattr(self.map, "shop_poi", {})
        spawn = tuple(poi.get("player_spawn", (8, 13)))
        self.player.grid = self.map.get_valid_spawn_point(spawn)
        self.player.px, self.player.py = self.map.world_to_px(self.player.grid)
        self.player.frame_from = (self.player.px, self.player.py)
        self.player.frame_to = (self.player.px, self.player.py)
        self.player.moving = False
        self.player.is_hidden = False
        self.inspected_tile = None
        self._shop_warp_lock = True
        self.map_fade_alpha = 180.0
        self._apply_viewport()
        return True

    def exit_shop(self):
        """Kembali dari map interior Warung Bolu ke world map."""
        if getattr(self, "active_map_id", "world") != "shop":
            return False
        self.active_map_id = "world"
        self.events.suppress_world_npc_percepts = False
        self.map = self.world_map
        self.map_w, self.map_h = self.map.map_px_size()
        self.player.map = self.map
        door_cfg = getattr(self.map, "world_shop_door", {"trigger": [15, 43], "return": [15, 44]})
        ret_pos = tuple(door_cfg.get("return", (15, 44)))
        self.player.grid = self.map.get_valid_spawn_point(ret_pos)
        self.player.px, self.player.py = self.map.world_to_px(self.player.grid)
        self.player.frame_from = (self.player.px, self.player.py)
        self.player.frame_to = (self.player.px, self.player.py)
        self.player.moving = False
        self.inspected_tile = None
        self._shop_warp_lock = True
        self.map_fade_alpha = 180.0
        self._apply_viewport()
        self.events.emit_player_moved(self.player.grid)
        return True

    def _check_shop_auto_warp(self):
        """Mengecek apakah Bolu menginjak ubin pintu masuk/keluar Warung (Auto-Warp tanpa [E])."""
        if not getattr(self, "shop_map", None) or self.player.moving:
            return
        pg = tuple(self.player.grid)
        if getattr(self, "active_map_id", "world") == "world":
            door_cfg = getattr(self.map, "world_shop_door", {"trigger": [15, 43], "return": [15, 44]})
            trig = tuple(door_cfg.get("trigger", (15, 43)))
            if pg == trig:
                if not getattr(self, "_shop_warp_lock", False):
                    self.enter_shop()
            else:
                self._shop_warp_lock = False
        else:
            poi = getattr(self.map, "shop_poi", {})
            exit_door = tuple(poi.get("exit_door", (14, 14)))
            if pg == exit_door:
                if not getattr(self, "_shop_warp_lock", False):
                    self.exit_shop()
            else:
                self._shop_warp_lock = False

    def _draw_shop_door_markers(self):
        """Menggambar penanda lembut di pintu Warung Bolu (world) atau pintu keluar (shop)."""
        if not getattr(self, "shop_map", None):
            return
        font_tiny = self.fonts.get("tiny") or pygame.font.Font(None, 12)
        ticks = pygame.time.get_ticks()
        pulse = 0.5 + 0.5 * math.sin(ticks * 0.005)
        if getattr(self, "active_map_id", "world") == "world":
            door_cfg = getattr(self.map, "world_shop_door", {"trigger": [15, 43]})
            pos = tuple(door_cfg.get("trigger", (15, 43)))
            label = "Warung Bolu"
        else:
            poi = getattr(self.map, "shop_poi", {})
            pos = tuple(poi.get("exit_door", (14, 14)))
            label = "Keluar"
        wx, wy = self.map.world_to_px(pos)
        sx, sy = self.camera.world_to_screen(wx, wy)
        sz = max(8, int(round(self.map.cell_size * self.camera.zoom)))
        pad_r = pygame.Rect(int(sx - sz // 2), int(sy - sz // 2), sz, sz)
        glow = pygame.Surface((sz, sz), SRCALPHA)
        pygame.draw.rect(glow, (245, 195, 75, int(65 + pulse * 55)), glow.get_rect(), border_radius=4)
        pygame.draw.rect(glow, (215, 145, 35, 190), glow.get_rect(), width=2, border_radius=4)
        self.screen.blit(glow, pad_r.topleft)

        dist = abs(self.player.grid[0] - pos[0]) + abs(self.player.grid[1] - pos[1])
        if dist <= 5:
            lbl_s = font_tiny.render(label, True, (90, 50, 12))
            bw = lbl_s.get_width() + 12
            bh = lbl_s.get_height() + 4
            card = pygame.Surface((bw, bh), SRCALPHA)
            pygame.draw.rect(card, (255, 250, 236, 230), card.get_rect(), border_radius=4)
            pygame.draw.rect(card, (205, 145, 50), card.get_rect(), 1, border_radius=4)
            bx = int(sx - bw // 2)
            by = int(pad_r.top - bh - 4)
            self.screen.blit(card, (bx, by))
            self.screen.blit(lbl_s, (bx + 6, by + 2))

    def _draw_call_bubble(self):
        sx, sy = self.camera.world_to_screen(self.player.px, self.player.py)
        text = "Bolu!!"
        surf = self.fonts["bubble"].render(text, True, (20, 20, 26))
        pad_x, pad_y = 10, 6
        w = surf.get_width() + pad_x * 2
        h = surf.get_height() + pad_y * 2
        rect = pygame.Rect(0, 0, w, h)
        top_head_sy = sy + (self.map.cell_size * self.camera.zoom) / 2.0 - (32 * (self.map.cell_size / 16.0) * self.camera.zoom)
        rect.midbottom = (int(sx), int(top_head_sy - 4))
        pygame.draw.rect(self.screen, (255, 255, 255), rect, border_radius=4)
        pygame.draw.rect(self.screen, (30, 30, 40), rect, 1, border_radius=4)
        self.screen.blit(surf, (rect.x + pad_x, rect.y + pad_y))

    def _draw_stealth_badge(self):
        """Gambar lencana mengambang di atas kepala pemain saat bersembunyi di semak."""
        sx, sy = self.camera.world_to_screen(self.player.px, self.player.py)
        font = self.fonts.get("tiny") or pygame.font.Font(None, 13)
        text = "Sembunyi"
        surf = font.render(text, True, (245, 255, 240))
        pad_x, pad_y = 6, 2
        w = surf.get_width() + pad_x * 2
        h = surf.get_height() + pad_y * 2
        badge_rect = pygame.Rect(0, 0, w, h)
        top_head_sy = sy + (self.map.cell_size * self.camera.zoom) / 2.0 - (32 * (self.map.cell_size / 16.0) * self.camera.zoom)
        badge_rect.midbottom = (int(sx), int(top_head_sy - 4))
        bg_surf = pygame.Surface((w, h), SRCALPHA)
        pygame.draw.rect(bg_surf, (30, 90, 45, 215), bg_surf.get_rect(), border_radius=4)
        pygame.draw.rect(bg_surf, (110, 220, 140), bg_surf.get_rect(), 1, border_radius=4)
        self.screen.blit(bg_surf, badge_rect)
        self.screen.blit(surf, (badge_rect.x + pad_x, badge_rect.y + pad_y))

    def _draw_tower_portal(self):
        """Merender aura portal Menara Kuno (Abandoned Tower) di (38, 5)."""
        portal_pos = getattr(self.map, "boss_portal", {"x": 38, "y": 5})
        pt_x, pt_y = portal_pos.get("x", 38), portal_pos.get("y", 5)
        wx = pt_x * 16 + 8
        wy = pt_y * 16 + 8
        sx, sy = self.camera.world_to_screen(wx, wy)

        rune_count = len(getattr(self.player, "rune_keys", []))
        is_ready = rune_count >= 3

        ticks = pygame.time.get_ticks()
        pulse = (math.sin(ticks * 0.005) + 1.0) * 0.5
        radius = int(round((16 + pulse * 6) * self.camera.zoom))

        aura_surf = pygame.Surface((radius * 2 + 4, radius * 2 + 4), SRCALPHA)
        if is_ready:
            aura_color = (175, 70, 255, int(90 + pulse * 60))
            ring_color = (255, 225, 110, int(160 + pulse * 70))
        else:
            aura_color = (60, 120, 210, int(60 + pulse * 40))
            ring_color = (120, 180, 255, int(110 + pulse * 50))

        pygame.draw.circle(aura_surf, aura_color, (radius + 2, radius + 2), radius)
        pygame.draw.circle(aura_surf, ring_color, (radius + 2, radius + 2), radius, width=2)
        self.screen.blit(aura_surf, (int(sx - radius - 2), int(sy - radius - 2)))

        dx = abs(self.player.grid[0] - pt_x)
        dy = abs(self.player.grid[1] - pt_y)
        if max(dx, dy) <= 3:
            font = self.fonts.get("bubble", self.fonts.get("sm"))
            font_sub = self.fonts.get("tiny") or pygame.font.Font(None, 12)
            if is_ready:
                main_txt = "[E] Masuk Menara Kuno & Hadapi Boss Kage!"
                sub_txt = "3/3 Kunci Rune Terpasang • Portal Siap!"
                col = (255, 235, 140)
                border_col = (195, 120, 255)
                bg_col = (45, 20, 60, 235)
            else:
                main_txt = f"Gerbang Tersegel ({rune_count}/3 Kunci)"
                sub_txt = "Kumpulkan 3 Kunci Rune dari peti untuk membuka!"
                col = (220, 225, 235)
                border_col = (100, 150, 220)
                bg_col = (25, 35, 55, 230)

            t_surf = font.render(main_txt, True, col)
            s_surf = font_sub.render(sub_txt, True, (210, 200, 190))
            pad_x, pad_y = 12, 6
            bw = max(t_surf.get_width(), s_surf.get_width()) + pad_x * 2
            bh = t_surf.get_height() + s_surf.get_height() + pad_y * 2 + 2
            bx = int(sx - bw // 2)
            by = int(sy - radius - bh - 8)

            box_surf = pygame.Surface((bw, bh), SRCALPHA)
            pygame.draw.rect(box_surf, bg_col, box_surf.get_rect(), border_radius=6)
            pygame.draw.rect(box_surf, border_col, box_surf.get_rect(), 1, border_radius=6)
            self.screen.blit(box_surf, (bx, by))
            self.screen.blit(t_surf, (bx + (bw - t_surf.get_width()) // 2, by + pad_y))
            self.screen.blit(s_surf, (bx + (bw - s_surf.get_width()) // 2, by + pad_y + t_surf.get_height() + 2))

    def _draw_whistle_waves(self):
        """Menggambar cincin gelombang suara ekspansif saat siulan dibunyikan."""
        for wave in self.whistle_waves:
            wx, wy = wave["pos"]
            sx, sy = self.camera.world_to_screen(wx, wy)
            r = int(round(wave["radius"] * self.camera.zoom))
            if r <= 2:
                continue
            surf = pygame.Surface((r * 2 + 4, r * 2 + 4), SRCALPHA)
            alpha = wave.get("alpha", 180)
            color = (255, 230, 100, alpha)
            pygame.draw.circle(surf, color, (r + 2, r + 2), r, width=2)
            if r > 15:
                inner_r = max(2, r - int(12 * self.camera.zoom))
                inner_col = (255, 245, 180, int(alpha * 0.6))
                pygame.draw.circle(surf, inner_col, (r + 2, r + 2), inner_r, width=1)
            self.screen.blit(surf, (int(sx - r - 2), int(sy - r - 2)))

    def _draw_npc_speech_bubbles(self):
        """Menggambar balon dialog percakapan dan respon sensorik di atas kepala NPC."""
        for n in (self.npc, self.npc_kuro, self.npc_shiro):
            if n and getattr(n, "speech_bubble", None):
                sx, sy = self.camera.world_to_screen(n.px, n.py)
                font = self.fonts.get("bubble") or pygame.font.Font(None, 14)
                surf = font.render(n.speech_bubble, True, (35, 25, 20))
                pad_x, pad_y = 8, 4
                bw = surf.get_width() + pad_x * 2
                bh = surf.get_height() + pad_y * 2
                bx = int(sx - bw // 2)
                top_head_sy = sy + (self.map.cell_size * self.camera.zoom) / 2.0 - (32 * (self.map.cell_size / 16.0) * self.camera.zoom)
                by = int(top_head_sy - 6 - bh)
                b_surf = pygame.Surface((bw, bh), SRCALPHA)
                pygame.draw.rect(b_surf, (255, 253, 246, 235), b_surf.get_rect(), border_radius=5)
                pygame.draw.rect(b_surf, (200, 160, 110), b_surf.get_rect(), 1, border_radius=5)
                self.screen.blit(b_surf, (bx, by))
                self.screen.blit(surf, (bx + pad_x, by + pad_y))

    def _draw_ai_ticker_banner(self):
        """Menggambar banner notifikasi cerdas AI Ticker di bagian tengah atas layar dengan tema Cozy Warm Parchment."""
        if not self.ai_ticker_info or self.ai_ticker_info.get("timer", 0.0) <= 0:
            return

        w, h = self.screen.get_size()
        panel_w = self.camera.left_panel_w
        free_w = w - panel_w
        cx = panel_w + free_w // 2

        title = self.ai_ticker_info.get("title", "")
        detail = self.ai_ticker_info.get("detail", "")
        timer = self.ai_ticker_info.get("timer", 0.0)
        alpha = min(255, int(255 * (timer / 0.35))) if timer < 0.35 else 255

        font_t = self.fonts.get("bubble", self.fonts.get("sm"))
        font_d = self.fonts.get("tiny") or pygame.font.Font(None, 13)

        # Pilih aksen warna yang harmonis sesuai jenis notifikasi
        if "SOUND PERCEPT" in title:
            t_col = (30, 110, 175)
            accent_col = (50, 135, 205)
        elif "GERBANG TERKUNCI" in title:
            t_col = (185, 50, 35)
            accent_col = (215, 70, 50)
        elif "RESOLUTION" in title:
            t_col = (35, 125, 55)
            accent_col = (55, 155, 75)
        else:
            t_col = (155, 75, 15)
            accent_col = (205, 135, 25)

        t_surf = font_t.render(title, True, t_col)
        d_surf = font_d.render(detail, True, (65, 48, 36))

        pad_x, pad_y = 20, 9
        bw = max(t_surf.get_width(), d_surf.get_width()) + pad_x * 2 + 10
        bh = t_surf.get_height() + d_surf.get_height() + pad_y * 2 + 5
        bx = cx - bw // 2
        by = 16

        # Bayangan lembut (Drop shadow)
        shadow_surf = pygame.Surface((bw, bh), SRCALPHA)
        pygame.draw.rect(shadow_surf, (45, 35, 25, int(35 * (alpha / 255.0))), (0, 0, bw, bh), border_radius=10)
        self.screen.blit(shadow_surf, (bx + 2, by + 3))

        # Kartu utama tema Cozy Warm Parchment
        bg_surf = pygame.Surface((bw, bh), SRCALPHA)
        pygame.draw.rect(bg_surf, (255, 253, 248, min(246, alpha)), bg_surf.get_rect(), border_radius=10)
        # Garis aksen vertikal di tepi kiri banner
        pygame.draw.rect(bg_surf, (*accent_col[:3], alpha), pygame.Rect(5, 6, 4, bh - 12), border_radius=2)
        # Border ganda elegan
        pygame.draw.rect(bg_surf, (212, 186, 150, alpha), (0, 0, bw, bh), 2, border_radius=10)
        pygame.draw.rect(bg_surf, (255, 255, 255, min(200, alpha)), (1, 1, bw - 2, bh - 2), 1, border_radius=9)
        self.screen.blit(bg_surf, (bx, by))

        if alpha < 255:
            t_surf.set_alpha(alpha)
            d_surf.set_alpha(alpha)

        self.screen.blit(t_surf, (bx + pad_x + 6, by + pad_y))
        self.screen.blit(d_surf, (bx + pad_x + 6, by + pad_y + t_surf.get_height() + 4))

    def _trigger_whistle(self):
        """Picu peluit / pancingan suara Bolu (Whistle Mechanic [SPASI] - plan_dev.md Section 4.2)."""
        self.player.show_call_bubble()
        # Efek visual cincin audio yang melebar
        self.whistle_waves.append({
            "pos": (self.player.px, self.player.py),
            "radius": 12.0,
            "max_radius": float(config.WHISTLE_RADIUS) * config.TILE_SIZE,
            "speed": 240.0,
            "alpha": 220,
        })
        if hasattr(self, "audio") and hasattr(self.audio, "play_chest_prompt"):
            self.audio.play_chest_prompt()

        heard_count = 0
        all_npcs = [getattr(self, "npc", None), getattr(self, "npc_kuro", None), getattr(self, "npc_shiro", None)]
        for n in all_npcs:
            if n and hasattr(n, "on_noise_heard"):
                if n.on_noise_heard(self.player.grid):
                    heard_count += 1

        if heard_count > 0:
            self.refresh_search_focus(force=True)
            self.ai_ticker_info = {
                "title": f"[SOUND PERCEPT] Siulan Bolu Didengar ({heard_count} NPC Menyelidiki)!",
                "detail": "Stimulus audio memicu peralihan state NPC ke INVESTIGATING (5.0s) menuju titik siulan.",
                "timer": 3.8,
            }
        else:
            self.ai_ticker_info = {
                "title": f"[SOUND PERCEPT] Siulan Bolu Berbunyi -> Tidak ada NPC dalam jangkauan dengar ({config.WHISTLE_RADIUS} ubin).",
                "detail": "Suara peluit tidak mencapai radius pendengaran NPC di sekeliling peta.",
                "timer": 2.5,
            }

    def _trigger_chase(self):
        """Callback dari tombol Panggil NPC di tab companion."""
        self._trigger_whistle()

    def _interact_tower_portal(self):
        """Interaksi dengan Portal Menara Kuno (Abandoned Tower) menuju Boss Battle."""
        rune_count = len(getattr(self.player, "rune_keys", []))
        if rune_count < 3:
            needed = 3 - rune_count
            self.ai_ticker_info = {
                "title": f"[GERBANG TERKUNCI] Butuh 3 Kunci Rune ({rune_count}/3 Terkumpul)!",
                "detail": f"Buka {needed} peti harta lagi di penjuru peta untuk melengkapi segel Portal Menara Kuno.",
                "timer": 4.0,
            }
            if hasattr(self, "audio") and hasattr(self.audio, "play_chest_prompt"):
                self.audio.play_chest_prompt()
            return

        # Jika sudah memiliki 3 kunci, buktikan klausa logika KB (Resolution Refutation)
        proved, steps, summary = False, [], None
        if hasattr(self, "inter_npc_manager") and self.inter_npc_manager:
            proved, steps, summary = self.inter_npc_manager.can_open_portal()

        self.ai_ticker_info = {
            "title": "[KB RESOLUTION] HasKey_A & HasKey_B & HasKey_C => PortalActive [TERBUKTI!]",
            "detail": "Segel gerbang Menara Kuno terbuka! Memasuki pertarungan menghadapi Boss Kage!",
            "timer": 4.5,
        }
        # Masuk fase Pre-Battle Boss Kage (bisa atur kesulitan di Tab 05-06 sebelum duel)
        self.enter_boss_pre_battle()

    # =========================================================================
    # MATERI 09: JEMBATAN ANTARPULAU AMBRUK & BAYESIAN BELIEF UPDATE
    # =========================================================================

    def _sync_bridge_walkability(self) -> None:
        eng = getattr(self, "bridge_uncertainty", None)
        risky_map = getattr(self.map, "risky_bridges", {})
        if not eng or not risky_map:
            return
        dyn = getattr(self.map, "dynamic_blocked_set", None)
        if dyn is None:
            dyn = set()
            self.map.dynamic_blocked_set = dyn

        changed = False
        for key, b_info in risky_map.items():
            tiles = b_info.get("tiles", [])
            if not tiles:
                continue
            tile_set = set(tiles)
            exits = b_info.get("safe_exits", ((22, 6), (28, 6)))
            is_collapsed = eng.bridges.get(key, {}).get("collapsed", False)
            if is_collapsed:
                if not tile_set.issubset(dyn):
                    dyn.update(tile_set)
                    changed = True
                for npc_obj in (getattr(self, "npc", None), getattr(self, "npc_kuro", None), getattr(self, "npc_shiro", None)):
                    if npc_obj and tuple(npc_obj.grid) in tile_set:
                        nx, ny = npc_obj.grid
                        safe_g = min(exits, key=lambda e: abs(e[0] - nx) + abs(e[1] - ny))
                        npc_obj.grid = safe_g
                        wx, wy = self.map.world_to_px(safe_g)
                        npc_obj.px, npc_obj.py = wx, wy
                        npc_obj.moving = False
                        npc_obj.path = []
                        changed = True
            else:
                if dyn & tile_set:
                    dyn.difference_update(tile_set)
                    changed = True

        if changed and hasattr(self, "refresh_search_focus"):
            self.refresh_search_focus(force=True)

    def _check_upper_bridge_crossing(self) -> None:
        eng = getattr(self, "bridge_uncertainty", None)
        risky_map = getattr(self.map, "risky_bridges", {})
        if not eng or not risky_map or not getattr(self, "player", None) or self.player.moving:
            return

        pg = tuple(self.player.grid)
        # Auto-pilih jembatan terdekat di Tab 7 jika Bolu mendekat
        best_key = None
        best_dist = 999
        for key, b_info in risky_map.items():
            for t in b_info.get("tiles", []):
                d = abs(pg[0] - t[0]) + abs(pg[1] - t[1])
                if d < best_dist:
                    best_dist = d
                    best_key = key
        if best_key and best_dist <= 4:
            eng.select_bridge(best_key)

        for key, b_info in risky_map.items():
            tiles = b_info.get("tiles", [])
            if pg not in set(tiles):
                continue
            if eng.bridges.get(key, {}).get("collapsed", False):
                continue
            res = eng.try_cross_bridge(key)
            if not res.get("collapsed"):
                return

            self._sync_bridge_walkability()
            if hasattr(self, "overlay") and hasattr(self.overlay, "nav_rail"):
                self.overlay.nav_rail.set_badge(6, active=True)
            exits = b_info.get("safe_exits", ((22, 6), (28, 6)))
            safe_exit = min(exits, key=lambda e: abs(e[0] - pg[0]) + abs(e[1] - pg[1]))
            self.player.grid = safe_exit
            wx, wy = self.map.world_to_px(safe_exit)
            self.player.px, self.player.py = wx, wy
            self.player.moving = False
            self.player.path = []

            loss_msg = ""
            if getattr(self.player, "persistent_potions", 0) > 0:
                self.player.persistent_potions -= 1
                inv = getattr(self.player, "inventory", [])
                if "Ramuan" in inv:
                    inv.remove("Ramuan")
                loss_msg = "1 Ramuan hanyut terbawa arus!"
            else:
                inv = getattr(self.player, "inventory", [])
                non_key_idx = next((i for i, it in enumerate(inv) if "kunci" not in str(it).lower() and "rune" not in str(it).lower()), None)
                if non_key_idx is not None:
                    lost_item = inv.pop(non_key_idx)
                    loss_msg = f"Item '{lost_item}' hanyut terbawa arus!"
                else:
                    self.player.persistent_hp = max(1, self.player.persistent_hp - 10)
                    loss_msg = "Bolu terjatuh ke tepi (-10 HP)!"

            if hasattr(self, "audio") and self.audio and hasattr(self.audio, "play_reroll"):
                self.audio.play_reroll()

            b_label = b_info.get("label", "Jembatan").upper()
            self.ai_ticker_info = {
                "title": f"[M9: {b_label} AMBRUK!] Arus deras memutus jembatan!",
                "detail": f"{loss_msg} Memutar lewat pulau tengah (Kunci Rune tetap aman).",
                "timer": 5.5,
            }
            return

    def _update_bridge_uncertainty(self, dt: float) -> None:
        eng = getattr(self, "bridge_uncertainty", None)
        if not eng:
            return
        self._sync_bridge_walkability()
        self._check_upper_bridge_crossing()

        if eng.weather_state != "HUJAN":
            return
        sw, sh = self.screen.get_size()
        drops = getattr(self, "_rain_drops", None)
        if drops is None:
            drops = [
                {
                    "x": random.uniform(0, max(1, sw)),
                    "y": random.uniform(0, max(1, sh)),
                    "speed": random.uniform(620.0, 920.0) if i < 65 else random.uniform(440.0, 620.0),
                    "len": random.uniform(14.0, 22.0) if i < 65 else random.uniform(8.0, 14.0),
                    "fg": i < 65,
                }
                for i in range(125)
            ]
            self._rain_drops = drops
        for d in drops:
            d["x"] -= d["speed"] * 0.25 * dt
            d["y"] += d["speed"] * dt
            if d["y"] > sh + 24 or d["x"] < -24:
                d["x"] = random.uniform(-20, sw + 120)
                d["y"] = random.uniform(-45, -5)

        splashes = getattr(self, "_rain_splashes", None)
        if splashes is None:
            splashes = [
                {
                    "x": random.uniform(0, max(1, sw)),
                    "y": random.uniform(0, max(1, sh)),
                    "t": random.uniform(0.0, 0.45),
                    "max_t": 0.45,
                }
                for _ in range(18)
            ]
            self._rain_splashes = splashes
        for sp in splashes:
            sp["t"] += dt
            if sp["t"] >= sp["max_t"]:
                sp["x"] = random.uniform(40, max(41, sw - 20))
                sp["y"] = random.uniform(40, max(41, sh - 20))
                sp["t"] = 0.0

    def _draw_bridge_uncertainty_overlay(self) -> None:
        eng = getattr(self, "bridge_uncertainty", None)
        risky_map = getattr(self.map, "risky_bridges", {})
        if not eng or not risky_map:
            return

        sw, sh = self.screen.get_size()
        zoom = self.camera.zoom
        sz = max(4, int(round(self.map.cell_size * zoom)))
        ticks = pygame.time.get_ticks()

        # 1. Efek hujan deras dua lapis + riak percikan air + tint badai sejuk
        if eng.weather_state == "HUJAN":
            tint = getattr(self, "_rain_tint_surf", None)
            if tint is None or tint.get_size() != (sw, sh):
                tint = pygame.Surface((sw, sh), SRCALPHA)
                tint.fill((14, 24, 48, 64))
                self._rain_tint_surf = tint
            self.screen.blit(tint, (0, 0))

            drops = getattr(self, "_rain_drops", None)
            splashes = getattr(self, "_rain_splashes", None)
            if drops or splashes:
                rain_surf = pygame.Surface((sw, sh), SRCALPHA)
                if drops:
                    for d in drops:
                        x1, y1, ln = int(d["x"]), int(d["y"]), d["len"]
                        if d.get("fg"):
                            col = (210, 232, 255, 165)
                            w_line = 2
                        else:
                            col = (175, 205, 245, 95)
                            w_line = 1
                        pygame.draw.line(rain_surf, col, (x1, y1), (int(x1 - ln * 0.25), int(y1 + ln)), w_line)
                if splashes:
                    for sp in splashes:
                        p = sp["t"] / max(0.01, sp["max_t"])
                        rx = int(4 + p * 8)
                        ry = int(2 + p * 3)
                        al = int(125 * (1.0 - p))
                        pygame.draw.ellipse(rain_surf, (205, 232, 255, al), pygame.Rect(int(sp["x"]) - rx, int(sp["y"]) - ry, rx * 2, ry * 2), 1)
                self.screen.blit(rain_surf, (0, 0))

        # 2. Visual & Badge Saran Memutar untuk setiap jembatan berisiko (Atas, Kiri, Bawah)
        font_tiny = self.fonts.get("tiny") or pygame.font.Font(None, 13)
        pulse = 0.5 + 0.5 * math.sin(ticks * 0.005)

        for key, b_info in risky_map.items():
            tiles = b_info.get("tiles", [])
            if not tiles:
                continue
            b_state = eng.bridges.get(key, {})
            post = b_state.get("posterior", 0.1)
            status = eng.get_bridge_status(key)
            exp = eng.get_expected_cost_comparison(key)
            rec_detour = exp["recommend_detour"]

            if status == "AMBRUK":
                for gx, gy in tiles:
                    wx, wy = self.map.world_to_px((gx, gy))
                    sx, sy = self.camera.world_to_screen(wx, wy)
                    rect = pygame.Rect(int(sx - sz // 2), int(sy - sz // 2), sz, sz)
                    fill_s = pygame.Surface((sz, sz), SRCALPHA)
                    fill_s.fill((28, 78, 128, 175))
                    self.screen.blit(fill_s, rect.topleft)
                    pygame.draw.rect(self.screen, (198, 52, 48), rect, 1)
                    pad = max(3, sz // 5)
                    pygame.draw.line(self.screen, (235, 72, 65), (rect.x + pad, rect.y + pad), (rect.right - pad, rect.bottom - pad), 2)
                    pygame.draw.line(self.screen, (235, 72, 65), (rect.right - pad, rect.y + pad), (rect.x + pad, rect.bottom - pad), 2)
            elif status == "RAWAN" or eng.weather_state == "HUJAN":
                alpha_fill = int(42 + 34 * pulse) if status == "RAWAN" else 26
                col_border = (218, 115, 28) if status == "RAWAN" else (65, 145, 215)
                col_fill = (245, 155, 45, alpha_fill) if status == "RAWAN" else (95, 175, 245, alpha_fill)
                for gx, gy in tiles:
                    wx, wy = self.map.world_to_px((gx, gy))
                    sx, sy = self.camera.world_to_screen(wx, wy)
                    rect = pygame.Rect(int(sx - sz // 2), int(sy - sz // 2), sz, sz)
                    fill_s = pygame.Surface((sz, sz), SRCALPHA)
                    fill_s.fill(col_fill)
                    self.screen.blit(fill_s, rect.topleft)
                    pygame.draw.rect(self.screen, col_border, rect, 1)

            if eng.weather_state == "HUJAN" or status != "UTUH":
                mid_tile = tiles[len(tiles) // 2]
                wx, wy = self.map.world_to_px(mid_tile)
                sx, sy = self.camera.world_to_screen(wx, wy)
                if status == "AMBRUK":
                    b_txt = "AMBRUK • Memutar Lewat Tengah"
                    b_bg, b_fg, b_bd = (252, 232, 230), (185, 42, 38), (195, 58, 52)
                elif rec_detour:
                    b_txt = f"RAWAN {post * 100:.0f}% • Disarankan Memutar"
                    b_bg, b_fg, b_bd = (255, 242, 214), (175, 82, 14), (210, 115, 28)
                else:
                    b_txt = f"P(Ambruk) {post * 100:.0f}% • Aman"
                    b_bg, b_fg, b_bd = (235, 244, 254), (35, 95, 165), (70, 140, 210)
                tw, th = font_tiny.size(b_txt)
                pill = pygame.Rect(int(sx) - (tw + 14) // 2, int(sy) - sz // 2 - th - 10, tw + 14, th + 6)
                pygame.draw.rect(self.screen, b_bg, pill, border_radius=6)
                pygame.draw.rect(self.screen, b_bd, pill, 1, border_radius=6)
                self.screen.blit(font_tiny.render(b_txt, True, b_fg), (pill.x + 7, pill.y + 3))

    # =========================================================================
    # KLIK-UNTUK-INSPEKSI ELEMEN MAP (O(1) SAAT KLIK, NOL BEBAN IDLE)
    # =========================================================================

    def _get_layer3_lookup(self) -> Dict[Tuple[int, int], Tuple[str, int, int]]:
        """Cache peta (gx, gy) -> (src, atlas_x, atlas_y) dari layer objek teratas (ordered_layers[-1])."""
        cache = getattr(self, "_layer3_lookup_cache", None)
        if cache is not None:
            return cache
        lookup: Dict[Tuple[int, int], Tuple[str, int, int]] = {}
        skip_tokens = ("wood_bridge", "tilled_dirt", "grass.png", "water.png")

        for src_dict in (getattr(self.map, "decorations", {}), getattr(self.map, "obstacles", {})):
            for pos, val in src_dict.items():
                if isinstance(val, tuple) and len(val) >= 3 and val[0]:
                    if not any(tk in val[0].lower() for tk in skip_tokens):
                        lookup[pos] = (val[0], int(val[1]), int(val[2]))

        ordered = getattr(self.map, "ordered_layers", [])
        if ordered:
            for pos, val in ordered[-1]:
                if isinstance(val, tuple) and len(val) >= 3 and val[0]:
                    if not any(tk in val[0].lower() for tk in skip_tokens):
                        lookup[pos] = (val[0], int(val[1]), int(val[2]))

        self._layer3_lookup_cache = lookup
        return lookup

    def _object_group_key(self, src: str, ax: int, ay: int) -> str:
        """Kunci grup objek agar BFS hanya menyatukan ubin dari benda yang sama."""
        s = src.lower()
        if "ext_10a" in s:
            if ax == 7 and ay in (9, 10):
                return "ext_lamp"
            if ax in (9, 10) and ay in (9, 10):
                return "ext_tree_2x2"
            if ax == 11 and ay in (9, 10):
                return "ext_tree_1x2"
            return "ext_building"
        if "objects.png" in s:
            if ax in (3, 4) and ay in (3, 4):
                return "obj_table"
            if ax == 3 and ay == 0:
                return "obj_sign"
            return f"obj_{ax}_{ay}"
        if "basic_grass_biom_things" in s:
            if ay <= 1 and ax <= 4:
                return "bio_tree"
            return "bio_prop"
        return s

    def _collect_connected_same_src(
        self, start: Tuple[int, int], target_key: str, lookup: Dict[Tuple[int, int], Tuple[str, int, int]], max_tiles: int = 80
    ) -> List[Tuple[int, int]]:
        """Mengumpulkan seluruh ubin terhubung milik satu objek yang sama (BFS cepat saat klik)."""
        from collections import deque

        visited = {start}
        q = deque([start])
        while q and len(visited) < max_tiles:
            cx, cy = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = (cx + dx, cy + dy)
                if nb in visited:
                    continue
                meta = lookup.get(nb)
                if meta and self._object_group_key(meta[0], meta[1], meta[2]) == target_key:
                    visited.add(nb)
                    q.append(nb)
        return list(visited)

    def _classify_layer3_object(self, src: str, ax: int, ay: int) -> Tuple[str, str, str, Tuple[int, int, int]]:
        """Mengembalikan (badge, title, detail, color) yang spesifik sesuai aset & koordinat atlas."""
        s = src.lower()
        if "abandoned tower" in s:
            return ("BANGUNAN", "Menara Kuno (Sarang Boss)", "Markas Boss Kage (Obstacle): masuk lewat portal depan dengan 3 Kunci Rune.", (135, 70, 195))
        if "clock tower" in s:
            return ("BANGUNAN", "Menara Jam", "Bangunan menara (Obstacle): memblokir rute Pathfinding A* & UCS.", (175, 80, 60))
        if "mansion" in s:
            return ("BANGUNAN", "Mansion", "Bangunan besar (Obstacle): tidak dapat dilewati Player maupun NPC.", (175, 80, 60))
        if "merchant house" in s:
            return ("BANGUNAN", "Rumah Pedagang", "Bangunan desa (Obstacle): tidak dapat dilewati Player maupun NPC.", (175, 80, 60))
        if "painters house" in s:
            return ("BANGUNAN", "Rumah Pelukis", "Bangunan desa (Obstacle): tidak dapat dilewati Player maupun NPC.", (175, 80, 60))
        if "workshop house" in s:
            return ("BANGUNAN", "Bengkel / Workshop", "Bangunan desa (Obstacle): tidak dapat dilewati Player maupun NPC.", (175, 80, 60))
        if "chicken_house" in s:
            return ("BANGUNAN", "Kandang Ayam", "Kandang desa (Obstacle): memblokir rute Pathfinding.", (175, 80, 60))
        if "ext_10a" in s:
            if ax == 7 and ay in (9, 10):
                return ("DEKORASI", "Lampu Taman (1x2)", "Lampu penerangan desa (Obstacle): memblokir jalur Pathfinding.", (195, 135, 35))
            if ax in (9, 10) and ay in (9, 10):
                return ("POHON", "Pohon Rindang (2x2)", "Obstacle alami: 4 ubin pohon ini diblokir di Pathfinding A* & UCS.", (45, 145, 75))
            if ax == 11 and ay in (9, 10):
                return ("POHON", "Pohon Ramping (1x2)", "Obstacle alami: 2 ubin pohon ini diblokir di Pathfinding A* & UCS.", (45, 145, 75))
            return ("BANGUNAN", "Bangunan Desa", "Struktur bangunan (Obstacle): diblokir di grid Pathfinding.", (175, 80, 60))
        if "fences" in s:
            return ("PAGAR", "Pagar Kayu", "Pembatas jalan (Obstacle): menghalangi jalur Player & NPC.", (165, 105, 45))
        if "hills" in s:
            return ("TEBING", "Tebing / Bukit", "Kontur tinggi (Obstacle): membatasi area dataran.", (155, 100, 55))
        if "basic_grass_biom_things" in s:
            if ay <= 1 and ax <= 4:
                return ("POHON", "Pohon", "Obstacle alami: diblokir di grid Pathfinding A* & UCS.", (45, 145, 75))
            return ("OBJEK", "Batu / Tunggul / Dekorasi", "Objek alam di peta (Obstacle bila tidak bisa dilewati).", (140, 110, 80))
        if "objects.png" in s:
            if ax in (3, 4) and ay in (3, 4):
                return ("OBJEK", "Meja Kayu (2x2)", "Meja taman di tengah pulau (Obstacle): tidak bisa dilewati.", (155, 100, 50))
            if ax == 3 and ay == 0:
                return ("OBJEK", "Papan Petunjuk", "Penanda jalan di pulau.", (155, 105, 55))
            return ("DEKORASI", "Properti Desa", "Objek dekorasi peta.", (145, 115, 65))
        return ("OBJEK", "Objek Peta", "Elemen lingkungan pada peta.", (145, 115, 65))

    def _handle_map_inspect_click(self, pos: Tuple[int, int]):
        """Mengidentifikasi objek utuh (multi-ubin) atau terrain pada peta yang diklik kiri."""
        if getattr(self, "gacha_active", False) or getattr(self, "gacha_showcase", None):
            return
        wx = (pos[0] - self.camera.offset_x) / max(0.01, self.camera.zoom)
        wy = (pos[1] - self.camera.offset_y) / max(0.01, self.camera.zoom)
        gx = int(wx // self.map.cell_size)
        gy = int(wy // self.map.cell_size)
        if not (0 <= gx < self.map.width and 0 <= gy < self.map.height):
            self.inspected_tile = None
            return
        grid_pos = (gx, gy)
        cur = getattr(self, "inspected_tile", None)
        if cur and grid_pos in cur.get("tiles", [cur.get("pos")]):
            self.inspected_tile = None
            return

        tiles = [grid_pos]
        if grid_pos == self.player.grid:
            hidden_note = " (Tersembunyi di semak)" if getattr(self.player, "is_hidden", False) else ""
            info = ("PLAYER", f"Bolu (Hero){hidden_note}", "Karakter utama: gerakkan dengan WASD/Panah.", (55, 145, 90))
        else:
            cand_hit = None
            if getattr(self, "active_map_id", "world") == "world":
                for ent in getattr(self, "world_shop_candidates", {}).values():
                    if ent.visible and ent.grid == grid_pos:
                        cand_hit = ent
                        break
            if cand_hit:
                if hasattr(self, "persona_manager") and self.persona_manager:
                    self.persona_manager.active_npc_id = cand_hit.npc_id
                dist_c = abs(self.player.grid[0] - cand_hit.grid[0]) + abs(self.player.grid[1] - cand_hit.grid[1])
                if dist_c <= 3:
                    self.chat_target_npc_id = cand_hit.npc_id
                    self.chat_input_active = True
                    self.chat_input_text = ""
                    self.inspected_tile = None
                    return
                info = ("KANDIDAT M10", f"{cand_hit.name} ({cand_hit.role_label})", "Dekati (<=2 ubin) lalu tekan [C] untuk mengobrol & merekrut.", (45, 125, 195))
                self.inspected_tile = {"pos": grid_pos, "tiles": [grid_pos], "badge": info[0], "title": info[1], "detail": info[2], "color": info[3]}
                return

            cust_hit = None
            if getattr(self, "active_map_id", "world") == "world":
                for ent in getattr(self, "world_shop_customers", {}).values():
                    if ent.visible and ent.grid == grid_pos:
                        cust_hit = ent
                        break
            if cust_hit:
                info = ("WARGA / PEMBELI", f"{cust_hit.name} ({cust_hit.role_label})", cust_hit.speech_bubble or "Calon pembeli Warung Bolu.", (42, 138, 76))
                self.inspected_tile = {"pos": grid_pos, "tiles": [grid_pos], "badge": info[0], "title": info[1], "detail": info[2], "color": info[3]}
                return

            npc_hit = next(
                (n for n in (getattr(self, "npc", None), getattr(self, "npc_kuro", None), getattr(self, "npc_shiro", None)) if n and n.grid == grid_pos),
                None,
            )
            if npc_hit:
                st = "Mengejar Bolu!" if npc_hit.chasing else ("Investigasi Suara" if getattr(npc_hit, "investigating", False) else "Patroli Rute A*/UCS")
                info = ("NPC AI", npc_hit.name, f"Status: {st} | Sentuh untuk Pre-Battle.", (205, 115, 30))
            else:
                chest_hit = next((c for c in getattr(self, "chests", []) if tuple(c["pos"]) == grid_pos), None)
                portal = getattr(self.map, "boss_portal", {"x": 38, "y": 5})
                portal_pos = (portal.get("x", 38), portal.get("y", 5))
                if chest_hit:
                    opened = chest_hit.get("opened", False)
                    info = (
                        "PETI",
                        f"Peti Harta ({'Terbuka' if opened else 'Tersegel'})",
                        "Sudah diambil." if opened else "Dekati & tekan [E] untuk gacha + trigger KB & PDDL.",
                        (195, 135, 30),
                    )
                elif grid_pos == portal_pos:
                    rk = len(getattr(self.player, "rune_keys", []))
                    info = ("BOSS PORTAL", "Portal Menara Kuno", f"Butuh 3 Kunci Rune (Saat ini: {rk}/3) untuk lawan Boss Kage.", (135, 70, 195))
                elif any(grid_pos in b_info.get("tiles", []) for b_info in getattr(self.map, "risky_bridges", {}).values()):
                    matched_key, matched_info = next(
                        (k, v) for k, v in self.map.risky_bridges.items() if grid_pos in v.get("tiles", [])
                    )
                    tiles = list(matched_info.get("tiles", []))
                    eng = getattr(self, "bridge_uncertainty", None)
                    if eng:
                        eng.select_bridge(matched_key)
                        exp = eng.get_expected_cost_comparison(matched_key)
                        st = eng.get_bridge_status(matched_key)
                        b_state = eng.bridges.get(matched_key, {})
                        col = (195, 52, 48) if st == "AMBRUK" else ((185, 95, 20) if st == "RAWAN" else (45, 125, 195))
                        info = (
                            "JEMBATAN M9",
                            f"{matched_info.get('label', 'Jembatan')} ({st})",
                            f"P(Ambruk): {b_state.get('posterior', 0.1) * 100:.1f}% | Entropi: {eng.get_entropy(matched_key):.2f} bit | {exp['recommend_text']}.",
                            col,
                        )
                    else:
                        info = ("JEMBATAN", matched_info.get("label", "Jembatan"), "Jalur pintas antarpulau.", (155, 105, 45))
                elif grid_pos in getattr(self.map, "bridge_set", set()):
                    info = ("JEMBATAN AMAN", "Jembatan Pulau Tengah", "Jalur memutar aman (0% risiko ambruk).", (45, 145, 75))
                elif self.map.is_bush(grid_pos):
                    info = ("STEALTH", "Semak Persembunyian", "Bolu tak terlihat NPC dari jarak > 1 ubin saat di sini.", (45, 145, 75))
                else:
                    # Cek Pohon 2x2 (trees / trees_pink) dan Pohon 1x2 (trees_small)
                    fol = getattr(self.map, "foliage", {}) or {}
                    tree_tiles = None
                    for tx, ty in fol.get("trees", []) + fol.get("trees_pink", []):
                        box = [(tx, ty), (tx + 1, ty), (tx, ty + 1), (tx + 1, ty + 1)]
                        if grid_pos in box:
                            tree_tiles = box
                            break
                    if not tree_tiles:
                        for tx, ty in fol.get("trees_small", []):
                            box = [(tx, ty), (tx, ty + 1)]
                            if grid_pos in box:
                                tree_tiles = box
                                break

                    if tree_tiles:
                        tiles = tree_tiles
                        sz_lbl = "2x2" if len(tree_tiles) == 4 else "1x2"
                        info = ("POHON", f"Pohon ({sz_lbl})", f"Obstacle alami ({len(tree_tiles)} ubin): diblokir di grid Pathfinding A* & UCS.", (45, 145, 75))
                    else:
                        l3 = self._get_layer3_lookup()
                        if grid_pos in l3:
                            src, ax, ay = l3[grid_pos]
                            info = self._classify_layer3_object(src, ax, ay)
                            g_key = self._object_group_key(src, ax, ay)
                            tiles = self._collect_connected_same_src(grid_pos, g_key, l3)
                        elif grid_pos in self.map.water and grid_pos not in getattr(self.map, "bridge_set", set()):
                            info = ("AIR", "Sungai / Perairan", "Rintangan alami: tidak dapat dilewati Player & NPC.", (45, 130, 195))
                        elif grid_pos in self.map.obstacle_set or not self.map.is_walkable(grid_pos):
                            info = ("OBSTACLE", "Rintangan Peta", "Ubin diblokir pada grid Pathfinding A* & UCS.", (185, 65, 65))
                        elif grid_pos in getattr(self.map, "bridge_set", set()):
                            info = ("JEMBATAN", "Jembatan Kayu", "Jalur penyeberangan sungai (Walkable, Cost: 2.0).", (155, 105, 55))
                        elif self.map.is_dirt_road(grid_pos):
                            info = ("COST 1.0", "Jalan Tanah", "Terrain Cost: 1.0 (Jalur prioritas tercepat bagi A*).", (165, 115, 45))
                        else:
                            info = ("COST 2.0", "Padang Rumput", "Terrain Cost: 2.0 (2x lebih berat dari jalan tanah di A*).", (75, 145, 75))

        self.inspected_tile = {
            "pos": grid_pos,
            "tiles": tiles,
            "badge": info[0],
            "title": info[1],
            "detail": info[2],
            "color": info[3],
        }

    def _draw_inspected_tile_popup(self):
        """Merender highlight objek utuh (seluruh ubin terhubung) & kartu info di atasnya."""
        info = getattr(self, "inspected_tile", None)
        if not info:
            return
        tiles = info.get("tiles") or [info["pos"]]
        tiles_set = set(tiles)
        zoom = self.camera.zoom
        sz = max(8, int(round(self.map.cell_size * zoom)))
        col = info["color"]

        # Hitung bounding box objek & gambar highlight menyatu (hanya garis tepi luar)
        min_x = min_y = 10**9
        max_x = max_y = -10**9
        hl = pygame.Surface((sz, sz), SRCALPHA)
        hl.fill((*col, 50))
        for tg in tiles:
            wx, wy = self.map.world_to_px(tg)
            sx, sy = self.camera.world_to_screen(wx, wy)
            rx, ry = int(sx - sz // 2), int(sy - sz // 2)
            self.screen.blit(hl, (rx, ry))
            min_x = min(min_x, rx)
            min_y = min(min_y, ry)
            max_x = max(max_x, rx + sz)
            max_y = max(max_y, ry + sz)
            gx, gy = tg
            if (gx, gy - 1) not in tiles_set:
                pygame.draw.line(self.screen, col, (rx, ry), (rx + sz, ry), 2)
            if (gx, gy + 1) not in tiles_set:
                pygame.draw.line(self.screen, col, (rx, ry + sz), (rx + sz, ry + sz), 2)
            if (gx - 1, gy) not in tiles_set:
                pygame.draw.line(self.screen, col, (rx, ry), (rx, ry + sz), 2)
            if (gx + 1, gy) not in tiles_set:
                pygame.draw.line(self.screen, col, (rx + sz, ry), (rx + sz, ry + sz), 2)

        font_tiny = self.fonts.get("tiny") or pygame.font.Font(None, 13)
        font_sm = self.fonts.get("sm") or pygame.font.Font(None, 16)
        b_surf = font_tiny.render(f"[{info['badge']}]", True, col)
        t_surf = font_sm.render(info["title"], True, (42, 32, 24))
        d_surf = font_tiny.render(info["detail"], True, (95, 80, 68))

        pad_x, pad_y = 10, 7
        cw = max(b_surf.get_width() + t_surf.get_width() + 26, d_surf.get_width() + pad_x * 2)
        ch = 44
        sw, sh = self.screen.get_size()
        left_w = self.camera.left_panel_w
        obj_cx = (min_x + max_x) // 2
        cx = max(left_w + 8, min(sw - cw - 8, obj_cx - cw // 2))
        cy = min_y - ch - 8
        if cy < 8:
            cy = min(sh - ch - 8, max_y + 8)
        card_r = pygame.Rect(cx, cy, cw, ch)

        card = pygame.Surface((cw, ch), SRCALPHA)
        pygame.draw.rect(card, (255, 253, 248, 246), card.get_rect(), border_radius=8)
        pygame.draw.rect(card, col, card.get_rect(), 2, border_radius=8)
        self.screen.blit(card, card_r.topleft)
        self.screen.blit(b_surf, (card_r.x + pad_x, card_r.y + pad_y))
        self.screen.blit(t_surf, (card_r.x + pad_x + b_surf.get_width() + 6, card_r.y + pad_y - 2))
        self.screen.blit(d_surf, (card_r.x + pad_x, card_r.y + pad_y + 17))

    # =========================================================================
    # MATERI 10 & 11: KANDIDAT WARGA, BUBBLE CHAT LLM & INTERIOR WARUNG
    # =========================================================================

    def _spawn_world_shop_candidates(self) -> None:
        from ..world.shop_npc_entity import ShopNPCEntity

        self.world_shop_candidates = {}
        self.world_shop_customers = {}
        pam = getattr(self, "persona_manager", None)
        if not pam:
            return
        door_cfg = getattr(self.world_map, "world_shop_door", {"trigger": [15, 43]})
        door_trig = tuple(door_cfg.get("trigger", (15, 43)))

        for nid, prof in pam.profiles.items():
            spawn = tuple(prof.get("spawn_world", (19, 43)))
            ent = ShopNPCEntity(
                npc_id=nid,
                name=prof["name"],
                role_label=prof.get("title", "Warga"),
                map_data=self.world_map,
                spawn_grid=spawn,
                sprite_rel_dir=prof["sprite_dir"],
                kind="CANDIDATE",
                wander_enabled=True,
                wander_radius=10,
                roam_anywhere=True,
            )
            ent.set_speech(prof.get("greeting", "Halo!"), 9999.0)
            self.world_shop_candidates[nid] = ent

        for cprof in getattr(pam, "customer_profiles", []):
            cid = cprof["id"]
            cspawn = tuple(cprof.get("spawn_world", (26, 44)))
            cent = ShopNPCEntity(
                npc_id=cid,
                name=cprof["name"],
                role_label=cprof.get("title", "Pembeli"),
                map_data=self.world_map,
                spawn_grid=cspawn,
                sprite_rel_dir=cprof["sprite_dir"],
                kind="CUSTOMER",
                wander_enabled=True,
                wander_radius=12,
                roam_anywhere=True,
                shop_door_target=door_trig,
                visit_shop_chance=0.40,
            )
            cent.set_speech(cprof.get("world_chatter", "Sedang melihat-lihat barang Warung Bolu!"), 9999.0)
            self.world_shop_customers[cid] = cent

        # Arahkan 1 warga selatan (cleric) langsung berjalan ke Warung Bolu agar langsung terlihat hidup
        cleric_ent = self.world_shop_customers.get("cleric")
        if cleric_ent and cleric_ent.set_target_grid(door_trig):
            cleric_ent.heading_to_shop = True
            cleric_ent.set_speech("Mampir ke Warung Bolu ah!", 8.0)

    def _init_shop_chests(self) -> None:
        smap = getattr(self, "shop_map", None)
        poi = getattr(smap, "shop_poi", {}) if smap else {}
        raw = poi.get("shop_chests", [])
        # Hanya tampilkan Peti Gudang (STORAGE); chest loot di area toko dihilangkan
        self.shop_chests = [
            {
                "id": c.get("id", f"shop_chest_{i}"),
                "name": c.get("name", "Peti Gudang Warung"),
                "kind": c.get("kind", "STORAGE"),
                "pos": tuple(c.get("pos", (1, 4))),
                "loot": list(c.get("loot", [])),
                "opened": False,
            }
            for i, c in enumerate(raw)
            if c.get("kind") == "STORAGE"
        ]

    def _open_shop_chest(self, chest: Dict[str, Any]) -> None:
        econ = getattr(self, "shop_economy", None)
        mas = getattr(self, "shop_mas", None)
        if not econ:
            return

        if chest.get("kind") == "STORAGE":
            modal = getattr(self, "warehouse_chest_modal", None)
            if modal:
                modal.open(chest.get("id", "storage_vault"))
                return
            added = econ.sync_from_player_inventory(self.player)
            has_stocker = bool(econ.hired_stocker and mas and mas.stocker_entity)
            has_orch = bool(getattr(econ, "hired_orchestrator", None))
            if added > 0:
                if mas:
                    mas.post_message("Bolu", "Gudang", "DEPOSIT", f"Bolu menyetor {added} rampasan battle ke Peti Gudang.")
                    if has_stocker and has_orch:
                        mas.request_restock(silent_if_pending=True)
                    mas.spawn_fx_popup(chest["pos"], f"+{added} Gudang", icon_path=econ.COIN_ICON_PATH, color=(42, 138, 76))
                self.ai_ticker_info = {
                    "title": f"[PETI GUDANG] {added} rampasan masuk ke Gudang Warung!",
                    "detail": (
                        f"Gudang: {econ.total_warehouse_count()} | Etalase: {econ.total_display_count()}/{econ.get_max_display_slots()}."
                        if has_stocker
                        else "Barang tersimpan di Gudang. Rekrut Tukang Stok [C] untuk memajang ke etalase!"
                    ),
                    "timer": 4.0,
                }
            else:
                if not has_stocker:
                    detail_txt = "Belum ada Tukang Stok. Rekrut Bram / Timo lewat [C] untuk memajang ke etalase!"
                else:
                    tid = mas.request_restock(silent_if_pending=False) if mas else None
                    detail_txt = (
                        f"Menugaskan Tukang Stok ({tid}) memajang barang ke meja!"
                        if tid
                        else "Semua rampasan battle sudah masuk ke Gudang."
                    )
                self.ai_ticker_info = {
                    "title": f"[PETI GUDANG] Total Gudang: {econ.total_warehouse_count()} | Etalase: {econ.total_display_count()}/{econ.get_max_display_slots()}",
                    "detail": detail_txt,
                    "timer": 3.5,
                }
            if hasattr(self, "overlay") and hasattr(self.overlay, "nav_rail"):
                self.overlay.nav_rail.set_badge(8, active=True, color=(42, 138, 76))
            return

        if chest.get("opened", False):
            return
        chest["opened"] = True
        loot_ids = list(chest.get("loot", []))
        added_names = econ.add_chest_loot_to_warehouse(loot_ids)
        if mas:
            mas.post_message(
                "Bolu",
                "Gudang",
                "SHOP_LOOT",
                f"{chest['name']} dibuka: {', '.join(added_names)} masuk Gudang.",
            )
            if econ.hired_stocker and getattr(econ, "hired_orchestrator", None):
                mas.request_restock(silent_if_pending=True)
            mas.spawn_fx_popup(chest["pos"], f"+{len(added_names)} Item", icon_path="Icons/Icons_15.png", color=(215, 130, 25))
        if hasattr(self, "audio") and hasattr(self.audio, "play_chest_win"):
            self.audio.play_chest_win()
        if hasattr(self, "overlay") and hasattr(self.overlay, "nav_rail"):
            self.overlay.nav_rail.set_badge(8, active=True, color=(215, 130, 25))
        self.ai_ticker_info = {
            "title": f"[LOOT TOKO] {chest['name']} dibuka (+{len(added_names)} barang)!",
            "detail": ", ".join(added_names) if added_names else "Tidak ada item baru.",
            "timer": 4.5,
        }

    def on_npc_recruited(self, npc_id: str, contract: Dict[str, Any]) -> None:
        cand = getattr(self, "world_shop_candidates", {}).get(npc_id)
        if cand:
            cand.visible = False
        if hasattr(self, "shop_mas") and self.shop_mas:
            self.shop_mas.spawn_staff(contract["role"], contract)
        if hasattr(self, "overlay") and hasattr(self.overlay, "nav_rail"):
            self.overlay.nav_rail.set_badge(7, active=True, color=(42, 138, 76))
            self.overlay.nav_rail.set_badge(8, active=True, color=(42, 138, 76))
        self.ai_ticker_info = {
            "title": f"[M10 REKRUTMEN] {contract['name']} bergabung sebagai {contract['role']}!",
            "detail": f"Komisi kontrak {int(round(contract['commission']*100))}% aktif. Pegawai siap bertugas di Warung Bolu.",
            "timer": 4.5,
        }
        if getattr(self, "chat_target_npc_id", None) == npc_id:
            self.chat_input_active = False
            self.chat_input_text = ""

    def _try_open_nearby_candidate_chat(self) -> None:
        best_id = None
        best_dist = 999
        for nid, ent in getattr(self, "world_shop_candidates", {}).items():
            if not ent.visible:
                continue
            d = max(abs(self.player.grid[0] - ent.grid[0]), abs(self.player.grid[1] - ent.grid[1]))
            if d <= 2 and d < best_dist:
                best_dist = d
                best_id = nid
        if best_id:
            if hasattr(self, "persona_manager") and self.persona_manager:
                self.persona_manager.active_npc_id = best_id
            self.chat_target_npc_id = best_id
            self.chat_input_active = True
            self.chat_input_text = ""
        else:
            self.ai_ticker_info = {
                "title": "[M10 CHAT] Dekati salah satu Warga Kandidat di Desa Selatan lalu tekan [C]!",
                "detail": "Temui Bram, Sari, Timo, Raka, atau Mandor Kiki di area selatan dekat Warung Bolu.",
                "timer": 3.0,
            }

    def _submit_chat_message(self, text: str) -> None:
        txt = str(text or "").strip()
        if not txt or not getattr(self, "chat_target_npc_id", None):
            return
        pam = getattr(self, "persona_manager", None)
        if not pam:
            return
        if getattr(pam.llm, "pending_count", 0) > 0:
            return
        self.chat_input_text = ""
        trace = pam.send_player_message(self.chat_target_npc_id, txt, sync=(pam.llm.mode == "OFFLINE"))
        if trace:
            self._apply_llm_trace_feedback(trace)

    def _apply_llm_trace_feedback(self, trace: Dict[str, Any]) -> None:
        nid = trace.get("npc_id")
        reply = trace.get("llm_json", {}).get("reply", "")
        cand = getattr(self, "world_shop_candidates", {}).get(nid)
        if cand and reply:
            cand.set_speech(reply, 9999.0)
        if hasattr(self, "overlay") and hasattr(self.overlay, "nav_rail"):
            self.overlay.nav_rail.set_badge(7, active=True, color=config.COLOR_ACCENT_BLUE)

    def _get_viewport_rect(self) -> pygame.Rect:
        sw, sh = self.screen.get_size()
        left_w = int(getattr(self.camera, "left_panel_w", config.NAV_RAIL_WIDTH))
        return pygame.Rect(left_w + 8, 8, max(200, sw - left_w - 16), max(200, sh - 16))

    def _draw_world_candidates_and_bubbles(self) -> None:
        cands = getattr(self, "world_shop_candidates", {})
        pam = getattr(self, "persona_manager", None)
        chat_ui = getattr(self, "shop_chat_ui", None)
        if not cands or not chat_ui:
            return

        vp = self._get_viewport_rect()
        cell_scale = float(getattr(self.map, "cell_size", 16)) / 16.0
        head_offset = 32.0 * cell_scale * self.camera.zoom

        custs = getattr(self, "world_shop_customers", {})

        # Gambar sprite seluruh kandidat & warga pembeli di world map (HD direct scaling)
        for ent in cands.values():
            if ent.visible:
                self._draw_sprite(ent.sprite.current_image, ent.px, ent.py, display_height=ent.sprite.display_height)
        for ent in custs.values():
            if ent.visible:
                self._draw_sprite(ent.sprite.current_image, ent.px, ent.py, display_height=ent.sprite.display_height)

        # Saat tidak chat, tampilkan pill ringkas [C] bila dekat (<= 2 ubin). Saat chat aktif, dialog pindah ke panel RPG bawah.
        chat_active = getattr(self, "chat_input_active", False)
        if not chat_active:
            for nid, ent in cands.items():
                if not ent.visible:
                    continue
                d = max(abs(self.player.grid[0] - ent.grid[0]), abs(self.player.grid[1] - ent.grid[1]))
                if d <= 2:
                    sx, sy = self.camera.world_to_screen(ent.px, ent.py)
                    head_y = sy + (self.map.cell_size * self.camera.zoom) / 2.0 - head_offset
                    chat_ui.draw_interact_hint_pill(self.screen, sx, head_y, ent.name, self.fonts, vp)

    def _get_shop_icon_surface(self, rel_path: str, size_px: int) -> Optional[pygame.Surface]:
        key = f"{rel_path}:{size_px}"
        cache = getattr(self, "_shop_icon_cache", {})
        if key in cache:
            return cache[key]
        full = os.path.join(config.ASSET_DIR, rel_path.replace("/", os.sep))
        if not os.path.exists(full):
            return None
        try:
            raw = pygame.image.load(full)
            if pygame.display.get_surface() is not None:
                raw = raw.convert_alpha()
            surf = pygame.transform.smoothscale(raw, (max(8, size_px), max(8, size_px)))
            cache[key] = surf
            return surf
        except Exception:
            return None

    def _draw_shop_interior_items_and_npcs(self) -> None:
        econ = getattr(self, "shop_economy", None)
        mas = getattr(self, "shop_mas", None)
        chat_ui = getattr(self, "shop_chat_ui", None)
        poi = getattr(self.map, "shop_poi", {})
        cell_scale = float(getattr(self.map, "cell_size", 32)) / 16.0
        vp = self._get_viewport_rect()
        font_tiny = self.fonts.get("tiny") or pygame.font.Font(None, 12)

        # 0. Label zona warung (Gudang & Meja Kasir + Level Warung) + Chest Interaktif Map Toko
        shop_lv = econ.get_shop_overall_level() if econ else 1
        for z_lbl, z_pos in [("GUDANG", poi.get("storage_point", (2, 4))), (f"MEJA KASIR • Lv.{shop_lv}", poi.get("cashier_spot", (11, 6)))]:
            wx, wy = self.map.world_to_px(tuple(z_pos))
            sx, sy = self.camera.world_to_screen(wx, wy)
            ls = font_tiny.render(z_lbl, True, (255, 248, 232))
            pill = pygame.Rect(int(sx - ls.get_width() // 2 - 6), int(sy - 30 * self.camera.zoom), ls.get_width() + 12, ls.get_height() + 4)
            pill_s = pygame.Surface((pill.width, pill.height), SRCALPHA)
            pygame.draw.rect(pill_s, (38, 28, 20, 175), pill_s.get_rect(), border_radius=4)
            self.screen.blit(pill_s, pill.topleft)
            self.screen.blit(ls, (pill.x + 6, pill.y + 2))

        closed_raw = getattr(self, "chest_closed_surf", None)
        opened_raw = getattr(self, "chest_opened_surf", None)
        chest_px = max(20, int(round(30 * self.camera.zoom)))
        for ch in getattr(self, "shop_chests", []):
            wx, wy = self.map.world_to_px(ch["pos"])
            sx, sy = self.camera.world_to_screen(wx, wy)
            cid = ch.get("id", "storage_vault")
            is_storage = ch.get("kind") == "STORAGE"
            unlocked = econ.is_warehouse_chest_unlocked(cid) if (is_storage and econ) else True
            st = econ.get_warehouse_chest(cid) if (is_storage and econ) else None
            is_open = bool(ch.get("opened", False))
            raw_img = opened_raw if is_open else closed_raw
            crect = pygame.Rect(int(sx - chest_px // 2), int(sy - chest_px // 2), chest_px, chest_px)
            if raw_img:
                scaled_ch = pygame.transform.scale(raw_img, (chest_px, chest_px))
                if not unlocked:
                    scaled_ch = scaled_ch.copy()
                    scaled_ch.set_alpha(125)
                self.screen.blit(scaled_ch, crect.topleft)
            else:
                col = (120, 95, 90) if not unlocked else ((100, 90, 80) if is_open else (75, 130, 195))
                pygame.draw.rect(self.screen, col, crect, border_radius=4)

            if is_storage:
                short_name = ch.get("name", "Peti Gudang")
                if unlocked and st:
                    lbl_txt = f"{short_name} ({len(st['items'])}/{st['capacity']})"
                    bg_col = (32, 72, 128, 215)
                else:
                    lbl_txt = f"{short_name} [TERKUNCI]"
                    bg_col = (145, 42, 42, 220)
                tag = font_tiny.render(lbl_txt, True, (255, 248, 230))
                tr = tag.get_rect(center=(crect.centerx, crect.top - 7))
                bg = pygame.Surface((tr.width + 8, tr.height + 2), SRCALPHA)
                pygame.draw.rect(bg, bg_col, bg.get_rect(), border_radius=4)
                self.screen.blit(bg, (tr.x - 4, tr.y - 1))
                self.screen.blit(tag, tr.topleft)

            dx = abs(self.player.grid[0] - ch["pos"][0])
            dy = abs(self.player.grid[1] - ch["pos"][1])
            if max(dx, dy) <= 1 and (is_storage or not is_open):
                if is_storage and not unlocked and econ:
                    ucost = econ.get_warehouse_chest_unlock_cost(cid)
                    p_txt = f"[E] Buka Kunci ({ucost}G)"
                elif is_storage:
                    p_txt = f"[E] Buka {ch.get('name', 'Peti Gudang')}"
                else:
                    p_txt = f"[E] Buka {ch.get('name', 'Peti')}"
                ps = font_tiny.render(p_txt, True, (135, 65, 15))
                pr = ps.get_rect(center=(crect.centerx, crect.top - 22))
                card = pygame.Surface((pr.width + 12, pr.height + 6), SRCALPHA)
                pygame.draw.rect(card, (255, 252, 244, 245), card.get_rect(), border_radius=5)
                pygame.draw.rect(card, (205, 165, 95), card.get_rect(), 1, border_radius=5)
                self.screen.blit(card, (pr.x - 6, pr.y - 3))
                self.screen.blit(ps, pr.topleft)

        # 1. Gambar visual barang dagangan di meja etalase dari display_slots (harga manual ala Moonlighter)
        if econ:
            tables = poi.get("display_tables") or [
                [[2, 10], [3, 10], [4, 10]],
                [[12, 10], [13, 10], [14, 10]],
                [[12, 5], [13, 5], [14, 5]],
            ]
            unlocked_tables = econ.get_unlocked_table_count()
            is_gold_tier = econ.get_upgrade_level("table_tier") >= 3
            icon_sz = max(18, int(round(24 * self.camera.zoom)))

            for tbl_idx in range(min(unlocked_tables, len(tables))):
                tbl_coords = tables[tbl_idx][:3]
                near_tbl = False
                for sub_i, coord in enumerate(tbl_coords):
                    slot_idx = tbl_idx * 3 + sub_i
                    gx, gy = int(coord[0]), int(coord[1])
                    if max(abs(self.player.grid[0] - gx), abs(self.player.grid[1] - gy)) <= 1:
                        near_tbl = True
                    slot = econ.display_slots[slot_idx] if slot_idx < len(econ.display_slots) else None
                    if not slot:
                        continue
                    iid = slot["item_id"]
                    info = econ.get_item_info(iid)
                    if not info:
                        continue
                    price_txt = f"{econ.get_sell_price(iid)}G"
                    wx, wy = self.map.world_to_px((gx, gy))
                    sx, sy = self.camera.world_to_screen(wx, wy)
                    pad_r = max(11, icon_sz // 2 + 2)
                    pad_surf = pygame.Surface((pad_r * 2, pad_r * 2), SRCALPHA)
                    pad_fill = (255, 246, 206, 215) if is_gold_tier else (252, 244, 224, 185)
                    pad_bd = (232, 178, 48, 245) if is_gold_tier else (175, 138, 88, 220)
                    pygame.draw.circle(pad_surf, pad_fill, (pad_r, pad_r), pad_r)
                    pygame.draw.circle(pad_surf, pad_bd, (pad_r, pad_r), pad_r, 2 if is_gold_tier else 1)
                    self.screen.blit(pad_surf, pad_surf.get_rect(center=(int(sx), int(sy) - 2)))
                    ic = self._get_shop_icon_surface(info["icon_path"], icon_sz)
                    if ic:
                        self.screen.blit(ic, ic.get_rect(center=(int(sx), int(sy) - 2)))
                    pt = font_tiny.render(price_txt, True, (255, 240, 175))
                    pr = pt.get_rect(center=(int(sx), int(sy) + icon_sz // 2 + 5))
                    pbg = pygame.Surface((pr.width + 6, pr.height + 2), SRCALPHA)
                    pygame.draw.rect(pbg, (42, 28, 18, 200), pbg.get_rect(), border_radius=3)
                    self.screen.blit(pbg, (pr.x - 3, pr.y - 1))
                    self.screen.blit(pt, pr.topleft)

                # Prompt [E] Atur Meja saat Bolu di dekat meja yang sudah terbuka
                if near_tbl:
                    mid_slot = tbl_coords[1] if len(tbl_coords) >= 2 else tbl_coords[0]
                    wx, wy = self.map.world_to_px(tuple(mid_slot))
                    sx, sy = self.camera.world_to_screen(wx, wy)
                    p_txt = f"[E] Atur Meja {tbl_idx + 1}"
                    ps = font_tiny.render(p_txt, True, (135, 65, 15))
                    pr = ps.get_rect(center=(int(sx), int(sy - icon_sz // 2 - 18)))
                    card = pygame.Surface((pr.width + 12, pr.height + 6), SRCALPHA)
                    pygame.draw.rect(card, (255, 252, 244, 245), card.get_rect(), border_radius=5)
                    pygame.draw.rect(card, (205, 165, 95), card.get_rect(), 1, border_radius=5)
                    self.screen.blit(card, (pr.x - 6, pr.y - 3))
                    self.screen.blit(ps, pr.topleft)

            # Prompt Kasir Manual [E] Layani Pembeli saat ada pembeli menunggu Bolu di meja kasir
            waiting_c = mas.get_waiting_player_customer() if (mas and hasattr(mas, "get_waiting_player_customer")) else None
            if waiting_c:
                c_spot = tuple(poi.get("cashier_spot", (5, 4)))
                wx, wy = self.map.world_to_px(c_spot)
                sx, sy = self.camera.world_to_screen(wx, wy)
                if waiting_c.get("manual_bargain_offer"):
                    c_txt = f"[E] Terima {waiting_c['manual_bargain_offer']}G | [X] Tolak"
                else:
                    c_txt = f"[E] Layani Pembeli (+{waiting_c.get('base_price', 0)}G)"
                cs = font_tiny.render(c_txt, True, (26, 118, 52))
                cr = cs.get_rect(center=(int(sx), int(sy - 26)))
                ccard = pygame.Surface((cr.width + 14, cr.height + 8), SRCALPHA)
                pygame.draw.rect(ccard, (238, 252, 240, 248), ccard.get_rect(), border_radius=6)
                pygame.draw.rect(ccard, (42, 148, 72), ccard.get_rect(), 2, border_radius=6)
                self.screen.blit(ccard, (cr.x - 7, cr.y - 4))
                self.screen.blit(cs, cr.topleft)

            # Tampilkan label terkunci di atas meja yang belum di-upgrade
            for tbl_idx in range(unlocked_tables, len(tables)):
                mid_slot = tables[tbl_idx][1] if len(tables[tbl_idx]) >= 2 else tables[tbl_idx][0]
                wx, wy = self.map.world_to_px(tuple(mid_slot))
                sx, sy = self.camera.world_to_screen(wx, wy)
                lk_txt = f"Terkunci (Upgrade Lv.{tbl_idx + 1})"
                ls = font_tiny.render(lk_txt, True, (245, 228, 198))
                lr = ls.get_rect(center=(int(sx), int(sy)))
                lbg = pygame.Surface((lr.width + 12, lr.height + 6), SRCALPHA)
                pygame.draw.rect(lbg, (48, 36, 28, 195), lbg.get_rect(), border_radius=5)
                pygame.draw.rect(lbg, (185, 148, 95, 220), lbg.get_rect(), 1, border_radius=5)
                self.screen.blit(lbg, (lr.x - 6, lr.y - 3))
                self.screen.blit(ls, lr.topleft)

        # 2. Gambar Kasir, Tukang Stok & Pelanggan + status bubble
        if mas:
            entities = mas.get_render_entities()
            for ent in entities:
                self._draw_sprite(ent.sprite.current_image, ent.px, ent.py, display_height=ent.sprite.display_height)
                if getattr(ent, "kind", "") == "ORCHESTRATOR":
                    sx, sy = self.camera.world_to_screen(ent.px, ent.py)
                    badge_s = font_tiny.render("ORCHESTRATOR", True, (62, 36, 8))
                    br = badge_s.get_rect(center=(int(sx), int(sy - 30 * cell_scale * self.camera.zoom)))
                    pill = pygame.Rect(br.x - 6, br.y - 2, br.width + 12, br.height + 4)
                    pygame.draw.rect(self.screen, (255, 232, 148), pill, border_radius=5)
                    pygame.draw.rect(self.screen, config.COLOR_ACCENT_GOLD, pill, width=1, border_radius=5)
                    self.screen.blit(badge_s, br.topleft)
            if chat_ui:
                head_offset = 32.0 * cell_scale * self.camera.zoom
                placed_bubbles = []
                for ent in entities:
                    if ent.speech_bubble:
                        sx, sy = self.camera.world_to_screen(ent.px, ent.py)
                        extra_up = (14.0 * self.camera.zoom) if getattr(ent, "kind", "") == "ORCHESTRATOR" else 0.0
                        head_y = sy + (self.map.cell_size * self.camera.zoom) / 2.0 - head_offset - extra_up
                        chat_ui.draw_npc_bubble(
                            self.screen,
                            sx,
                            head_y,
                            ent.name,
                            ent.role_label,
                            ent.speech_bubble,
                            self.fonts,
                            vp,
                            trust=None,
                            placed_rects=placed_bubbles,
                        )

            # 3. Efek transaksi koin / restok melayang (+XX G)
            for fx in getattr(mas, "shop_fx_popups", []):
                wx, wy = self.map.world_to_px(fx["pos"])
                sx, sy = self.camera.world_to_screen(wx, wy)
                rise = fx.get("elapsed", 0.0) * 26.0 * self.camera.zoom
                alpha = int(max(0, min(255, 255 * (1.0 - fx.get("elapsed", 0.0) / max(0.1, fx.get("duration", 2.2))))))
                lbl = self.fonts.get("sm", font_tiny).render(fx["text"], True, fx.get("color", (255, 225, 85)))
                lbl.set_alpha(alpha)
                tx = int(sx - lbl.get_width() // 2)
                ty = int(sy - 38 * self.camera.zoom - rise)
                ic = self._get_shop_icon_surface(fx.get("icon_path", "Icons/Icons_01.png"), 18) if fx.get("icon_path") else None
                pill_w = lbl.get_width() + (26 if ic else 14)
                pill_h = max(lbl.get_height() + 8, 24)
                pill = pygame.Surface((pill_w, pill_h), SRCALPHA)
                pygame.draw.rect(pill, (36, 26, 18, int(alpha * 0.85)), pill.get_rect(), border_radius=7)
                pygame.draw.rect(pill, (235, 190, 80, alpha), pill.get_rect(), 1, border_radius=7)
                self.screen.blit(pill, (tx - (20 if ic else 7), ty - 4))
                if ic:
                    ic_c = ic.copy()
                    ic_c.set_alpha(alpha)
                    self.screen.blit(ic_c, (tx - 15, ty - 1))
                self.screen.blit(lbl, (tx + (6 if ic else 0), ty))

    def _draw_active_chat_bar(self) -> None:
        nid = getattr(self, "chat_target_npc_id", None)
        pam = getattr(self, "persona_manager", None)
        chat_ui = getattr(self, "shop_chat_ui", None)
        if not nid or not pam or not chat_ui:
            return
        prof = pam.profiles.get(nid, {})
        st = pam.states.get(nid, {})
        vp = self._get_viewport_rect()
        busy = getattr(pam.llm, "pending_count", 0) > 0
        ent = getattr(self, "world_shop_candidates", {}).get(nid)
        portrait_surf = None
        if ent and getattr(ent, "sprite", None):
            down_seq = ent.sprite.frames.get("down") or []
            portrait_surf = down_seq[0] if down_seq else ent.sprite.current_image
        reply_text = st.get("last_reply", prof.get("greeting", "Halo!"))
        chat_ui.draw_chat_bar(
            self.screen,
            vp,
            prof.get("name", nid),
            prof.get("title", "Warga"),
            int(st.get("trust", 0)),
            int(st.get("trust_threshold", 80)),
            getattr(self, "chat_input_text", ""),
            busy,
            self.fonts,
            reply_text=reply_text,
            portrait_surf=portrait_surf,
        )

    def _on_new_day(self) -> None:
        """Memproses pergantian hari: hitung gaji harian sesuai kontrak dan catat ke MessageBoard."""
        dc = getattr(self, "day_cycle", None)
        econ = getattr(self, "shop_economy", None)
        mas = getattr(self, "shop_mas", None)
        if not dc or not econ:
            return
        day_num = dc.day_number
        rec = econ.process_daily_payroll(day_num)
        if rec.get("shop_was_closed") and rec.get("staff_count", 0) > 0:
            extra = f" (Tunggakan lama: {rec['unpaid']}G)" if rec.get("unpaid", 0) > 0 else ""
            msg = f"Hari {day_num}: Toko tutup seharian - gaji karyawan hari ini 0G{extra}."
            self.ai_ticker_info = {
                "title": f"[HARI {day_num}] Toko Tutup - Gaji Karyawan 0G",
                "detail": f"Toko tidak dibuka kemarin, jadi gaji tidak dihitung{extra}.",
                "timer": 4.0,
            }
            if mas:
                sender = econ.hired_orchestrator["name"] if getattr(econ, "hired_orchestrator", None) else "Sistem"
                mas.post_message(sender, "Bolu", "PAYROLL", msg)
        elif rec["due"] > 0 or rec["paid"] > 0 or rec["unpaid"] > 0:
            summary_staff = ", ".join(rec["breakdown"])
            if rec["unpaid"] > 0:
                msg = f"Hari {day_num}: Gaji dibayar {rec['paid']}G, TUNGGAKAN {rec['unpaid']}G ({summary_staff})."
                self.ai_ticker_info = {
                    "title": f"[HARI {day_num}] TUNGGAKAN GAJI PEGAWAI (-{rec['unpaid']}G)!",
                    "detail": f"Saldo kurang! Lunasi lewat Tab 8 atau hasil jualan ({summary_staff}).",
                    "timer": 5.0,
                }
            else:
                msg = f"Hari {day_num}: Gaji karyawan dibayar -{rec['paid']}G ({summary_staff})."
                self.ai_ticker_info = {
                    "title": f"[HARI {day_num}] Gaji Karyawan Dibayar (-{rec['paid']}G)",
                    "detail": f"Kontrak aktif: {summary_staff}. Omzet total: {econ.total_gross_revenue}G.",
                    "timer": 4.2,
                }
            if mas:
                sender = econ.hired_orchestrator["name"] if getattr(econ, "hired_orchestrator", None) else "Sistem"
                mas.post_message(sender, "Bolu", "PAYROLL", msg)
            if hasattr(self, "overlay") and hasattr(self.overlay, "nav_rail"):
                col = (195, 48, 48) if rec["unpaid"] > 0 else (205, 135, 25)
                self.overlay.nav_rail.set_badge(8, active=True, color=col)
        else:
            self.ai_ticker_info = {
                "title": f"[HARI {day_num}] Pagi Baru Dimulai!",
                "detail": "Belum ada karyawan aktif (0G biaya gaji harian).",
                "timer": 3.0,
            }

    def _get_night_light_masks(self, rad: int, cut_alpha: int, glow_alpha: int) -> Tuple[pygame.Surface, pygame.Surface]:
        """Menghasilkan mask gradien radial halus (cached) agar cahaya menyatu lembut tanpa garis pinggir."""
        base_n = 72
        if not hasattr(self, "_night_radial_base"):
            half = (base_n - 1) * 0.5
            pts: List[Tuple[int, int, float]] = []
            for py in range(base_n):
                dy = (py - half) / half
                for px in range(base_n):
                    dx = (px - half) / half
                    d2 = dx * dx + dy * dy
                    if d2 < 1.0:
                        f = (1.0 - d2) ** 2
                        if f > 0.008:
                            pts.append((px, py, f))
            self._night_radial_base = pts
            self._night_cut_cache: Dict[Tuple[int, int], pygame.Surface] = {}
            self._night_glow_cache: Dict[Tuple[int, int], pygame.Surface] = {}

        size = max(16, rad * 2)
        c_key = (size, cut_alpha // 6)
        cut_surf = self._night_cut_cache.get(c_key)
        if cut_surf is None:
            raw = pygame.Surface((base_n, base_n), SRCALPHA)
            for px, py, f in self._night_radial_base:
                raw.set_at((px, py), (0, 0, 0, int(round(cut_alpha * f))))
            cut_surf = pygame.transform.smoothscale(raw, (size, size))
            if len(self._night_cut_cache) > 16:
                self._night_cut_cache.clear()
            self._night_cut_cache[c_key] = cut_surf

        g_key = (size, glow_alpha // 3)
        glow_surf = self._night_glow_cache.get(g_key)
        if glow_surf is None:
            raw_g = pygame.Surface((base_n, base_n), SRCALPHA)
            for px, py, f in self._night_radial_base:
                raw_g.set_at((px, py), (255, 200, 105, int(round(glow_alpha * f))))
            glow_surf = pygame.transform.smoothscale(raw_g, (size, size))
            if len(self._night_glow_cache) > 16:
                self._night_glow_cache.clear()
            self._night_glow_cache[g_key] = glow_surf

        return cut_surf, glow_surf

    def _draw_day_night_lighting(self, in_shop: bool = False) -> None:
        """Menggambar tint waktu (Pagi/Siang/Senja/Malam) + cahaya lentera gradien halus."""
        dc = getattr(self, "day_cycle", None)
        if not dc:
            return
        r, g, b, a = dc.get_ambient_tint(in_shop=in_shop)
        if a <= 2:
            return
        sw, sh = self.screen.get_size()
        left_w = int(getattr(self.camera, "left_panel_w", config.NAV_RAIL_WIDTH))
        vp = pygame.Rect(left_w, 0, max(1, sw - left_w), max(1, sh))
        if vp.width <= 0 or vp.height <= 0:
            return

        tint_surf = pygame.Surface((vp.width, vp.height), SRCALPHA)
        tint_surf.fill((r, g, b, a))

        night_int = dc.get_night_intensity()
        z = float(self.camera.zoom)
        rad_main = max(24, int(round(42 * z)))
        rad_lamp = max(18, int(round(30 * z)))

        # (world_x, world_y, radius_px)
        lights_world: List[Tuple[float, float, int]] = [(self.player.px, self.player.py, rad_main)]
        if not in_shop:
            door_trig = tuple(getattr(self.world_map, "world_shop_door", {}).get("trigger", (15, 43)))
            dwx, dwy = self.map.world_to_px(door_trig)
            lights_world.append((dwx, dwy, rad_main))
            portal_pos = getattr(self.map, "boss_portal", {"x": 38, "y": 5})
            pwx, pwy = self.map.world_to_px((portal_pos.get("x", 38), portal_pos.get("y", 5)))
            lights_world.append((pwx, pwy, rad_main))
            for lpos in getattr(self.map, "lamp_positions", []):
                lwx, lwy = self.map.world_to_px(lpos)
                lights_world.append((lwx, lwy, rad_lamp))
        else:
            poi = getattr(self.shop_map, "shop_poi", {}) if self.shop_map else {}
            cwx, cwy = self.map.world_to_px(tuple(poi.get("cashier_spot", (11, 6))))
            lights_world.append((cwx, cwy, rad_lamp))

        if night_int > 0.05 and BLEND_RGBA_SUB:
            cut_alpha = int(round(a * 0.88))
            glow_alpha = int(round(24 * night_int))
            warm_blits: List[Tuple[pygame.Surface, Tuple[int, int]]] = []
            for wx, wy, rad in lights_world:
                sx, sy = self.camera.world_to_screen(wx, wy)
                lx = int(round(sx - vp.x))
                ly = int(round(sy - vp.y))
                if -rad <= lx <= vp.width + rad and -rad <= ly <= vp.height + rad:
                    cut_mask, glow_mask = self._get_night_light_masks(rad, cut_alpha, glow_alpha)
                    tint_surf.blit(cut_mask, (lx - rad, ly - rad), special_flags=BLEND_RGBA_SUB)
                    if glow_alpha > 2:
                        warm_blits.append((glow_mask, (vp.x + lx - rad, vp.y + ly - rad)))
            self.screen.blit(tint_surf, vp.topleft)
            for g_surf, g_pos in warm_blits:
                self.screen.blit(g_surf, g_pos)
            return

        self.screen.blit(tint_surf, vp.topleft)

    def _draw_day_clock_pill(self) -> None:
        """Merender pill Hari & Fase Waktu di kanan atas di bawah [H] Buku Panduan."""
        dc = getattr(self, "day_cycle", None)
        if not dc:
            return
        font_sm = self.fonts.get("tiny", self.fonts["sm"])
        lbl = dc.get_clock_label()
        phase = dc.get_phase()
        if phase == "MALAM":
            txt_col, bg_col, bd_col = (232, 240, 255), (28, 36, 72, 232), (110, 145, 225)
        elif phase == "SENJA":
            txt_col, bg_col, bd_col = (120, 52, 16), (255, 238, 212, 238), (217, 119, 6)
        else:
            txt_col, bg_col, bd_col = (90, 54, 18), (248, 242, 228, 232), (196, 174, 144)
        t_surf = font_sm.render(lbl, True, txt_col)
        cw = t_surf.get_width() + 22
        ch = 26
        sw = self.screen.get_width()
        ref = getattr(self, "btn_guide_pill", None)
        cy = (ref.bottom + 6) if ref else 50
        cx = sw - cw - 14
        rect = pygame.Rect(cx, cy, cw, ch)
        self.day_clock_pill_rect = rect
        pill = pygame.Surface((cw, ch), SRCALPHA)
        pygame.draw.rect(pill, bg_col, pill.get_rect(), border_radius=8)
        pygame.draw.rect(pill, bd_col, pill.get_rect(), 1, border_radius=8)
        self.screen.blit(pill, rect.topleft)
        self.screen.blit(t_surf, t_surf.get_rect(center=rect.center))

    def _get_coin_anim_frames(self) -> List[pygame.Surface]:
        """Memuat 8 frame rotasi koin emas dari assets/coin/... untuk animasi berputar."""
        cached = getattr(self, "_coin_hud_frames", None)
        if cached is not None:
            return cached

        frame_order = [
            "south.png",
            "south-east.png",
            "east.png",
            "north-east.png",
            "north.png",
            "north-west.png",
            "west.png",
            "south-west.png",
        ]
        base_dirs = [
            os.path.join(config.ASSET_DIR, "coin", "a_shining_gold_coin_with_a_cat", "rotations"),
            os.path.join(config.ASSET_DIR, "ui", "shop_icons", "coin", "a_shining_gold_coin_with_a_cat", "rotations"),
        ]
        frames: List[pygame.Surface] = []
        for bdir in base_dirs:
            if not os.path.isdir(bdir):
                continue
            for fn in frame_order:
                fpath = os.path.join(bdir, fn)
                if os.path.exists(fpath):
                    try:
                        img = pygame.image.load(fpath).convert_alpha()
                        frames.append(pygame.transform.smoothscale(img, (24, 24)))
                    except Exception:
                        pass
            if frames:
                break

        self._coin_hud_frames = frames
        return frames

    def _draw_coin_hud_pill(self) -> None:
        """Merender UI animasi koin 8-frame beserta total koin pemain di pojok kanan atas."""
        econ = getattr(self, "shop_economy", None)
        gold_val = int(getattr(econ, "gold", 0)) if econ else 0
        frames = self._get_coin_anim_frames()

        font_val = self.fonts.get("bubble", self.fonts.get("sm"))
        font_lbl = self.fonts.get("tiny", self.fonts.get("sm"))

        val_surf = font_val.render(f"{gold_val:,}", True, (150, 88, 12))
        unit_surf = font_lbl.render("Koin", True, (135, 108, 74))

        icon_sz = 24
        pad_x = 10
        gap_icon = 7
        gap_unit = 5
        pw = pad_x + icon_sz + gap_icon + val_surf.get_width() + gap_unit + unit_surf.get_width() + pad_x
        ph = 32

        sw = self.screen.get_width()
        clock_rect = getattr(self, "day_clock_pill_rect", None)
        guide_rect = getattr(self, "btn_guide_pill", None)
        if clock_rect is not None:
            px = clock_rect.left - pw - 8
            py = clock_rect.centery - ph // 2
        elif guide_rect is not None:
            px = sw - pw - 14
            py = guide_rect.bottom + 6
        else:
            px = sw - pw - 14
            py = 50

        rect = pygame.Rect(px, py, pw, ph)
        self.coin_hud_pill_rect = rect

        # Drop shadow lembut
        shadow = pygame.Surface((pw, ph), SRCALPHA)
        pygame.draw.rect(shadow, (0, 0, 0, 28), shadow.get_rect(), border_radius=10)
        self.screen.blit(shadow, (px + 2, py + 2))

        # Background pill hangat bernuansa emas
        pill = pygame.Surface((pw, ph), SRCALPHA)
        pygame.draw.rect(pill, (255, 250, 236, 244), pill.get_rect(), border_radius=10)
        pygame.draw.rect(pill, (205, 145, 38), pill.get_rect(), 2, border_radius=10)
        pygame.draw.line(pill, (255, 255, 255, 210), (10, 2), (pw - 10, 2), 1)
        self.screen.blit(pill, rect.topleft)

        # Animasi 8-frame koin berputar mulus (~9 FPS)
        ix = px + pad_x
        iy = py + (ph - icon_sz) // 2
        if frames:
            frame_idx = (pygame.time.get_ticks() // 110) % len(frames)
            self.screen.blit(frames[frame_idx], (ix, iy))
        else:
            pygame.draw.circle(self.screen, (230, 175, 35), (ix + icon_sz // 2, iy + icon_sz // 2), 10)
            pygame.draw.circle(self.screen, (165, 110, 20), (ix + icon_sz // 2, iy + icon_sz // 2), 10, 2)

        # Total koin + label
        tx = ix + icon_sz + gap_icon
        ty_val = py + (ph - val_surf.get_height()) // 2
        self.screen.blit(val_surf, (tx, ty_val))
        tx_unit = tx + val_surf.get_width() + gap_unit
        ty_unit = py + (ph - unit_surf.get_height()) // 2 + 1
        self.screen.blit(unit_surf, (tx_unit, ty_unit))

        # Pill Status Buka / Tutup Toko [O] khusus saat berada di dalam warung
        if getattr(self, "active_map_id", "world") == "shop" and econ:
            is_open = bool(getattr(econ, "shop_is_open", False))
            s_lbl = "TOKO: BUKA [O]" if is_open else "TOKO: TUTUP [O]"
            s_fg = (24, 118, 52) if is_open else (172, 48, 42)
            s_bg = (234, 250, 238, 244) if is_open else (252, 238, 234, 244)
            s_bd = (52, 158, 82) if is_open else (196, 78, 68)
            s_surf = font_lbl.render(s_lbl, True, s_fg)
            sw_p = s_surf.get_width() + 20
            sh_p = 30
            sx_p = px - sw_p - 8
            sy_p = py + (ph - sh_p) // 2
            self.btn_shop_open_pill = pygame.Rect(sx_p, sy_p, sw_p, sh_p)
            sp = pygame.Surface((sw_p, sh_p), SRCALPHA)
            pygame.draw.rect(sp, s_bg, sp.get_rect(), border_radius=9)
            pygame.draw.rect(sp, s_bd, sp.get_rect(), 2, border_radius=9)
            self.screen.blit(sp, self.btn_shop_open_pill.topleft)
            self.screen.blit(s_surf, s_surf.get_rect(center=self.btn_shop_open_pill.center))
        else:
            self.btn_shop_open_pill = pygame.Rect(0, 0, 0, 0)

