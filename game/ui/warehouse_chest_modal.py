"""WarehouseChestModal: UI Modal Peti Gudang Warung untuk transfer manual item & upgrade peti."""

import os
from typing import Any, Dict, List, Optional, Tuple
import pygame

from ..core import config
from ..core.item_catalog import get_item_meta
from .components import draw_card, draw_badge_pill, fit_text_to_width, render_fitted_text

SRCALPHA = getattr(pygame, "SRCALPHA", 0x00010000)
MOUSEBUTTONDOWN = getattr(pygame, "MOUSEBUTTONDOWN", 1025)
KEYDOWN = getattr(pygame, "KEYDOWN", 768)
K_ESCAPE = getattr(pygame, "K_ESCAPE", 27)


class WarehouseChestModal:
    """Modal interaktif untuk membuka Peti Gudang 1/2/3, memindahkan item manual, dan upgrade slot."""

    def __init__(self, app_ref: Any):
        self.app = app_ref
        self.visible: bool = False
        self.active_chest_id: str = "storage_vault"
        self.feedback_msg: str = ""
        self.feedback_ok: bool = True
        self.feedback_timer: float = 0.0

        # Clickable hitboxes rebuilt each draw
        self._modal_rect = pygame.Rect(0, 0, 0, 0)
        self._close_rect = pygame.Rect(0, 0, 0, 0)
        self._tab_rects: List[Tuple[str, pygame.Rect]] = []
        self._player_slot_rects: List[Tuple[int, pygame.Rect]] = []
        self._chest_slot_rects: List[Tuple[int, pygame.Rect]] = []
        self._unlock_btn_rect = pygame.Rect(0, 0, 0, 0)
        self._upgrade_btn_rect = pygame.Rect(0, 0, 0, 0)
        self._icon_cache: Dict[Tuple[str, int], Optional[pygame.Surface]] = {}

    def open(self, chest_id: str = "storage_vault") -> None:
        self.visible = True
        self.active_chest_id = chest_id or "storage_vault"
        self.feedback_msg = ""
        self.feedback_timer = 0.0

    def close(self) -> None:
        self.visible = False
        self.feedback_msg = ""
        self.feedback_timer = 0.0

    def update(self, dt: float) -> None:
        if self.feedback_timer > 0.0:
            self.feedback_timer = max(0.0, self.feedback_timer - dt)
            if self.feedback_timer <= 0.0:
                self.feedback_msg = ""

    def _set_feedback(self, ok: bool, msg: str) -> None:
        self.feedback_ok = ok
        self.feedback_msg = msg
        self.feedback_timer = 3.5

    def _get_item_icon(self, item_id: str, size: int = 30) -> Optional[pygame.Surface]:
        key = (item_id, size)
        if key in self._icon_cache:
            return self._icon_cache[key]

        surf = None
        # 1. Cek app.item_images (ui/items + Icons)
        item_imgs = getattr(self.app, "item_images", {}) or {}
        if item_id in item_imgs and item_imgs[item_id]:
            try:
                surf = pygame.transform.smoothscale(item_imgs[item_id], (size, size))
            except Exception:
                surf = None

        # 2. Cek katalog shop_economy (artefak toko seperti ancient_bronze_sword, dll.)
        if surf is None:
            econ = getattr(self.app, "shop_economy", None)
            info = econ.get_item_info(item_id) if econ else None
            rel = info.get("icon_path", "") if info else ""
            if not rel:
                rel = get_item_meta(item_id).get("icon_path", "")
            if rel:
                full = os.path.join(config.ASSET_DIR, *rel.split("/"))
                if os.path.exists(full):
                    try:
                        raw = pygame.image.load(full).convert_alpha()
                        surf = pygame.transform.smoothscale(raw, (size, size))
                    except Exception:
                        surf = None

        self._icon_cache[key] = surf
        return surf

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.visible:
            return False

        if event.type == KEYDOWN and event.key == K_ESCAPE:
            self.close()
            return True

        if event.type == MOUSEBUTTONDOWN and event.button == 1 and hasattr(event, "pos"):
            pos = event.pos
            # Tutup jika klik di luar modal atau tombol tutup
            if self._close_rect.collidepoint(pos) or (self._modal_rect.width > 0 and not self._modal_rect.collidepoint(pos)):
                self.close()
                return True

            # Tab Peti Gudang 1 / 2 / 3
            for cid, trect in self._tab_rects:
                if trect.collidepoint(pos):
                    self.active_chest_id = cid
                    self.feedback_msg = ""
                    return True

            econ = getattr(self.app, "shop_economy", None)
            player = getattr(self.app, "player", None)
            mas = getattr(self.app, "shop_mas", None)
            if not econ or not player:
                return True

            # Tombol Buka Kunci Peti (jika terkunci)
            if self._unlock_btn_rect.width > 0 and self._unlock_btn_rect.collidepoint(pos):
                ok, msg = econ.unlock_warehouse_chest(self.active_chest_id)
                self._set_feedback(ok, msg)
                return True

            # Tombol Upgrade Kapasitas Peti (+2 Slot, maks 20)
            if self._upgrade_btn_rect.width > 0 and self._upgrade_btn_rect.collidepoint(pos):
                ok, msg = econ.upgrade_warehouse_chest_capacity(self.active_chest_id)
                self._set_feedback(ok, msg)
                return True

            # Klik item di Tas Inventaris Bolu -> pindahkan manual ke Peti Gudang aktif
            for inv_idx, srect in self._player_slot_rects:
                if srect.collidepoint(pos):
                    ok, msg = econ.transfer_player_item_to_chest(player, inv_idx, self.active_chest_id)
                    self._set_feedback(ok, msg)
                    if ok and mas:
                        mas.post_message("Bolu", "Gudang", "MANUAL_DEPOSIT", msg)
                        if econ.hired_stocker and getattr(econ, "hired_orchestrator", None):
                            mas.request_restock(silent_if_pending=True)
                    return True

            # Klik item di Peti Gudang -> ambil kembali ke Tas Inventaris Bolu
            for ch_idx, crect in self._chest_slot_rects:
                if crect.collidepoint(pos):
                    ok, msg = econ.transfer_chest_item_to_player(player, self.active_chest_id, ch_idx)
                    self._set_feedback(ok, msg)
                    return True

            return True

        return False

    def draw(self, surface: pygame.Surface, fonts: Dict[str, pygame.font.Font]) -> None:
        if not self.visible:
            return

        econ = getattr(self.app, "shop_economy", None)
        player = getattr(self.app, "player", None)
        if not econ or not player:
            return

        sw, sh = surface.get_size()
        font_title = fonts.get("title") or pygame.font.Font(None, 20)
        font_bubble = fonts.get("bubble") or pygame.font.Font(None, 17)
        font_sm = fonts.get("sm") or pygame.font.Font(None, 15)
        font_tiny = fonts.get("tiny") or pygame.font.Font(None, 13)

        # Backdrop gelap transparan
        overlay = pygame.Surface((sw, sh), SRCALPHA)
        overlay.fill((22, 16, 12, 155))
        surface.blit(overlay, (0, 0))

        mw = min(740, sw - 40)
        mh = min(510, sh - 40)
        mx = (sw - mw) // 2
        my = (sh - mh) // 2
        self._modal_rect = pygame.Rect(mx, my, mw, mh)
        draw_card(surface, self._modal_rect, (255, 251, 243), border_color=(188, 155, 112), border_radius=12)

        # Header
        hdr_h = 46
        hdr_rect = pygame.Rect(mx + 2, my + 2, mw - 4, hdr_h)
        pygame.draw.rect(surface, (246, 236, 218), hdr_rect, border_radius=10)
        pygame.draw.line(surface, (218, 198, 170), (mx + 12, my + hdr_h), (mx + mw - 12, my + hdr_h), 1)

        title_s = font_title.render("PETI GUDANG WARUNG", True, (68, 42, 18))
        surface.blit(title_s, (mx + 18, my + (hdr_h - title_s.get_height()) // 2))

        # Badge saldo Gold
        gold_badge = pygame.Rect(mx + 250, my + 11, 130, 26)
        draw_badge_pill(surface, gold_badge, f"Saldo: {econ.gold} G", (255, 245, 214), (155, 92, 14), font_sm)

        # Tombol Tutup [ESC]
        self._close_rect = pygame.Rect(mx + mw - 104, my + 10, 88, 26)
        draw_card(surface, self._close_rect, (248, 234, 228), border_color=(198, 110, 95), border_radius=6)
        cl_s = font_tiny.render("[ESC] Tutup", True, (155, 48, 42))
        surface.blit(cl_s, cl_s.get_rect(center=self._close_rect.center))

        # Baris Tab Peti 1 / 2 / 3
        tab_y = my + hdr_h + 10
        tab_h = 30
        tab_gap = 8
        tab_w = (mw - 36 - tab_gap * 2) // 3
        self._tab_rects = []
        for idx, cid in enumerate(econ.WAREHOUSE_CHEST_ORDER):
            st = econ.get_warehouse_chest(cid)
            if not st:
                continue
            tx = mx + 18 + idx * (tab_w + tab_gap)
            trect = pygame.Rect(tx, tab_y, tab_w, tab_h)
            self._tab_rects.append((cid, trect))
            is_active = (cid == self.active_chest_id)
            unlocked = bool(st.get("unlocked", False))
            if is_active:
                t_bg = (255, 247, 224) if unlocked else (252, 238, 236)
                t_bd = config.COLOR_ACCENT_GOLD if unlocked else config.COLOR_STATUS_DANGER
            else:
                t_bg = (244, 238, 228)
                t_bd = (212, 198, 178)
            draw_card(surface, trect, t_bg, border_color=t_bd, border_radius=7)
            lbl = (
                f"{st['name']} ({len(st['items'])}/{st['capacity']})"
                if unlocked
                else f"{st['name']} [TERKUNCI]"
            )
            t_col = (52, 34, 18) if unlocked else (165, 55, 50)
            ls = font_tiny.render(fit_text_to_width(font_tiny, lbl, tab_w - 12), True, t_col)
            surface.blit(ls, ls.get_rect(center=trect.center))

        # Dua Kolom Utama: Kiri (Tas Bolu) & Kanan (Peti Gudang Aktif)
        body_y = tab_y + tab_h + 10
        body_h = mh - (body_y - my) - 48
        col_gap = 12
        left_w = int((mw - 36 - col_gap) * 0.44)
        right_w = (mw - 36 - col_gap) - left_w

        left_rect = pygame.Rect(mx + 18, body_y, left_w, body_h)
        right_rect = pygame.Rect(left_rect.right + col_gap, body_y, right_w, body_h)
        draw_card(surface, left_rect, (250, 245, 235), border_color=(215, 200, 178), border_radius=8)
        draw_card(surface, right_rect, (250, 245, 235), border_color=(215, 200, 178), border_radius=8)

        # --- PANEL KIRI: TAS INVENTARIS BOLU ---
        inv = list(getattr(player, "inventory", []) or [])
        max_inv = int(getattr(player, "max_inventory_slots", 7))
        lh = font_sm.render(f"Tas Bolu ({len(inv)}/{max_inv})", True, (58, 38, 20))
        surface.blit(lh, (left_rect.x + 12, left_rect.y + 8))
        lsub = font_tiny.render("Klik item -> simpan ke peti", True, (130, 110, 88))
        surface.blit(lsub, (left_rect.x + 12, left_rect.y + 27))

        self._player_slot_rects = []
        p_cols = 4
        p_gap = 6
        p_pad = 12
        p_sw = (left_rect.width - p_pad * 2 - p_gap * (p_cols - 1)) // p_cols
        p_sh = 56
        p_sy = left_rect.y + 46
        mouse_pos = pygame.mouse.get_pos()
        hovered_tip: Optional[Tuple[str, str]] = None

        max_visible_p = min(max_inv, 20)
        for idx in range(max_visible_p):
            r_idx = idx // p_cols
            c_idx = idx % p_cols
            sx = left_rect.x + p_pad + c_idx * (p_sw + p_gap)
            sy = p_sy + r_idx * (p_sh + p_gap)
            if sy + p_sh > left_rect.bottom - 8:
                break
            srect = pygame.Rect(sx, sy, p_sw, p_sh)
            if idx < len(inv):
                raw_k = str(inv[idx])
                meta = get_item_meta(raw_k)
                iid = econ.resolve_item_id(raw_k) or meta.get("id", raw_k)
                hov = srect.collidepoint(mouse_pos)
                draw_card(
                    surface,
                    srect,
                    (255, 250, 232) if hov else (255, 253, 248),
                    border_color=config.COLOR_ACCENT_GOLD if hov else (210, 192, 165),
                    border_radius=6,
                )
                ic = self._get_item_icon(iid, 28)
                if ic:
                    surface.blit(ic, (srect.centerx - 14, srect.y + 5))
                nm = fit_text_to_width(font_tiny, meta.get("name", raw_k), p_sw - 6)
                ns = font_tiny.render(nm, True, (52, 38, 24))
                surface.blit(ns, (srect.centerx - ns.get_width() // 2, srect.bottom - 18))
                self._player_slot_rects.append((idx, srect))
                if hov:
                    hovered_tip = (meta.get("name", raw_k), f"Klik untuk simpan ke Peti | Harga jual: {econ.get_sell_price(iid)}G")
            else:
                draw_card(surface, srect, (242, 236, 226), border_color=(220, 210, 195), border_radius=6)
                es = font_tiny.render(f"{idx + 1}", True, (182, 170, 152))
                surface.blit(es, es.get_rect(center=srect.center))

        # --- PANEL KANAN: ISI PETI GUDANG AKTIF ---
        st = econ.get_warehouse_chest(self.active_chest_id) or econ.get_warehouse_chest("storage_vault")
        self._chest_slot_rects = []
        self._unlock_btn_rect = pygame.Rect(0, 0, 0, 0)
        self._upgrade_btn_rect = pygame.Rect(0, 0, 0, 0)

        if st and not st.get("unlocked", False):
            # Tampilan Peti Terkunci
            lock_title = font_bubble.render(f"{st['name']} TERKUNCI", True, (170, 50, 45))
            surface.blit(lock_title, lock_title.get_rect(center=(right_rect.centerx, right_rect.y + 72)))

            info1 = font_sm.render("Upgrade untuk membuka peti gudang baru!", True, (75, 58, 42))
            info2 = font_tiny.render("Kapasitas awal: 10 slot (dapat di-upgrade hingga 20 slot).", True, (120, 102, 82))
            surface.blit(info1, info1.get_rect(center=(right_rect.centerx, right_rect.y + 114)))
            surface.blit(info2, info2.get_rect(center=(right_rect.centerx, right_rect.y + 138)))

            ucost = econ.get_warehouse_chest_unlock_cost(st["id"])
            can_buy = econ.gold >= ucost
            ub_w, ub_h = 240, 38
            self._unlock_btn_rect = pygame.Rect(right_rect.centerx - ub_w // 2, right_rect.y + 180, ub_w, ub_h)
            ub_hov = self._unlock_btn_rect.collidepoint(mouse_pos)
            u_bg = (255, 242, 198) if (can_buy and ub_hov) else ((250, 236, 192) if can_buy else (238, 232, 224))
            u_bd = config.COLOR_ACCENT_GOLD if can_buy else (195, 185, 172)
            draw_card(surface, self._unlock_btn_rect, u_bg, border_color=u_bd, border_radius=8)
            u_lbl = font_sm.render(f"Buka Kunci Peti ({ucost} G)", True, (135, 76, 12) if can_buy else (145, 132, 118))
            surface.blit(u_lbl, u_lbl.get_rect(center=self._unlock_btn_rect.center))
        elif st:
            # Tampilan Peti Terbuka (Grid maks 20 slot: 5 kolom x 4 baris)
            items_in_chest = list(st.get("items", []))
            cap = int(st.get("capacity", econ.WAREHOUSE_CHEST_BASE_CAP))
            max_cap = econ.WAREHOUSE_CHEST_MAX_CAP

            rh = font_sm.render(f"{st['name']} ({len(items_in_chest)}/{cap} Slot | Maks {max_cap})", True, (58, 38, 20))
            surface.blit(rh, (right_rect.x + 12, right_rect.y + 8))
            rsub = font_tiny.render("Klik item -> ambil kembali ke Tas Bolu", True, (130, 110, 88))
            surface.blit(rsub, (right_rect.x + 12, right_rect.y + 27))

            c_cols = 5
            c_gap = 6
            c_pad = 12
            c_sw = (right_rect.width - c_pad * 2 - c_gap * (c_cols - 1)) // c_cols
            c_sh = 56
            c_sy = right_rect.y + 46

            for idx in range(max_cap):
                r_idx = idx // c_cols
                c_idx = idx % c_cols
                sx = right_rect.x + c_pad + c_idx * (c_sw + c_gap)
                sy = c_sy + r_idx * (c_sh + c_gap)
                srect = pygame.Rect(sx, sy, c_sw, c_sh)

                if idx < len(items_in_chest):
                    iid = items_in_chest[idx]
                    info = econ.get_item_info(iid) or get_item_meta(iid)
                    hov = srect.collidepoint(mouse_pos)
                    draw_card(
                        surface,
                        srect,
                        (240, 248, 255) if hov else (255, 253, 248),
                        border_color=config.COLOR_ACCENT_BLUE if hov else (196, 182, 160),
                        border_radius=6,
                    )
                    ic = self._get_item_icon(iid, 28)
                    if ic:
                        surface.blit(ic, (srect.centerx - 14, srect.y + 5))
                    nm = fit_text_to_width(font_tiny, info.get("name", iid), c_sw - 6)
                    ns = font_tiny.render(nm, True, (45, 36, 26))
                    surface.blit(ns, (srect.centerx - ns.get_width() // 2, srect.bottom - 18))
                    self._chest_slot_rects.append((idx, srect))
                    if hov:
                        hovered_tip = (info.get("name", iid), f"Klik untuk ambil ke Tas | Harga jual: {econ.get_sell_price(iid)}G")
                elif idx < cap:
                    # Slot terbuka tapi kosong
                    draw_card(surface, srect, (244, 238, 228), border_color=(218, 206, 188), border_radius=6)
                    es = font_tiny.render(f"{idx + 1}", True, (180, 168, 150))
                    surface.blit(es, es.get_rect(center=srect.center))
                else:
                    # Slot terkunci (bisa dibuka lewat upgrade hingga 20)
                    draw_card(surface, srect, (232, 226, 218), border_color=(208, 198, 186), border_radius=6)
                    ls = font_tiny.render("Terkunci", True, (168, 156, 144))
                    surface.blit(ls, ls.get_rect(center=srect.center))

            # Tombol Upgrade Kapasitas Peti (+2 Slot)
            up_y = right_rect.bottom - 36
            self._upgrade_btn_rect = pygame.Rect(right_rect.x + 12, up_y, right_rect.width - 24, 28)
            if cap >= max_cap:
                draw_card(surface, self._upgrade_btn_rect, (236, 232, 224), border_color=(205, 196, 182), border_radius=6)
                ul = font_tiny.render(f"Kapasitas {st['name']} Maksimal ({max_cap}/{max_cap} Slot)", True, (130, 120, 108))
            else:
                up_cost = econ.get_warehouse_chest_upgrade_cost(st["id"])
                can_up = econ.gold >= up_cost
                up_hov = self._upgrade_btn_rect.collidepoint(mouse_pos)
                up_bg = (255, 244, 206) if (can_up and up_hov) else ((250, 238, 198) if can_up else (238, 232, 224))
                up_bd = config.COLOR_ACCENT_GOLD if can_up else (196, 186, 174)
                draw_card(surface, self._upgrade_btn_rect, up_bg, border_color=up_bd, border_radius=6)
                ul = font_tiny.render(
                    f"Upgrade +{econ.WAREHOUSE_CHEST_CAP_STEP} Slot Peti ({up_cost} G) | Saat ini: {cap}/{max_cap}",
                    True,
                    (138, 78, 14) if can_up else (148, 134, 120),
                )
            surface.blit(ul, ul.get_rect(center=self._upgrade_btn_rect.center))

        # Footer: Feedback atau Tooltip Hover
        foot_y = my + mh - 34
        if self.feedback_msg:
            fcol = config.COLOR_STATUS_SUCCESS if self.feedback_ok else config.COLOR_STATUS_DANGER
            render_fitted_text(surface, font_sm, self.feedback_msg, fcol, (mx + 20, foot_y + 4), mw - 40)
        elif hovered_tip:
            render_fitted_text(surface, font_sm, f"{hovered_tip[0]} - {hovered_tip[1]}", (68, 52, 34), (mx + 20, foot_y + 4), mw - 40)
        else:
            render_fitted_text(
                surface,
                font_tiny,
                "Pindahkan item secara manual antara Tas Bolu dan Peti Gudang. Barang di gudang siap di-restock ke meja penjualan.",
                (125, 108, 88),
                (mx + 20, foot_y + 6),
                mw - 40,
            )
