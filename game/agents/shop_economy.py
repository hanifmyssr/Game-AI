"""ShopEconomy: Mengelola Gudang, Etalase, Gold, Kontrak Pegawai, dan Laporan Penjualan."""

import json
import os
import random
import time
from typing import Any, Dict, List, Optional, Tuple

from ..core import config
from ..core.item_catalog import get_full_item_catalog, get_item_meta


class ShopEconomy:
    """Mesin ekonomi mikro Warung Senjata & Artefak Bolu."""

    MAX_ITEMS_PER_TABLE = 3
    MAX_DISPLAY_SLOTS = 9
    POTION_COST_GOLD = 40
    SUPPLY_CRATE_COST_GOLD = 100
    WAREHOUSE_CHEST_ORDER = ("storage_vault", "storage_vault_2", "storage_vault_3")
    WAREHOUSE_CHEST_BASE_CAP = 10
    WAREHOUSE_CHEST_MAX_CAP = 20
    WAREHOUSE_CHEST_CAP_STEP = 2
    WAREHOUSE_CHEST_UNLOCK_COSTS: Dict[str, int] = {
        "storage_vault": 0,
        "storage_vault_2": 120,
        "storage_vault_3": 220,
    }
    COIN_ICON_PATH = "ui/shop_icons/coin/a_shining_gold_coin_with_a_cat/rotations/south.png"
    UPGRADE_DEFS: Dict[str, Dict[str, Any]] = {
        "table_tier": {
            "name": "Meja & Etalase",
            "max_level": 3,
            "costs": {1: 150, 2: 300},
            "levels": {
                1: {"slots": 3, "tables": 1, "price_bonus": 0.0, "desc": "1 meja aktif (3 slot)."},
                2: {"slots": 6, "tables": 2, "price_bonus": 0.05, "desc": "Buka Meja 2 (6 slot) +5% harga jual."},
                3: {"slots": 9, "tables": 3, "price_bonus": 0.12, "desc": "Buka Meja 3 (9 slot) + bingkai emas +12% harga."},
            },
        },
        "stocker_tier": {
            "name": "Logistik Tukang Stok A*",
            "max_level": 3,
            "costs": {1: 120, 2: 260},
            "levels": {
                1: {"carry": 1, "step_duration": 0.24, "wait_sec": 0.9, "desc": "Angkut 1 item/trip, kecepatan normal."},
                2: {"carry": 2, "step_duration": 0.18, "wait_sec": 0.6, "desc": "Angkut 2 item/trip, jalan A* +25% lebih cepat."},
                3: {"carry": 3, "step_duration": 0.14, "wait_sec": 0.4, "desc": "Angkut 3 item/trip (1 meja penuh), jalan +40% cepat."},
            },
        },
        "cashier_tier": {
            "name": "Layanan Kasir & Reputasi",
            "max_level": 3,
            "costs": {1: 160, 2: 320},
            "levels": {
                1: {"max_customers": 1, "serve_sec": 2.4, "price_bonus": 0.0, "vip_boost": False, "desc": "1 pembeli bergantian, layanan normal (2.4s)."},
                2: {"max_customers": 1, "serve_sec": 1.7, "price_bonus": 0.10, "vip_boost": False, "desc": "Layanan lebih sigap (1.7s) +10% harga jual."},
                3: {"max_customers": 1, "serve_sec": 1.2, "price_bonus": 0.20, "vip_boost": True, "desc": "Layanan kilat (1.2s), VIP LLM lebih sering +20% harga."},
            },
        },
    }
    SUPPLY_CRATE_POOL: List[str] = [
        "iron_battle_axe",
        "steel_kite_shield",
        "horned_knight_helm",
        "amber_gemstone",
        "crimson_orb",
        "sapphire_pendant",
        "ancient_spell_scroll",
        "pure_blue_elixir",
        "ancient_bronze_sword",
        "golden_amulet",
        "obsidian_dagger",
        "ancient_war_hammer",
    ]
    BATTLE_NAME_TO_IMAGE_KEY = {
        "Pedang Ksatria Oyen": "item_sword",
        "Busur Presisi Kuro": "item_bow",
        "Belati Bayangan Kage": "item_dagger",
        "Tongkat Sihir Shiro": "mega_potion",
        "Perisai Tempur Kucing": "item_shield",
    }
    ITEM_STAT_BUFFS: Dict[str, Tuple[int, int]] = {
        "Pedang Ksatria Oyen": (4, 1),
        "Busur Presisi Kuro": (3, 0),
        "Belati Bayangan Kage": (5, 0),
        "Tongkat Sihir Shiro": (3, 2),
        "Perisai Tempur Kucing": (3, 2),
        "item_sword": (5, 0),
        "item_shield": (0, 4),
        "item_boots": (0, 0),
    }
    POTION_SHOP_DEFS: Dict[str, Dict[str, Any]] = {
        "hp_potion": {
            "name": "Ramuan Darah",
            "cost": 40,
            "icon_path": "ui/items/health_potion.png",
            "desc": "+1 Ramuan tempur (+25 HP saat duel).",
            "max_qty": 0,
        },
        "full_heal": {
            "name": "Sari Pemulih Penuh",
            "cost": 55,
            "icon_path": "ui/items/mega_potion.png",
            "desc": "Pulihkan HP Bolu saat ini ke 100/100 penuh.",
            "max_qty": 0,
        },
        "atk_elixir": {
            "name": "Eliksir Kekuatan (+3 ATK)",
            "cost": 80,
            "icon_path": "Icons/Icons_16.png",
            "desc": "Permanen +3 ATK serangan Bolu (maks 5x/sesi).",
            "max_qty": 5,
        },
        "def_elixir": {
            "name": "Eliksir Perisai (+2 DEF)",
            "cost": 75,
            "icon_path": "Icons/Icons_18.png",
            "desc": "Permanen +2 DEF pertahanan Bolu (maks 5x/sesi).",
            "max_qty": 5,
        },
    }

    # init ekonomi, modal awal, upgrade, peti gudang
    # Menyiapkan katalog barang dagangan, batas upgrade, serta mereset seluruh status ekonomi warung.
    # Dipanggil di `game/app.py` saat game mulai untuk membuat `app.shop_economy`.
    # Menginisialisasi modal awal 50G, stok gudang/etalase, peti gudang, dan slot pegawai.
    def __init__(self, catalog_path: Optional[str] = None):
        self.catalog_path = catalog_path or getattr(
            config, "SHOP_CATALOG_FILE", os.path.join(config.DATA_DIR, "shop_catalog.json")
        )
        self.catalog: Dict[str, Dict[str, Any]] = {}
        self.alias_to_id: Dict[str, str] = {}
        self.coin_icon_path: str = ""
        self.forbidden_prefixes: List[str] = ["kunci", "rune"]
        self._load_catalog()

        self.gold: int = 50
        self.warehouse_stock: Dict[str, int] = {}
        self.display_stock: Dict[str, int] = {}

        # Kontrak Pegawai (diisi lewat Materi 10 recruit_npc)
        self.hired_cashier: Optional[Dict[str, Any]] = None
        self.hired_stocker: Optional[Dict[str, Any]] = None
        self.hired_orchestrator: Optional[Dict[str, Any]] = None

        # Laporan Keuangan (Shop Ledger & Gaji Harian)
        self.total_gross_revenue: int = 0
        self.total_commission_paid: int = 0
        self.total_wages_paid: int = 0
        self.unpaid_wages: int = 0
        self.total_items_sold: int = 0
        self.sales_ledger: List[Dict[str, Any]] = []
        self.payroll_history: List[Dict[str, Any]] = []

        # Starter stock awal agar warung siap didemokan begitu pegawai direkrut
        self.reset()

    # load katalog, shop_catalog, lore_rag
    # Memuat data item dagangan dari `data/shop_catalog.json` beserta nama aliasnya.
    # Dipanggil dari `ShopEconomy.__init__()` di `game/agents/shop_economy.py`.
    # Menjadi sumber harga dasar, statistik item, ikon, dan teks `lore_rag` untuk seluruh sistem RAG toko.
    def _load_catalog(self) -> None:
        if not os.path.exists(self.catalog_path):
            return
        with open(self.catalog_path, "r", encoding="utf-8") as f:
            doc = json.load(f)
        self.coin_icon_path = doc.get("coin_icon", "")
        self.forbidden_prefixes = [str(x).lower() for x in doc.get("forbidden_prefixes", ["kunci", "rune"])]
        for item in doc.get("items", []):
            iid = item["id"]
            self.catalog[iid] = item
            self.alias_to_id[iid.lower()] = iid
            self.alias_to_id[item["name"].lower()] = iid
            for al in item.get("aliases", []):
                self.alias_to_id[str(al).lower()] = iid

        # Daftarkan juga seluruh item dari item_catalog (ui/items + Icons) agar bisa dijual di toko
        for cid, cmeta in get_full_item_catalog().items():
            if cid not in self.catalog:
                self.catalog[cid] = {
                    "id": cid,
                    "name": cmeta["name"],
                    "category": cmeta.get("category", "Artefak"),
                    "rarity": "Langka",
                    "base_price": int(cmeta.get("base_price", 75)),
                    "atk_stat": cmeta.get("stat_text", ""),
                    "icon_path": cmeta.get("icon_path", ""),
                    "lore_rag": cmeta.get("desc", ""),
                    "aliases": [cid.lower(), cmeta["name"].lower()],
                    "sellable": True,
                }
            self.alias_to_id.setdefault(cid.lower(), cid)
            self.alias_to_id.setdefault(cmeta["name"].lower(), cid)

    # reset ekonomi, reset gold, reset stok
    # Mengembalikan Gold, gudang, etalase, peti gudang, kontrak pegawai, dan laporan penjualan ke kondisi awal.
    # Dipanggil saat inisialisasi dan saat game diulang lewat `App.reset_game_state()` di `game/app.py`.
    # Seluruh progres ekonomi warung dimulai ulang secara bersih saat sesi baru dijalankan.
    def reset(self) -> None:
        self.gold = 50
        self.warehouse_chests_state: Dict[str, Dict[str, Any]] = {
            "storage_vault": {
                "id": "storage_vault",
                "name": "Peti Gudang 1",
                "unlocked": True,
                "capacity": self.WAREHOUSE_CHEST_BASE_CAP,
                "upgrade_level": 0,
                "items": [],
            },
            "storage_vault_2": {
                "id": "storage_vault_2",
                "name": "Peti Gudang 2",
                "unlocked": False,
                "capacity": self.WAREHOUSE_CHEST_BASE_CAP,
                "upgrade_level": 0,
                "items": [],
            },
            "storage_vault_3": {
                "id": "storage_vault_3",
                "name": "Peti Gudang 3",
                "unlocked": False,
                "capacity": self.WAREHOUSE_CHEST_BASE_CAP,
                "upgrade_level": 0,
                "items": [],
            },
        }
        self._rebuild_warehouse_stock_from_chests()
        self.display_slots: List[Optional[Dict[str, Any]]] = [None] * self.MAX_DISPLAY_SLOTS
        self.display_stock: Dict[str, int] = {}
        self.shop_is_open: bool = False
        self.shop_opened_today: bool = False
        self.demo_mode_active: bool = False
        self._demo_snapshot: Optional[Dict[str, Any]] = None
        self.hired_cashier = None
        self.hired_stocker = None
        self.hired_orchestrator = None
        self.total_gross_revenue = 0
        self.total_commission_paid = 0
        self.total_wages_paid = 0
        self.unpaid_wages = 0
        self.total_items_sold = 0
        self.sales_ledger = []
        self.payroll_history = []
        self.upgrades: Dict[str, int] = {
            "table_tier": 1,
            "stocker_tier": 1,
            "cashier_tier": 1,
        }
        self.elixir_purchases = {"atk_elixir": 0, "def_elixir": 0}
        self.elixir_purchases: Dict[str, int] = {"atk_elixir": 0, "def_elixir": 0}

    # harness kunci rune, forbidden item, guardrail item misi
    # Memeriksa apakah suatu item adalah item misi terlarang (Kunci Rune) yang tidak boleh dijual.
    # Dipanggil sebagai guardrail di `deposit_spoils()`, `sync_from_player_inventory()`, `transfer_player_item_to_chest()`, dan `persona_agent.py`.
    # Melindungi Kunci Rune agar pemain tidak bisa kehilangan progres menuju Boss Menara.
    def is_forbidden_item(self, raw_name: str) -> bool:
        low = str(raw_name).lower()
        return any(pref in low for pref in self.forbidden_prefixes)

    # alias item, resolve id, rampasan duel
    # Mengubah nama item bebas (ID katalog, nama Indonesia, atau alias rampasan duel) menjadi ID katalog resmi.
    # Dipanggil di `deposit_spoils()`, `sync_from_player_inventory()`, dan `PersonaAgentManager.get_player_inventory()`.
    # Barang hasil duel maupun peti suplai tetap cocok dengan katalog warung tanpa salah nama atau ikon.
    def resolve_item_id(self, raw_name: str) -> Optional[str]:
        if not raw_name or self.is_forbidden_item(raw_name):
            return None
        low = str(raw_name).strip().lower()
        if low in self.alias_to_id:
            return self.alias_to_id[low]
        for alias, iid in self.alias_to_id.items():
            if alias in low or low in alias:
                return iid
        return None

    # info item, harga dasar, metadata katalog
    # Mengambil dictionary metadata lengkap sebuah item berdasarkan ID katalognya.
    # Dipanggil oleh `shop_mas.py`, `persona_agent.py`, `display_table_modal.py`, dan tab UI untuk membaca nama/harga/lore.
    # Memastikan informasi barang yang ditampilkan di UI, bubble chat, dan RAG selalu konsisten.
    def get_item_info(self, item_id: str) -> Optional[Dict[str, Any]]:
        return self.catalog.get(item_id)

    def get_upgrade_level(self, key: str) -> int:
        return int(self.upgrades.get(key, 1))

    # level warung, overall level, badge lv
    # Menghitung level keseluruhan warung dari rata-rata level upgrade meja, tukang stok, dan kasir.
    # Dipanggil dari tampilan UI Tab 9 (`tab_multi_agent.py`) dan header `shop_upgrade_modal.py`.
    # Menampilkan badge tingkat perkembangan warung (`Lv.1`, `Lv.2`, `Lv.3`).
    def get_shop_overall_level(self) -> int:
        vals = [self.get_upgrade_level(k) for k in ("table_tier", "stocker_tier", "cashier_tier")]
        return max(1, sum(vals) // 3)

    def get_next_upgrade_cost(self, key: str) -> Optional[int]:
        u = self.UPGRADE_DEFS.get(key)
        if not u:
            return None
        lv = self.get_upgrade_level(key)
        return u["costs"].get(lv)

    def get_unlocked_table_count(self) -> int:
        lv = self.get_upgrade_level("table_tier")
        return int(self.UPGRADE_DEFS["table_tier"]["levels"][lv]["tables"])

    def get_max_display_slots(self) -> int:
        lv = self.get_upgrade_level("table_tier")
        return int(self.UPGRADE_DEFS["table_tier"]["levels"][lv]["slots"])

    def get_next_empty_table_index(self) -> Optional[int]:
        """Mengembalikan indeks meja terbuka pertama (0, 1, 2) yang memiliki slot kosong."""
        max_slots = self.get_max_display_slots()
        for s_idx in range(max_slots):
            if self.display_slots[s_idx] is None:
                return s_idx // self.MAX_ITEMS_PER_TABLE
        return None

    def get_stocker_stats(self) -> Dict[str, Any]:
        lv = self.get_upgrade_level("stocker_tier")
        return dict(self.UPGRADE_DEFS["stocker_tier"]["levels"][lv])

    def get_cashier_stats(self) -> Dict[str, Any]:
        lv = self.get_upgrade_level("cashier_tier")
        return dict(self.UPGRADE_DEFS["cashier_tier"]["levels"][lv])

    # sinkron etalase, display_stock, slot meja
    # Memperbarui kamus `display_stock` agar selalu sinkron dengan isi 9 slot meja etalase.
    # Dipanggil internal setelah barang ditaruh/diambil/terjual dari meja etalase di `shop_economy.py`.
    # Mencegah perbedaan jumlah stok antara tampilan fisik di meja dan data di laporan UI.
    def _rebuild_display_stock_from_slots(self) -> None:
        """Sinkronkan kamus agregat display_stock dari 9 slot meja etalase."""
        agg: Dict[str, int] = {}
        max_slots = self.get_max_display_slots()
        for idx, slot in enumerate(self.display_slots):
            if idx >= max_slots or not slot:
                continue
            iid = slot.get("item_id")
            if iid:
                agg[iid] = agg.get(iid, 0) + 1
        self.display_stock = agg

    def place_item_on_display_slot(
        self,
        player: Any,
        source: str,
        source_ref: Any,
        slot_idx: int,
    ) -> Tuple[bool, str]:
        """Memajang 1 item ke slot meja etalase tertentu dengan harga jual katalog."""
        max_slots = self.get_max_display_slots()
        if slot_idx < 0 or slot_idx >= max_slots:
            return False, "Slot meja etalase ini belum terbuka (upgrade Meja & Etalase)."
        if self.display_slots[slot_idx] is not None:
            return False, "Slot meja ini sudah terisi! Ambil dulu atau pilih slot kosong."

        iid: Optional[str] = None
        if source == "player":
            if not player or not hasattr(player, "inventory"):
                return False, "Tas inventaris tidak ditemukan."
            inv_idx = int(source_ref)
            if inv_idx < 0 or inv_idx >= len(player.inventory):
                return False, "Slot tas tidak valid."
            raw_key = str(player.inventory[inv_idx])
            if self.is_forbidden_item(raw_key):
                return False, "Kunci Rune tidak boleh dijual di meja etalase."
            iid = self.resolve_item_id(raw_key)
            if not iid or iid not in self.catalog:
                return False, f"Item '{raw_key}' tidak bisa dijual."
            player.inventory.pop(inv_idx)
            atk_b, def_b = self.ITEM_STAT_BUFFS.get(raw_key, (None, None))
            if atk_b is None:
                meta = get_item_meta(raw_key)
                atk_b = int(meta.get("atk_bonus", 0))
                def_b = int(meta.get("def_bonus", 0))
            player.atk_bonus = max(0, int(getattr(player, "atk_bonus", 0)) - atk_b)
            player.def_bonus = max(0, int(getattr(player, "def_bonus", 0)) - def_b)
        elif source == "chest":
            chest_id, item_idx = source_ref
            st = self.warehouse_chests_state.get(chest_id)
            if not st or not st.get("unlocked", False):
                return False, "Peti gudang tidak terbuka."
            if item_idx < 0 or item_idx >= len(st["items"]):
                return False, "Slot peti gudang tidak valid."
            iid = st["items"].pop(item_idx)
            self._rebuild_warehouse_stock_from_chests()
        else:
            return False, "Sumber item tidak dikenal."

        sell_price = self.get_sell_price(iid)
        self.display_slots[slot_idx] = {"item_id": iid, "price": sell_price, "reserved_by": None}
        self._rebuild_display_stock_from_slots()
        info = self.catalog.get(iid, {})
        return True, f"{info.get('name', iid)} dipajang di Slot {slot_idx + 1} ({sell_price}G)!"

    def remove_item_from_display_slot(self, player: Any, slot_idx: int) -> Tuple[bool, str]:
        """Mengambil kembali item dari slot meja ke Tas Bolu (atau Peti Gudang jika tas penuh)."""
        if slot_idx < 0 or slot_idx >= len(self.display_slots):
            return False, "Slot tidak valid."
        slot = self.display_slots[slot_idx]
        if not slot:
            return False, "Slot meja sudah kosong."
        if slot.get("reserved_by"):
            return False, "Item sedang dibawa pelanggan ke meja kasir!"

        iid = slot["item_id"]
        info = self.catalog.get(iid, {})
        if player and hasattr(player, "is_inventory_full") and not player.is_inventory_full():
            player.inventory.append(iid)
            meta = get_item_meta(iid)
            if meta.get("atk_bonus", 0):
                player.atk_bonus = int(getattr(player, "atk_bonus", 0)) + int(meta["atk_bonus"])
            if meta.get("def_bonus", 0):
                player.def_bonus = int(getattr(player, "def_bonus", 0)) + int(meta["def_bonus"])
            self.display_slots[slot_idx] = None
            self._rebuild_display_stock_from_slots()
            return True, f"{info.get('name', iid)} diambil kembali ke Tas Bolu."

        # Fallback: coba masukkan ke Peti Gudang yang terbuka
        ok, _ = self.deposit_spoils(iid, qty=1)
        if ok:
            self.display_slots[slot_idx] = None
            self._rebuild_display_stock_from_slots()
            return True, f"Tas penuh - {info.get('name', iid)} dikembalikan ke Peti Gudang."
        return False, "Tas Bolu dan semua Peti Gudang penuh!"

    def unreserve_display_slot(self, npc_id: str) -> None:
        for slot in self.display_slots:
            if slot and slot.get("reserved_by") == npc_id:
                slot["reserved_by"] = None

    def toggle_shop_open(self) -> Tuple[bool, str]:
        self.shop_is_open = not self.shop_is_open
        if self.shop_is_open:
            self.shop_opened_today = True
            return True, "WARUNG DIBUKA! Pelanggan mulai berdatangan."
        return False, "WARUNG DITUTUP! Kamu bisa menata meja dengan santai."

    def _rebuild_warehouse_stock_from_chests(self) -> None:
        """Sinkronkan kamus agregat warehouse_stock dari isi seluruh peti gudang yang terbuka."""
        agg: Dict[str, int] = {}
        for cid in self.WAREHOUSE_CHEST_ORDER:
            st = self.warehouse_chests_state.get(cid)
            if not st or not st.get("unlocked", False):
                continue
            for iid in st.get("items", []):
                agg[iid] = agg.get(iid, 0) + 1
        self.warehouse_stock = agg

    def get_warehouse_chest(self, chest_id: str) -> Optional[Dict[str, Any]]:
        return self.warehouse_chests_state.get(chest_id)

    def is_warehouse_chest_unlocked(self, chest_id: str) -> bool:
        st = self.warehouse_chests_state.get(chest_id)
        return bool(st and st.get("unlocked", False))

    def get_warehouse_chest_unlock_cost(self, chest_id: str) -> int:
        return int(self.WAREHOUSE_CHEST_UNLOCK_COSTS.get(chest_id, 150))

    def get_warehouse_chest_upgrade_cost(self, chest_id: str) -> int:
        st = self.warehouse_chests_state.get(chest_id)
        lv = int(st.get("upgrade_level", 0)) if st else 0
        return 60 + lv * 25

    def get_demo_fill_pool(self) -> List[str]:
        """Mengembalikan daftar ID item jual yang valid (punya ikon) untuk mengisi penuh peti saat Mode Demo."""
        preferred_order: List[str] = []
        seen = set()
        for iid in list(self.SUPPLY_CRATE_POOL) + list(self.catalog.keys()):
            if iid in seen:
                continue
            seen.add(iid)
            info = self.catalog.get(iid)
            if not info or not info.get("sellable", True) or self.is_forbidden_item(iid):
                continue
            rel = str(info.get("icon_path", "") or "")
            if rel:
                full = os.path.join(config.ASSET_DIR, *rel.split("/"))
                if not os.path.exists(full):
                    continue
            preferred_order.append(iid)
        return preferred_order or ["ancient_bronze_sword", "golden_amulet", "obsidian_dagger"]

    def fill_all_warehouse_chests_full(self) -> int:
        """Membuka seluruh peti gudang dan mengisinya penuh sesuai kapasitas masing-masing."""
        pool = self.get_demo_fill_pool()
        added = 0
        cursor = 0
        for cid in self.WAREHOUSE_CHEST_ORDER:
            st = self.warehouse_chests_state.get(cid)
            if not st:
                continue
            st["unlocked"] = True
            cap = int(st.get("capacity", self.WAREHOUSE_CHEST_BASE_CAP))
            items = list(st.get("items", []))
            while len(items) < cap:
                items.append(pool[cursor % len(pool)])
                cursor += 1
                added += 1
            st["items"] = items[:cap]
        self._rebuild_warehouse_stock_from_chests()
        return added

    def unlock_warehouse_chest(self, chest_id: str) -> Tuple[bool, str]:
        """Membuka kunci Peti Gudang 2 / 3 menggunakan Gold."""
        st = self.warehouse_chests_state.get(chest_id)
        if not st:
            return False, "Peti gudang tidak ditemukan."
        if st.get("unlocked", False):
            return False, f"{st['name']} sudah terbuka."
        cost = self.get_warehouse_chest_unlock_cost(chest_id)
        if self.gold < cost:
            return False, f"Koin tidak cukup (butuh {cost}G, saldo {self.gold}G)."
        self.gold -= cost
        st["unlocked"] = True
        self._rebuild_warehouse_stock_from_chests()
        return True, f"{st['name']} berhasil dibuka (-{cost}G)! Kapasitas {st['capacity']} slot."

    def upgrade_warehouse_chest_capacity(self, chest_id: str) -> Tuple[bool, str]:
        """Menambah kapasitas slot peti gudang (+2 slot, maksimal 20 slot) menggunakan Gold."""
        st = self.warehouse_chests_state.get(chest_id)
        if not st:
            return False, "Peti gudang tidak ditemukan."
        if not st.get("unlocked", False):
            return False, f"Buka kunci {st['name']} terlebih dahulu."
        cur_cap = int(st.get("capacity", self.WAREHOUSE_CHEST_BASE_CAP))
        if cur_cap >= self.WAREHOUSE_CHEST_MAX_CAP:
            return False, f"{st['name']} sudah mencapai kapasitas maksimal ({self.WAREHOUSE_CHEST_MAX_CAP} slot)."
        cost = self.get_warehouse_chest_upgrade_cost(chest_id)
        if self.gold < cost:
            return False, f"Koin tidak cukup (butuh {cost}G, saldo {self.gold}G)."
        self.gold -= cost
        new_cap = min(self.WAREHOUSE_CHEST_MAX_CAP, cur_cap + self.WAREHOUSE_CHEST_CAP_STEP)
        st["capacity"] = new_cap
        st["upgrade_level"] = int(st.get("upgrade_level", 0)) + 1
        return True, f"Kapasitas {st['name']} naik ke {new_cap}/{self.WAREHOUSE_CHEST_MAX_CAP} slot (-{cost}G)!"

    def transfer_player_item_to_chest(self, player: Any, inv_index: int, chest_id: str) -> Tuple[bool, str]:
        """Memindahkan 1 item secara manual dari tas inventaris Bolu ke Peti Gudang tertentu."""
        if not player or not hasattr(player, "inventory"):
            return False, "Inventaris pemain tidak ditemukan."
        st = self.warehouse_chests_state.get(chest_id)
        if not st:
            return False, "Peti gudang tidak ditemukan."
        if not st.get("unlocked", False):
            return False, f"{st['name']} masih terkunci! Upgrade untuk membukanya."
        if len(st["items"]) >= int(st["capacity"]):
            return False, f"{st['name']} penuh ({len(st['items'])}/{st['capacity']})! Upgrade kapasitas peti."
        if inv_index < 0 or inv_index >= len(player.inventory):
            return False, "Slot item tas tidak valid."

        raw_key = str(player.inventory[inv_index])
        if self.is_forbidden_item(raw_key):
            return False, "Kunci Rune tidak boleh dipindahkan ke peti gudang."
        iid = self.resolve_item_id(raw_key)
        if not iid or iid not in self.catalog:
            return False, f"Item '{raw_key}' tidak bisa disimpan di peti gudang."

        # Hapus dari tas & lepas buff stat jika ada
        player.inventory.pop(inv_index)
        atk_b, def_b = self.ITEM_STAT_BUFFS.get(raw_key, (None, None))
        if atk_b is None:
            meta = get_item_meta(raw_key)
            atk_b = int(meta.get("atk_bonus", 0))
            def_b = int(meta.get("def_bonus", 0))
        player.atk_bonus = max(0, int(getattr(player, "atk_bonus", 0)) - atk_b)
        player.def_bonus = max(0, int(getattr(player, "def_bonus", 0)) - def_b)

        st["items"].append(iid)
        self._rebuild_warehouse_stock_from_chests()
        info = self.catalog.get(iid, {})
        return True, f"{info.get('name', iid)} dipindahkan ke {st['name']}."

    def transfer_chest_item_to_player(self, player: Any, chest_id: str, item_index: int) -> Tuple[bool, str]:
        """Mengambil 1 item secara manual dari Peti Gudang kembali ke tas inventaris Bolu."""
        if not player or not hasattr(player, "inventory"):
            return False, "Inventaris pemain tidak ditemukan."
        st = self.warehouse_chests_state.get(chest_id)
        if not st or not st.get("unlocked", False):
            return False, "Peti gudang tidak tersedia."
        if item_index < 0 or item_index >= len(st["items"]):
            return False, "Slot item peti tidak valid."
        if hasattr(player, "is_inventory_full") and player.is_inventory_full():
            max_s = getattr(player, "max_inventory_slots", 7)
            return False, f"Tas inventaris Bolu penuh ({len(player.inventory)}/{max_s})!"

        iid = st["items"].pop(item_index)
        player.inventory.append(iid)
        # Pasang kembali buff stat jika item punya bonus tempur (item dari ui/items)
        meta = get_item_meta(iid)
        atk_b = int(meta.get("atk_bonus", 0))
        def_b = int(meta.get("def_bonus", 0))
        if atk_b:
            player.atk_bonus = int(getattr(player, "atk_bonus", 0)) + atk_b
        if def_b:
            player.def_bonus = int(getattr(player, "def_bonus", 0)) + def_b

        self._rebuild_warehouse_stock_from_chests()
        info = self.catalog.get(iid, {})
        return True, f"{info.get('name', iid)} diambil kembali ke tas Bolu."

    def upgrade_player_inventory(self, player: Any, max_slots_cap: int = 20) -> Tuple[bool, str]:
        """Menambah +1 slot kapasitas tas inventaris pemain menggunakan Gold/Koin."""
        if not player or not hasattr(player, "max_inventory_slots"):
            return False, "Player tidak ditemukan."
        if player.max_inventory_slots >= max_slots_cap:
            return False, f"Kapasitas tas sudah maksimal ({max_slots_cap} slot)."
        cost = player.get_inventory_upgrade_cost()
        if self.gold < cost:
            return False, f"Koin tidak cukup (butuh {cost}G, saldo {self.gold}G)."
        self.gold -= cost
        player.max_inventory_slots += 1
        player.inventory_upgrade_level += 1
        return True, f"Slot tas bertambah menjadi {player.max_inventory_slots} (-{cost}G)!"

    # upgrade warung, meja etalase, logistik stok, layanan kasir
    # Membeli peningkatan level untuk meja etalase, logistik tukang stok, atau layanan kasir.
    # Dipanggil saat tombol Upgrade diklik di `game/ui/shop_upgrade_modal.py`.
    # Memotong Gold warung lalu membuka slot meja tambahan, mempercepat A* stok, atau menambah bonus harga jual.
    def purchase_upgrade(self, key: str) -> Tuple[bool, str]:
        u = self.UPGRADE_DEFS.get(key)
        if not u:
            return False, "Upgrade tidak ditemukan."
        lv = self.get_upgrade_level(key)
        if lv >= u["max_level"]:
            return False, f"{u['name']} sudah mencapai level maksimal (Lv.{lv})."
        cost = u["costs"].get(lv)
        if cost is None:
            return False, f"{u['name']} sudah maksimal."
        if self.gold < cost:
            return False, f"Gold tidak cukup (butuh {cost}G, saldo {self.gold}G)."
        self.gold -= cost
        new_lv = lv + 1
        self.upgrades[key] = new_lv
        eff = u["levels"][new_lv]["desc"]
        return True, f"{u['name']} naik ke Lv.{new_lv}! {eff}"

    # peti suplai, supply crate, 100g, restok gudang
    # Memesan ulang peti suplai seharga 100G agar peti loot di dalam toko tertutup dan bisa diambil lagi.
    # Dipanggil dari tombol Pesan Peti Suplai di `game/ui/shop_upgrade_modal.py`.
    # Memberi pemain cara cepat mengisi stok gudang menggunakan Gold warung.
    def buy_supply_crate(self, shop_chests: Optional[List[Dict[str, Any]]] = None) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """Membeli Peti Suplai Pedagang (100G) untuk mengisi ulang chest loot di map toko (atau langsung masuk gudang)."""
        if self.gold < self.SUPPLY_CRATE_COST_GOLD:
            return False, f"Gold tidak cukup untuk Peti Suplai (butuh {self.SUPPLY_CRATE_COST_GOLD}G, saldo {self.gold}G).", None
        valid_pool = [iid for iid in self.SUPPLY_CRATE_POOL if iid in self.catalog]
        if not valid_pool:
            return False, "Katalog suplai kosong.", None
        picks = random.sample(valid_pool, k=min(3, len(valid_pool)))
        self.gold -= self.SUPPLY_CRATE_COST_GOLD

        refilled_chest = None
        if shop_chests:
            opened_loot = [c for c in shop_chests if c.get("kind") == "LOOT" and c.get("opened", False)]
            if opened_loot:
                refilled_chest = opened_loot[0]
                refilled_chest["loot"] = picks
                refilled_chest["opened"] = False
                return True, f"Peti Suplai tiba! {refilled_chest['name']} terisi ulang (+{len(picks)} item). Buka dengan [E]!", refilled_chest

        names = self.add_chest_loot_to_warehouse(picks)
        return True, f"Peti Suplai (-{self.SUPPLY_CRATE_COST_GOLD}G) langsung masuk Gudang: {', '.join(names)}.", None

    # harga jual, bonus bram, bonus upgrade
    # Menghitung harga jual sebuah item dengan mempertimbangkan bonus Bram (senjata) serta upgrade meja dan kasir.
    # Dipanggil oleh `shop_mas.py` saat pembeli melihat/menawar item dan oleh `complete_sale()` di `shop_economy.py`.
    # Label harga di atas meja etalase langsung naik saat Bram bekerja atau warung di-upgrade.
    def get_sell_price(self, item_id: str) -> int:
        info = self.catalog.get(item_id)
        if not info:
            return 50
        base = float(info.get("base_price", 60))
        # Bonus Mantan Blacksmith (+15% harga taksir senjata) jika Bram direkrut
        if self.hired_stocker and self.hired_stocker.get("npc_id") == "bram":
            if info.get("category") == "Senjata":
                base *= 1.15
        # Bonus harga dari Upgrade Meja Etalase & Reputasi Kasir
        tbl_bonus = float(self.UPGRADE_DEFS["table_tier"]["levels"][self.get_upgrade_level("table_tier")]["price_bonus"])
        csh_bonus = float(self.UPGRADE_DEFS["cashier_tier"]["levels"][self.get_upgrade_level("cashier_tier")]["price_bonus"])
        base *= (1.0 + tbl_bonus + csh_bonus)
        return int(round(base))

    # setor gudang, deposit spoils, guardrail kunci rune
    # Memasukkan satu barang dagangan ke gudang warung setelah melewati guardrail Kunci Rune.
    # Dipanggil oleh `sync_from_player_inventory()`, `shop_mas.py`, atau pengujian di `scratch/verify_shop_m10_m11.py`.
    # Menambah stok siap jual di gudang sekaligus menolak item misi agar tidak ikut terjual.
    def deposit_spoils(self, raw_item_name: str, qty: int = 1) -> Tuple[bool, str]:
        """Menyetor rampasan perang / item non-kunci ke Peti Gudang Warung yang masih memiliki slot kosong."""
        if self.is_forbidden_item(raw_item_name):
            return False, f"HARNESS REJECT: '{raw_item_name}' adalah Kunci Misi (tidak boleh dijual)."
        iid = self.resolve_item_id(raw_item_name)
        if not iid:
            return False, f"Item '{raw_item_name}' tidak terdaftar di katalog jual warung."
        info = self.catalog[iid]
        if not info.get("sellable", True):
            return False, f"Item '{info['name']}' berstatus tidak untuk dijual."
        need = max(1, qty)
        placed = 0
        for cid in self.WAREHOUSE_CHEST_ORDER:
            st = self.warehouse_chests_state.get(cid)
            if not st or not st.get("unlocked", False):
                continue
            free = int(st["capacity"]) - len(st["items"])
            if free <= 0:
                continue
            take = min(free, need - placed)
            for _ in range(take):
                st["items"].append(iid)
            placed += take
            if placed >= need:
                break
        if placed <= 0:
            return False, "Semua Peti Gudang penuh! Upgrade kapasitas atau buka kunci peti baru."
        self._rebuild_warehouse_stock_from_chests()
        return True, f"{info['name']} x{placed} masuk ke Gudang Warung."

    # setor loot, pindah tas ke gudang, cabut buff senjata
    # Memindahkan barang rampasan dari tas Bolu ke gudang warung dan mencabut buff pasif senjata yang disetor.
    # Dipanggil saat tombol `Setor Loot` di Tab 9 atau interaksi Peti Gudang `[E]` di `game/app.py`.
    # Menciptakan pilihan nyata antara memakai senjata untuk duel atau menjualnya menjadi Gold.
    def sync_from_player_inventory(self, player: Any) -> int:
        """Menyetor item rampasan dari tas Bolu ke Gudang, menghapusnya dari tas & melepas buff senjatanya."""
        if not player or not hasattr(player, "inventory"):
            return 0
        added = 0
        consumables = {"health_potion", "mega_potion"}
        paired_to_remove: set = set()
        kept_items: List[str] = []

        # Fase 1: setor item rampasan bernama (Battle Spoils) & tandai image_key pasangannya
        for raw in list(player.inventory):
            key_str = str(raw)
            if self.is_forbidden_item(key_str) or key_str in consumables:
                continue
            if key_str in self.BATTLE_NAME_TO_IMAGE_KEY:
                ok, _ = self.deposit_spoils(key_str, qty=1)
                if ok:
                    added += 1
                    atk_b, def_b = self.ITEM_STAT_BUFFS.get(key_str, (0, 0))
                    player.atk_bonus = max(0, int(getattr(player, "atk_bonus", 0)) - atk_b)
                    player.def_bonus = max(0, int(getattr(player, "def_bonus", 0)) - def_b)
                    paired_to_remove.add(self.BATTLE_NAME_TO_IMAGE_KEY[key_str])
                    continue

        # Fase 2: bangun ulang player.inventory; item non-kunci lain yang dijual juga dihapus & dilepas buff-nya
        for raw in list(player.inventory):
            key_str = str(raw)
            if key_str in self.BATTLE_NAME_TO_IMAGE_KEY:
                # Sudah diproses di Fase 1 (tetap simpan hanya jika gagal setor)
                continue
            if key_str in paired_to_remove:
                paired_to_remove.discard(key_str)
                continue
            if self.is_forbidden_item(key_str) or key_str in consumables:
                kept_items.append(raw)
                continue
            iid = self.resolve_item_id(key_str)
            if iid:
                ok, _ = self.deposit_spoils(key_str, qty=1)
                if ok:
                    added += 1
                    atk_b, def_b = self.ITEM_STAT_BUFFS.get(key_str, (None, None))
                    if atk_b is None:
                        meta = get_item_meta(key_str)
                        atk_b = int(meta.get("atk_bonus", 0))
                        def_b = int(meta.get("def_bonus", 0))
                    player.atk_bonus = max(0, int(getattr(player, "atk_bonus", 0)) - atk_b)
                    player.def_bonus = max(0, int(getattr(player, "def_bonus", 0)) - def_b)
                    continue
            kept_items.append(raw)

        player.inventory[:] = kept_items
        return added

    def add_chest_loot_to_warehouse(self, item_ids: List[str]) -> List[str]:
        """Menambahkan hasil loot Chest (toko / world map) langsung ke Gudang Warung."""
        added_names: List[str] = []
        for raw_id in item_ids:
            ok, _ = self.deposit_spoils(raw_id, qty=1)
            if ok:
                iid = self.resolve_item_id(raw_id)
                info = self.get_item_info(iid) if iid else None
                added_names.append(info["name"] if info else str(raw_id))
        return added_names

    def total_warehouse_count(self) -> int:
        return sum(max(0, v) for v in self.warehouse_stock.values())

    def total_display_count(self) -> int:
        return sum(max(0, v) for v in self.display_stock.values())

    # restok etalase, pindah gudang ke meja, display
    # Memindahkan item dari gudang warung ke meja etalase yang terbuka.
    # Dipanggil oleh `StockerAgent` di `game/agents/shop_mas.py` saat tiba di rak atau saat simulasi background.
    # Barang langsung terpajang di atas meja etalase dengan label harga sehingga bisa dilihat dan dibeli pelanggan.
    def move_warehouse_to_display(
        self,
        item_id: Optional[str] = None,
        qty: int = 1,
        preferred_table_idx: Optional[int] = None,
    ) -> Optional[str]:
        """Memindahkan barang dari Gudang ke Etalase jika slot meja yang terbuka masih tersedia."""
        max_slots = self.get_max_display_slots()
        if self.total_display_count() >= max_slots:
            return None

        if preferred_table_idx is not None:
            t_idx = max(0, int(preferred_table_idx))
            t_start = t_idx * self.MAX_ITEMS_PER_TABLE
            t_end = min(max_slots, t_start + self.MAX_ITEMS_PER_TABLE)
            candidate_slots = [i for i in range(t_start, t_end) if self.display_slots[i] is None]
        else:
            candidate_slots = [i for i in range(max_slots) if self.display_slots[i] is None]

        if not candidate_slots:
            return None

        target_id = item_id
        if target_id and self.warehouse_stock.get(target_id, 0) <= 0:
            target_id = None
        if not target_id:
            # Pilih item yang masih ada di gudang (prioritaskan yang habis di etalase)
            avail = [k for k, v in self.warehouse_stock.items() if v > 0]
            if not avail:
                return None
            avail.sort(key=lambda k: self.display_stock.get(k, 0))
            target_id = avail[0]

        actual = min(qty, self.warehouse_stock.get(target_id, 0), len(candidate_slots))
        if actual <= 0:
            return None
        # Hapus item dari peti gudang yang menyimpannya
        removed = 0
        for cid in self.WAREHOUSE_CHEST_ORDER:
            st = self.warehouse_chests_state.get(cid)
            if not st or not st.get("unlocked", False):
                continue
            while removed < actual and target_id in st["items"]:
                st["items"].remove(target_id)
                removed += 1
            if removed >= actual:
                break
        self._rebuild_warehouse_stock_from_chests()
        # Masukkan ke slot kosong meja tujuan dengan harga jual katalog
        sell_p = self.get_sell_price(target_id)
        for s_idx in candidate_slots[:actual]:
            self.display_slots[s_idx] = {
                "item_id": target_id,
                "price": sell_p,
                "reserved_by": None,
            }
        self._rebuild_display_stock_from_slots()
        return target_id

    # transaksi jual, complete_sale, komisi kasir, shop ledger
    # Menyelesaikan satu transaksi penjualan (kurangi etalase, hitung harga akhir, potong komisi kasir, catat ke ledger).
    # Dipanggil oleh `_finalize_bargain_customer()`, `_finalize_serving_customer()`, `_finalize_manual_player_sale()`, dan `tick_background()` di `shop_mas.py`.
    # Saldo Gold warung bertambah, stok etalase berkurang, dan riwayat transaksi muncul di Shop Ledger Tab 9.
    def complete_sale(
        self,
        item_id: str,
        buyer_name: str,
        price_multiplier: float = 1.0,
        cashier_name: Optional[str] = None,
        final_price_override: Optional[int] = None,
        negotiation_note: str = "",
        slot_idx: Optional[int] = None,
        manual_by_player: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """Mencatat transaksi penjualan dari etalase beserta potongan komisi kontrak Kasir."""
        # Cari slot meja yang sesuai
        chosen_slot_idx = None
        if slot_idx is not None and 0 <= slot_idx < len(self.display_slots):
            s = self.display_slots[slot_idx]
            if s and s.get("item_id") == item_id:
                chosen_slot_idx = slot_idx
        if chosen_slot_idx is None:
            for idx, s in enumerate(self.display_slots):
                if s and s.get("item_id") == item_id:
                    chosen_slot_idx = idx
                    break

        if chosen_slot_idx is None and self.display_stock.get(item_id, 0) <= 0:
            return None
        info = self.catalog.get(item_id)
        if not info:
            return None

        slot_price = None
        if chosen_slot_idx is not None:
            slot_price = self.display_slots[chosen_slot_idx].get("price")
            self.display_slots[chosen_slot_idx] = None
            self._rebuild_display_stock_from_slots()
        else:
            self.display_stock[item_id] -= 1
            if self.display_stock[item_id] <= 0:
                del self.display_stock[item_id]

        if final_price_override is not None and final_price_override > 0:
            gross = max(1, int(final_price_override))
        elif slot_price is not None and slot_price > 0:
            gross = max(1, int(round(slot_price * price_multiplier)))
        else:
            gross = max(1, int(round(self.get_sell_price(item_id) * price_multiplier)))

        # Jika Bolu melayani sendiri di kasir -> 0% komisi!
        if manual_by_player:
            comm_rate = 0.0
        else:
            comm_rate = float(self.hired_cashier.get("commission", 0.15)) if self.hired_cashier else 0.0
        commission = int(round(gross * comm_rate))
        net = max(1, gross - commission)

        self.gold += net
        self.total_gross_revenue += gross
        self.total_commission_paid += commission
        self.total_items_sold += 1

        # Otomatis melunasi tunggakan gaji karyawan dari hasil penjualan jika ada
        if self.unpaid_wages > 0 and self.gold > 0:
            settled = min(self.gold, self.unpaid_wages)
            self.gold -= settled
            self.unpaid_wages -= settled
            self.total_wages_paid += settled

        entry = {
            "buyer": buyer_name,
            "item_id": item_id,
            "item_name": info["name"],
            "gross": gross,
            "commission": commission,
            "commission_pct": int(round(comm_rate * 100)),
            "net_gold": net,
            "note": negotiation_note,
            "cashier": "Bolu (Manual)" if manual_by_player else (cashier_name or (self.hired_cashier["name"] if self.hired_cashier else "Bolu")),
            "timestamp": time.strftime("%H:%M:%S"),
        }
        self.sales_ledger.insert(0, entry)
        if len(self.sales_ledger) > 25:
            self.sales_ledger = self.sales_ledger[:25]
        return entry

    def buy_potion_with_gold(self, player: Any) -> Tuple[bool, str]:
        """Menukar Gold hasil warung dengan +1 Health Potion untuk petualangan Bolu."""
        return self.buy_player_potion("hp_potion", player)

    # kedai ramuan, beli potion, eliksir atk def
    # Membeli ramuan atau eliksir peningkat status permanen Bolu memakai Gold warung.
    # Dipanggil dari tombol di sub-tab Kedai Ramuan pada `game/ui/shop_upgrade_modal.py`.
    # Mengurangi Gold warung dan langsung menambah potion tempur, memulihkan HP, atau menambah ATK/DEF Bolu.
    def buy_player_potion(self, potion_key: str, player: Any) -> Tuple[bool, str]:
        """Membeli salah satu dari 4 jenis potion/eliksir Kedai Ramuan memakai Gold warung."""
        pdef = self.POTION_SHOP_DEFS.get(potion_key)
        if not pdef:
            return False, "Jenis ramuan tidak ditemukan."
        cost = int(pdef["cost"])
        max_qty = int(pdef.get("max_qty", 0))
        if max_qty > 0 and self.elixir_purchases.get(potion_key, 0) >= max_qty:
            return False, f"Batas beli {pdef['name']} ({max_qty}x/sesi) sudah tercapai."
        if potion_key == "full_heal" and player is not None:
            cur_hp = int(getattr(player, "persistent_hp", config.MAX_HP))
            if cur_hp >= config.MAX_HP:
                return False, f"HP Bolu sudah penuh ({cur_hp}/{config.MAX_HP})."
        if self.gold < cost:
            return False, f"Gold kurang! Butuh {cost}G (saldo {self.gold}G)."

        self.gold -= cost
        if potion_key == "hp_potion":
            if player is not None:
                player.persistent_potions = int(getattr(player, "persistent_potions", 0)) + 1
            return True, f"Beli Ramuan Darah (-{cost}G). Potion: {getattr(player, 'persistent_potions', 1)}x."
        if potion_key == "full_heal":
            if player is not None:
                player.persistent_hp = config.MAX_HP
            return True, f"HP Bolu pulih penuh {config.MAX_HP}/{config.MAX_HP} (-{cost}G)!"
        if potion_key == "atk_elixir":
            self.elixir_purchases["atk_elixir"] = self.elixir_purchases.get("atk_elixir", 0) + 1
            if player is not None:
                player.atk_bonus = int(getattr(player, "atk_bonus", 0)) + 3
            return True, f"Eliksir Kekuatan (-{cost}G)! ATK Bolu sekarang +{getattr(player, 'atk_bonus', 3)}."
        if potion_key == "def_elixir":
            self.elixir_purchases["def_elixir"] = self.elixir_purchases.get("def_elixir", 0) + 1
            if player is not None:
                player.def_bonus = int(getattr(player, "def_bonus", 0)) + 2
            return True, f"Eliksir Perisai (-{cost}G)! DEF Bolu sekarang +{getattr(player, 'def_bonus', 2)}."
        return False, "Ramuan tidak dikenal."

    # rag, retrieve_rag_context, katalog, lore_rag, semantic memory
    # Fungsi RAG sederhana yang mencari `top_k` item paling relevan di katalog berdasarkan kata kunci dan stok etalase.
    # Dipanggil oleh `PersonaAgentManager._build_prompts()` (`persona_agent.py`) dan negosiasi kasir (`shop_mas.py`).
    # Menyediakan referensi `lore_rag` nyata ke prompt LLM sehingga NPC tidak mengarang harga atau status barang.
    def retrieve_rag_context(self, query_text: str, top_k: int = 2) -> List[Dict[str, Any]]:
        """RAG sederhana atas shop_catalog.json untuk menjawab pertanyaan pembeli/kandidat tanpa halusinasi."""
        q = str(query_text or "").lower()
        scored: List[Tuple[int, Dict[str, Any]]] = []
        for iid, item in self.catalog.items():
            score = 0
            if item["name"].lower() in q or iid.lower() in q:
                score += 5
            if item.get("category", "").lower() in q:
                score += 2
            for tok in q.split():
                if len(tok) >= 3 and (tok in item["lore_rag"].lower() or tok in item["name"].lower()):
                    score += 1
            if self.display_stock.get(iid, 0) > 0:
                score += 2
            scored.append((score, item))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [it for _, it in scored[:top_k]]

    # kontrak pegawai, daftar staf aktif
    # Mengembalikan daftar kontrak seluruh pegawai aktif (Kasir, Tukang Stok, dan Orchestrator).
    # Dipanggil oleh `get_total_daily_wage()`, `process_daily_payroll()`, dan tampilan Tab 9 (`tab_multi_agent.py`).
    # Menjadi sumber daftar beban gaji harian yang harus dibayar setiap pergantian hari.
    def get_active_staff_contracts(self) -> List[Dict[str, Any]]:
        staff: List[Dict[str, Any]] = []
        for c in (self.hired_cashier, self.hired_stocker, getattr(self, "hired_orchestrator", None)):
            if isinstance(c, dict):
                staff.append(c)
        return staff

    def get_total_daily_wage(self) -> int:
        return sum(int(c.get("daily_wage", 0)) for c in self.get_active_staff_contracts())

    # gaji harian, payroll, tunggakan, unpaid_wages, ganti hari
    # Memproses pembayaran gaji harian semua pegawai saat berganti hari dan mencatat tunggakan jika Gold kurang.
    # Dipanggil dari `App._update()` saat `day_cycle.py` berpindah hari atau saat tombol `Lanjut Hari` diklik di Tab 9.
    # Saldo Gold terpotong sesuai hasil negosiasi gaji; jika kurang, `unpaid_wages` naik dan auto-restock berhenti sementara.
    def process_daily_payroll(self, day_number: int) -> Dict[str, Any]:
        """Memotong gaji harian pegawai aktif sesuai kesepakatan kontrak saat berganti hari.
        Jika toko tutup seharian (tidak pernah dibuka di hari itu), gaji hari tersebut tidak dihitung (0G).
        """
        staff = self.get_active_staff_contracts()
        opened_that_day = bool(getattr(self, "shop_opened_today", False) or self.shop_is_open)
        # Reset penanda untuk hari baru (tetap True jika warung dibiarkan terbuka melewati pergantian hari)
        self.shop_opened_today = bool(self.shop_is_open)

        if not opened_that_day:
            rec = {
                "day": int(day_number),
                "due": 0,
                "total_owed": max(0, self.unpaid_wages),
                "paid": 0,
                "unpaid": max(0, self.unpaid_wages),
                "breakdown": [f"{c['name']} 0G (Tutup)" for c in staff],
                "status": "LIBUR" if self.unpaid_wages <= 0 else "TUNGGAKAN",
                "shop_was_closed": True,
                "staff_count": len(staff),
            }
            if staff:
                self.payroll_history.insert(0, rec)
                if len(self.payroll_history) > 15:
                    self.payroll_history = self.payroll_history[:15]
            return rec

        due = sum(int(c.get("daily_wage", 0)) for c in staff)
        total_owed = due + max(0, self.unpaid_wages)
        paid = min(max(0, self.gold), total_owed)
        self.gold -= paid
        remaining = total_owed - paid
        self.unpaid_wages = remaining
        self.total_wages_paid += paid

        breakdown = [f"{c['name']} {int(c.get('daily_wage', 0))}G" for c in staff]
        rec = {
            "day": int(day_number),
            "due": due,
            "total_owed": total_owed,
            "paid": paid,
            "unpaid": remaining,
            "breakdown": breakdown,
            "status": "LUNAS" if remaining <= 0 else "TUNGGAKAN",
            "shop_was_closed": False,
            "staff_count": len(staff),
        }
        if staff or paid > 0 or remaining > 0:
            self.payroll_history.insert(0, rec)
            if len(self.payroll_history) > 15:
                self.payroll_history = self.payroll_history[:15]
        return rec

    # lunasi gaji, bayar tunggakan
    # Melunasi tunggakan gaji pegawai (`unpaid_wages`) menggunakan Gold warung yang tersedia.
    # Dipanggil saat tombol `Lunasi Gaji` diklik di `game/ui/tabs/tab_multi_agent.py`.
    # Jika tunggakan menjadi 0G, status peringatan hilang dan Tukang Stok kembali aktif bekerja otomatis.
    def pay_unpaid_wages(self) -> Tuple[bool, str]:
        if self.unpaid_wages <= 0:
            return False, "Tidak ada tunggakan gaji."
        if self.gold <= 0:
            return False, f"Gold kosong (tunggakan masih {self.unpaid_wages}G)."
        paid = min(self.gold, self.unpaid_wages)
        self.gold -= paid
        self.unpaid_wages -= paid
        self.total_wages_paid += paid
        if self.unpaid_wages == 0:
            return True, f"Tunggakan gaji lunas (-{paid}G)! Pegawai kembali bekerja normal."
        return True, f"Dibayar {paid}G ke tunggakan gaji (sisa {self.unpaid_wages}G)."

    def get_summary_snapshot(self) -> Dict[str, Any]:
        return {
            "gold": self.gold,
            "warehouse_total": self.total_warehouse_count(),
            "display_total": self.total_display_count(),
            "warehouse_stock": dict(self.warehouse_stock),
            "display_stock": dict(self.display_stock),
            "hired_cashier": self.hired_cashier,
            "hired_stocker": self.hired_stocker,
            "hired_orchestrator": getattr(self, "hired_orchestrator", None),
            "total_items_sold": self.total_items_sold,
            "total_gross_revenue": self.total_gross_revenue,
            "total_commission_paid": self.total_commission_paid,
            "total_wages_paid": self.total_wages_paid,
            "unpaid_wages": self.unpaid_wages,
            "daily_wage_bill": self.get_total_daily_wage(),
        }
