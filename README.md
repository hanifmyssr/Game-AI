# Bakekok: Game Petualangan 2D Berbasis Kecerdasan Buatan

Tugas Besar Mata Kuliah Kecerdasan Buatan  
Program Studi Ilmu Komputer, Universitas Pendidikan Indonesia  
**Kelompok 7**

---

## 1. Anggota Kelompok 7

1. Muhammad Hanif Muyassar
2. Moch Fadillah Pratama
3. Muhammad Zidan Mirza Fedrieka

---

## 2. Ringkasan Permainan

**Bakekok** adalah game petualangan 2D berbasis grid yang menggabungkan eksplorasi peta, pertarungan *turn-based*, serta pengelolaan warung untuk mendemonstrasikan penerapan algoritma kecerdasan buatan secara visual dan interaktif.

* **Peta Dunia (`data/map_tubes.json`, 44 x 48 ubin):** Pemain mengendalikan **Bolu** (spawn di `(22, 23)`) untuk mengumpulkan **3 Kunci Rune** dari peti harta karun guna membuka **Portal Menara Kuno** `(38, 5)` dan menghadapi **Boss Kage** (*Kage the Shadow Lord*), sambil menyelinap atau bertarung melawan 3 penjaga sektor:
  * **Oyen** (*Warrior*): berpatroli di sekitar Peti B `(5, 24)`.
  * **Kuro** (*Ranger*): berpatroli di sekitar Peti C `(34, 28)`.
  * **Shiro** (*Mage*): berpatroli di sekitar Peti A `(9, 3)`.
* **Warung Senjata & Artefak Bolu (`data/map_shop.json`, 17 x 15 ubin):** Terhubung melalui *Auto-Warp* pada pintu `Workshop House` selatan `(15, 43)` (keluar melalui `(8, 14)` ke `(15, 44)`). Pemain dapat merekrut pegawai melalui wawancara berbasis LLM, menyetorkan barang rampasan duel, memantau operasional Multi-Agent, membayar gaji harian, membeli ramuan, serta meningkatkan level fasilitas warung.

---

## 3. Prasyarat, Instalasi, dan Konfigurasi

### Prasyarat Sistem
* Python `3.10` atau lebih baru (teruji pada Python `3.11`, `3.12`, dan `3.14`).
* Sistem operasi Windows, macOS, atau Linux.

### Instalasi Dependensi
Jalankan perintah berikut dari dalam folder `Game-AI`:

```bash
pip install -r requirements.txt
```

Dependensi utama proyek ini adalah `pygame-ce >= 2.5.0`. Koneksi HTTP API LLM menggunakan pustaka standar Python (`urllib.request`) tanpa SDK eksternal tambahan.

### Konfigurasi API LLM (Opsional)
Secara default, game berjalan pada mode **Deterministic Offline Fallback** sehingga seluruh fitur dapat dimainkan tanpa koneksi internet maupun API key.

Untuk mengaktifkan mode `ONLINE`:
1. Salin file `.env.example` menjadi `.env` di dalam folder `Game-AI`.
2. Pilih salah satu metode koneksi di dalam `.env`:
   * **Opsi 1 (Langsung ke Google Gemini API):**
     ```env
     GEMINI_API_KEY=isi_api_key_gemini_anda
     LLM_MODEL=gemini-2.5-flash
     ```
   * **Opsi 2 (Proxy OpenAI-compatible seperti 9Router, Groq, atau OpenRouter):**
     ```env
     LLM_API_BASE=http://localhost:20128/v1
     LLM_API_KEY=isi_api_key_anda
     LLM_MODEL=gemini/gemini-3-flash-preview
     ```
3. Jalankan game, lalu aktifkan toggle mode **`ONLINE`** melalui **Tab 8 (`10: LLM AGENT & PERSONA`)** atau **Tab Settings**.

*Catatan: File `.env` sudah masuk ke `.gitignore` agar kredensial tidak pernah ikut terunggah ke repositori Git.*

### Menjalankan Permainan
```bash
python main.py
```

---

## 4. Arsitektur dan Implementasi Sistem AI

Seluruh sistem AI dapat diamati dan diaudit secara langsung selama permainan berlangsung melalui **Panel Inspektur** di sisi kiri layar (`[Tab]`).

