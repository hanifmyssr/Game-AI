"""Tab 0: Hero Companion & Inventory (Cozy Adventurer Journal Theme).

Menampilkan status Bolu, inventaris peti harta dengan sprite pixel art, dan kontrol game.
"""

from typing import Dict, Any, Optional
import pygame
from ...core import config
from ...core.item_catalog import get_item_meta
from ..components import draw_card, draw_badge_pill, draw_metric_tile, render_fitted_text, fit_text_to_width, UIButton

MOUSEMOTION = getattr(pygame, "MOUSEMOTION", 1024)
MOUSEBUTTONDOWN = getattr(pygame, "MOUSEBUTTONDOWN", 1025)
MOUSEWHEEL = getattr(pygame, "MOUSEWHEEL", 1027)


class TabCompanion:
    """Tab 0: Status Karakter & Inventaris Peti."""

    def __init__(self, rect: pygame.Rect, fonts: Dict[str, pygame.font.Font], app_ref: Any):
        self.rect = pygame.Rect(rect)
        self.fonts = fonts
        self.app = app_ref

        # State slider / scroll inventaris
        self.inv_scroll_idx: int = 0
        self.inv_rect = pygame.Rect(0, 0, 0, 0)
        self.upgrade_feedback: str = ""
        self.upgrade_feedback_ok: bool = True
        self.upgrade_feedback_timer: float = 0.0

        f_tiny = fonts.get("tiny") or pygame.font.Font(None, 13)

        # Tombol Upgrade Kapasitas Tas (+1 Slot dengan Koin)
        self.btn_upgrade_bag = UIButton(
            pygame.Rect(0, 0, 120, 24),
            "+1 Slot (50G)",
            f_tiny,
            on_click=self._on_upgrade_bag,
            bg_color=(250, 240, 215),
            hover_color=(255, 248, 228),
            active_color=(238, 222, 185),
            border_color=config.COLOR_ACCENT_GOLD,
        )

        # Tombol Navigasi Slide Tas Inventaris [<] dan [>]
        self.btn_inv_prev = UIButton(
            pygame.Rect(0, 0, 24, 22),
            "<",
            f_tiny,
            on_click=self._on_inv_prev,
            bg_color=(246, 240, 230),
            hover_color=(255, 252, 245),
            active_color=(235, 225, 210),
            border_color=(215, 198, 175),
        )
        self.btn_inv_next = UIButton(
            pygame.Rect(0, 0, 24, 22),
            ">",
            f_tiny,
            on_click=self._on_inv_next,
            bg_color=(246, 240, 230),
            hover_color=(255, 252, 245),
            active_color=(235, 225, 210),
            border_color=(215, 198, 175),
        )

        btn_w = self.rect.width - 24
        self.btn_call = UIButton(
            pygame.Rect(self.rect.x + 12, self.rect.y + 540, btn_w, 38),
            "Panggil NPC Pengejar [SPACE]",
            fonts.get("sm") or pygame.font.Font(None, 16),
            on_click=self._on_call_chaser,
            bg_color=(242, 235, 222),
            hover_color=(255, 252, 245),
            active_color=(230, 220, 205),
            border_color=config.COLOR_CARD_BORDER,
        )

    def _on_inv_prev(self) -> None:
        if self.inv_scroll_idx > 0:
            self.inv_scroll_idx -= 1

    def _on_inv_next(self) -> None:
        self.inv_scroll_idx += 1

    def _on_upgrade_bag(self) -> None:
        econ = getattr(self.app, "shop_economy", None)
        player = getattr(self.app, "player", None)
        if not econ or not player:
            self.upgrade_feedback = "Ekonomi/Player belum siap."
            self.upgrade_feedback_ok = False
            self.upgrade_feedback_timer = 3.0
            return
        ok, msg = econ.upgrade_player_inventory(player)
        self.upgrade_feedback = msg
        self.upgrade_feedback_ok = ok
        self.upgrade_feedback_timer = 3.5

    def resize(self, rect: pygame.Rect) -> None:
        self.rect = pygame.Rect(rect)
        cx = self.rect.x + 12
        card_w = self.rect.width - 24
        inv_y = self.rect.y + 12 + 115 + 12 + 46 + 12
        inv_h = 180
        self.inv_rect = pygame.Rect(cx, inv_y, card_w, inv_h)
        btn_next_x = cx + card_w - 32
        btn_prev_x = btn_next_x - 28
        self.btn_inv_prev.rect = pygame.Rect(btn_prev_x, inv_y + 6, 24, 22)
        self.btn_inv_next.rect = pygame.Rect(btn_next_x, inv_y + 6, 24, 22)
        self.btn_upgrade_bag.rect = pygame.Rect(cx + 12, inv_y + inv_h - 32, card_w - 24, 24)
        btn_w = self.rect.width - 24
        call_y = max(inv_y + inv_h + 14, self.rect.y + 540)
        self.btn_call.rect = pygame.Rect(cx, call_y, btn_w, 38)

    def _on_call_chaser(self) -> None:
        if hasattr(self.app, "_trigger_chase"):
            self.app._trigger_chase()

    def handle_event(self, event: pygame.event.Event) -> bool:
        if self.btn_call.handle_event(event):
            return True
        if self.btn_upgrade_bag.handle_event(event):
            return True
        if self.btn_inv_prev.handle_event(event):
            return True
        if self.btn_inv_next.handle_event(event):
            return True

        # Dukungan Scroll MouseWheel untuk Slide Tas Inventaris
        if event.type == MOUSEWHEEL:
            mouse_pos = getattr(pygame.mouse, "get_pos", lambda: (0, 0))()
            if self.inv_rect.collidepoint(mouse_pos):
                if event.y < 0 or getattr(event, "x", 0) > 0:
                    self._on_inv_next()
                    return True
                elif event.y > 0 or getattr(event, "x", 0) < 0:
                    self._on_inv_prev()
                    return True

        if event.type == MOUSEBUTTONDOWN and event.button == 1 and hasattr(event, "pos"):
            for s_rect, name, desc in getattr(self, "_slot_tooltips", []):
                if s_rect.collidepoint(event.pos):
                    cur = getattr(self, "selected_slot_tip", None)
                    self.selected_slot_tip = None if (cur and cur[0] == name) else (name, desc, s_rect)
                    return True
            if getattr(self, "selected_slot_tip", None):
                self.selected_slot_tip = None

        return False

    def update(self, dt: float) -> None:
        if self.upgrade_feedback_timer > 0.0:
            self.upgrade_feedback_timer = max(0.0, self.upgrade_feedback_timer - dt)
            if self.upgrade_feedback_timer <= 0.0:
                self.upgrade_feedback = ""

    def draw(self, surface: pygame.Surface) -> None:
        font_tiny = self.fonts.get("tiny") or pygame.font.Font(None, 13)
        font_sm = self.fonts.get("sm") or pygame.font.Font(None, 16)
        font_title = self.fonts.get("title") or pygame.font.Font(None, 19)

        compact = self.rect.height < 600
        gap = 8 if compact else 12
        cx = self.rect.x + 12
        cy = self.rect.y + gap
        card_w = self.rect.width - 24

        # 1. KARTU PROFIL BOLU
        title_surf = font_title.render("Bolu", True, config.COLOR_TEXT_PRIMARY)
        role_text = "Hero Petualang"
        badge_pad_x = 10
        badge_w = font_tiny.size(role_text)[0] + badge_pad_x * 2
        badge_h = max(22, font_tiny.get_height() + 6)
        top_h = max(title_surf.get_height(), badge_h)

        hp = getattr(self.app.player, "persistent_hp", config.MAX_HP)
        max_hp = config.MAX_HP
        hp_ratio = max(0.0, min(1.0, hp / float(max_hp)))
        hp_lbl = font_tiny.render(f"HP: {hp} / {max_hp}", True, config.COLOR_TEXT_PRIMARY)

        potions = getattr(self.app.player, "persistent_potions", 0)
        grid_pos = getattr(self.app.player, "grid", (0, 0))
        econ = getattr(self.app, "shop_economy", None)
        gold_val = econ.gold if econ else 0
        staff_cnt = (
            (1 if econ and econ.hired_cashier else 0)
            + (1 if econ and econ.hired_stocker else 0)
            + (1 if econ and getattr(econ, "hired_orchestrator", None) else 0)
        )
        sub_info = f"Ramuan: {potions}x  |  Gold: {gold_val}G  |  Pegawai: {staff_cnt}/3"
        sub_surf = font_tiny.render(sub_info, True, config.COLOR_TEXT_SECONDARY)

        pad_y = 8 if compact else 12
        hero_card_h = pad_y + top_h + 6 + hp_lbl.get_height() + 5 + 14 + 6 + sub_surf.get_height() + pad_y
        hero_rect = pygame.Rect(cx, cy, card_w, hero_card_h)
        draw_card(surface, hero_rect, config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)

        # Baris 1: Nama "Bolu" dan Badge "Hero Petualang"
        cur_y = cy + pad_y
        surface.blit(title_surf, (cx + 14, cur_y + (top_h - title_surf.get_height()) // 2))
        role_x = cx + 14 + title_surf.get_width() + 10
        role_badge = pygame.Rect(role_x, cur_y + (top_h - badge_h) // 2, badge_w, badge_h)
        draw_badge_pill(surface, role_badge, role_text, (244, 236, 224), config.COLOR_TEXT_SECONDARY, font_tiny)

        # Baris 2: Label HP
        cur_y += top_h + 6
        surface.blit(hp_lbl, (cx + 14, cur_y))

        # Baris 3: HP Bar
        cur_y += hp_lbl.get_height() + 5
        bar_rect = pygame.Rect(cx + 14, cur_y, card_w - 28, 14)
        pygame.draw.rect(surface, (232, 224, 212), bar_rect, border_radius=7)
        fill_w = int(round(bar_rect.width * hp_ratio))
        if fill_w > 0:
            fill_color = config.COLOR_STATUS_SUCCESS if hp_ratio > 0.4 else config.COLOR_STATUS_DANGER
            pygame.draw.rect(surface, fill_color, pygame.Rect(bar_rect.x, bar_rect.y, fill_w, bar_rect.height), border_radius=7)
        pygame.draw.rect(surface, (195, 182, 165), bar_rect, width=1, border_radius=7)

        # Baris 4: Ramuan & Posisi
        cur_y += bar_rect.height + 6
        surface.blit(sub_surf, (cx + 14, cur_y))

        # 2. METRIK DUNIA EKSPLORASI
        cy += hero_card_h + gap
        tile_w = (card_w - 10) // 2
        tile_h = max(48 if compact else 54, font_tiny.get_height() + font_sm.get_height() + (14 if compact else 18))

        opened_chests = sum(1 for c in getattr(self.app, "chests", []) if c.get("opened", False))
        total_chests = len(getattr(self.app, "chests", []))
        rune_count = len(getattr(self.app.player, "rune_keys", []))
        chickens_count = len(getattr(self.app, "chicken_entities", []))

        key_lbl = "Kunci Rune"
        key_val = f"{rune_count} / 3" if rune_count < 3 else "3/3 (SIAP!)"
        key_col = (155, 45, 215) if rune_count >= 3 else config.COLOR_ACCENT_GOLD

        draw_metric_tile(surface, pygame.Rect(cx, cy, tile_w, tile_h),
                         key_lbl, key_val,
                         val_color=key_col,
                         font_lbl=font_tiny, font_val=font_sm)

        draw_metric_tile(surface, pygame.Rect(cx + tile_w + 10, cy, tile_w, tile_h),
                         "Peti Terbuka", f"{opened_chests} / {total_chests}",
                         val_color=config.COLOR_ACCENT_BLUE,
                         font_lbl=font_tiny, font_val=font_sm)

        # 3. KARTU TAS INVENTARIS (SLOT KOSONG AWAL, KAPASITAS 7 -> UPGRADE KOIN)
        cy += tile_h + gap
        inv_h = 158 if compact else 180
        self.inv_rect = pygame.Rect(cx, cy, card_w, inv_h)
        draw_card(surface, self.inv_rect, config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)

        inventory = list(getattr(self.app.player, "inventory", []) or [])
        max_slots = int(getattr(self.app.player, "max_inventory_slots", 7))
        item_imgs = getattr(self.app, "item_images", {}) or {}

        visible_count = 3
        max_scroll = max(0, max_slots - visible_count)
        self.inv_scroll_idx = max(0, min(self.inv_scroll_idx, max_scroll))

        # Header Inventaris & Tombol Slide [<] [>]
        is_full = len(inventory) >= max_slots
        hdr_col = config.COLOR_STATUS_DANGER if is_full else config.COLOR_TEXT_PRIMARY
        hdr_suffix = " PENUH" if is_full else ""
        inv_title = font_sm.render(f"Tas Inventaris ({len(inventory)}/{max_slots}){hdr_suffix}", True, hdr_col)
        surface.blit(inv_title, (cx + 14, cy + 8))

        # Posisi tombol slide di kanan atas kartu
        btn_next_x = cx + card_w - 32
        btn_prev_x = btn_next_x - 28
        self.btn_inv_prev.rect = pygame.Rect(btn_prev_x, cy + 6, 24, 22)
        self.btn_inv_next.rect = pygame.Rect(btn_next_x, cy + 6, 24, 22)
        self.btn_inv_prev.draw(surface)
        self.btn_inv_next.draw(surface)

        slot_w = (card_w - 32) // visible_count
        slot_h = 72 if compact else 80
        slot_y = cy + (30 if compact else 34)

        self._slot_tooltips = []

        for i in range(visible_count):
            slot_idx = self.inv_scroll_idx + i
            if slot_idx >= max_slots:
                break
            sx = cx + 12 + i * (slot_w + 4)
            s_rect = pygame.Rect(sx, slot_y, slot_w, slot_h)

            if slot_idx < len(inventory):
                raw_item = inventory[slot_idx]
                meta = get_item_meta(raw_item)
                item_id = meta.get("id", str(raw_item))
                name = meta.get("name", str(raw_item))
                buff = meta.get("badge_mini") or meta.get("badge", "ITEM")
                desc_full = f"{meta.get('stat_text', buff)} - {meta.get('desc', 'Item petualangan.')}"
                slot_key = f"#{slot_idx + 1} {name}"
                self._slot_tooltips.append((s_rect, slot_key, desc_full))

                is_sel = bool(getattr(self, "selected_slot_tip", None) and self.selected_slot_tip[0] == slot_key)
                s_bg = (255, 249, 232) if is_sel else (248, 242, 230)
                s_bd = config.COLOR_ACCENT_BLUE if is_sel else meta.get("color", config.COLOR_ACCENT_GOLD)
                draw_card(surface, s_rect, s_bg, border_color=s_bd, border_radius=6)

                drawn_sprite = False
                if item_id in item_imgs and item_imgs[item_id]:
                    raw_img = item_imgs[item_id]
                    scaled_item = pygame.transform.smoothscale(raw_img, (28, 28))
                    surface.blit(scaled_item, (s_rect.centerx - 14, s_rect.y + 6))
                    drawn_sprite = True

                if not drawn_sprite:
                    ic_surf = font_title.render("[?]", True, config.COLOR_ACCENT_GOLD)
                    surface.blit(ic_surf, (s_rect.centerx - ic_surf.get_width() // 2, s_rect.y + 8))

                nm_fit = fit_text_to_width(font_tiny, name, slot_w - 8)
                nm_surf = font_tiny.render(nm_fit, True, config.COLOR_TEXT_PRIMARY)
                surface.blit(nm_surf, (s_rect.centerx - nm_surf.get_width() // 2, s_rect.y + 38))

                bf_fit = fit_text_to_width(font_tiny, buff, slot_w - 8)
                bf_surf = font_tiny.render(bf_fit, True, config.COLOR_STATUS_SUCCESS)
                surface.blit(bf_surf, (s_rect.centerx - bf_surf.get_width() // 2, s_rect.y + 56))
            else:
                # Slot Kosong (tanpa gambar template)
                draw_card(surface, s_rect, (244, 239, 231), border_color=(220, 210, 195), border_radius=6)
                slot_num = font_tiny.render(f"Slot {slot_idx + 1}", True, (175, 162, 145))
                surface.blit(slot_num, (s_rect.centerx - slot_num.get_width() // 2, s_rect.y + 18))
                empty_lbl = font_tiny.render("Kosong", True, (190, 178, 162))
                surface.blit(empty_lbl, (s_rect.centerx - empty_lbl.get_width() // 2, s_rect.y + 42))

        # Indikator Titik Halaman / Slide (atau pesan feedback upgrade)
        if self.upgrade_feedback:
            fb_col = config.COLOR_STATUS_SUCCESS if self.upgrade_feedback_ok else config.COLOR_STATUS_DANGER
            render_fitted_text(surface, font_tiny, self.upgrade_feedback, fb_col, (cx + 12, slot_y + slot_h + 6), card_w - 24)
        else:
            dot_y = slot_y + slot_h + (7 if compact else 12)
            total_pages = max_scroll + 1
            dot_gap = 6
            dot_radius = 3
            max_dots_shown = min(total_pages, 12)
            total_dots_w = max_dots_shown * (dot_radius * 2) + max(0, max_dots_shown - 1) * dot_gap
            dot_start_x = cx + (card_w - total_dots_w) // 2

            for p in range(max_dots_shown):
                dx = dot_start_x + p * (dot_radius * 2 + dot_gap) + dot_radius
                active_idx = self.inv_scroll_idx if total_pages <= max_dots_shown else int(round(self.inv_scroll_idx * (max_dots_shown - 1) / max(1, total_pages - 1)))
                col = config.COLOR_ACCENT_GOLD if p == active_idx else (210, 198, 180)
                pygame.draw.circle(surface, col, (dx, dot_y), dot_radius)

        # Tombol Upgrade Kapasitas Tas dengan Koin
        upgrade_cost = (
            self.app.player.get_inventory_upgrade_cost()
            if hasattr(self.app.player, "get_inventory_upgrade_cost")
            else 50
        )
        if max_slots >= 20:
            self.btn_upgrade_bag.text = f"Kapasitas Tas Maksimal ({max_slots} Slot)"
            self.btn_upgrade_bag.bg_color = (235, 230, 222)
        else:
            can_afford = gold_val >= upgrade_cost
            self.btn_upgrade_bag.text = f"+1 Slot Tas ({upgrade_cost}G) | Saldo: {gold_val}G"
            self.btn_upgrade_bag.bg_color = (250, 240, 212) if can_afford else (240, 234, 226)
        self.btn_upgrade_bag.rect = pygame.Rect(cx + 12, cy + inv_h - (28 if compact else 32), card_w - 24, 22 if compact else 24)
        self.btn_upgrade_bag.draw(surface)

        # 4. PANDUAN KONTROL CEPAT
        cy += inv_h + gap
        keys_info = [
            ("W A S D / Arrow", "Gerak & Auto-Warp Pintu Warung"),
            ("[E] / Dekati Peti", "Buka Peti & Portal Menara"),
            ("[C] Dekat Warga", "Ngobrol Bubble Chat & Rekrut"),
            ("[SPACE]", "Panggil NPC Patroli ke posisi"),
            ("[Tab] / [T]", "Panel Inspektur / Pohon AI"),
        ]
        line_h = max(19 if compact else 22, font_tiny.get_height() + (3 if compact else 6))
        guide_h = (30 if compact else 36) + len(keys_info) * line_h + (4 if compact else 8)
        guide_rect = pygame.Rect(cx, cy, card_w, guide_h)
        draw_card(surface, guide_rect, config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)

        gd_title = font_sm.render("Petunjuk Kontrol", True, config.COLOR_TEXT_PRIMARY)
        surface.blit(gd_title, (cx + 14, cy + (6 if compact else 8)))

        for idx, (k_btn, k_desc) in enumerate(keys_info):
            ky = cy + (26 if compact else 32) + idx * line_h
            kb_surf = font_tiny.render(k_btn, True, config.COLOR_ACCENT_GOLD)
            kd_surf = font_tiny.render(f": {k_desc}", True, config.COLOR_TEXT_PRIMARY)
            surface.blit(kb_surf, (cx + 14, ky))
            surface.blit(kd_surf, (cx + 14 + kb_surf.get_width(), ky))

        tip = getattr(self, "selected_slot_tip", None)
        if tip:
            t_name, t_desc, t_rect = tip
            tip_r = pygame.Rect(cx, slot_y + slot_h + 6, card_w, 42)
            draw_card(surface, tip_r, (255, 253, 248), border_color=config.COLOR_ACCENT_BLUE, border_radius=6)
            surface.blit(font_tiny.render(f"{t_name}:", True, config.COLOR_ACCENT_BLUE), (tip_r.x + 8, tip_r.y + 4))
            render_fitted_text(surface, font_tiny, t_desc, config.COLOR_TEXT_PRIMARY, (tip_r.x + 8, tip_r.y + 20), card_w - 16)

        cy += guide_h + (6 if compact else 14)
        self.btn_call.rect = pygame.Rect(cx, cy, card_w, 32 if compact else 42)
        self.btn_call.draw(surface)

    def draw_popups(self, surface: pygame.Surface) -> None:
        pass
