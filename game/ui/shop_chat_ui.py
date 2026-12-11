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
    return lines[:6]


def _tail_fit_text(font: pygame.font.Font, text: str, max_w: int) -> str:
    """Menjaga bagian akhir teks (dekat kursor) tetap terlihat saat input panjang."""
    s = str(text or "")
    if font.size(s)[0] <= max_w:
        return s
    prefix = "..."
    lo, hi = 0, len(s)
    best = prefix
    while lo <= hi:
        mid = (lo + hi) // 2
        cand = prefix + s[mid:]
        if font.size(cand)[0] <= max_w:
            best = cand
            hi = mid - 1
        else:
            lo = mid + 1
    return best


def _wrap_dialogue_lines(font: pygame.font.Font, text: str, max_w: int, max_lines: int = 3) -> List[str]:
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
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = fit_text_to_width(font, lines[-1] + "...", max_w)
    return lines


def _extract_portrait_bust(portrait_surf: pygame.Surface, target_h: int) -> pygame.Surface:
    """Memotong area transparan sprite sheet & menskalakan bust HD tanpa blur."""
    try:
        bbox = portrait_surf.get_bounding_rect(min_alpha=12)
        if bbox.width > 4 and bbox.height > 4:
            cropped = portrait_surf.subsurface(bbox).copy()
        else:
            cropped = portrait_surf.copy()
        # Ambil ~78% bagian atas (kepala sampai pinggang/lutut) ala potret RPG
        bust_h = max(8, int(round(cropped.get_height() * 0.78)))
        bust = cropped.subsurface(pygame.Rect(0, 0, cropped.get_width(), bust_h)).copy()
        scale = target_h / max(1, bust.get_height())
        new_w = max(16, int(round(bust.get_width() * scale)))
        return pygame.transform.scale(bust, (new_w, target_h))
    except Exception:
        return portrait_surf


