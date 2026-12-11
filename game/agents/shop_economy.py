"""ShopEconomy: Mengelola Gudang, Etalase, Gold, Kontrak Pegawai, dan Laporan Penjualan."""

import json
import os
import time
from typing import Any, Dict, List, Optional, Tuple

from ..core import config


class ShopEconomy:
    """Mesin ekonomi mikro Warung Senjata & Artefak Bolu."""

    MAX_ITEMS_PER_TABLE = 3
    MAX_DISPLAY_SLOTS = 9
    POTION_COST_GOLD = 40
    BATTLE_NAME_TO_IMAGE_KEY = {
        "Pedang Ksatria Oyen": "item_sword",
        "Busur Presisi Kuro": "item_bow",
        "Belati Bayangan Kage": "item_dagger",
        "Tongkat Sihir Shiro": "mega_potion",
        "Perisai Tempur Kucing": "item_shield",
    }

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

        # Laporan Keuangan (Shop Ledger)
        self.total_gross_revenue: int = 0
        self.total_commission_paid: int = 0
        self.total_items_sold: int = 0
        self.sales_ledger: List[Dict[str, Any]] = []

        # Starter stock awal agar warung siap didemokan begitu pegawai direkrut
        self.reset()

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

    def reset(self) -> None:
        self.gold = 50
        self.warehouse_stock = {
            "ancient_bronze_sword": 2,
            "golden_amulet": 1,
            "weathered_stone_tablet": 1,
        }
        self.display_stock = {
            "ancient_bronze_sword": 1,
        }
        self.hired_cashier = None
        self.hired_stocker = None
        self.total_gross_revenue = 0
        self.total_commission_paid = 0
        self.total_items_sold = 0
        self.sales_ledger = []

    def is_forbidden_item(self, raw_name: str) -> bool:
        low = str(raw_name).lower()
        return any(pref in low for pref in self.forbidden_prefixes)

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

    def get_item_info(self, item_id: str) -> Optional[Dict[str, Any]]:
        return self.catalog.get(item_id)

    def get_sell_price(self, item_id: str) -> int:
        info = self.catalog.get(item_id)
        if not info:
            return 50
        base = int(info.get("base_price", 60))
        # Bonus Mantan Blacksmith (+15% harga taksir senjata) jika Bram direkrut
        if self.hired_stocker and self.hired_stocker.get("npc_id") == "bram":
            if info.get("category") == "Senjata":
                base = int(round(base * 1.15))
        return base

    def deposit_spoils(self, raw_item_name: str, qty: int = 1) -> Tuple[bool, str]:
        """Menyetor rampasan perang / item non-kunci ke Gudang Warung (Guardrail: tolak Kunci Rune)."""
        if self.is_forbidden_item(raw_item_name):
            return False, f"HARNESS REJECT: '{raw_item_name}' adalah Kunci Misi (tidak boleh dijual)."
        iid = self.resolve_item_id(raw_item_name)
        if not iid:
            return False, f"Item '{raw_item_name}' tidak terdaftar di katalog jual warung."
        info = self.catalog[iid]
        if not info.get("sellable", True):
            return False, f"Item '{info['name']}' berstatus tidak untuk dijual."
        self.warehouse_stock[iid] = self.warehouse_stock.get(iid, 0) + max(1, qty)
        return True, f"{info['name']} x{qty} masuk ke Gudang Warung."

    def sync_from_player_inventory(self, player: Any) -> int:
        """Menyetor item rampasan yang kompatibel dari inventory Bolu ke gudang tanpa mengambil Kunci Rune."""
        if not player or not hasattr(player, "inventory"):
            return 0
        added = 0
        synced_keys = getattr(player, "_shop_synced_items", None)
        if synced_keys is None:
            synced_keys = set()
            player._shop_synced_items = synced_keys

        for raw in list(player.inventory):
            key_str = str(raw)
            if key_str in synced_keys or self.is_forbidden_item(key_str):
                continue
            iid = self.resolve_item_id(key_str)
            if iid:
                ok, _ = self.deposit_spoils(key_str, qty=1)
                if ok:
                    synced_keys.add(key_str)
                    added += 1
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

    def move_warehouse_to_display(self, item_id: Optional[str] = None, qty: int = 1) -> Optional[str]:
        """Memindahkan 1 barang dari Gudang ke Etalase jika slot masih tersedia."""
        if self.total_display_count() >= self.MAX_DISPLAY_SLOTS:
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

        actual = min(qty, self.warehouse_stock.get(target_id, 0), self.MAX_DISPLAY_SLOTS - self.total_display_count())
        if actual <= 0:
            return None
        self.warehouse_stock[target_id] -= actual
        if self.warehouse_stock[target_id] <= 0:
            del self.warehouse_stock[target_id]
        self.display_stock[target_id] = self.display_stock.get(target_id, 0) + actual
        return target_id

    def complete_sale(
        self,
        item_id: str,
        buyer_name: str,
        price_multiplier: float = 1.0,
        cashier_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Mencatat transaksi penjualan dari etalase beserta potongan komisi kontrak Kasir."""
        if self.display_stock.get(item_id, 0) <= 0:
            return None
        info = self.catalog.get(item_id)
        if not info:
            return None

        self.display_stock[item_id] -= 1
        if self.display_stock[item_id] <= 0:
            del self.display_stock[item_id]

        gross = max(10, int(round(self.get_sell_price(item_id) * price_multiplier)))
        comm_rate = float(self.hired_cashier.get("commission", 0.15)) if self.hired_cashier else 0.0
        commission = int(round(gross * comm_rate))
        net = max(1, gross - commission)

        self.gold += net
        self.total_gross_revenue += gross
        self.total_commission_paid += commission
        self.total_items_sold += 1

        entry = {
            "buyer": buyer_name,
            "item_id": item_id,
            "item_name": info["name"],
            "gross": gross,
            "commission": commission,
            "commission_pct": int(round(comm_rate * 100)),
            "net_gold": net,
            "cashier": cashier_name or (self.hired_cashier["name"] if self.hired_cashier else "Bolu"),
            "timestamp": time.strftime("%H:%M:%S"),
        }
        self.sales_ledger.insert(0, entry)
        if len(self.sales_ledger) > 25:
            self.sales_ledger = self.sales_ledger[:25]
        return entry

    def buy_potion_with_gold(self, player: Any) -> Tuple[bool, str]:
        """Menukar Gold hasil warung dengan +1 Health Potion untuk petualangan Bolu."""
        if self.gold < self.POTION_COST_GOLD:
            return False, f"Gold kurang! Butuh {self.POTION_COST_GOLD}G (saat ini {self.gold}G)."
        self.gold -= self.POTION_COST_GOLD
        if player is not None:
            player.persistent_potions = int(getattr(player, "persistent_potions", 0)) + 1
        return True, f"Beli 1 Health Potion (-{self.POTION_COST_GOLD}G). Ramuan Bolu: {getattr(player, 'persistent_potions', 1)}x."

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

    def get_summary_snapshot(self) -> Dict[str, Any]:
        return {
            "gold": self.gold,
            "warehouse_total": self.total_warehouse_count(),
            "display_total": self.total_display_count(),
            "warehouse_stock": dict(self.warehouse_stock),
            "display_stock": dict(self.display_stock),
            "hired_cashier": self.hired_cashier,
            "hired_stocker": self.hired_stocker,
            "total_items_sold": self.total_items_sold,
            "total_gross_revenue": self.total_gross_revenue,
            "total_commission_paid": self.total_commission_paid,
        }
