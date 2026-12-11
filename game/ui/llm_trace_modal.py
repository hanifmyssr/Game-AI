"""LLMTraceModal: Modal inspeksi Prompt, Tools, RAG, Reasoning & Harness Clamp (Materi 10)."""

from typing import Any, Dict, List
import pygame

from ..core import config
from .components import draw_card, draw_badge_pill, render_fitted_text

MOUSEBUTTONDOWN = getattr(pygame, "MOUSEBUTTONDOWN", 1025)
MOUSEWHEEL = getattr(pygame, "MOUSEWHEEL", 1027)
KEYDOWN = getattr(pygame, "KEYDOWN", 768)
K_ESCAPE = getattr(pygame, "K_ESCAPE", 27)
SRCALPHA = getattr(pygame, "SRCALPHA", 0x00010000)


def _wrap_text_lines(font: pygame.font.Font, text: str, max_w: int) -> List[str]:
    out: List[str] = []
    for raw_para in str(text or "-").splitlines():
        if not raw_para.strip():
            out.append("")
            continue
        cur = ""
        for word in raw_para.split(" "):
            cand = f"{cur} {word}".strip()
            if font.size(cand)[0] <= max_w:
                cur = cand
            else:
                if cur:
                    out.append(cur)
                # Potong kata yang terlalu panjang
                if font.size(word)[0] > max_w:
                    chunk = ""
                    for ch in word:
                        if font.size(chunk + ch)[0] <= max_w:
                            chunk += ch
                        else:
                            if chunk:
                                out.append(chunk)
                            chunk = ch
                    cur = chunk
                else:
                    cur = word
        if cur:
            out.append(cur)
    return out or ["-"]