```mermaid
flowchart TD
    A["1. Eksplorasi & Peti [E]<br/>Pathfinding UCS / A* & Stealth"] --> B["2. Knowledge Base (TELL -> ASK)<br/>CNF, Resolution Refutation & R6_PORTAL"]
    B --> C["3. Automated Planning (PDDL / STRIPS)<br/>Forward Progression A* & Backward Regression"]
    C --> D["4. Uncertainty Jembatan Pintas<br/>Bayes' Rule, Shannon Entropy & Expected Cost"]
    D --> E["5. Pre-Battle & Duel Turn-Based<br/>CSP, Local Search & Minimax Alpha-Beta"]
    E --> F["6. Rekrutmen Agen LLM [C]<br/>NPCPersona, 4 Read Tools, RAG & Harness"]
    F --> G["7. Hybrid Multi-Agent Warung<br/>Orchestrator, Kasir, Stocker A* & A2A 2 Ronde"]
    G --> H["8. Siklus Harian & Ekonomi<br/>120s/Hari, Gaji Harian, Upgrade & Kedai Ramuan"]
```

### 4.1 Informed Search (`game/ai/search.py`)
* Mendukung perbandingan **Uniform Cost Search (UCS)** dan **A\*** dengan bobot medan (*terrain cost*) berbeda pada peta grid, lengkap dengan visualisasi jalur dan area ekspansi simpul di peta (`[Ctrl]` dan Tab Search).

### 4.2 Adversarial Search (`game/ai/battle_ai.py`)
* Mengendalikan keputusan duel *turn-based* lawan menggunakan **Minimax** dengan **Alpha-Beta Pruning**, dapat diaudit melalui pohon keputusan interaktif (`[T]`).

### 4.3 CSP dan Local Search (`game/ai/npc_config_csp.py`, `game/ai/npc_config_optimizer.py`)
* Menyusun dan mengoptimasi komposisi skuad lawan pada fase *Pre-Battle* berdasarkan batasan (*constraints*) dan fungsi evaluasi lokal.

### 4.4 Propositional Logic & Knowledge Representation (`game/logic/`)
* Aturan logika disimpan secara deklaratif dalam bentuk *Conjunctive Normal Form* (CNF) pada `KnowledgeBase` (`kb_rules.py`) dan dibuktikan oleh `ResolutionRefutationEngine` (`inference_engine.py`).
* Saat Bolu membuka peti dengan `[E]`, sistem memanggil `TELL` fakta `ChestOpened_{A/B/C}`, `HasLootedItem_Player`, dan `HasKey_{A/B/C}`, lalu `ASK` menetapkan 1 NPC pengejar dan 2 penjaga peti tersisa.
* Aturan **`R6_PORTAL`** memastikan Portal Menara Kuno `(38, 5)` hanya terbuka setelah ketiga Kunci Rune terkumpul. Visualisasi pembuktian tersedia pada `[K]` dan Tab Logic.

### 4.5 Automated Classical Planning (`game/planning/`)
* Mengimplementasikan dua perencana STRIPS/PDDL (`planner_engine.py`): **Forward Progression (A\*)** dan **Backward Regression (STRIPS)**.
* Diterapkan pada dua domain: **Domain Patroli Dunia** (`domain_world_patrol.py`) dan **Domain Taktik Duel Tag-Team** (`domain_battle_tactics.py`). Rincian *Preconditions*, *Add List*, dan *Delete List* dapat dilihat melalui `[P]` dan `[T]`.

### 4.6 Decision Under Uncertainty (`game/ai/uncertainty.py`)
* Mengelola 3 jembatan pintas berisiko (**Atas**, **Kiri**, **Bawah**) yang memiliki status tersembunyi (`RAPUH` vs `KOKOH`) dibandingkan rute aman Pulau Tengah (risiko ambruk 0%).
* Mendukung pembaruan probabilitas posterior menggunakan **Bayes' Rule**, perhitungan **Shannon Entropy**, serta **Expected Cost** untuk rekomendasi rute (`Aman Dilintasi` vs `Disarankan Memutar`) melalui Tab Uncertainty.

