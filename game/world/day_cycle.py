"""DayNightCycle: Siklus waktu Siang-Malam (90 detik/hari) dan efek pencahayaan ambient."""

from typing import Tuple


class DayNightCycle:
    """Mengelola progresi hari, fase waktu (Pagi/Siang/Senja/Malam), dan warna tint layar."""

    def __init__(self, day_duration_sec: float = 90.0) -> None:
        self.day_duration_sec: float = max(10.0, float(day_duration_sec))
        self.day_number: int = 1
        self.day_progress: float = 0.0  # 0.0 = 06:00 Pagi, 1.0 = ganti ke hari berikutnya

    def reset(self) -> None:
        self.day_number = 1
        self.day_progress = 0.0

    def update(self, dt: float) -> bool:
        """Memajukan waktu saat eksplorasi. Mengembalikan True tepat saat berganti hari baru."""
        if dt <= 0:
            return False
        self.day_progress += dt / self.day_duration_sec
        if self.day_progress >= 1.0:
            self.day_progress -= 1.0
            if self.day_progress >= 1.0:
                self.day_progress %= 1.0
            self.day_number += 1
            return True
        return False

    def skip_to_next_day(self) -> bool:
        """Memajukan waktu langsung ke pagi hari berikutnya (untuk pengujian/demo cepat)."""
        self.day_number += 1
        self.day_progress = 0.0
        return True

    def get_phase(self) -> str:
        p = self.day_progress
        if p < 0.22:
            return "PAGI"
        if p < 0.56:
            return "SIANG"
        if p < 0.72:
            return "SENJA"
        return "MALAM"

    def get_clock_str(self) -> str:
        # Konversi day_progress [0..1) ke 06:00 .. 05:59 keesokan harinya
        total_minutes = int(self.day_progress * 24 * 60)
        hh = (6 + total_minutes // 60) % 24
        mm = (total_minutes % 60 // 10) * 10
        return f"{hh:02d}:{mm:02d}"

    def get_clock_label(self) -> str:
        phase_map = {"PAGI": "Pagi", "SIANG": "Siang", "SENJA": "Senja", "MALAM": "Malam"}
        return f"Hari {self.day_number} • {phase_map.get(self.get_phase(), 'Siang')} {self.get_clock_str()}"

    def is_night(self) -> bool:
        return self.day_progress >= 0.72

    def get_night_intensity(self) -> float:
        """Mengembalikan intensitas cahaya malam 0.0..1.0 untuk efek lentera hangat."""
        p = self.day_progress
        if p < 0.64:
            return 0.0
        if p < 0.78:
            return (p - 0.64) / 0.14
        if p < 0.94:
            return 1.0
        return max(0.0, 1.0 - (p - 0.94) / 0.06 * 0.45)

    def get_ambient_tint(self, in_shop: bool = False) -> Tuple[int, int, int, int]:
        """Menghitung warna tint RGBA halus tanpa mengganggu keterbacaan UI."""
        p = self.day_progress
        r, g, b, a = 0, 0, 0, 0
        if p < 0.08:
            # Fajar sejuk tipis memudar ke pagi cerah
            t = 1.0 - p / 0.08
            r, g, b, a = 32, 42, 82, int(round(36 * t))
        elif p < 0.55:
            return (0, 0, 0, 0)
        elif p < 0.68:
            # Senja jingga hangat
            t = (p - 0.55) / 0.13
            r, g, b, a = 240, 128, 52, int(round(42 * t))
        elif p < 0.78:
            # Transisi Senja -> Malam biru tua
            t = (p - 0.68) / 0.10
            r = int(round(240 + (16 - 240) * t))
            g = int(round(128 + (24 - 128) * t))
            b = int(round(52 + (64 - 52) * t))
            a = int(round(42 + (112 - 42) * t))
        elif p < 0.95:
            r, g, b, a = 16, 24, 64, 112
        else:
            # Jelang subuh mulai sedikit menerang
            t = (p - 0.95) / 0.05
            r, g, b, a = 16, 24, 64, int(round(112 - 44 * t))

        if in_shop:
            # Di dalam toko jauh lebih lembut supaya warna barang etalase tetap jelas
            a = min(a, 42)
        return (r, g, b, max(0, min(255, a)))