class LLMTraceModal:
    """Modal bedah Prompt, Raw JSON, Reasoning & Harness Guardrail untuk presentasi Materi 10."""

    def __init__(self, fonts: Dict[str, pygame.font.Font], app_ref: Any):
        self.fonts = fonts
        self.app = app_ref
        self.is_open: bool = False
        self.panel_rect = pygame.Rect(0, 0, 740, 560)
        self.close_rect = pygame.Rect(0, 0, 28, 28)
        self.scroll_y: float = 0.0
        self.max_scroll: float = 0.0

    def open(self) -> None:
        self.is_open = True
        self.scroll_y = 0.0

    def close(self) -> None:
        self.is_open = False

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.is_open:
            return False
        if event.type == KEYDOWN and event.key == K_ESCAPE:
            self.close()
            return True
        if event.type == MOUSEWHEEL:
            self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y - event.y * 28.0))
            return True
        if event.type == MOUSEBUTTONDOWN and hasattr(event, "pos"):
            if event.button == 4:
                self.scroll_y = max(0.0, self.scroll_y - 28.0)
                return True
            if event.button == 5:
                self.scroll_y = min(self.max_scroll, self.scroll_y + 28.0)
                return True
            if event.button == 1:
                if not self.panel_rect.collidepoint(event.pos) or self.close_rect.collidepoint(event.pos):
                    self.close()
                    return True
                return True
        return False

    def draw(self, surface: pygame.Surface) -> None:
        if not self.is_open:
            return
        pam = getattr(self.app, "persona_manager", None)
        trace = getattr(pam, "last_trace", {}) if pam else {}

        sw, sh = surface.get_size()
        font_lg = self.fonts.get("lg") or self.fonts.get("md") or pygame.font.Font(None, 20)
        font_sm = self.fonts.get("sm") or pygame.font.Font(None, 15)
        font_tiny = self.fonts.get("tiny") or pygame.font.Font(None, 12)

        dim = pygame.Surface((sw, sh), SRCALPHA)
        dim.fill((20, 14, 10, 165))
        surface.blit(dim, (0, 0))

        mw = min(760, sw - 48)
        mh = min(580, sh - 48)
        self.panel_rect = pygame.Rect((sw - mw) // 2, (sh - mh) // 2, mw, mh)
        draw_card(surface, self.panel_rect, (250, 245, 236), border_color=config.COLOR_ACCENT_GOLD, border_radius=12)

        px, py = self.panel_rect.x + 18, self.panel_rect.y + 14
        npc_n = trace.get("npc_name", "-")
        hdr = font_lg.render(f"INSPEKSI PROMPT & TRACE LLM — {npc_n}", True, config.COLOR_TEXT_PRIMARY)
        surface.blit(hdr, (px, py))

        self.close_rect = pygame.Rect(self.panel_rect.right - 40, py - 2, 28, 28)
        draw_card(surface, self.close_rect, (242, 230, 215), border_color=config.COLOR_CARD_BORDER, border_radius=6)
        xs = font_sm.render("X", True, config.COLOR_TEXT_PRIMARY)
        surface.blit(xs, xs.get_rect(center=self.close_rect.center))

        meta_str = (
            f"Model: {trace.get('model', '-')}  |  Provider: {trace.get('provider', '-')}  |  "
            f"Latensi: {trace.get('latency_ms', 0)} ms  |  Token: ~{trace.get('tokens_est', 0)}  |  "
            f"Reasoning Tok: {trace.get('reasoning_tokens', 0)}  |  Window: {trace.get('window_count', 0)}/6"
        )
        render_fitted_text(surface, font_tiny, meta_str, config.COLOR_ACCENT_BLUE, (px, py + 28), mw - 36)

        # Area Konten Scrollable
        body_rect = pygame.Rect(px, py + 50, mw - 36, mh - 86)
        draw_card(surface, body_rect, config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)

        orig_clip = surface.get_clip()
        surface.set_clip(body_rect.inflate(-6, -6))

        cur_y = float(body_rect.y + 10) - self.scroll_y
        text_w = body_rect.width - 28
        lx = body_rect.x + 12

        sections = [
            (
                "1. HARNESS GUARDRAIL & KEPUTUSAN",
                (
                    f"Raw delta LLM: {trace.get('raw_delta', 0):+d}  ->  Clamped Harness: {trace.get('clamped_delta', 0):+d}\n"
                    f"Intent: {trace.get('llm_json', {}).get('intent', '-')}  |  "
                    f"Komisi: {int(round((trace.get('llm_json', {}).get('agreed_commission') or 0.15) * 100))}%\n"
                    f"Verdict: {trace.get('harness_verdict', '-')}"
                ),
                (234, 244, 255),
                config.COLOR_ACCENT_BLUE,
            ),
            (
                "2. READ-ONLY TOOLS & RAG KATALOG",
                (
                    f"Tools Grounding: {trace.get('tools_summary') or '-'}\n"
                    + ("RAG Hits:\n- " + "\n- ".join(trace.get("rag_snippets", [])) if trace.get("rag_snippets") else "RAG Hits: 0 item cocok di chat terakhir.")
                ),
                (236, 248, 238),
                config.COLOR_STATUS_SUCCESS,
            ),
            (
                "3. REASONING / THINKING & RAW OUTPUT LLM",
                (
                    (f"[Reasoning / CoT]:\n{trace['reasoning_text']}\n\n" if trace.get("reasoning_text") else f"[Reasoning Tokens]: {trace.get('reasoning_tokens', 0)} token internal model\n")
                    + f"[Raw JSON Output]:\n{trace.get('raw_text') or '(Belum ada percakapan di sesi ini)'}"
                ),
                (255, 248, 226),
                config.COLOR_ACCENT_GOLD,
            ),
            (
                "4. SYSTEM PROMPT (PERSONA & ATURAN JSON)",
                trace.get("system_prompt") or "(Kirim minimal 1 pesan [C] untuk melihat System Prompt lengkap)",
                (248, 243, 235),
                config.COLOR_TEXT_PRIMARY,
            ),
            (
                "5. USER PROMPT (TOOLS + RAG + SLIDING WINDOW)",
                trace.get("user_prompt") or "(Kirim minimal 1 pesan [C] untuk melihat User Prompt lengkap)",
                (248, 243, 235),
                config.COLOR_TEXT_PRIMARY,
            ),
        ]

        line_h = font_tiny.get_height() + 3
        start_y_top = cur_y
        for title, body_txt, bg_col, title_col in sections:
            lines = _wrap_text_lines(font_tiny, body_txt, text_w - 16)
            box_h = 28 + len(lines) * line_h + 8
            srect = pygame.Rect(lx, int(cur_y), text_w, box_h)
            if srect.bottom >= body_rect.top and srect.top <= body_rect.bottom:
                draw_card(surface, srect, bg_col, border_color=config.COLOR_CARD_BORDER, border_radius=6)
                surface.blit(font_sm.render(title, True, title_col), (srect.x + 10, srect.y + 6))
                ty = srect.y + 26
                for ln in lines:
                    surface.blit(font_tiny.render(ln, True, config.COLOR_TEXT_PRIMARY), (srect.x + 10, ty))
                    ty += line_h
            cur_y += box_h + 10

        total_content_h = cur_y - start_y_top
        self.max_scroll = max(0.0, total_content_h - body_rect.height + 16)
        self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y))
        surface.set_clip(orig_clip)

        # Scrollbar indicator
        if self.max_scroll > 0:
            thumb_h = max(24, int(body_rect.height * (body_rect.height / max(body_rect.height + 1, total_content_h))))
            track_h = max(1, body_rect.height - 12 - thumb_h)
            thumb_y = body_rect.y + 6 + int((self.scroll_y / self.max_scroll) * track_h)
            pygame.draw.rect(surface, (185, 168, 146), pygame.Rect(body_rect.right - 7, thumb_y, 4, thumb_h), border_radius=2)

        foot = font_tiny.render("Scroll mouse untuk membaca prompt lengkap | Tekan [ESC] atau klik di luar untuk menutup.", True, config.COLOR_TEXT_MUTED)
        surface.blit(foot, (px, self.panel_rect.bottom - 24))
