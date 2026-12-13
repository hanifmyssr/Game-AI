"""Entry point port Python game Bakekok (Godot -> Python).

Jalankan:  python main.py
"""

from game.app import App


# entry point, jalankan game, start, main
# Memulai aplikasi utama game Bakekok dengan menjalankan objek App.
# Dipanggil saat pengguna menjalankan `python main.py`; memanggil `App().run()` di `game/app.py`.
# Membuka jendela game, memuat peta serta seluruh sistem AI, lalu memulai loop permainan 60 FPS.
def main():
    App().run()


# entry point, if __name__, eksekusi utama
# Memastikan fungsi main() hanya dijalankan ketika file ini dieksekusi langsung.
# Aktif saat file `main.py` dijalankan langsung sebagai skrip utama (bukan di-import oleh file lain).
# Menjadi titik awal berjalannya seluruh permainan Bakekok.
if __name__ == "__main__":
    main()