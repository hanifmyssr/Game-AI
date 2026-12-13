"""DisplayTableModal: UI Meja Penjualan (Pajang & Ambil Item dari Tas Bolu / Peti Gudang)."""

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


class DisplayTableModal:
    """Modal interaktif Meja Penjualan untuk menaruh dan mengambil item di etalase."""

    def __init__(self, app_ref: Any):
        self.app = app_ref
        self.visible: bool = False
        self.active_table_idx: int = 0   # 0, 1, 2
        self.selected_slot_idx: int = 0  # 0..8
        self.source_tab: str = "player"  # "player" | "chest"
        self.feedback_msg: str = ""
        self.feedback_ok: bool = True
        self.feedback_timer: float = 0.0

        self._modal_rect = pygame.Rect(0, 0, 0, 0)
        self._close_rect = pygame.Rect(0, 0, 0, 0)
        self._table_tab_rects: List[Tuple[int, pygame.Rect]] = []
        self._slot_rects: List[Tuple[int, pygame.Rect]] = []
        self._remove_item_rect = pygame.Rect(0, 0, 0, 0)
        self._src_tab_rects: List[Tuple[str, pygame.Rect]] = []
        self._src_item_rects: List[Tuple[Any, pygame.Rect]] = []
        self._icon_cache: Dict[Tuple[str, int], Optional[pygame.Surface]] = {}

    def open(self, table_idx: int = 0) -> None:
        econ = getattr(self.app, "shop_economy", None)
        max_tbl = econ.get_unlocked_table_count() if econ else 1
        self.active_table_idx = max(0, min(table_idx, max_tbl - 1))
        self.selected_slot_idx = self.active_table_idx * 3
        self.visible = True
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
        item_imgs = getattr(self.app, "item_images", {}) or {}
        if item_id in item_imgs and item_imgs[item_id]:
            try:
                surf = pygame.transform.smoothscale(item_imgs[item_id], (size, size))
            except Exception:
                surf = None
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
            if self._close_rect.collidepoint(pos) or (self._modal_rect.width > 0 and not self._modal_rect.collidepoint(pos)):
                self.close()
                return True

            econ = getattr(self.app, "shop_economy", None)
            player = getattr(self.app, "player", None)
            if not econ or not player:
                return True

            # Tab Meja 1 / 2 / 3
            unlocked_tables = econ.get_unlocked_table_count()
            for tidx, trect in self._table_tab_rects:
                if trect.collidepoint(pos):
                    if tidx < unlocked_tables:
                        self.active_table_idx = tidx
                        self.selected_slot_idx = tidx * 3
                        self.feedback_msg = ""
                    else:
                        self._set_feedback(False, f"Meja {tidx + 1} terkunci! Upgrade Meja & Etalase terlebih dahulu.")
                    return True

            # Klik salah satu dari 3 slot di meja aktif
            for sidx, srect in self._slot_rects:
                if srect.collidepoint(pos):
                    self.selected_slot_idx = sidx
                    return True

            # Tombol Ambil dari Meja
            if self._remove_item_rect.width > 0 and self._remove_item_rect.collidepoint(pos):
                ok, msg = econ.remove_item_from_display_slot(player, self.selected_slot_idx)
                self._set_feedback(ok, msg)
                return True

            # Tab Sumber (Tas Bolu / Peti Gudang)
            for stab, srect in self._src_tab_rects:
                if srect.collidepoint(pos):
                    self.source_tab = stab
                    return True

            # Klik item dari Tas Bolu / Peti Gudang -> pajang ke slot meja
            for ref, irect in self._src_item_rects:
                if irect.collidepoint(pos):
                    target_slot = self.selected_slot_idx
                    base_s = self.active_table_idx * 3
                    if econ.display_slots[target_slot] is not None:
                        found_empty = None
                        for cand in range(base_s, base_s + 3):
                            if econ.display_slots[cand] is None:
                                found_empty = cand
                                break
                        if found_empty is not None:
                            target_slot = found_empty
                    src_kind, src_ref, _ = ref
                    ok, msg = econ.place_item_on_display_slot(player, src_kind, src_ref, target_slot)
                    if ok:
                        self.selected_slot_idx = target_slot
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
        font_sm = fonts.get("sm") or pygame.font.Font(None, 15)
        font_tiny = fonts.get("tiny") or pygame.font.Font(None, 13)

        overlay = pygame.Surface((sw, sh), SRCALPHA)
        overlay.fill((22, 16, 12, 155))
        surface.blit(overlay, (0, 0))

        mw = min(720, sw - 40)
        mh = min(460, sh - 40)
        mx = (sw - mw) // 2
        my = (sh - mh) // 2
        self._modal_rect = pygame.Rect(mx, my, mw, mh)
        draw_card(surface, self._modal_rect, (255, 251, 243), border_color=(188, 155, 112), border_radius=12)

        # Header
        hdr_h = 46
        pygame.draw.rect(surface, (246, 236, 218), (mx + 2, my + 2, mw - 4, hdr_h), border_radius=10)
        pygame.draw.line(surface, (218, 198, 170), (mx + 12, my + hdr_h), (mx + mw - 12, my + hdr_h), 1)
        t_s = font_title.render("MEJA PENJUALAN WARUNG", True, (68, 42, 18))
        surface.blit(t_s, (mx + 18, my + (hdr_h - t_s.get_height()) // 2))

        status_lbl = "TOKO: BUKA" if econ.shop_is_open else "TOKO: TUTUP"
        st_bg = (232, 248, 236) if econ.shop_is_open else (248, 236, 232)
        st_fg = (32, 135, 65) if econ.shop_is_open else (175, 60, 50)
        draw_badge_pill(surface, pygame.Rect(mx + 290, my + 11, 115, 25), status_lbl, st_bg, st_fg, font_tiny)

        self._close_rect = pygame.Rect(mx + mw - 104, my + 10, 88, 26)
        draw_card(surface, self._close_rect, (248, 234, 228), border_color=(198, 110, 95), border_radius=6)
        cl_s = font_tiny.render("[ESC] Tutup", True, (155, 48, 42))
        surface.blit(cl_s, cl_s.get_rect(center=self._close_rect.center))

        # Tab Meja 1 / 2 / 3
        tab_y = my + hdr_h + 10
        tab_h = 28
        tab_gap = 8
        tab_w = (mw - 36 - tab_gap * 2) // 3
        unlocked_tables = econ.get_unlocked_table_count()
        self._table_tab_rects = []
        for tidx in range(3):
            tx = mx + 18 + tidx * (tab_w + tab_gap)
            trect = pygame.Rect(tx, tab_y, tab_w, tab_h)
            self._table_tab_rects.append((tidx, trect))
            is_unlk = tidx < unlocked_tables
            is_act = tidx == self.active_table_idx
            filled = sum(1 for s in econ.display_slots[tidx * 3 : tidx * 3 + 3] if s is not None)
            t_bg = (255, 247, 224) if is_act else ((244, 238, 228) if is_unlk else (236, 230, 224))
            t_bd = config.COLOR_ACCENT_GOLD if is_act else ((212, 198, 178) if is_unlk else (202, 194, 186))
            draw_card(surface, trect, t_bg, border_color=t_bd, border_radius=7)
            lbl = f"Meja {tidx + 1} ({filled}/3)" if is_unlk else f"Meja {tidx + 1} [TERKUNCI]"
            tc = (52, 34, 18) if is_unlk else (155, 140, 130)
            ls = font_tiny.render(lbl, True, tc)
            surface.blit(ls, ls.get_rect(center=trect.center))

        # Body: Kiri (3 Slot Meja + Info Item) & Kanan (Pilih Item)
        body_y = tab_y + tab_h + 10
        body_h = mh - (body_y - my) - 46
        col_gap = 12
        left_w = int((mw - 36 - col_gap) * 0.50)
        right_w = (mw - 36 - col_gap) - left_w

        left_rect = pygame.Rect(mx + 18, body_y, left_w, body_h)
        right_rect = pygame.Rect(left_rect.right + col_gap, body_y, right_w, body_h)
        draw_card(surface, left_rect, (250, 245, 235), border_color=(215, 200, 178), border_radius=8)
        draw_card(surface, right_rect, (250, 245, 235), border_color=(215, 200, 178), border_radius=8)

        mouse_pos = pygame.mouse.get_pos()

        # --- PANEL KIRI: 3 SLOT MEJA AKTIF ---
        surface.blit(font_sm.render(f"Slot Meja Penjualan {self.active_table_idx + 1}:", True, (58, 38, 20)), (left_rect.x + 12, left_rect.y + 10))
        base_s = self.active_table_idx * 3
        s_gap = 8
        s_w = (left_rect.width - 24 - s_gap * 2) // 3
        s_h = 90
        s_y = left_rect.y + 34
        self._slot_rects = []
        for i in range(3):
            sidx = base_s + i
            sx = left_rect.x + 12 + i * (s_w + s_gap)
            srect = pygame.Rect(sx, s_y, s_w, s_h)
            self._slot_rects.append((sidx, srect))
            slot = econ.display_slots[sidx]
            is_sel = sidx == self.selected_slot_idx
            draw_card(
                surface,
                srect,
                (255, 250, 232) if is_sel else (255, 253, 248),
                border_color=config.COLOR_ACCENT_BLUE if is_sel else (210, 194, 170),
                border_radius=7,
            )
            if slot:
                iid = slot["item_id"]
                info = econ.get_item_info(iid) or get_item_meta(iid)
                ic = self._get_item_icon(iid, 34)
                if ic:
                    surface.blit(ic, (srect.centerx - 17, srect.y + 8))
                nm = fit_text_to_width(font_tiny, info.get("name", iid), s_w - 8)
                ns = font_tiny.render(nm, True, (45, 34, 24))
                surface.blit(ns, (srect.centerx - ns.get_width() // 2, srect.y + 46))
                ps = font_sm.render(f"{econ.get_sell_price(iid)} G", True, (165, 95, 12))
                surface.blit(ps, (srect.centerx - ps.get_width() // 2, srect.y + 64))
            else:
                es1 = font_tiny.render(f"Slot {i + 1}", True, (165, 152, 136))
                es2 = font_tiny.render("Kosong", True, (190, 178, 162))
                surface.blit(es1, (srect.centerx - es1.get_width() // 2, srect.y + 28))
                surface.blit(es2, (srect.centerx - es2.get_width() // 2, srect.y + 48))

        # --- INFO ITEM TERPILIH & TOMBOL AMBIL ---
        sel_slot = econ.display_slots[self.selected_slot_idx]
        info_y = s_y + s_h + 14
        info_h = left_rect.bottom - info_y - 12
        info_box = pygame.Rect(left_rect.x + 12, info_y, left_rect.width - 24, max(100, info_h))
        draw_card(surface, info_box, (255, 253, 248), border_color=(218, 204, 184), border_radius=7)

        self._remove_item_rect = pygame.Rect(0, 0, 0, 0)
        if sel_slot:
            iid = sel_slot["item_id"]
            info = econ.get_item_info(iid) or get_item_meta(iid)
            sell_p = econ.get_sell_price(iid)
            surface.blit(
                font_sm.render(fit_text_to_width(font_sm, info.get("name", iid), info_box.width - 20), True, (58, 38, 20)),
                (info_box.x + 12, info_box.y + 10),
            )
            cat_str = f"Kategori: {info.get('category', 'Koleksi')}  •  Harga Jual: {sell_p} G"
            render_fitted_text(surface, font_tiny, cat_str, (150, 92, 16), (info_box.x + 12, info_box.y + 32), info_box.width - 24)
            desc = info.get("lore_rag") or info.get("desc") or "Barang dagangan warung."
            render_fitted_text(surface, font_tiny, desc, (115, 98, 82), (info_box.x + 12, info_box.y + 52), info_box.width - 24)

            self._remove_item_rect = pygame.Rect(info_box.x + 12, info_box.bottom - 38, info_box.width - 24, 28)
            draw_card(surface, self._remove_item_rect, (250, 236, 234), border_color=config.COLOR_STATUS_DANGER, border_radius=6)
            rs_s = font_tiny.render("Ambil Item dari Meja", True, (170, 48, 42))
            surface.blit(rs_s, rs_s.get_rect(center=self._remove_item_rect.center))
        else:
            msg1 = font_sm.render("Slot meja ini masih kosong.", True, (125, 108, 88))
            msg2 = font_tiny.render("Klik item di panel kanan (Tas / Gudang) untuk memajangnya.", True, (150, 135, 115))
            surface.blit(msg1, msg1.get_rect(center=(info_box.centerx, info_box.centery - 12)))
            surface.blit(msg2, msg2.get_rect(center=(info_box.centerx, info_box.centery + 12)))

        # --- PANEL KANAN: PILIH ITEM DARI TAS / PETI GUDANG ---
        self._src_tab_rects = []
        st_w = (right_rect.width - 28) // 2
        for idx_t, (sk, slbl) in enumerate([("player", "Tas Bolu"), ("chest", "Peti Gudang")]):
            sr = pygame.Rect(right_rect.x + 12 + idx_t * (st_w + 4), right_rect.y + 10, st_w, 26)
            self._src_tab_rects.append((sk, sr))
            act = self.source_tab == sk
            draw_card(surface, sr, (255, 247, 224) if act else (242, 236, 226), border_color=config.COLOR_ACCENT_GOLD if act else (210, 198, 180), border_radius=6)
            ss = font_tiny.render(slbl, True, (58, 38, 20) if act else (125, 110, 92))
            surface.blit(ss, ss.get_rect(center=sr.center))

        surface.blit(font_tiny.render("Klik item -> pajang di meja:", True, (130, 110, 88)), (right_rect.x + 12, right_rect.y + 42))

        source_entries: List[Tuple[str, Any, str]] = []
        if self.source_tab == "player":
            for idx_i, raw_k in enumerate(getattr(player, "inventory", []) or []):
                if econ.is_forbidden_item(str(raw_k)):
                    continue
                iid = econ.resolve_item_id(str(raw_k))
                if iid and iid in econ.catalog:
                    source_entries.append(("player", idx_i, iid))
        else:
            for cid in econ.WAREHOUSE_CHEST_ORDER:
                cst = econ.get_warehouse_chest(cid)
                if not cst or not cst.get("unlocked", False):
                    continue
                for idx_i, iid in enumerate(cst.get("items", [])):
                    source_entries.append(("chest", (cid, idx_i), iid))

        self._src_item_rects = []
        cols = 3
        gap_i = 6
        iw = (right_rect.width - 24 - gap_i * (cols - 1)) // cols
        ih = 60
        iy0 = right_rect.y + 62
        hovered_tip: Optional[str] = None

        if not source_entries:
            empty_msg = "Tas Bolu kosong." if self.source_tab == "player" else "Semua Peti Gudang kosong."
            es = font_tiny.render(empty_msg, True, (155, 138, 120))
            surface.blit(es, es.get_rect(center=(right_rect.centerx, right_rect.centery)))
        else:
            for idx_e, entry in enumerate(source_entries):
                r_i = idx_e // cols
                c_i = idx_e % cols
                ix = right_rect.x + 12 + c_i * (iw + gap_i)
                iy = iy0 + r_i * (ih + gap_i)
                if iy + ih > right_rect.bottom - 8:
                    break
                irect = pygame.Rect(ix, iy, iw, ih)
                src_k, src_ref, iid = entry
                info = econ.get_item_info(iid) or get_item_meta(iid)
                hov = irect.collidepoint(mouse_pos)
                draw_card(
                    surface,
                    irect,
                    (255, 250, 232) if hov else (255, 253, 248),
                    border_color=config.COLOR_ACCENT_GOLD if hov else (210, 194, 170),
                    border_radius=6,
                )
                ic = self._get_item_icon(iid, 28)
                if ic:
                    surface.blit(ic, (irect.centerx - 14, irect.y + 6))
                nm = fit_text_to_width(font_tiny, info.get("name", iid), iw - 6)
                ns = font_tiny.render(nm, True, (48, 36, 24))
                surface.blit(ns, (irect.centerx - ns.get_width() // 2, irect.bottom - 19))
                self._src_item_rects.append((entry, irect))
                if hov:
                    hovered_tip = f"{info.get('name', iid)} ({econ.get_sell_price(iid)}G) - Klik untuk pajang di Meja {self.active_table_idx + 1}"

        # Footer
        foot_y = my + mh - 32
        if self.feedback_msg:
            fcol = config.COLOR_STATUS_SUCCESS if self.feedback_ok else config.COLOR_STATUS_DANGER
            render_fitted_text(surface, font_sm, self.feedback_msg, fcol, (mx + 20, foot_y + 4), mw - 40)
        elif hovered_tip:
            render_fitted_text(surface, font_sm, hovered_tip, (68, 52, 34), (mx + 20, foot_y + 4), mw - 40)
        else:
            render_fitted_text(
                surface,
                font_tiny,
                "Pajang barang dari Tas Bolu atau Peti Gudang, lalu tekan [O] untuk membuka toko!",
                (125, 108, 88),
                (mx + 20, foot_y + 6),
                mw - 40,
            )