class ShopChatBarUI:
    """Kotak dialog RPG bawah viewport (ala Visual Novel) + 3 quick chips & input persuasi."""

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

        max_w = 268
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

    def draw_interact_hint_pill(
        self,
        surface: pygame.Surface,
        screen_x: float,
        head_top_y: float,
        npc_name: str,
        fonts: Dict[str, pygame.font.Font],
        viewport_rect: pygame.Rect,
    ) -> None:
        """Pill ringkas [C] Bicara tanpa kotak pesan besar sebelum interaksi dimulai."""
        font_tiny = fonts.get("tiny") or pygame.font.Font(None, 12)
        label = f"[C] {npc_name}"
        pw = font_tiny.size(label)[0] + 16
        ph = font_tiny.get_height() + 8
        pill = pygame.Rect(int(screen_x - pw // 2), int(head_top_y - ph - 6), pw, ph)
        pill.clamp_ip(viewport_rect)
        draw_badge_pill(surface, pill, label, (255, 248, 224), config.COLOR_ACCENT_GOLD, font_tiny, border_color=config.COLOR_ACCENT_GOLD)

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
        reply_text: str = "",
        portrait_surf: Optional[pygame.Surface] = None,
    ) -> None:
        font_tiny = fonts.get("tiny") or pygame.font.Font(None, 12)
        font_sm = fonts.get("sm") or pygame.font.Font(None, 15)

        bar_w = min(820, max(360, viewport_rect.width - 28))
        bar_h = 166
        bx = viewport_rect.centerx - bar_w // 2
        by = viewport_rect.bottom - bar_h - 12
        bar = pygame.Rect(bx, by, bar_w, bar_h)

        # 1. Portrait NPC berdiri di kiri atas kotak dialog (behind box border)
        port_space = 0
        if portrait_surf is not None:
            port_h = 112 if bar_w >= 500 else 88
            bust = _extract_portrait_bust(portrait_surf, port_h)
            px = bar.x + 14
            py = bar.y - port_h + 10
            if py < viewport_rect.top + 8:
                py = viewport_rect.top + 8
            # Latar bingkai halus di belakang potret agar kontras dari peta
            frame_w = max(bust.get_width() + 14, 78)
            frame_r = pygame.Rect(px - 6, bar.y - port_h + 4, frame_w, port_h + 6)
            if frame_r.top >= viewport_rect.top + 4:
                draw_card(surface, frame_r, (245, 236, 220), border_color=(65, 48, 36), border_radius=10)
                surface.blit(bust, (frame_r.centerx - bust.get_width() // 2, bar.y - bust.get_height() + 4))
                port_space = frame_w + 14

        # 2. Bayangan & Kotak Dialog Utama
        shadow = pygame.Surface((bar_w, bar_h), SRCALPHA)
        pygame.draw.rect(shadow, (20, 14, 8, 70), shadow.get_rect(), border_radius=12)
        surface.blit(shadow, (bx + 3, by + 5))

        draw_card(surface, bar, config.COLOR_CARD_BG, border_color=(45, 34, 26), border_radius=12)
        pygame.draw.rect(surface, config.COLOR_ACCENT_GOLD, bar.inflate(-4, -4), width=2, border_radius=10)

        # 3. Nameplate Tab gelap + Trust Pill menempel di tepi atas kotak dialog
        plate_x = bar.x + (port_space if port_space > 0 else 16)
        plate_title = f"{npc_name} • {npc_title}"
        trust_str = f"Trust {trust}/{threshold}%"
        t_col = (120, 235, 145) if trust >= threshold else ((255, 215, 110) if trust >= 50 else (255, 145, 145))

        max_plate_w = max(180, bar.right - plate_x - 16)
        plate_title_fit = fit_text_to_width(font_sm, plate_title, max_plate_w - font_tiny.size(trust_str)[0] - 32)
        plate_w = min(max_plate_w, font_sm.size(plate_title_fit)[0] + font_tiny.size(trust_str)[0] + 34)
        plate_r = pygame.Rect(plate_x, bar.y - 24, plate_w, 28)
        pygame.draw.rect(surface, (38, 30, 24), plate_r, border_radius=8)
        pygame.draw.rect(surface, config.COLOR_ACCENT_GOLD, plate_r, width=2, border_radius=8)

        n_s = font_sm.render(plate_title_fit, True, (255, 248, 235))
        surface.blit(n_s, (plate_r.x + 12, plate_r.centery - n_s.get_height() // 2))
        tr_s = font_tiny.render(trust_str, True, t_col)
        surface.blit(tr_s, (plate_r.right - tr_s.get_width() - 10, plate_r.centery - tr_s.get_height() // 2))

        # 4. Area Teks Balasan NPC (3 baris lega ala RPG) + Indikator Ikon Kanan
        ind_r = pygame.Rect(bar.right - 48, bar.y + 24, 32, 32)
        pygame.draw.circle(surface, (236, 224, 202), ind_r.center, 15)
        pygame.draw.circle(surface, (65, 48, 36), ind_r.center, 15, width=2)
        bob = 2 if (pygame.time.get_ticks() // 380) % 2 == 0 else 0
        tri_pts = [
            (ind_r.centerx - 6, ind_r.centery - 3 + bob),
            (ind_r.centerx + 6, ind_r.centery - 3 + bob),
            (ind_r.centerx, ind_r.centery + 5 + bob),
        ]
        pygame.draw.polygon(surface, config.COLOR_ACCENT_BLUE if busy else (45, 34, 26), tri_pts)

        speech_w = bar_w - 76
        if busy:
            dots = "." * (((pygame.time.get_ticks() // 320) % 3) + 1)
            speech_lines = [f"{npc_name} sedang memikirkan jawaban{dots}"]
            speech_col = config.COLOR_ACCENT_BLUE
        else:
            speech_lines = _wrap_dialogue_lines(font_sm, reply_text or "Halo! Ada yang bisa kubantu?", speech_w, max_lines=3)
            speech_col = config.COLOR_TEXT_PRIMARY

        sy = bar.y + 14
        line_h = font_sm.get_height() + 4
        for ln in speech_lines:
            ls = font_sm.render(ln, True, speech_col)
            surface.blit(ls, (bar.x + 16, sy))
            sy += line_h

        pygame.draw.line(surface, (218, 204, 182), (bar.x + 14, bar.y + 84), (bar.right - 14, bar.y + 84), width=1)

        # 5. Baris Quick Chips Persuasi
        chips_def = [
            ("Tunjukkan Item", "Saya bawa senjata dan artefak asli di tas, silakan lihat kualitasnya!"),
            ("Tawar Komisi 20%", "Saya tawarkan kontrak komisi 20% dari hasil penjualan kasir."),
            ("Ajukan Rekrut", "Ayo bergabung bekerja di Warung Senjata & Artefak Bolu sekarang!"),
        ]
        self.chip_rects = []
        cx = bar.x + 14
        cy = bar.y + 92
        for lbl, payload in chips_def:
            cw = font_tiny.size(lbl)[0] + 16
            if cx + cw > bar.right - 14:
                break
            cr = pygame.Rect(cx, cy, cw, 22)
            draw_card(surface, cr, (248, 240, 224), border_color=(205, 165, 95), border_radius=6)
            cs = font_tiny.render(lbl, True, (115, 65, 18))
            surface.blit(cs, cs.get_rect(center=cr.center))
            self.chip_rects.append((cr, lbl, payload))
            cx += cw + 8

        # 6. Baris Input Ketikan + Kirim + Tutup
        btn_close_w = 72
        btn_send_w = 88
        in_w = bar_w - 28 - btn_send_w - btn_close_w - 14
        in_rect = pygame.Rect(bar.x + 14, bar.bottom - 42, in_w, 32)
        draw_card(surface, in_rect, (255, 255, 255), border_color=config.COLOR_ACCENT_BLUE, border_radius=6)

        cursor = "|" if (pygame.time.get_ticks() // 450) % 2 == 0 and not busy else ""
        shown = "Mengirim ke LLM..." if busy else (input_text or "Ketik pesan persuasi (maks 200 huruf)...")
        t_col = config.COLOR_TEXT_PRIMARY if (input_text and not busy) else config.COLOR_TEXT_MUTED
        txt_show = (input_text + cursor) if (input_text or not busy) else shown
        if not input_text and not busy:
            txt_show = "Ketik pesan persuasi..." + cursor
        t_surf = font_sm.render(_tail_fit_text(font_sm, txt_show, in_w - 16), True, t_col)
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