### 4.7 LLM sebagai Agent (`game/agents/llm_client.py`, `game/agents/persona_agent.py`)
* **5 Kandidat `NPCPersona`:** *Bram* (`STOK`), *Sari* (`KASIR`), *Timo* (`STOK`), *Raka* (`KASIR`), dan *Mandor Kiki* (`ORCHESTRATOR`). Dekati warga dan tekan `[C]` untuk membuka *Bubble Chat* dan *Chat Bar*.
* **4 Read Tools:** `get_candidate_profile()`, `get_player_inventory()` (mengecualikan Kunci Rune), `get_combat_record()`, dan `get_shop_status()`.
* **RAG Katalog & Memori:** Mengambil `top_k=2` item relevan dari `data/shop_catalog.json` (`retrieve_rag_context()`), menyimpan *Sliding Window* 6 pesan terakhir, dan *Episodic Memory* 4 catatan terakhir.
* **Harness Guardrails & Write Tool (`recruit_npc()`):**
  * Menjepit `trust_delta` ke rentang `[-15, +40]`, `agreed_daily_wage` ke `[10, 120]`, `agreed_commission` ke `10% - 30%`, serta panjang balasan maksimal 28 kata.
  * Memverifikasi slot peran kosong, `trust >= 65`, syarat dunia nyata (`is_requirement_met()`), dan gaji harian minimal sebelum menyimpan kontrak ke `ShopEconomy`.
* **Koneksi Hybrid & Streaming:** Menjalankan request secara *non-blocking* di *background thread*. Jalur Direct Gemini dan OpenAI-compatible sama-sama mencoba **SSE Streaming** terlebih dahulu (untuk menampilkan preview proses berpikir di Tab 8), fallback otomatis ke **Non-Streaming**, dan fallback ke **Offline Deterministik** bila gagal/timeout.
* **Audit Transparan:** Modal **`LLMTraceModal`** menampilkan metadata model/latensi/token, *Harness clamp*, Read Tools, RAG Hits, *Reasoning/Raw JSON Output*, *System Prompt*, dan *User Prompt*.

### 4.8 Hybrid Multi-Agent Warung (`game/agents/shop_mas.py`, `game/agents/shop_economy.py`)
* **Perbandingan Operasi (`OFFLINE_MANUAL` vs `ORCHESTRATOR`):** Sebelum Mandor Kiki direkrut, pengisian rak dipicu manual (`Picu Restock A*`) dan toko berhenti saat Bolu di peta dunia. Setelah Mandor Kiki aktif di `(8, 5)`, orkestrasi memantau slot kosong, menerbitkan tugas ke `TaskLedger`, memberi *dispatch* ke Kasir, dan menjalankan `tick_background` setiap 5 detik saat Bolu berada di luar toko.
* **Koordinasi Shared State:**
  * **`TaskLedger`** (maks 20 entri): melacak tugas restock (`PENDING`, `IN_PROGRESS`, `DONE`) dan mencegah tugas ganda.
  * **`MessageBoard`** (maks 30 entri): mencatat log komunikasi antaragen (`STOCK_LOW`, `RESTOCK_REQUEST`, `RESTOCK_DONE`, `CUSTOMER_ARRIVED`, `BARGAIN_OFFER`, `BARGAIN_COUNTER`, `SALE_COMPLETED`, `WALK_AWAY`).
* **Spesialisasi Pekerja:**
  * **StockerAgent (Bram / Timo):** Navigasi **A\*** pada grid `17 x 15` dengan 5 fase FSM (`IDLE`, `PICKING`, `TO_SHELF`, `PLACING`, `TO_STORAGE`).
  * **CashierAgent (Sari / Raka):** Memilih barang sesuai `preferred_categories`, menjalankan **Negosiasi A2A 2 Ronde** (`BARGAIN_OFFER` oleh LLM Pembeli dan `BARGAIN_COUNTER` oleh LLM Kasir berbasis `lore_rag` dengan lantai harga 85%) atau **VIP RAG Pitch** (Archmage Vael dan Grom dengan batas pengali `max_price_ratio`), memotong komisi kontrak, dan mencatat **`Shop Ledger`**.
