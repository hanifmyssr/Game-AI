"""Tab 7 (M10): LLM Agent & NPCPersona Inspector (Cozy Adventurer Journal Theme)."""

from typing import Any, Dict, List
import pygame

from ...agents.llm_client import LLMClient
from ...core import config
from ..components import draw_card, draw_badge_pill, UIDropdown, UIButton, render_fitted_text


class TabLLMAgent:
    """Tab 7: Inspektur Materi 10 (LLM Agent, NPCPersona, Sliding Window, Harness & RAG)."""

    def __init__(self, rect: pygame.Rect, fonts: Dict[str, pygame.font.Font], app_ref: Any):
        self.rect = pygame.Rect(rect)
        self.fonts = fonts
        self.app = app_ref
        self.cand_buttons: List[tuple] = []
        self.btn_mode_toggle_rect = pygame.Rect(0, 0, 0, 0)
        pam = getattr(self.app, "persona_manager", None)
        init_opts = pam.get_available_model_options() if pam else list(LLMClient.CURATED_MODEL_OPTIONS)
        self.dropdown_model = UIDropdown(
            pygame.Rect(self.rect.x + 12, self.rect.y + 250, self.rect.width - 24, 28),
            init_opts,
            on_select=self._on_select_model,
            font=fonts.get("tiny") or fonts.get("sm") or pygame.font.Font(None, 13),
        )
        self.dropdown_model.item_height = 26
        self.btn_recruit = UIButton(
            pygame.Rect(self.rect.x + 12, self.rect.y + 300, self.rect.width - 24, 34),
            "Rekrut Kandidat Aktif",
            fonts.get("sm") or pygame.font.Font(None, 15),
            on_click=self._on_try_recruit,
            bg_color=(232, 248, 236),
            hover_color=(215, 242, 222),
            active_color=(195, 232, 206),
            border_color=config.COLOR_STATUS_SUCCESS,
        )
        self.feedback_msg: str = ""
        self.feedback_timer: float = 0.0

    def resize(self, rect: pygame.Rect) -> None:
        self.rect = pygame.Rect(rect)

    def _on_select_model(self, _idx: int, model_id: str) -> None:
        pam = getattr(self.app, "persona_manager", None)
        if not pam or not pam.active_npc_id:
            return
        nid = pam.active_npc_id
        chosen = pam.set_npc_model(nid, model_id)
        npc_name = pam.profiles.get(nid, {}).get("name", nid)
        self.feedback_msg = f"Model {npc_name} -> {LLMClient.format_model_label(chosen)}"
        self.feedback_timer = 3.5

    def _on_try_recruit(self) -> None:
        pam = getattr(self.app, "persona_manager", None)
        if not pam or not pam.active_npc_id:
            return
        prof = pam.profiles.get(pam.active_npc_id, {})
        st = pam.states.get(pam.active_npc_id, {})
        ok, msg = pam.recruit_npc(pam.active_npc_id, prof.get("preferred_role"), st.get("agreed_commission"))
        self.feedback_msg = msg
        self.feedback_timer = 4.0

    def handle_event(self, event: pygame.event.Event) -> bool:
        if getattr(self.dropdown_model, "is_open", False) and self.dropdown_model.handle_event(event):
            return True
        if self.dropdown_model.handle_event(event):
            return True
        if self.btn_recruit.handle_event(event):
            return True
        if event.type == getattr(pygame, "MOUSEBUTTONDOWN", 1025) and event.button == 1 and hasattr(event, "pos"):
            pam = getattr(self.app, "persona_manager", None)
            if pam and self.btn_mode_toggle_rect.collidepoint(event.pos):
                pam.llm.refresh_credentials()
                new_mode = pam.llm.toggle_mode()
                active_m = pam.get_npc_model(pam.active_npc_id) if pam.active_npc_id else pam.llm.model_name
                self.feedback_msg = pam.llm.last_provider_note if new_mode == "OFFLINE" else f"Mode ONLINE aktif ({active_m})"
                self.feedback_timer = 4.0
                return True
            for rect, nid in self.cand_buttons:
                if rect.collidepoint(event.pos) and pam:
                    pam.active_npc_id = nid
                    self.dropdown_model.is_open = False
                    self.dropdown_model.set_selected_by_key(pam.get_npc_model(nid))
                    return True
        return False

    def update(self, dt: float) -> None:
        if self.feedback_timer > 0:
            self.feedback_timer = max(0.0, self.feedback_timer - dt)
            if self.feedback_timer <= 0:
                self.feedback_msg = ""

    def draw(self, surface: pygame.Surface) -> None:
        font_tiny = self.fonts.get("tiny") or pygame.font.Font(None, 12)
        font_sm = self.fonts.get("sm") or pygame.font.Font(None, 15)

        cx = self.rect.x + 12
        cy = self.rect.y + 12
        card_w = self.rect.width - 24
        pam = getattr(self.app, "persona_manager", None)
        if not pam:
            draw_card(surface, pygame.Rect(cx, cy, card_w, 72), config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER)
            surface.blit(font_sm.render("PersonaAgentManager belum aktif.", True, config.COLOR_TEXT_SECONDARY), (cx + 12, cy + 24))
            return

        # 1. KARTU ENGINE & PEMILIH KANDIDAT
        c1_h = 112
        draw_card(surface, pygame.Rect(cx, cy, card_w, c1_h), config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)
        busy = getattr(pam.llm, "pending_count", 0) > 0
        st_lbl = "THINKING..." if busy else f"{pam.llm.mode} (Klik)"
        st_col = config.COLOR_ACCENT_BLUE if busy else (config.COLOR_STATUS_SUCCESS if pam.llm.mode == "ONLINE" else config.COLOR_ACCENT_GOLD)
        surface.blit(font_sm.render("Engine LLM (Materi 10):", True, config.COLOR_TEXT_PRIMARY), (cx + 12, cy + 10))
        bw = font_tiny.size(st_lbl)[0] + 16
        self.btn_mode_toggle_rect = pygame.Rect(cx + card_w - bw - 10, cy + 8, bw, 22)
        draw_badge_pill(surface, self.btn_mode_toggle_rect, st_lbl, (244, 238, 226), st_col, font_tiny, border_color=st_col)

        trace = getattr(pam, "last_trace", {})
        prov_shown = trace.get("provider") if trace.get("npc_id") else pam.llm.last_provider_note
        lat_ms = int(trace.get("latency_ms", 0))
        tok_txt = f"Provider: {prov_shown} | ~{trace.get('tokens_est', 0)} tok | {lat_ms}ms"
        render_fitted_text(surface, font_tiny, tok_txt, config.COLOR_TEXT_SECONDARY, (cx + 12, cy + 34), card_w - 24)

        # Baris tombol 4 kandidat
        self.cand_buttons = []
        ids = list(pam.profiles.keys())[:4]
        if ids:
            btn_gap = 6
            btn_w = (card_w - 24 - btn_gap * (len(ids) - 1)) // len(ids)
            bx = cx + 12
            by = cy + 62
            for nid in ids:
                prof = pam.profiles[nid]
                st = pam.states.get(nid, {})
                is_sel = (nid == pam.active_npc_id)
                r = pygame.Rect(bx, by, btn_w, 34)
                bg = (255, 248, 224) if is_sel else (246, 240, 230)
                bd = config.COLOR_ACCENT_GOLD if is_sel else config.COLOR_CARD_BORDER
                draw_card(surface, r, bg, border_color=bd, border_radius=6)
                tag = f"{prof['name']}"
                sub = "OK" if st.get("recruited") else f"{st.get('trust', 0)}%"
                render_fitted_text(surface, font_tiny, tag, config.COLOR_TEXT_PRIMARY, (r.x + 6, r.y + 3), r.width - 12)
                render_fitted_text(surface, font_tiny, sub, config.COLOR_STATUS_SUCCESS if st.get("recruited") else config.COLOR_ACCENT_BLUE, (r.x + 6, r.y + 18), r.width - 12)
                self.cand_buttons.append((r, nid))
                bx += btn_w + btn_gap

        # 2. KARTU NPCPERSONA, TRUST & HARNESS CHECKLIST
        cy += c1_h + 10
        nid = pam.active_npc_id or (ids[0] if ids else None)
        prof = pam.profiles.get(nid, {}) if nid else {}
        st = pam.states.get(nid, {}) if nid else {}
        req_ok, req_msg = pam.is_requirement_met(nid) if nid else (False, "-")

        c2_h = 226
        draw_card(surface, pygame.Rect(cx, cy, card_w, c2_h), config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)
        name_hdr = f"{prof.get('name', '-')} - {prof.get('title', '-')}"
        render_fitted_text(surface, font_sm, name_hdr, config.COLOR_TEXT_PRIMARY, (cx + 12, cy + 10), card_w - 86)
        role_txt = prof.get("preferred_role", "KASIR")
        rw = font_tiny.size(role_txt)[0] + 14
        draw_badge_pill(surface, pygame.Rect(cx + card_w - rw - 10, cy + 8, rw, 20), role_txt, (236, 244, 255), config.COLOR_ACCENT_BLUE, font_tiny, border_color=config.COLOR_ACCENT_BLUE)

        trust = int(st.get("trust", 0))
        thresh = int(st.get("trust_threshold", 80))
        t_lbl = font_tiny.render(f"Trust Meter: {trust}% (Target >= {thresh}%)", True, config.COLOR_TEXT_PRIMARY)
        surface.blit(t_lbl, (cx + 12, cy + 36))

        bar_r = pygame.Rect(cx + 12, cy + 54, card_w - 24, 12)
        pygame.draw.rect(surface, (232, 224, 212), bar_r, border_radius=6)
        fw = int(round(bar_r.width * max(0.0, min(1.0, trust / 100.0))))
        if fw > 0:
            fcol = config.COLOR_STATUS_SUCCESS if trust >= thresh else config.COLOR_ACCENT_GOLD
            pygame.draw.rect(surface, fcol, pygame.Rect(bar_r.x, bar_r.y, fw, bar_r.height), border_radius=6)
        pygame.draw.rect(surface, (195, 182, 165), bar_r, width=1, border_radius=6)

        req_col = config.COLOR_STATUS_SUCCESS if req_ok else config.COLOR_STATUS_DANGER
        render_fitted_text(surface, font_tiny, f"Syarat Nyata [{'OK' if req_ok else 'BELUM'}]: {req_msg}", req_col, (cx + 12, cy + 74), card_w - 24)
        render_fitted_text(surface, font_tiny, f"Gaya Bicara: {prof.get('tone', '-')}", config.COLOR_TEXT_SECONDARY, (cx + 12, cy + 94), card_w - 24)
        render_fitted_text(surface, font_tiny, f"Komisi Kontrak: {int(round(st.get('agreed_commission', 0.15)*100))}% | Dekati NPC & tekan [C]", config.COLOR_TEXT_SECONDARY, (cx + 12, cy + 112), card_w - 24)
        render_fitted_text(surface, font_tiny, f"Model LLM ({prof.get('name', 'NPC')}):", config.COLOR_ACCENT_BLUE, (cx + 12, cy + 129), card_w - 24)
        if not self.dropdown_model.is_open:
            self.dropdown_model.options = pam.get_available_model_options()
            if nid:
                self.dropdown_model.set_selected_by_key(pam.get_npc_model(nid))
        self.dropdown_model.rect = pygame.Rect(cx + 12, cy + 145, card_w - 24, 28)
        self.dropdown_model.draw(surface)

        self.btn_recruit.rect = pygame.Rect(cx + 12, cy + 181, card_w - 24, 34)
        if st.get("recruited"):
            self.btn_recruit.text = f"[REKRUT] Bekerja sebagai {st.get('assigned_role')}"
        else:
            self.btn_recruit.text = f"Rekrut {prof.get('name', 'NPC')} Sekarang"
        self.btn_recruit.draw(surface)

        # 3. LIVE EXECUTION TRACE & SLIDING WINDOW
        cy += c2_h + 8
        c3_h = 166
        draw_card(surface, pygame.Rect(cx, cy, card_w, c3_h), config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)
        surface.blit(font_sm.render("Live Trace & Sliding Window (Max 6):", True, config.COLOR_TEXT_PRIMARY), (cx + 12, cy + 8))

        tools_sum = trace.get("tools_summary")
        if not tools_sum:
            inv_t = pam.get_player_inventory()
            cbt_t = pam.get_combat_record()
            shp_t = pam.get_shop_status()
            tools_sum = f"Bag={inv_t.get('bag_count', 0)}, Gudang={shp_t.get('warehouse_total', 0)}, Duel={cbt_t.get('duel_wins', 0)}, Gold={shp_t.get('gold', 0)}G"
        render_fitted_text(surface, font_tiny, f"Tools: {tools_sum}", config.COLOR_TEXT_SECONDARY, (cx + 12, cy + 28), card_w - 24)

        verdict = self.feedback_msg or trace.get("harness_verdict", "-")
        render_fitted_text(surface, font_tiny, f"Harness: {verdict}", config.COLOR_ACCENT_BLUE, (cx + 12, cy + 46), card_w - 24)
        llm_j = trace.get("llm_json", {})
        j_str = f"JSON -> delta={llm_j.get('trust_delta', 0)}, intent={llm_j.get('intent', '-')}"
        render_fitted_text(surface, font_tiny, j_str, config.COLOR_ACCENT_GOLD, (cx + 12, cy + 64), card_w - 24)

        hist = st.get("history", [])[-3:]
        hy = cy + 86
        for msg in hist:
            line = f"{msg.get('sender', '?')}: {msg.get('text', '')}"
            render_fitted_text(surface, font_tiny, line, config.COLOR_TEXT_SECONDARY, (cx + 12, hy), card_w - 24)
            hy += 22

        # 4. MEMORY & RAG INSPECTOR
        cy += c3_h + 8
        c4_h = 104
        draw_card(surface, pygame.Rect(cx, cy, card_w, c4_h), config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)
        surface.blit(font_sm.render("Episodic Memory & RAG Katalog:", True, config.COLOR_TEXT_PRIMARY), (cx + 12, cy + 8))
        ep = st.get("episodic_memory", [])
        ep_line = ep[-1] if ep else f"0 entri memori untuk {prof.get('name', 'NPC')}."
        render_fitted_text(surface, font_tiny, f"Memori: {ep_line}", config.COLOR_TEXT_SECONDARY, (cx + 12, cy + 32), card_w - 24)
        rags = trace.get("rag_snippets", [])
        rag1 = rags[0] if rags else "0 entri RAG cocok (sebut item/senjata di chat)."
        rag2 = rags[1] if len(rags) > 1 else ""
        render_fitted_text(surface, font_tiny, f"RAG 1: {rag1}", config.COLOR_TEXT_SECONDARY, (cx + 12, cy + 54), card_w - 24)
        if rag2:
            render_fitted_text(surface, font_tiny, f"RAG 2: {rag2}", config.COLOR_TEXT_SECONDARY, (cx + 12, cy + 74), card_w - 24)

    def draw_popups(self, surface: pygame.Surface) -> None:
        self.dropdown_model.draw_menu(surface)
