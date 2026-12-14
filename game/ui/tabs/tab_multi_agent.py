"""Tab 8 (M11): Multi-Agent System Warung Senjata & Artefak Bolu."""

import os
from typing import Any, Dict, List, Optional
import pygame

from ...core import config
from ..components import draw_card, draw_badge_pill, draw_metric_tile, UIButton, render_fitted_text

MOUSEWHEEL = getattr(pygame, "MOUSEWHEEL", 1027)


class TabMultiAgent:
    """Tab 8: Inspektur Materi 11 (Agen Kasir, Agen Tukang Stok A*, Shop Ledger & Message Board)."""

    def __init__(self, rect: pygame.Rect, fonts: Dict[str, pygame.font.Font], app_ref: Any):
        self.rect = pygame.Rect(rect)
        self.fonts = fonts
        self.app = app_ref

        f_sm = fonts.get("sm") or pygame.font.Font(None, 15)
        self.btn_deposit = UIButton(
            pygame.Rect(0, 0, 140, 32),
            "Setor Loot ke Gudang",
            f_sm,
            on_click=self._on_deposit_loot,
            bg_color=(242, 235, 222),
            hover_color=(255, 252, 245),
            active_color=(230, 220, 205),
            border_color=config.COLOR_CARD_BORDER,
        )
        self.btn_buy_potion = UIButton(
            pygame.Rect(0, 0, 140, 32),
            "Kedai Ramuan",
            f_sm,
            on_click=self._on_buy_potion,
            bg_color=(232, 248, 236),
            hover_color=(215, 242, 222),
            active_color=(195, 232, 206),
            border_color=config.COLOR_STATUS_SUCCESS,
        )
        self.btn_restock = UIButton(
            pygame.Rect(0, 0, 140, 32),
            "Picu Restock A*",
            f_sm,
            on_click=self._on_trigger_restock,
            bg_color=(236, 244, 255),
            hover_color=(218, 234, 252),
            active_color=(200, 222, 248),
            border_color=config.COLOR_ACCENT_BLUE,
        )
        self.btn_upgrade = UIButton(
            pygame.Rect(0, 0, 140, 32),
            "Upgrade Warung",
            f_sm,
            on_click=self._on_open_upgrade,
            bg_color=(255, 246, 218),
            hover_color=(255, 238, 195),
            active_color=(248, 224, 168),
            border_color=config.COLOR_ACCENT_GOLD,
        )
        self.btn_next_day = UIButton(
            pygame.Rect(0, 0, 140, 28),
            "Lanjut Hari",
            f_sm,
            on_click=self._on_skip_day,
            bg_color=(238, 242, 255),
            hover_color=(220, 230, 252),
            active_color=(200, 215, 245),
            border_color=config.COLOR_ACCENT_BLUE,
        )
        self.btn_pay_arrears = UIButton(
            pygame.Rect(0, 0, 140, 28),
            "Lunasi Gaji",
            f_sm,
            on_click=self._on_pay_arrears,
            bg_color=(252, 235, 235),
            hover_color=(248, 215, 215),
            active_color=(240, 195, 195),
            border_color=config.COLOR_STATUS_DANGER,
        )
        self.btn_demo_mode = UIButton(
            pygame.Rect(0, 0, 280, 28),
            "Mode Demo: OFF (3 NPC + Chest Full)",
            f_sm,
            on_click=self._on_toggle_demo_mode,
            bg_color=(255, 244, 214),
            hover_color=(255, 235, 185),
            active_color=(248, 222, 155),
            border_color=config.COLOR_ACCENT_GOLD,
        )
        self.status_msg: str = ""
        self.status_timer: float = 0.0
        self.ledger_scroll_y: float = 0.0
        self.ledger_max_scroll: float = 0.0
        self._ledger_card_rect = pygame.Rect(0, 0, 0, 0)
        self.board_scroll_y: float = 0.0
        self.board_max_scroll: float = 0.0
        self._board_card_rect = pygame.Rect(0, 0, 0, 0)
        f_tiny = fonts.get("tiny") or pygame.font.Font(None, 12)
        self.btn_ledger_up = UIButton(
            pygame.Rect(0, 0, 22, 20),
            "^",
            f_tiny,
            on_click=self._on_ledger_up,
            bg_color=(244, 238, 228),
            hover_color=(255, 252, 245),
            active_color=(232, 222, 206),
            border_color=config.COLOR_CARD_BORDER,
        )
        self.btn_ledger_down = UIButton(
            pygame.Rect(0, 0, 22, 20),
            "v",
            f_tiny,
            on_click=self._on_ledger_down,
            bg_color=(244, 238, 228),
            hover_color=(255, 252, 245),
            active_color=(232, 222, 206),
            border_color=config.COLOR_CARD_BORDER,
        )
        self.btn_board_up = UIButton(
            pygame.Rect(0, 0, 22, 20),
            "^",
            f_tiny,
            on_click=self._on_board_up,
            bg_color=(244, 238, 228),
            hover_color=(255, 252, 245),
            active_color=(232, 222, 206),
            border_color=config.COLOR_CARD_BORDER,
        )
        self.btn_board_down = UIButton(
            pygame.Rect(0, 0, 22, 20),
            "v",
            f_tiny,
            on_click=self._on_board_down,
            bg_color=(244, 238, 228),
            hover_color=(255, 252, 245),
            active_color=(232, 222, 206),
            border_color=config.COLOR_CARD_BORDER,
        )

    def _on_ledger_up(self) -> None:
        self.ledger_scroll_y = max(0.0, self.ledger_scroll_y - 36.0)

    def _on_ledger_down(self) -> None:
        self.ledger_scroll_y = min(self.ledger_max_scroll, self.ledger_scroll_y + 36.0)

    def _on_board_up(self) -> None:
        self.board_scroll_y = max(0.0, self.board_scroll_y - 36.0)

    def _on_board_down(self) -> None:
        self.board_scroll_y = min(self.board_max_scroll, self.board_scroll_y + 36.0)

    @staticmethod
    def _wrap_text(font: pygame.font.Font, text: str, max_w: int) -> List[str]:
        words = str(text or "").split(" ")
        lines: List[str] = []
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip() if cur else w
            if font.size(cand)[0] <= max_w:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                # Jika 1 kata lebih panjang dari max_w, potong aman
                if font.size(w)[0] > max_w:
                    chunk = ""
                    for ch in w:
                        if font.size(chunk + ch)[0] <= max_w:
                            chunk += ch
                        else:
                            if chunk:
                                lines.append(chunk)
                            chunk = ch
                    cur = chunk
                else:
                    cur = w
        if cur:
            lines.append(cur)
        return lines or [""]

    def _on_open_upgrade(self) -> None:
        modal = getattr(self.app, "shop_upgrade_modal", None)
        if modal:
            modal.open(tab="UPGRADE")

    def resize(self, rect: pygame.Rect) -> None:
        self.rect = pygame.Rect(rect)

    def _on_deposit_loot(self) -> None:
        econ = getattr(self.app, "shop_economy", None)
        player = getattr(self.app, "player", None)
        if not econ:
            return
        added = econ.sync_from_player_inventory(player)
        if added > 0:
            self.status_msg = f"{added} rampasan baru masuk ke Gudang Warung."
        else:
            self.status_msg = "Semua loot non-kunci sudah masuk (Kunci Rune dilindungi)."
        self.status_timer = 4.0

    def _on_buy_potion(self) -> None:
        modal = getattr(self.app, "shop_upgrade_modal", None)
        if modal:
            modal.open(tab="POTION")
            return
        econ = getattr(self.app, "shop_economy", None)
        player = getattr(self.app, "player", None)
        if econ:
            _, msg = econ.buy_potion_with_gold(player)
            self.status_msg = msg
            self.status_timer = 4.0

    def _on_trigger_restock(self) -> None:
        mas = getattr(self.app, "shop_mas", None)
        econ = getattr(self.app, "shop_economy", None)
        if not mas:
            return
        if not mas.stocker_entity or not (econ and econ.hired_stocker):
            self.status_msg = "Belum ada Tukang Stok! Rekrut Bram / Timo lewat [C]."
            self.status_timer = 3.5
            return
        tid = mas.request_restock(silent_if_pending=False)
        self.status_msg = f"Permintaan restock {tid} dikirim ke MessageBoard." if tid else "Etalase penuh atau gudang kosong."
        self.status_timer = 3.5

    def _on_skip_day(self) -> None:
        dc = getattr(self.app, "day_cycle", None)
        if dc and dc.skip_to_next_day():
            if hasattr(self.app, "_on_new_day"):
                self.app._on_new_day()
            self.status_msg = f"Waktu maju ke {dc.get_clock_label()}."
            self.status_timer = 4.0

    def _on_pay_arrears(self) -> None:
        econ = getattr(self.app, "shop_economy", None)
        if not econ:
            return
        _, msg = econ.pay_unpaid_wages()
        self.status_msg = msg
        self.status_timer = 4.0

    def _on_toggle_demo_mode(self) -> None:
        mas = getattr(self.app, "shop_mas", None)
        if not mas:
            return
        active, msg = mas.toggle_demo_mode()
        self.status_msg = msg
        self.status_timer = 5.0
        self.app.ai_ticker_info = {
            "title": "[TAB 11] Mode Demo AKTIF!" if active else "[TAB 11] Mode Demo NONAKTIF",
            "detail": msg,
            "timer": 4.2,
        }

    def handle_event(self, event: pygame.event.Event) -> bool:
        if self.btn_ledger_up.handle_event(event):
            return True
        if self.btn_ledger_down.handle_event(event):
            return True
        if self.btn_board_up.handle_event(event):
            return True
        if self.btn_board_down.handle_event(event):
            return True
        if event.type == MOUSEWHEEL:
            mx, my = getattr(pygame.mouse, "get_pos", lambda: (0, 0))()
            if self._ledger_card_rect.collidepoint((mx, my)) and self.ledger_max_scroll > 0:
                new_scroll = max(
                    0.0,
                    min(self.ledger_max_scroll, self.ledger_scroll_y - event.y * 28.0),
                )
                if abs(new_scroll - self.ledger_scroll_y) > 0.01:
                    self.ledger_scroll_y = new_scroll
                    return True
            if self._board_card_rect.collidepoint((mx, my)) and self.board_max_scroll > 0:
                new_scroll = max(
                    0.0,
                    min(self.board_max_scroll, self.board_scroll_y - event.y * 28.0),
                )
                if abs(new_scroll - self.board_scroll_y) > 0.01:
                    self.board_scroll_y = new_scroll
                    return True
        if self.btn_deposit.handle_event(event):
            return True
        if self.btn_buy_potion.handle_event(event):
            return True
        if self.btn_restock.handle_event(event):
            return True
        if self.btn_upgrade.handle_event(event):
            return True
        if self.btn_next_day.handle_event(event):
            return True
        if self.btn_pay_arrears.handle_event(event):
            return True
        if self.btn_demo_mode.handle_event(event):
            return True
        return False

    def update(self, dt: float) -> None:
        if self.status_timer > 0:
            self.status_timer = max(0.0, self.status_timer - dt)
            if self.status_timer <= 0:
                self.status_msg = ""

    def draw(self, surface: pygame.Surface) -> None:
        font_tiny = self.fonts.get("tiny") or pygame.font.Font(None, 12)
        font_sm = self.fonts.get("sm") or pygame.font.Font(None, 15)

        cx = self.rect.x + 12
        cy = self.rect.y + 12
        card_w = self.rect.width - 24
        econ = getattr(self.app, "shop_economy", None)
        mas = getattr(self.app, "shop_mas", None)
        if not econ or not mas:
            draw_card(surface, pygame.Rect(cx, cy, card_w, 72), config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER)
            surface.blit(font_sm.render("Modul Multi-Agent Warung belum aktif.", True, config.COLOR_TEXT_SECONDARY), (cx + 12, cy + 24))
            return

        # 1. METRIK GOLD & STOK GUDANG / ETALASE
        tile_w = (card_w - 10) // 2
        tile_h = 56
        gold_tile = pygame.Rect(cx, cy, tile_w, tile_h)
        draw_metric_tile(surface, gold_tile, f"Gold Warung (Lv.{econ.get_shop_overall_level()})", f"{econ.gold} G", val_color=config.COLOR_ACCENT_GOLD, font_lbl=font_tiny, font_val=font_sm)
        draw_metric_tile(surface, pygame.Rect(cx + tile_w + 10, cy, tile_w, tile_h), "Stok (Gudang / Rak)", f"{econ.total_warehouse_count()} / {econ.total_display_count()} ({econ.get_max_display_slots()} max)", val_color=config.COLOR_ACCENT_BLUE, font_lbl=font_tiny, font_val=font_sm)

        # 2. KARTU PEGAWAI & KONTRAK AKTIF
        cy += tile_h + 10
        c2_h = 238
        draw_card(surface, pygame.Rect(cx, cy, card_w, c2_h), config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)
        dc = getattr(self.app, "day_cycle", None)
        clock_hdr = dc.get_clock_label() if dc else "Hari 1"
        wage_bill = econ.get_total_daily_wage()
        surface.blit(font_sm.render("Pegawai & Gaji Harian Warung:", True, config.COLOR_TEXT_PRIMARY), (cx + 12, cy + 8))

        if econ.hired_cashier:
            c = econ.hired_cashier
            cust_info = f"{mas.active_customers[0]['profile']['name']} [{mas.active_customers[0]['state']}]" if mas.active_customers else (mas.cashier_entity.speech_bubble if mas.cashier_entity and mas.cashier_entity.speech_bubble else 'Siaga')
            c_txt = f"Kasir: {c['name']} ({int(round(c['commission']*100))}%, {int(c.get('daily_wage', 0))}G/hr) | {cust_info}"
            c_col = config.COLOR_STATUS_SUCCESS
        else:
            c_txt = "Kasir: [Kosong] -> Rekrut Sari / Raka lewat [C]"
            c_col = config.COLOR_TEXT_MUTED
        render_fitted_text(surface, font_tiny, c_txt, c_col, (cx + 12, cy + 31), card_w - 24)

        if econ.hired_stocker:
            s = econ.hired_stocker
            alen = mas.stocker_entity.last_astar_len if mas.stocker_entity else 0
            st_lbl = "TUNGGAKAN" if getattr(econ, "unpaid_wages", 0) > 0 else mas.stocker_state
            s_txt = f"Stok: {s['name']} ({int(s.get('daily_wage', 0))}G/hr) | {st_lbl} (A* {alen})"
            s_col = config.COLOR_STATUS_DANGER if getattr(econ, "unpaid_wages", 0) > 0 else config.COLOR_ACCENT_BLUE
        else:
            s_txt = "Stok: [Kosong] -> Rekrut Bram / Timo lewat [C]"
            s_col = config.COLOR_TEXT_MUTED
        render_fitted_text(surface, font_tiny, s_txt, s_col, (cx + 12, cy + 50), card_w - 24)

        if getattr(econ, "hired_orchestrator", None):
            o = econ.hired_orchestrator
            o_txt = f"Orch: {o['name']} ({int(o.get('daily_wage', 0))}G/hr) | {getattr(mas, 'orchestrator_state', 'MONITORING')}"
            o_col = config.COLOR_ACCENT_GOLD
        else:
            o_txt = "Orch: [Kosong] -> Rekrut Mandor Kiki lewat [C]"
            o_col = config.COLOR_TEXT_MUTED
        render_fitted_text(surface, font_tiny, o_txt, o_col, (cx + 12, cy + 69), card_w - 24)

        day_line = f"{clock_hdr} | Beban Gaji: {wage_bill}G/hari"
        if getattr(econ, "unpaid_wages", 0) > 0:
            day_line += f" | Tunggak: {econ.unpaid_wages}G"
            d_col = config.COLOR_STATUS_DANGER
        else:
            d_col = config.COLOR_TEXT_SECONDARY
        render_fitted_text(surface, font_tiny, day_line, d_col, (cx + 12, cy + 88), card_w - 24)

        # Tombol aksi cepat warung (3x2 rapi)
        bw_half = (card_w - 30) // 2
        self.btn_deposit.rect = pygame.Rect(cx + 12, cy + 108, bw_half, 26)
        self.btn_buy_potion.rect = pygame.Rect(cx + 18 + bw_half, cy + 108, bw_half, 26)
        self.btn_restock.rect = pygame.Rect(cx + 12, cy + 138, bw_half, 26)
        self.btn_upgrade.rect = pygame.Rect(cx + 18 + bw_half, cy + 138, bw_half, 26)
        self.btn_next_day.rect = pygame.Rect(cx + 12, cy + 168, bw_half, 26)
        self.btn_pay_arrears.rect = pygame.Rect(cx + 18 + bw_half, cy + 168, bw_half, 26)
        self.btn_upgrade.text = f"Upgrade (Lv.{econ.get_shop_overall_level()})"
        self.btn_pay_arrears.text = f"Lunasi ({econ.unpaid_wages}G)" if getattr(econ, "unpaid_wages", 0) > 0 else "Gaji Lunas"
        self.btn_deposit.draw(surface)
        self.btn_buy_potion.draw(surface)
        self.btn_restock.draw(surface)
        self.btn_upgrade.draw(surface)
        self.btn_next_day.draw(surface)
        self.btn_pay_arrears.draw(surface)

        demo_on = bool(getattr(econ, "demo_mode_active", False))
        self.btn_demo_mode.rect = pygame.Rect(cx + 12, cy + 200, card_w - 24, 28)
        if demo_on:
            self.btn_demo_mode.text = "Mode Demo: AKTIF (3 NPC + Chest Full)"
            self.btn_demo_mode.bg_color = (224, 246, 230)
            self.btn_demo_mode.hover_color = (205, 238, 214)
            self.btn_demo_mode.active_color = (188, 228, 200)
            self.btn_demo_mode.border_color = config.COLOR_STATUS_SUCCESS
        else:
            self.btn_demo_mode.text = "Aktifkan Mode Demo (3 NPC + Chest Full)"
            self.btn_demo_mode.bg_color = (255, 244, 214)
            self.btn_demo_mode.hover_color = (255, 235, 185)
            self.btn_demo_mode.active_color = (248, 222, 155)
            self.btn_demo_mode.border_color = config.COLOR_ACCENT_GOLD
        self.btn_demo_mode.draw(surface)

        # 2b. DIAGRAM LIVE DIPERBESAR: ORCHESTRATOR -> WORKER -> PELANGGAN (MATERI 11)
        cy += c2_h + 10
        c_orch_h = 164
        draw_card(surface, pygame.Rect(cx, cy, card_w, c_orch_h), config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)
        o_state = getattr(mas, "orchestrator_state", "OFFLINE_MANUAL")
        surface.blit(font_sm.render(f"Diagram Orkestrasi AI [{o_state}]:", True, config.COLOR_TEXT_PRIMARY), (cx + 12, cy + 8))

        # Baris 1: Node Orchestrator di tengah atas
        orch_w = min(210, card_w - 32)
        orch_r = pygame.Rect(cx + (card_w - orch_w) // 2, cy + 32, orch_w, 24)
        o_hired = getattr(econ, "hired_orchestrator", None) is not None and mas.orchestrator_entity is not None
        o_active = o_hired and (o_state != "MONITORING")
        orch_lbl = f"Orchestrator: {mas.orchestrator_entity.name}" if o_hired else "Manajer Toko: BELUM DIREKRUT"
        draw_badge_pill(
            surface,
            orch_r,
            orch_lbl,
            (255, 244, 210) if o_active else ((244, 238, 228) if o_hired else (246, 236, 236)),
            config.COLOR_ACCENT_GOLD if o_active else (config.COLOR_TEXT_PRIMARY if o_hired else config.COLOR_STATUS_DANGER),
            font_tiny,
            border_color=config.COLOR_ACCENT_GOLD if o_hired else config.COLOR_STATUS_DANGER,
        )

        # Baris 2: Worker Stocker (kiri) & Cashier (kanan) dengan jarak lega
        node_w = (card_w - 36) // 2
        st_r = pygame.Rect(cx + 12, cy + 72, node_w, 24)
        cs_r = pygame.Rect(cx + card_w - 12 - node_w, cy + 72, node_w, 24)
        st_active = (o_state == "DISPATCH_STOCKER" or mas.stocker_state != "IDLE")
        active_bargain = any(c.get("state") in ("BARGAIN_OFFER", "BARGAIN_COUNTER") for c in mas.active_customers)
        cs_active = (o_state == "DISPATCH_CASHIER" or active_bargain or any(c.get("state") == "SERVING" for c in mas.active_customers))

        pygame.draw.line(surface, config.COLOR_ACCENT_BLUE if st_active else (195, 185, 170), (orch_r.centerx - 24, orch_r.bottom), (st_r.centerx, st_r.top), 2 if st_active else 1)
        pygame.draw.line(surface, config.COLOR_STATUS_SUCCESS if cs_active else (195, 185, 170), (orch_r.centerx + 24, orch_r.bottom), (cs_r.centerx, cs_r.top), 2 if cs_active else 1)

        draw_badge_pill(surface, st_r, f"Stok A*: {mas.stocker_state}", (232, 242, 255) if st_active else (244, 240, 234), config.COLOR_ACCENT_BLUE if st_active else config.COLOR_TEXT_MUTED, font_tiny, border_color=config.COLOR_ACCENT_BLUE if st_active else config.COLOR_CARD_BORDER)
        cs_lbl = "A2A NEGO" if active_bargain else ("SERVING" if cs_active else ("SIAGA" if econ.hired_cashier else "KOSONG"))
        draw_badge_pill(surface, cs_r, f"Kasir RAG: {cs_lbl}", (232, 248, 236) if cs_active else (244, 240, 234), config.COLOR_STATUS_SUCCESS if cs_active else config.COLOR_TEXT_MUTED, font_tiny, border_color=config.COLOR_STATUS_SUCCESS if cs_active else config.COLOR_CARD_BORDER)

        # Baris 3: Node Pelanggan Aktif (A2A <-> Kasir) + Keputusan Live
        cust_r = pygame.Rect(cx + 12, cy + 108, card_w - 24, 22)
        if mas.active_customers:
            ac = mas.active_customers[0]
            c_txt_n = f"Pelanggan (1/1): {ac['profile']['name']} [{ac.get('visit_intent', '-')}] -> {ac['state']}"
            c_bg_n, c_fg_n = (255, 248, 228), (138, 76, 14)
        else:
            c_txt_n = "Pelanggan (0/1): Menunggu warga masuk ke toko..."
            c_bg_n, c_fg_n = (244, 240, 234), config.COLOR_TEXT_MUTED
        pygame.draw.line(surface, config.COLOR_ACCENT_GOLD if mas.active_customers else (195, 185, 170), (cs_r.centerx, cs_r.bottom), (cs_r.centerx, cust_r.top), 2 if mas.active_customers else 1)
        draw_badge_pill(surface, cust_r, c_txt_n, c_bg_n, c_fg_n, font_tiny, border_color=config.COLOR_ACCENT_GOLD if mas.active_customers else config.COLOR_CARD_BORDER)

        dec_txt = getattr(mas, "last_orchestrator_decision", "Memantau stok & antrean.")
        render_fitted_text(surface, font_tiny, f"Aksi: {dec_txt}", config.COLOR_ACCENT_BLUE, (cx + 12, cy + 138), card_w - 24)

        # 3. SHOP LEDGER (LAPORAN PENJUALAN - SCROLLABLE)
        cy += c_orch_h + 10
        c3_h = 166
        ledger_card = pygame.Rect(cx, cy, card_w, c3_h)
        self._ledger_card_rect = ledger_card
        draw_card(surface, ledger_card, config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)
        render_fitted_text(surface, font_sm, f"Shop Ledger ({len(econ.sales_ledger)}):", config.COLOR_TEXT_PRIMARY, (cx + 12, cy + 8), card_w - 72)
        self.btn_ledger_down.rect = pygame.Rect(cx + card_w - 30, cy + 6, 22, 20)
        self.btn_ledger_up.rect = pygame.Rect(cx + card_w - 56, cy + 6, 22, 20)
        self.btn_ledger_up.draw(surface)
        self.btn_ledger_down.draw(surface)

        summary = f"Jual: {econ.total_items_sold}x | Kotor: {econ.total_gross_revenue}G | Komisi: -{econ.total_commission_paid}G | Gaji: -{getattr(econ, 'total_wages_paid', 0)}G"
        render_fitted_text(surface, font_tiny, summary, config.COLOR_ACCENT_GOLD, (cx + 12, cy + 30), card_w - 24)

        l_view = pygame.Rect(cx + 8, cy + 50, card_w - 22, c3_h - 58)
        pygame.draw.rect(surface, (252, 248, 240), l_view, border_radius=6)
        pygame.draw.rect(surface, (226, 214, 198), l_view, 1, border_radius=6)

        l_line_h = font_tiny.get_height() + 3
        l_max_w = l_view.width - 14
        l_entries = []
        if self.status_msg:
            l_entries.append((self._wrap_text(font_tiny, self.status_msg, l_max_w), config.COLOR_ACCENT_BLUE))
        if econ.sales_ledger:
            for row in econ.sales_ledger:
                note_s = f" ({row['note']})" if row.get("note") else ""
                r_txt = f"- {row['item_name']} -> {row['buyer']} (+{row['net_gold']}G){note_s}"
                l_entries.append((self._wrap_text(font_tiny, r_txt, l_max_w), config.COLOR_TEXT_SECONDARY))
        elif not self.status_msg:
            l_entries.append((self._wrap_text(font_tiny, "Belum ada transaksi penjualan tercatat.", l_max_w), config.COLOR_TEXT_MUTED))

        l_pad_top = 5
        l_gap = 5
        l_total_h = l_pad_top + sum(len(lines) * l_line_h + l_gap for lines, _ in l_entries) + 4
        self.ledger_max_scroll = max(0.0, float(l_total_h - l_view.height))
        self.ledger_scroll_y = max(0.0, min(self.ledger_scroll_y, self.ledger_max_scroll))

        prev_clip_l = surface.get_clip()
        surface.set_clip(l_view.clip(prev_clip_l) if prev_clip_l.width > 0 else l_view)
        ly = l_view.y + l_pad_top - int(round(self.ledger_scroll_y))
        for idx_l, (lines, col) in enumerate(l_entries):
            block_h = len(lines) * l_line_h
            if ly + block_h >= l_view.y - 4 and ly <= l_view.bottom + 4:
                for ln in lines:
                    surface.blit(font_tiny.render(ln, True, col), (l_view.x + 7, ly))
                    ly += l_line_h
                if idx_l < len(l_entries) - 1:
                    pygame.draw.line(surface, (234, 224, 208), (l_view.x + 6, ly + 2), (l_view.right - 6, ly + 2), 1)
                ly += l_gap
            else:
                ly += block_h + l_gap
        surface.set_clip(prev_clip_l)

        l_track_x = l_view.right + 4
        pygame.draw.rect(surface, (235, 226, 212), pygame.Rect(l_track_x, l_view.y, 4, l_view.height), border_radius=2)
        if self.ledger_max_scroll > 0 and l_total_h > 0:
            l_thumb_h = max(18, int(l_view.height * (l_view.height / float(l_total_h))))
            l_thumb_y = l_view.y + int((l_view.height - l_thumb_h) * (self.ledger_scroll_y / self.ledger_max_scroll))
            pygame.draw.rect(surface, config.COLOR_ACCENT_GOLD, pygame.Rect(l_track_x, l_thumb_y, 4, l_thumb_h), border_radius=2)

        # 4. TASK LEDGER & MESSAGE BOARD (SCROLLABLE & BEBAS TUMPUK)
        cy += c3_h + 10
        c4_h = 220
        board_card = pygame.Rect(cx, cy, card_w, c4_h)
        self._board_card_rect = board_card
        draw_card(surface, board_card, config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)

        total_tasks = len(mas.task_ledger)
        total_msgs = len(mas.message_board)
        hdr_txt = f"Task ({total_tasks}) & Message Board ({total_msgs})"
        render_fitted_text(surface, font_sm, hdr_txt, config.COLOR_TEXT_PRIMARY, (cx + 12, cy + 8), card_w - 72)

        # Tombol scroll atas/bawah di pojok kanan atas kartu
        self.btn_board_down.rect = pygame.Rect(cx + card_w - 30, cy + 6, 22, 20)
        self.btn_board_up.rect = pygame.Rect(cx + card_w - 56, cy + 6, 22, 20)
        self.btn_board_up.draw(surface)
        self.btn_board_down.draw(surface)

        # Area viewport scrollable dengan clipping ketat agar teks tidak pernah menumpuk/meluber
        view_rect = pygame.Rect(cx + 8, cy + 32, card_w - 22, c4_h - 40)
        pygame.draw.rect(surface, (252, 248, 240), view_rect, border_radius=6)
        pygame.draw.rect(surface, (226, 214, 198), view_rect, 1, border_radius=6)

        line_h = font_tiny.get_height() + 3
        max_text_w = view_rect.width - 14

        # Bangun daftar entri terbungkus (wrapped) secara dinamis
        entries = []
        if mas.task_ledger:
            for t in mas.task_ledger:
                tcol = config.COLOR_STATUS_SUCCESS if t["status"] == "DONE" else config.COLOR_ACCENT_GOLD
                raw_t = f"[{t['status']}] {t['task_id']}: {t['item_name']} ({t['assigned_to']})"
                entries.append((self._wrap_text(font_tiny, raw_t, max_text_w), tcol, True))
        else:
            entries.append((self._wrap_text(font_tiny, "[Task] Menunggu tugas restock Gudang -> Etalase.", max_text_w), config.COLOR_TEXT_MUTED, True))

        if mas.message_board:
            for m in mas.message_board:
                t_str = f"[{m['time']}] " if m.get("time") else ""
                raw_m = f"{t_str}{m['sender']} -> {m['receiver']}: {m['summary']}"
                entries.append((self._wrap_text(font_tiny, raw_m, max_text_w), config.COLOR_TEXT_SECONDARY, False))
        else:
            entries.append((self._wrap_text(font_tiny, "MessageBoard kosong (rekrut Kasir/Stok untuk mulai).", max_text_w), config.COLOR_TEXT_MUTED, False))

        # Hitung tinggi total konten untuk batas scroll
        pad_top = 6
        entry_gap = 6
        total_content_h = pad_top
        for lines, _, _ in entries:
            total_content_h += len(lines) * line_h + entry_gap
        total_content_h += 4

        self.board_max_scroll = max(0.0, float(total_content_h - view_rect.height))
        self.board_scroll_y = max(0.0, min(self.board_scroll_y, self.board_max_scroll))

        # Gambar isi dengan clipping agar bersih
        prev_clip = surface.get_clip()
        surface.set_clip(view_rect.clip(prev_clip) if prev_clip.width > 0 else view_rect)
        cur_y = view_rect.y + pad_top - int(round(self.board_scroll_y))
        for idx_e, (lines, col, is_task) in enumerate(entries):
            block_h = len(lines) * line_h
            if cur_y + block_h >= view_rect.y - 4 and cur_y <= view_rect.bottom + 4:
                for ln in lines:
                    surface.blit(font_tiny.render(ln, True, col), (view_rect.x + 7, cur_y))
                    cur_y += line_h
                # Garis pemisah tipis antar entri agar mudah dibaca & tidak terlihat menumpuk
                if idx_e < len(entries) - 1:
                    sep_y = cur_y + 2
                    pygame.draw.line(surface, (234, 224, 208), (view_rect.x + 6, sep_y), (view_rect.right - 6, sep_y), 1)
                cur_y += entry_gap
            else:
                cur_y += block_h + entry_gap
        surface.set_clip(prev_clip)

        # Scrollbar visual di sisi kanan viewport jika konten bisa di-scroll
        track_x = view_rect.right + 4
        track_rect = pygame.Rect(track_x, view_rect.y, 4, view_rect.height)
        pygame.draw.rect(surface, (235, 226, 212), track_rect, border_radius=2)
        if self.board_max_scroll > 0 and total_content_h > 0:
            thumb_h = max(20, int(view_rect.height * (view_rect.height / float(total_content_h))))
            scroll_ratio = self.board_scroll_y / self.board_max_scroll
            thumb_y = view_rect.y + int((view_rect.height - thumb_h) * scroll_ratio)
            pygame.draw.rect(surface, config.COLOR_ACCENT_GOLD, pygame.Rect(track_x, thumb_y, 4, thumb_h), border_radius=2)

        self.content_bottom = cy + c4_h + 12

    def draw_popups(self, surface: pygame.Surface) -> None:
        pass