* **Dinamika Ekonomi & Siklus Harian (`game/world/day_cycle.py`):**
  * 1 hari = `120` detik (otomatis jeda saat battle atau pause) dengan pencahayaan malam dan 6 lampu jalan.
  * Setiap pergantian hari, total `daily_wage` seluruh pegawai aktif (Kasir, Tukang Stok, Orchestrator) dipotong otomatis. Jika Gold tidak cukup, sisa tercatat sebagai `TUNGGAKAN` dan *auto-restock* dijeda sampai dilunasi.
  * Modal awal `50G` plus stok awal. Keuntungan dapat dipakai untuk upgrade **Meja Etalase** (`150G` / `300G`, 3 -> 6 -> 9 slot, bonus harga hingga +12%), **Logistik Stok** (`120G` / `260G`, kapasitas angkut 1 -> 3), **Layanan Kasir** (`160G` / `320G`, bonus harga +10% / +20% dan `vip_boost`), **Peti Suplai** (`100G`), dan **Kedai Ramuan** (`40G - 80G`).

---

## 5. Kontrol dan Pintasan Keyboard

| Konteks | Tombol / Aksi | Fungsi |
| :--- | :--- | :--- |
| **Global & Panel** | `Tab` | Membuka / menutup Panel Inspektur AI |
| | `Alt + Tab` / `Ctrl + Tab` | Berpindah antar-tab inspektur (`Shift` untuk mundur) |
| | `H` atau tombol `[H] Buku Panduan` | Membuka / menutup panduan misi dan metode AI |
| | `F11` | Masuk / keluar mode layar penuh |
| | `+` / `-` | Memperbesar / memperkecil zoom kamera |
| **Eksplorasi & Warung** | `W, A, S, D` / `Panah` | Menggerakkan Bolu dan *Auto-Warp* pintu warung `(15, 43)` / `(8, 14)` |
| | `E` | Membuka peti harta, interaksi Peti Gudang, Portal Menara, atau layanan kasir manual |
| | `C` / Klik Warga | Membuka *Bubble Chat* dan wawancara rekrutmen LLM |
| | `Spasi` | Membunyikan peluit pemancing NPC patroli (peta dunia) |
| | `V` atau tombol `[V] Pause` | Menjeda gerak entitas dan siklus waktu untuk demo |
| | `K` / `P` | Membuka overlay Pembuktian Logika (`[K]`) atau Rencana PDDL (`[P]`) |
| | `Ctrl` | Menampilkan / menyembunyikan garis jalur pathfinding |
| | `B` | Pintasan langsung menuju fase *Pre-Battle* |
| **Pre-Battle & Duel** | `1 - 5` / `R` (Pre-Battle) | Memilih algoritma optimasi skuad / mengacak ulang skuad |
| | `T` | Membuka visualizer CSP/Local Search (Pre-Battle) atau Pohon Minimax (Battle) |
| | `Spasi` / `Enter` (Pre-Battle) | Memulai pertarungan |
| | `1`/`W`, `2`/`A`, `3`/`D`, `4`/`S` (Battle) | Memilih aksi *Attack*, *Heavy*, *Defend*, atau *Potion* |
| | `Esc` | Menutup modal/overlay atau keluar dari pertarungan |

---

## 6. Struktur Direktori Proyek

