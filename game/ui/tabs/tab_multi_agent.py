"""Tab 8 (M11): Multi-Agent System Warung Senjata & Artefak Bolu."""

import os
from typing import Any, Dict, Optional
import pygame

from ...core import config
from ..components import draw_card, draw_badge_pill, draw_metric_tile, UIButton, render_fitted_text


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
        self.status_msg: str = ""
        self.status_timer: float = 0.0
        self._coin_surf: Optional[pygame.Surface] = None

    def _get_coin_icon(self) -> Optional[pygame.Surface]:
        if self._coin_surf is not None:
            return self._coin_surf
        rel = "ui/shop_icons/coin/a_shining_gold_coin_with_a_cat/rotations/south.png"
        full = os.path.join(config.ASSET_DIR, rel.replace("/", os.sep))
        if os.path.exists(full):
            try:
                raw = pygame.image.load(full)
                if pygame.display.get_surface() is not None:
                    raw = raw.convert_alpha()
                self._coin_surf = pygame.transform.smoothscale(raw, (18, 18))
            except Exception:
                self._coin_surf = None
        return self._coin_surf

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

    def handle_event(self, event: pygame.event.Event) -> bool:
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

        # 1. METRIK GOLD (dengan Ikon Koin Asli) & STOK GUDANG / ETALASE
        tile_w = (card_w - 10) // 2
        tile_h = 56
        gold_tile = pygame.Rect(cx, cy, tile_w, tile_h)
        draw_metric_tile(surface, gold_tile, f"Gold Warung (Lv.{econ.get_shop_overall_level()})", f"      {econ.gold} G", val_color=config.COLOR_ACCENT_GOLD, font_lbl=font_tiny, font_val=font_sm)
        coin_ic = self._get_coin_icon()
        if coin_ic:
            surface.blit(coin_ic, (gold_tile.x + 10, gold_tile.y + 27))
        draw_metric_tile(surface, pygame.Rect(cx + tile_w + 10, cy, tile_w, tile_h), "Stok (Gudang / Rak)", f"{econ.total_warehouse_count()} / {econ.total_display_count()} ({econ.get_max_display_slots()} max)", val_color=config.COLOR_ACCENT_BLUE, font_lbl=font_tiny, font_val=font_sm)

        # 2. KARTU PEGAWAI & KONTRAK AKTIF
        cy += tile_h + 10
        c2_h = 186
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

        day_line = f"{clock_hdr} | Beban Gaji: {wage_bill}G/hari"
        if getattr(econ, "unpaid_wages", 0) > 0:
            day_line += f" | Tunggak: {econ.unpaid_wages}G"
            d_col = config.COLOR_STATUS_DANGER
        else:
            d_col = config.COLOR_TEXT_SECONDARY
        render_fitted_text(surface, font_tiny, day_line, d_col, (cx + 12, cy + 69), card_w - 24)

        # Tombol aksi cepat warung (3x2 rapi)
        bw_half = (card_w - 30) // 2
        self.btn_deposit.rect = pygame.Rect(cx + 12, cy + 90, bw_half, 26)
        self.btn_buy_potion.rect = pygame.Rect(cx + 18 + bw_half, cy + 90, bw_half, 26)
        self.btn_restock.rect = pygame.Rect(cx + 12, cy + 120, bw_half, 26)
        self.btn_upgrade.rect = pygame.Rect(cx + 18 + bw_half, cy + 120, bw_half, 26)
        self.btn_next_day.rect = pygame.Rect(cx + 12, cy + 150, bw_half, 26)
        self.btn_pay_arrears.rect = pygame.Rect(cx + 18 + bw_half, cy + 150, bw_half, 26)
        self.btn_upgrade.text = f"Upgrade (Lv.{econ.get_shop_overall_level()})"
        self.btn_pay_arrears.text = f"Lunasi ({econ.unpaid_wages}G)" if getattr(econ, "unpaid_wages", 0) > 0 else "Gaji Lunas"
        self.btn_deposit.draw(surface)
        self.btn_buy_potion.draw(surface)
        self.btn_restock.draw(surface)
        self.btn_upgrade.draw(surface)
        self.btn_next_day.draw(surface)
        self.btn_pay_arrears.draw(surface)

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

        # 3. SHOP LEDGER (LAPORAN PENJUALAN)
        cy += c_orch_h + 10
        c3_h = 148
        draw_card(surface, pygame.Rect(cx, cy, card_w, c3_h), config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)
        surface.blit(font_sm.render("Shop Ledger (Laporan Penjualan):", True, config.COLOR_TEXT_PRIMARY), (cx + 12, cy + 8))
        summary = f"Jual: {econ.total_items_sold}x | Kotor: {econ.total_gross_revenue}G | Komisi: -{econ.total_commission_paid}G | Gaji: -{getattr(econ, 'total_wages_paid', 0)}G"
        render_fitted_text(surface, font_tiny, summary, config.COLOR_ACCENT_GOLD, (cx + 12, cy + 30), card_w - 24)

        ly = cy + 52
        if self.status_msg:
            render_fitted_text(surface, font_tiny, self.status_msg, config.COLOR_ACCENT_BLUE, (cx + 12, ly), card_w - 24)
            ly += 22
        for row in econ.sales_ledger[:3]:
            note_s = f" ({row['note']})" if row.get("note") else ""
            r_txt = f"• {row['item_name']} -> {row['buyer']} (+{row['net_gold']}G){note_s}"
            render_fitted_text(surface, font_tiny, r_txt, config.COLOR_TEXT_SECONDARY, (cx + 12, ly), card_w - 24)
            ly += 22
        if not econ.sales_ledger and not self.status_msg:
            render_fitted_text(surface, font_tiny, "Belum ada transaksi penjualan tercatat.", config.COLOR_TEXT_MUTED, (cx + 12, ly), card_w - 24)

        # 4. TASK LEDGER & MESSAGE BOARD
        cy += c3_h + 10
        c4_h = 186
        draw_card(surface, pygame.Rect(cx, cy, card_w, c4_h), config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)
        surface.blit(font_sm.render("Task Ledger & Message Board:", True, config.COLOR_TEXT_PRIMARY), (cx + 12, cy + 8))

        ty = cy + 32
        if mas.task_ledger:
            for t in mas.task_ledger[:2]:
                tcol = config.COLOR_STATUS_SUCCESS if t["status"] == "DONE" else config.COLOR_ACCENT_GOLD
                render_fitted_text(surface, font_tiny, f"[{t['status']}] {t['task_id']}: {t['item_name']} ({t['assigned_to']})", tcol, (cx + 12, ty), card_w - 24)
                ty += 20
        else:
            render_fitted_text(surface, font_tiny, "[Task] Menunggu tugas restock Gudang -> Etalase.", config.COLOR_TEXT_MUTED, (cx + 12, ty), card_w - 24)
            ty += 20

        ty += 6
        if mas.message_board:
            for m in mas.message_board[:4]:
                m_txt = f"{m['sender']}->{m['receiver']}: {m['summary']}"
                render_fitted_text(surface, font_tiny, m_txt, config.COLOR_TEXT_SECONDARY, (cx + 12, ty), card_w - 24)
                ty += 24
        else:
            render_fitted_text(surface, font_tiny, "MessageBoard kosong (rekrut Kasir/Stok untuk mulai).", config.COLOR_TEXT_MUTED, (cx + 12, ty), card_w - 24)

        self.content_bottom = cy + c4_h + 12

    def draw_popups(self, surface: pygame.Surface) -> None:
        pass
