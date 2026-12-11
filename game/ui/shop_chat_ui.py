"""ShopChatUI: Bubble Chat di atas kepala NPC + Chat Bar [C] terisolasi di bawah viewport."""

from typing import Any, Callable, Dict, List, Optional, Tuple
import pygame

from ..core import config
from ..ui.components import draw_card, draw_badge_pill, fit_text_to_width

SRCALPHA = getattr(pygame, "SRCALPHA", 0x00010000)


def _wrap_bubble_lines(font: pygame.font.Font, text: str, max_w: int) -> List[str]:
    words = str(text or "").split(" ")
    lines: List[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if font.size(cand)[0] <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:4]


class ShopChatBarUI:
    """Kotak ketik chat bawah viewport + 3 quick-action chips saat chat_input_active = True."""

    def __init__(self):
        self.send_rect = pygame.Rect(0, 0, 0, 0)
        self.close_rect = pygame.Rect(0, 0, 0, 0)
        self.chip_rects: List[Tuple[pygame.Rect, str, str]] = []

    def draw_npc_bubble(
        self,
        surface: pygame.Surface,
        screen_x: float,
        head_top_y: float,
        npc_name: str,
        role_label: str,
        text: str,
        fonts: Dict[str, pygame.font.Font],
        viewport_rect: pygame.Rect,
        trust: Optional[int] = None,
        trust_threshold: int = 80,
        is_thinking: bool = False,
        hint_c: bool = False,
        placed_rects: Optional[List[pygame.Rect]] = None,
    ) -> None:
        font_tiny = fonts.get("tiny") or pygame.font.Font(None, 12)
        font_sm = fonts.get("sm") or pygame.font.Font(None, 15)

        max_w = 248
        pad_x, pad_y = 10, 7
        display_text = "..." if is_thinking else (text or "")
        lines = _wrap_bubble_lines(font_tiny, display_text, max_w - pad_x * 2)

        hdr_str = npc_name
        trust_str = f"Trust {trust}%" if trust is not None else role_label
        hdr_w = font_tiny.size(hdr_str)[0] + font_tiny.size(trust_str)[0] + 28
        body_w = max((font_tiny.size(ln)[0] for ln in lines), default=80) + pad_x * 2
        hint_str = "[C] Ajak Bicara" if hint_c else ""
        hint_w = (font_tiny.size(hint_str)[0] + pad_x * 2) if hint_str else 0

        bw = max(145, min(max_w, max(hdr_w, body_w, hint_w)))
        line_h = font_tiny.get_height() + 2
        hdr_h = font_tiny.get_height() + 4
        hint_h = (font_tiny.get_height() + 4) if hint_str else 0
        bh = pad_y * 2 + hdr_h + max(1, len(lines)) * line_h + hint_h

        bx = int(screen_x - bw // 2)
        by = int(head_top_y - bh - 10)
        box = pygame.Rect(bx, by, bw, bh)
        box.clamp_ip(viewport_rect)

        if placed_rects is not None:
            for prev in placed_rects:
                if box.colliderect(prev.inflate(6, 6)):
                    cand_up = box.copy()
                    cand_up.y = prev.y - bh - 6
                    if cand_up.y >= viewport_rect.top + 48:
                        box = cand_up
                    else:
                        box.y = prev.bottom + 6
                    box.clamp_ip(viewport_rect)
            placed_rects.append(box)

        shadow = pygame.Surface((bw, bh), SRCALPHA)
        pygame.draw.rect(shadow, (30, 20, 12, 42), shadow.get_rect(), border_radius=8)
        surface.blit(shadow, (box.x + 2, box.y + 3))

        draw_card(surface, box, config.COLOR_CARD_BG, border_color=config.COLOR_CARD_BORDER, border_radius=8)

        # Header Nama & Pill Trust
        n_surf = font_tiny.render(npc_name, True, config.COLOR_TEXT_PRIMARY)
        surface.blit(n_surf, (box.x + pad_x, box.y + pad_y))

        if trust is not None:
            t_col = config.COLOR_STATUS_SUCCESS if trust >= trust_threshold else (config.COLOR_ACCENT_GOLD if trust >= 50 else config.COLOR_STATUS_DANGER)
            t_bg = (232, 248, 236) if trust >= trust_threshold else ((254, 244, 218) if trust >= 50 else (254, 234, 234))
            tw = font_tiny.size(trust_str)[0] + 10
            tr = pygame.Rect(box.right - tw - 6, box.y + pad_y - 2, tw, font_tiny.get_height() + 4)
            draw_badge_pill(surface, tr, trust_str, t_bg, t_col, font_tiny, border_color=t_col)
        else:
            r_surf = font_tiny.render(fit_text_to_width(font_tiny, role_label, bw // 2), True, config.COLOR_ACCENT_BLUE)
            surface.blit(r_surf, (box.right - r_surf.get_width() - pad_x, box.y + pad_y))

        # Body Bubble
        ty = box.y + pad_y + hdr_h
        for ln in lines:
            l_s = font_tiny.render(ln, True, config.COLOR_TEXT_PRIMARY)
            surface.blit(l_s, (box.x + pad_x, ty))
            ty += line_h

        if hint_str:
            h_s = font_tiny.render(hint_str, True, config.COLOR_ACCENT_GOLD)
            surface.blit(h_s, (box.x + pad_x, ty + 2))

    def draw_chat_bar(
        self,
        surface: pygame.Surface,
        viewport_rect: pygame.Rect,
        npc_name: str,
        npc_title: str,
        trust: int,
        threshold: int,
        input_text: str,
        busy: bool,
        fonts: Dict[str, pygame.font.Font],
    ) -> None:
        font_tiny = fonts.get("tiny") or pygame.font.Font(None, 12)
        font_sm = fonts.get("sm") or pygame.font.Font(None, 15)

        bar_w = min(640, max(360, viewport_rect.width - 28))
        bar_h = 104
        bx = viewport_rect.centerx - bar_w // 2
        by = viewport_rect.bottom - bar_h - 14
        bar = pygame.Rect(bx, by, bar_w, bar_h)

        shadow = pygame.Surface((bar_w, bar_h), SRCALPHA)
        pygame.draw.rect(shadow, (20, 14, 8, 55), shadow.get_rect(), border_radius=12)
        surface.blit(shadow, (bx + 2, by + 4))

        draw_card(surface, bar, config.COLOR_CARD_BG, border_color=config.COLOR_ACCENT_GOLD, border_radius=12)

        # Baris 1: Nama Kandidat + 3 Quick Chips
        hdr = f"Bicara dengan {npc_name} ({npc_title}) • Trust {trust}/{threshold}%"
        h_s = font_tiny.render(fit_text_to_width(font_tiny, hdr, bar_w - 20), True, config.COLOR_TEXT_PRIMARY)
        surface.blit(h_s, (bar.x + 12, bar.y + 8))

        chips_def = [
            ("Tunjukkan Item", "Saya bawa senjata dan artefak asli di tas, silakan lihat kualitasnya!"),
            ("Tawar Komisi 20%", "Saya tawarkan kontrak komisi 20% dari hasil penjualan kasir."),
            ("Ajukan Rekrut", "Ayo bergabung bekerja di Warung Senjata & Artefak Bolu sekarang!"),
        ]
        self.chip_rects = []
        cx = bar.x + 12
        cy = bar.y + 29
        for lbl, payload in chips_def:
            cw = font_tiny.size(lbl)[0] + 16
            if cx + cw > bar.right - 12:
                break
            cr = pygame.Rect(cx, cy, cw, 22)
            draw_card(surface, cr, (248, 240, 224), border_color=(205, 165, 95), border_radius=6)
            cs = font_tiny.render(lbl, True, (115, 65, 18))
            surface.blit(cs, cs.get_rect(center=cr.center))
            self.chip_rects.append((cr, lbl, payload))
            cx += cw + 8

        # Baris 2: Kotak Input + Kirim + Tutup
        btn_close_w = 72
        btn_send_w = 88
        in_w = bar_w - 24 - btn_send_w - btn_close_w - 14
        in_rect = pygame.Rect(bar.x + 12, bar.bottom - 42, in_w, 32)
        draw_card(surface, in_rect, (255, 255, 255), border_color=config.COLOR_ACCENT_BLUE, border_radius=6)

        cursor = "|" if (pygame.time.get_ticks() // 450) % 2 == 0 and not busy else ""
        shown = "Mengirim ke LLM..." if busy else (input_text or "Ketik pesan persuasi (maks 200 huruf)...")
        t_col = config.COLOR_TEXT_PRIMARY if (input_text and not busy) else config.COLOR_TEXT_MUTED
        txt_show = (input_text + cursor) if (input_text or not busy) else shown
        if not input_text and not busy:
            txt_show = "Ketik pesan persuasi..." + cursor
        t_surf = font_sm.render(fit_text_to_width(font_sm, txt_show, in_w - 16), True, t_col)
        surface.blit(t_surf, (in_rect.x + 8, in_rect.centery - t_surf.get_height() // 2))

        self.send_rect = pygame.Rect(in_rect.right + 7, in_rect.y, btn_send_w, 32)
        draw_card(surface, self.send_rect, (42, 138, 76), border_color=(30, 105, 56), border_radius=6)
        s_lbl = font_tiny.render("Kirim [Enter]", True, (255, 255, 255))
        surface.blit(s_lbl, s_lbl.get_rect(center=self.send_rect.center))

        self.close_rect = pygame.Rect(self.send_rect.right + 7, in_rect.y, btn_close_w, 32)
        draw_card(surface, self.close_rect, (242, 232, 220), border_color=config.COLOR_CARD_BORDER, border_radius=6)
        c_lbl = font_tiny.render("Tutup [Esc]", True, config.COLOR_TEXT_PRIMARY)
        surface.blit(c_lbl, c_lbl.get_rect(center=self.close_rect.center))

    def handle_click(self, pos: Tuple[int, int]) -> Optional[Tuple[str, str]]:
        for rect, _, payload in self.chip_rects:
            if rect.collidepoint(pos):
                return ("CHIP", payload)
        if self.send_rect.collidepoint(pos):
            return ("SEND", "")
        if self.close_rect.collidepoint(pos):
            return ("CLOSE", "")
        return None