```text
Game-AI/
├── main.py                                 # Entry point utama aplikasi Bakekok
├── requirements.txt                        # Dependensi Python (pygame-ce >= 2.5.0)
├── .env.example                            # Template konfigurasi API LLM (salin ke .env)
├── .gitignore                              # Aturan filter file sementara, cache, dan rahasia
├── README.md                               # Dokumentasi proyek
│
├── data/
│   ├── map_tubes.json                      # Data peta dunia (44 x 48)
│   ├── map_shop.json                       # Data interior Warung Bolu (17 x 15)
│   ├── npc_profiles.json                   # Profil 5 kandidat pegawai & 6 profil pembeli
│   └── shop_catalog.json                   # Katalog 24 item dagangan, harga, dan lore_rag
│
├── assets/                                 # Sprite karakter, tileset peta, ikon item, & audio
│
├── game/
│   ├── app.py                              # Orkestrator utama (loop, event, resize, transisi mode)
│   ├── core/                               # Konfigurasi, animasi, audio, event bus, katalog item
│   ├── agents/
│   │   ├── llm_client.py                   # Client API LLM (Gemini & OpenAI-compatible SSE) + fallback
│   │   ├── persona_agent.py                # NPCPersona, 4 Read Tools, Write Tool, RAG & Harness
│   │   ├── shop_economy.py                 # Ekonomi warung, RAG, komisi, gaji harian, upgrade
│   │   └── shop_mas.py                     # Orchestrator, Kasir, Stocker A*, A2A, Ledger & Board
│   ├── ai/
│   │   ├── search.py                       # Pathfinding UCS & A*
│   │   ├── battle_ai.py                    # Minimax & Alpha-Beta Pruning
│   │   ├── npc_config_csp.py               # Constraint Satisfaction Problem skuad
│   │   ├── npc_config_optimizer.py         # Local Search optimasi skuad
│   │   ├── difficulty.py                   # Skala tingkat kesulitan
│   │   └── uncertainty.py                  # Bayes' Rule, Entropi & Expected Cost jembatan
│   ├── battle/                             # Sistem duel turn-based, VFX, latar arena, skuad NPC
│   ├── logic/                              # KB CNF, Resolution Refutation & koordinasi penjaga
│   ├── planning/                           # Tipe PDDL, domain patroli/taktik, planner & executor
│   ├── modes/                              # Mode Exploration, Pre-Battle, dan Battle
│   ├── world/                              # Data peta, siklus siang-malam, Player, NPC & ShopNPC
│   └── ui/
│       ├── inspector_dock.py               # Panel inspektur dengan resize & scroll
│       ├── nav_rail.py                     # Navigasi ikon tab sisi kiri
│       ├── llm_trace_modal.py              # Modal inspeksi Prompt, Tools, RAG, Reasoning & Harness
│       ├── shop_upgrade_modal.py           # Modal Upgrade Warung, Peti Suplai & Kedai Ramuan
│       ├── display_table_modal.py          # Modal pengaturan meja etalase
│       ├── warehouse_chest_modal.py        # Modal Peti Gudang
│       ├── shop_chat_ui.py                 # Bubble Chat & Chat Bar wawancara LLM
│       ├── graph_modal.py                  # Graf pohon Resolusi, PDDL & Minimax
│       ├── logic_overlay.py                # Overlay Logika Proposisional [K]
│       ├── planning_overlay.py             # Overlay Automated Planning [P]
│       ├── guide_modal.py                  # Modal Buku Panduan [H]
│       └── tabs/                           # Implementasi Tab 0..9 (Companion, M01-M11, Settings)
│
└── scratch/                                # Skrip verifikasi otomatis & utilitas kompilasi peta
    ├── compile_new_map.py                  # Kompilator peta dunia Tiled (.tmj -> data/map_tubes.json)
    ├── convert_shop_map.py                 # Kompilator peta warung Tiled (.tmj -> data/map_shop.json)
    ├── verify_shop_m10_m11.py              # Uji end-to-end Materi 10 & 11 (LLM, Harness, MAS)
    ├── verify_bridge_and_patrols.py        # Uji konektivitas jembatan & patroli NPC
    ├── test_tahap4_integration.py          # Uji integrasi Logika Proposisional & PDDL
    ├── test_plan_dev_boss_integration.py   # Uji stealth, peluit, Kunci Rune & Boss Kage
    ├── test_fullscreen_tab_fix.py          # Uji tata letak responsif & fullscreen (4 resolusi)
    ├── test_logic_resolution.py            # Uji unit Knowledge Base & Resolution Refutation
    └── test_automated_planning.py          # Uji unit Forward Progression A* & Backward Regression
```

---

## 7. Pengujian Otomatis dan Utilitas Peta

Seluruh pengujian otomatis dapat dijalankan langsung dari folder `Game-AI`:

```bash
python scratch/verify_shop_m10_m11.py
python scratch/verify_bridge_and_patrols.py
python scratch/test_tahap4_integration.py
python scratch/test_plan_dev_boss_integration.py
python scratch/test_fullscreen_tab_fix.py
python scratch/test_logic_resolution.py
python scratch/test_automated_planning.py
```

Jika peta Tiled (`.tmj`) diperbarui di `assets/maps/`, jalankan kompilator berikut untuk memperbarui data JSON peta game:

```bash
python scratch/compile_new_map.py
python scratch/convert_shop_map.py
```
