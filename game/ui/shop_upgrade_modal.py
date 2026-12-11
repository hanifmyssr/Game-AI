"""ShopUpgradeModal: Modal Upgrade Warung & Pesan Peti Suplai menggunakan Gold Warung."""

import os
from typing import Any, Dict, List, Optional, Tuple
import pygame

from ..core import config
from .components import draw_card, draw_badge_pill, render_fitted_text

MOUSEBUTTONDOWN = getattr(pygame, "MOUSEBUTTONDOWN", 1025)
KEYDOWN = getattr(pygame, "KEYDOWN", 768)
K_ESCAPE = getattr(pygame, "K_ESCAPE", 27)
SRCALPHA = getattr(pygame, "SRCALPHA", 0x00010000)


class ShopUpgradeModal:
    """Modal interaktif untuk upgrade Meja Etalase, Logistik Stocker, Kasir, dan Peti Suplai."""

    def __init__(self, fonts: Dict[str, pygame.font.Font], app_ref: Any):
        self.fonts = fonts
        self.app = app_ref
        self.is_open: bool = False
        self.panel_rect = pygame.Rect(0, 0, 560, 480)
        self.close_rect = pygame.Rect(0, 0, 28, 28)
        self.active_tab: str = "UPGRADE"  # "UPGRADE" atau "POTION"
        self.tab_upgrade_rect = pygame.Rect(0, 0, 0, 0)
        self.tab_potion_rect = pygame.Rect(0, 0, 0, 0)
        self.upgrade_buttons: List[Tuple[pygame.Rect, str]] = []
        self.potion_buttons: List[Tuple[pygame.Rect, str]] = []
        self.supply_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.feedback_msg: str = ""
        self.feedback_ok: bool = True
        self._coin_cache: Dict[int, Optional[pygame.Surface]] = {}
        self._icon_cache: Dict[Tuple[str, int], Optional[pygame.Surface]] = {}

    def open(self, tab: str = "UPGRADE") -> None:
        self.is_open = True
        self.active_tab = tab if tab in ("UPGRADE", "POTION") else "UPGRADE"
        self.feedback_msg = ""

    def _get_item_icon(self, rel_path: str, size: int = 28) -> Optional[pygame.Surface]:
        key = (rel_path, size)
        if key in self._icon_cache:
            return self._icon_cache[key]
        full = os.path.join(config.ASSET_DIR, rel_path.replace("/", os.sep))
        surf = None
        if os.path.exists(full):
            try:
                raw = pygame.image.load(full)
                if pygame.display.get_surface() is not None:
                    raw = raw.convert_alpha()
                surf = pygame.transform.smoothscale(raw, (size, size))
            except Exception:
                surf = None
        self._icon_cache[key] = surf
        return surf

    def close(self) -> None:
        self.is_open = False

    def toggle(self) -> None:
        if self.is_open:
            self.close()
        else:
            self.open()

    def _get_coin_icon(self, size: int) -> Optional[pygame.Surface]:
        if size in self._coin_cache:
            return self._coin_cache[size]
        econ = getattr(self.app, "shop_economy", None)
        rel = getattr(econ, "COIN_ICON_PATH", "ui/shop_icons/coin/a_shining_gold_coin_with_a_cat/rotations/south.png")
        full = os.path.join(config.ASSET_DIR, rel.replace("/", os.sep))
        surf = None
        if os.path.exists(full):
            try:
                raw = pygame.image.load(full)
                if pygame.display.get_surface() is not None:
                    raw = raw.convert_alpha()
                surf = pygame.transform.smoothscale(raw, (size, size))
            except Exception:
                surf = None
        self._coin_cache[size] = surf
        return surf

    def _trigger_upgrade(self, key: str) -> None:
        econ = getattr(self.app, "shop_economy", None)
        mas = getattr(self.app, "shop_mas", None)
        if not econ:
            return
        ok, msg = econ.purchase_upgrade(key)
        self.feedback_ok = ok
        self.feedback_msg = msg
        if ok:
            if hasattr(self.app, "audio") and hasattr(self.app.audio, "play_chest_win"):
                self.app.audio.play_chest_win()
            if mas:
                mas.post_message("Bolu", "Warung", "UPGRADE", msg)
                if key == "table_tier" and econ.total_warehouse_count() > 0:
                    mas.request_restock(silent_if_pending=True)
            if hasattr(self.app, "overlay") and hasattr(self.app.overlay, "nav_rail"):
                self.app.overlay.nav_rail.set_badge(8, active=True, color=config.COLOR_ACCENT_GOLD)

    def _trigger_supply_crate(self) -> None:
        econ = getattr(self.app, "shop_economy", None)
        mas = getattr(self.app, "shop_mas", None)
        if not econ:
            return
        chests = getattr(self.app, "shop_chests", [])
        ok, msg, refilled = econ.buy_supply_crate(shop_chests=chests)
        self.feedback_ok = ok
        self.feedback_msg = msg
        if ok:
            if hasattr(self.app, "audio") and hasattr(self.app.audio, "play_chest_win"):
                self.app.audio.play_chest_win()
            if mas:
                mas.post_message("Pedagang", "Bolu", "SUPPLY_CRATE", msg)
                if refilled:
                    mas.spawn_fx_popup(refilled["pos"], "Suplai Baru!", icon_path=econ.COIN_ICON_PATH, color=(255, 225, 85), duration=2.6)
                else:
                    mas.request_restock(silent_if_pending=True)

    def _trigger_buy_potion(self, pkey: str) -> None:
        econ = getattr(self.app, "shop_economy", None)
        player = getattr(self.app, "player", None)
        mas = getattr(self.app, "shop_mas", None)
        if not econ:
            return
        ok, msg = econ.buy_player_potion(pkey, player)
        self.feedback_ok = ok
        self.feedback_msg = msg
        if ok:
            if hasattr(self.app, "audio") and hasattr(self.app.audio, "play_chest_win"):
                self.app.audio.play_chest_win()
            if mas:
                mas.post_message("Apotek", "Bolu", "POTION", msg)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.is_open:
            return False
        if event.type == KEYDOWN and event.key == K_ESCAPE:
            self.close()
            return True
        if event.type == MOUSEBUTTONDOWN and event.button == 1 and hasattr(event, "pos"):
            pos = event.pos
            if not self.panel_rect.collidepoint(pos) or self.close_rect.collidepoint(pos):
                self.close()
                return True
            if self.tab_upgrade_rect.collidepoint(pos):
                self.active_tab = "UPGRADE"
                self.feedback_msg = ""
                return True
            if self.tab_potion_rect.collidepoint(pos):
                self.active_tab = "POTION"
                self.feedback_msg = ""
                return True
            if self.active_tab == "UPGRADE":
                for rect, ukey in self.upgrade_buttons:
                    if rect.collidepoint(pos):
                        self._trigger_upgrade(ukey)
                        return True
                if self.supply_btn_rect.collidepoint(pos):
                    self._trigger_supply_crate()
                    return True
            else:
                for rect, pkey in self.potion_buttons:
                    if rect.collidepoint(pos):
                        self._trigger_buy_potion(pkey)
                        return True
            return True
        return False

    def draw(self, surface: pygame.Surface) -> None:
        if not self.is_open:
            return
        econ = getattr(self.app, "shop_economy", None)
        if not econ:
            return

        sw, sh = surface.get_size()
        font_lg = self.fonts.get("lg") or self.fonts.get("md") or pygame.font.Font(None, 20)
        font_sm = self.fonts.get("sm") or pygame.font.Font(None, 15)
        font_tiny = self.fonts.get("tiny") or pygame.font.Font(None, 12)

        # Backdrop gelap lembut
        dim = pygame.Surface((sw, sh), SRCALPHA)
        dim.fill((20, 14, 10, 155))
        surface.blit(dim, (0, 0))

        mw = min(590, sw - 40)
        mh = min(532, sh - 36)
        self.panel_rect = pygame.Rect((sw - mw) // 2, (sh - mh) // 2, mw, mh)
        draw_card(surface, self.panel_rect, (250, 245, 236), border_color=config.COLOR_ACCENT_GOLD, border_radius=12)

        # Header
        px, py = self.panel_rect.x + 18, self.panel_rect.y + 14
        hdr_txt = f"WARUNG & KEDAI RAMUAN BOLU (Lv.{econ.get_shop_overall_level()})"
        hdr = font_lg.render(hdr_txt, True, config.COLOR_TEXT_PRIMARY)
        surface.blit(hdr, (px, py))

        # Saldo Gold dengan Ikon Koin Asli
        coin_22 = self._get_coin_icon(22)
        gold_str = f"{econ.gold} G"
        gw = font_sm.size(gold_str)[0] + (36 if coin_22 else 20)
        gold_pill = pygame.Rect(self.panel_rect.right - gw - 52, py - 2, gw, 28)
        draw_card(surface, gold_pill, (255, 248, 224), border_color=config.COLOR_ACCENT_GOLD, border_radius=8)
        gx = gold_pill.x + 8
        if coin_22:
            surface.blit(coin_22, (gx, gold_pill.centery - 11))
            gx += 24
        gs = font_sm.render(gold_str, True, (155, 92, 16))
        surface.blit(gs, (gx, gold_pill.centery - gs.get_height() // 2))

        # Tombol Tutup [X]
        self.close_rect = pygame.Rect(self.panel_rect.right - 40, py - 2, 28, 28)
        draw_card(surface, self.close_rect, (242, 230, 215), border_color=config.COLOR_CARD_BORDER, border_radius=6)
        xs = font_sm.render("X", True, config.COLOR_TEXT_PRIMARY)
        surface.blit(xs, xs.get_rect(center=self.close_rect.center))

        # Sub-Tab Switcher: Upgrade Warung | Kedai Ramuan
        tab_y = py + 32
        tab_w = (mw - 46) // 2
        self.tab_upgrade_rect = pygame.Rect(px, tab_y, tab_w, 28)
        self.tab_potion_rect = pygame.Rect(px + tab_w + 10, tab_y, tab_w, 28)
        for tr, tlbl, is_act in (
            (self.tab_upgrade_rect, "Upgrade Warung", self.active_tab == "UPGRADE"),
            (self.tab_potion_rect, "Kedai Ramuan Bolu (4 Potion)", self.active_tab == "POTION"),
        ):
            t_bg = (255, 246, 218) if is_act else (240, 234, 224)
            t_bd = config.COLOR_ACCENT_GOLD if is_act else config.COLOR_CARD_BORDER
            t_col = (120, 62, 14) if is_act else config.COLOR_TEXT_SECONDARY
            draw_card(surface, tr, t_bg, border_color=t_bd, border_radius=7)
            ts = font_sm.render(tlbl, True, t_col)
            surface.blit(ts, ts.get_rect(center=tr.center))

        cy = tab_y + 38
        card_w = mw - 36
        coin_16 = self._get_coin_icon(16)
        self.upgrade_buttons = []
        self.potion_buttons = []
        self.supply_btn_rect = pygame.Rect(0, 0, 0, 0)

        if self.active_tab == "POTION":
            player = getattr(self.app, "player", None)
            p_hp = int(getattr(player, "persistent_hp", config.MAX_HP)) if player else config.MAX_HP
            p_pot = int(getattr(player, "persistent_potions", 0)) if player else 0
            p_atk = int(getattr(player, "atk_bonus", 0)) if player else 0
            p_def = int(getattr(player, "def_bonus", 0)) if player else 0
            stat_line = f"Status Bolu: HP {p_hp}/{config.MAX_HP}  |  Ramuan {p_pot}x  |  ATK +{p_atk}  |  DEF +{p_def}"
            render_fitted_text(surface, font_tiny, stat_line, config.COLOR_ACCENT_BLUE, (px, cy), card_w)
            cy += 22

            p_card_h = 84
            for pkey in ("hp_potion", "full_heal", "atk_elixir", "def_elixir"):
                pdef = econ.POTION_SHOP_DEFS[pkey]
                cost = int(pdef["cost"])
                max_q = int(pdef.get("max_qty", 0))
                bought = econ.elixir_purchases.get(pkey, 0)
                prect = pygame.Rect(px, cy, card_w, p_card_h)
                draw_card(surface, prect, config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)

                ic = self._get_item_icon(pdef["icon_path"], 32)
                if ic:
                    surface.blit(ic, (prect.x + 12, prect.centery - 16))
                tx = prect.x + 54
                surface.blit(font_sm.render(pdef["name"], True, config.COLOR_TEXT_PRIMARY), (tx, prect.y + 12))
                if max_q > 0:
                    q_lbl = f"Beli: {bought}/{max_q}"
                    qw = font_tiny.size(q_lbl)[0] + 12
                    draw_badge_pill(surface, pygame.Rect(prect.right - 144 - qw, prect.y + 12, qw, 18), q_lbl, (236, 244, 255), config.COLOR_ACCENT_BLUE, font_tiny, border_color=config.COLOR_ACCENT_BLUE)
                render_fitted_text(surface, font_tiny, pdef["desc"], config.COLOR_TEXT_SECONDARY, (tx, prect.y + 38), card_w - 196)

                btn_r = pygame.Rect(prect.right - 132, prect.centery - 18, 120, 36)
                sold_out = (max_q > 0 and bought >= max_q)
                can_buy = (not sold_out) and (econ.gold >= cost)
                if sold_out:
                    draw_card(surface, btn_r, (232, 248, 236), border_color=config.COLOR_STATUS_SUCCESS, border_radius=7)
                    ms = font_sm.render("MAKS", True, config.COLOR_STATUS_SUCCESS)
                    surface.blit(ms, ms.get_rect(center=btn_r.center))
                else:
                    bg = (232, 248, 236) if can_buy else (238, 232, 224)
                    bd = config.COLOR_STATUS_SUCCESS if can_buy else (195, 185, 172)
                    tc = (26, 110, 56) if can_buy else config.COLOR_TEXT_MUTED
                    draw_card(surface, btn_r, bg, border_color=bd, border_radius=7)
                    bs = font_tiny.render(f"Beli {cost}G", True, tc)
                    tw = bs.get_width() + (20 if coin_16 else 0)
                    bx = btn_r.centerx - tw // 2
                    if coin_16:
                        surface.blit(coin_16, (bx, btn_r.centery - 8))
                        bx += 20
                    surface.blit(bs, (bx, btn_r.centery - bs.get_height() // 2))
                    self.potion_buttons.append((btn_r, pkey))
                cy += p_card_h + 8

            fb_y = cy + 6
            fb_txt = self.feedback_msg or "Tukarkan koin Warung menjadi ramuan tempur & eliksir permanen!"
            fb_col = (config.COLOR_STATUS_SUCCESS if self.feedback_ok else config.COLOR_STATUS_DANGER) if self.feedback_msg else config.COLOR_TEXT_MUTED
            render_fitted_text(surface, font_tiny, fb_txt, fb_col, (px + 4, fb_y), card_w - 8)
            return

        # Tab UPGRADE: 3 Kartu Jalur Upgrade
        card_h = 84

        for ukey in ("table_tier", "stocker_tier", "cashier_tier"):
            udef = econ.UPGRADE_DEFS[ukey]
            lv = econ.get_upgrade_level(ukey)
            max_lv = udef["max_level"]
            cost = econ.get_next_upgrade_cost(ukey)
            crect = pygame.Rect(px, cy, card_w, card_h)
            draw_card(surface, crect, config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)

            # Judul + Pill Level
            title_s = font_sm.render(udef["name"], True, config.COLOR_TEXT_PRIMARY)
            surface.blit(title_s, (crect.x + 12, crect.y + 10))
            lv_lbl = f"Lv.{lv}/{max_lv}"
            lw = font_tiny.size(lv_lbl)[0] + 14
            lv_col = config.COLOR_STATUS_SUCCESS if lv >= max_lv else config.COLOR_ACCENT_BLUE
            draw_badge_pill(surface, pygame.Rect(crect.x + 18 + title_s.get_width(), crect.y + 9, lw, 18), lv_lbl, (236, 244, 255), lv_col, font_tiny, border_color=lv_col)

            # 3-segment progress bar
            seg_x = crect.x + 12
            seg_y = crect.y + 34
            for i in range(max_lv):
                sr = pygame.Rect(seg_x + i * 38, seg_y, 32, 6)
                scol = config.COLOR_ACCENT_GOLD if i < lv else (225, 215, 200)
                pygame.draw.rect(surface, scol, sr, border_radius=3)

            # Deskripsi efek saat ini & level berikutnya
            cur_desc = udef["levels"][lv]["desc"]
            nxt_desc = udef["levels"][lv + 1]["desc"] if lv < max_lv else "Level maksimal tercapai!"
            render_fitted_text(surface, font_tiny, f"Aktif: {cur_desc}", config.COLOR_TEXT_SECONDARY, (crect.x + 12, crect.y + 46), card_w - 156)
            render_fitted_text(surface, font_tiny, f"Berikutnya: {nxt_desc}", config.COLOR_ACCENT_BLUE if lv < max_lv else config.COLOR_STATUS_SUCCESS, (crect.x + 12, crect.y + 64), card_w - 156)

            # Tombol Upgrade / MAX
            btn_r = pygame.Rect(crect.right - 132, crect.centery - 18, 120, 36)
            if cost is None:
                draw_card(surface, btn_r, (232, 248, 236), border_color=config.COLOR_STATUS_SUCCESS, border_radius=7)
                ms = font_sm.render("MAX", True, config.COLOR_STATUS_SUCCESS)
                surface.blit(ms, ms.get_rect(center=btn_r.center))
            else:
                can_buy = econ.gold >= cost
                bg = (232, 248, 236) if can_buy else (238, 232, 224)
                bd = config.COLOR_STATUS_SUCCESS if can_buy else (195, 185, 172)
                tc = (26, 110, 56) if can_buy else config.COLOR_TEXT_MUTED
                draw_card(surface, btn_r, bg, border_color=bd, border_radius=7)
                blbl = f"Upgrade {cost}G"
                bs = font_tiny.render(blbl, True, tc)
                total_w = bs.get_width() + (20 if coin_16 else 0)
                bx = btn_r.centerx - total_w // 2
                if coin_16:
                    surface.blit(coin_16, (bx, btn_r.centery - 8))
                    bx += 20
                surface.blit(bs, (bx, btn_r.centery - bs.get_height() // 2))
                self.upgrade_buttons.append((btn_r, ukey))

            cy += card_h + 10

        # Kartu Pesan Peti Suplai Pedagang (100G)
        sup_rect = pygame.Rect(px, cy, card_w, 72)
        draw_card(surface, sup_rect, (254, 249, 236), border_color=config.COLOR_ACCENT_GOLD, border_radius=8)
        surface.blit(font_sm.render("Pesan Peti Suplai Pedagang (Re-Stock Chest)", True, config.COLOR_TEXT_PRIMARY), (sup_rect.x + 12, sup_rect.y + 10))
        render_fitted_text(surface, font_tiny, "Isi ulang 1 Peti Loot di Map Toko (+3 senjata/artefak langka) agar modal berputar.", config.COLOR_TEXT_SECONDARY, (sup_rect.x + 12, sup_rect.y + 34), card_w - 156)
        render_fitted_text(surface, font_tiny, "Jika semua peti masih tertutup, barang langsung masuk ke Gudang Warung.", config.COLOR_TEXT_MUTED, (sup_rect.x + 12, sup_rect.y + 50), card_w - 156)

        self.supply_btn_rect = pygame.Rect(sup_rect.right - 132, sup_rect.centery - 18, 120, 36)
        can_sup = econ.gold >= econ.SUPPLY_CRATE_COST_GOLD
        s_bg = (255, 242, 206) if can_sup else (238, 232, 224)
        s_bd = config.COLOR_ACCENT_GOLD if can_sup else (195, 185, 172)
        s_tc = (140, 78, 12) if can_sup else config.COLOR_TEXT_MUTED
        draw_card(surface, self.supply_btn_rect, s_bg, border_color=s_bd, border_radius=7)
        slbl = f"Pesan {econ.SUPPLY_CRATE_COST_GOLD}G"
        ss = font_tiny.render(slbl, True, s_tc)
        tw = ss.get_width() + (20 if coin_16 else 0)
        sx = self.supply_btn_rect.centerx - tw // 2
        if coin_16:
            surface.blit(coin_16, (sx, self.supply_btn_rect.centery - 8))
            sx += 20
        surface.blit(ss, (sx, self.supply_btn_rect.centery - ss.get_height() // 2))

        # Status Feedback Bawah
        fb_y = sup_rect.bottom + 12
        fb_txt = self.feedback_msg or "Tekan [ESC] atau klik luar kotak untuk menutup."
        fb_col = (config.COLOR_STATUS_SUCCESS if self.feedback_ok else config.COLOR_STATUS_DANGER) if self.feedback_msg else config.COLOR_TEXT_MUTED
        render_fitted_text(surface, font_tiny, fb_txt, fb_col, (px + 4, fb_y), card_w - 8)
