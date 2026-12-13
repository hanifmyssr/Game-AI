"""Katalog Item Terpusat (ui/items + Icons) untuk Loot Battle, Peti Harta, & Tas Inventaris."""

import os
import random
from typing import Any, Dict, List, Optional

from . import config

# Metadata bawaan untuk 7 item di assets/ui/items/
UI_ITEM_DEFS: Dict[str, Dict[str, Any]] = {
    "health_potion": {
        "id": "health_potion",
        "name": "Health Potion",
        "category": "Ramuan",
        "icon_path": "ui/items/health_potion.png",
        "atk_bonus": 0,
        "def_bonus": 0,
        "potions": 1,
        "heal_hp": 0,
        "base_price": 45,
        "badge": "+1 Ramuan Pertempuran",
        "badge_mini": "+1 POT",
        "stat_text": "+1 Ramuan (+25 HP)",
        "desc": "Ramuan pemulih HP instan untuk pertarungan.",
        "color": (65, 185, 105),
    },
    "mega_potion": {
        "id": "mega_potion",
        "name": "Mega Potion",
        "category": "Ramuan",
        "icon_path": "ui/items/mega_potion.png",
        "atk_bonus": 0,
        "def_bonus": 0,
        "potions": 1,
        "heal_hp": 50,
        "base_price": 75,
        "badge": "+50 HP & +1 Ramuan",
        "badge_mini": "+50 HP",
        "stat_text": "+50 HP & +1 Ramuan",
        "desc": "Ramuan sakti yang memulihkan 50 HP seketika dan menambah stok ramuan.",
        "color": (50, 175, 195),
    },
    "item_sword": {
        "id": "item_sword",
        "name": "Pedang Ksatria",
        "category": "Senjata",
        "icon_path": "ui/items/item_sword.png",
        "atk_bonus": 5,
        "def_bonus": 0,
        "potions": 0,
        "heal_hp": 0,
        "base_price": 85,
        "badge": "+5 ATK Bonus",
        "badge_mini": "+5 ATK",
        "stat_text": "+5 ATK",
        "desc": "Menempa kekuatan hero, meningkatkan damage serangan setiap giliran.",
        "color": (220, 115, 35),
    },
    "item_shield": {
        "id": "item_shield",
        "name": "Perisai Baja",
        "category": "Zirah",
        "icon_path": "ui/items/item_shield.png",
        "atk_bonus": 0,
        "def_bonus": 4,
        "potions": 0,
        "heal_hp": 0,
        "base_price": 90,
        "badge": "+4 DEF Flat",
        "badge_mini": "+4 DEF",
        "stat_text": "+4 DEF",
        "desc": "Pertahanan kokoh yang memangkas damage yang diterima dari musuh.",
        "color": (55, 135, 220),
    },
    "item_boots": {
        "id": "item_boots",
        "name": "Boots Lincah",
        "category": "Artefak",
        "icon_path": "ui/items/item_boots.png",
        "atk_bonus": 1,
        "def_bonus": 1,
        "potions": 0,
        "heal_hp": 0,
        "base_price": 80,
        "badge": "+1 ATK +1 DEF",
        "badge_mini": "SPD",
        "stat_text": "+1 ATK, +1 DEF (Lincah)",
        "desc": "Sepatu pengembara ringan yang meningkatkan kelincahan melangkah.",
        "color": (205, 155, 35),
    },
    "item_bow": {
        "id": "item_bow",
        "name": "Busur Pemburu",
        "category": "Senjata",
        "icon_path": "ui/items/item_bow.png",
        "atk_bonus": 4,
        "def_bonus": 0,
        "potions": 0,
        "heal_hp": 0,
        "base_price": 90,
        "badge": "+4 ATK Presisi",
        "badge_mini": "+4 ATK",
        "stat_text": "+4 ATK",
        "desc": "Senjata jarak jauh presisi tinggi untuk menembus pertahanan lawan.",
        "color": (110, 175, 45),
    },
    "item_dagger": {
        "id": "item_dagger",
        "name": "Belati Bayangan",
        "category": "Senjata",
        "icon_path": "ui/items/item_dagger.png",
        "atk_bonus": 4,
        "def_bonus": 0,
        "potions": 0,
        "heal_hp": 0,
        "base_price": 100,
        "badge": "+4 ATK Crit",
        "badge_mini": "CRIT",
        "stat_text": "+4 ATK Kritikal",
        "desc": "Belati ringan mematikan dengan ketajaman menusuk titik lemah lawan.",
        "color": (175, 65, 205),
    },
}

# Metadata untuk semua 40 ikon di assets/Icons/Icons_01.png .. Icons_40.png
# Seluruh item dari folder Icons adalah barang koleksi / dagangan (TANPA efek stat tempur).
# Format: stem -> (name, category, price, desc, color)
_ICON_SPEC: Dict[str, tuple] = {
    "Icons_01": ("Tumpukan Koin Emas", "Koleksi", 95, "Tumpukan kepingan koin emas berkilau hasil temuan kuno.", (220, 170, 35)),
    "Icons_02": ("Peti Bunga Hutan", "Koleksi", 55, "Kotak kayu kecil penuh bunga putih liar dan dedaunan segar.", (115, 165, 80)),
    "Icons_03": ("Lempeng Giok Hijau", "Koleksi", 90, "Batu giok hijau persegi berkilau berbingkai biru keemasan.", (50, 175, 95)),
    "Icons_04": ("Pecahan Tembok Kuno", "Koleksi", 45, "Potongan batu bata abu-abu dan balok kayu dari reruntuhan tua.", (130, 135, 145)),
    "Icons_05": ("Panji Merah Tua", "Koleksi", 65, "Kain panji merah berlist emas yang tergantung di tiang kayu.", (195, 55, 55)),
    "Icons_06": ("Buah Pinus Hutan", "Koleksi", 40, "Buah pinus kering berwarna cokelat yang sering jatuh di hutan.", (155, 105, 65)),
    "Icons_07": ("Kunci Kristal Perak", "Koleksi", 110, "Kunci perak bercahaya dengan permata hijau di gagangnya.", (95, 195, 175)),
    "Icons_08": ("Jamur Ungu Mistis", "Koleksi", 60, "Jamur hutan bertudung ungu cerah yang tumbuh di tempat lembap.", (155, 85, 205)),
    "Icons_09": ("Kapak Perang Besi", "Koleksi", 88, "Kapak bermata baja tajam dengan gagang kayu kokoh.", (165, 115, 75)),
    "Icons_10": ("Botol Ramuan Gelap", "Koleksi", 70, "Botol kaca berisi cairan pekat misterius berikat pita merah.", (120, 90, 135)),
    "Icons_11": ("Bulu Burung Gelap", "Koleksi", 50, "Helai bulu burung biru tua yang halus dan ringan.", (85, 110, 150)),
    "Icons_12": ("Potongan Keju Emas", "Koleksi", 45, "Sepotong keju kuning berlubang yang harum dan menggugah selera.", (230, 185, 45)),
    "Icons_13": ("Jimat Kalung Bulu", "Koleksi", 75, "Kalung berhias bulu putih dengan siluet jubah pengembara.", (110, 110, 125)),
    "Icons_14": ("Batu Kerikil Sungai", "Koleksi", 35, "Kumpulan batu bulat abu-abu halus dari tepian sungai.", (135, 135, 140)),
    "Icons_15": ("Permata Amber Kuno", "Koleksi", 110, "Batu amber oval jingga keemasan yang memancarkan kilau hangat.", (215, 135, 35)),
    "Icons_16": ("Mutiara Putih Berkilau", "Koleksi", 115, "Butiran mutiara putih besar yang memantulkan cahaya lembut.", (185, 175, 165)),
    "Icons_17": ("Ekor Hewan Liar", "Koleksi", 48, "Ekor cokelat berbulu melengkung hasil temuan di alam liar.", (160, 105, 65)),
    "Icons_18": ("Kumbang Kulit Kayu", "Koleksi", 52, "Serangga cokelat bercangkang keras yang biasa hidup di pepohonan.", (145, 95, 55)),
    "Icons_19": ("Daging Segar", "Koleksi", 55, "Potongan daging merah segar berlemak untuk bekal perjalanan.", (200, 60, 70)),
    "Icons_20": ("Tanduk Kulit Berjahit", "Koleksi", 68, "Tanduk melengkung berbalut kulit abu-abu dengan jahitan rapi.", (125, 120, 115)),
    "Icons_21": ("Perisai Baja Penjaga", "Koleksi", 95, "Perisai baja abu-abu kokoh berikat pelat perunggu di tengahnya.", (135, 145, 160)),
    "Icons_22": ("Orb Kristal Merah", "Koleksi", 125, "Bola kristal merah mengilap yang memancarkan percikan cahaya.", (215, 55, 75)),
    "Icons_23": ("Gagang Pedang Patah", "Koleksi", 58, "Sisa gagang dan pelindung pedang tua yang bilahnya telah patah.", (150, 125, 95)),
    "Icons_24": ("Ikan Koi Merah Putih", "Koleksi", 72, "Ikan hias bercorak merah dan putih cerah dari kolam desa.", (215, 75, 65)),
    "Icons_25": ("Gulungan Kain Tenun", "Koleksi", 60, "Gulungan kain abu-abu tebal yang rapi untuk bahan kerajinan.", (145, 135, 130)),
    "Icons_26": ("Liontin Safir Mistis", "Koleksi", 115, "Liontin batu safir biru jernih berbingkai perak mengilap.", (65, 135, 225)),
    "Icons_27": ("Kartu Domino Merah", "Koleksi", 45, "Kepingan permainan domino putih bertitik merah koleksi kedai.", (190, 70, 70)),
    "Icons_28": ("Surat Bersegel Lilin", "Koleksi", 62, "Amplop surat perkamen terlipat rapi dengan segel lilin merah.", (185, 85, 75)),
    "Icons_29": ("Gulungan Mantra Kuno", "Koleksi", 80, "Naskah perkamen bertuliskan aksara kuno peninggalan sarjana.", (175, 145, 95)),
    "Icons_30": ("Eliksir Biru Murni", "Koleksi", 70, "Tabung kaca bertutup emas berisi cairan biru jernih.", (65, 165, 225)),
    "Icons_31": ("Bom Bundar Besi", "Koleksi", 78, "Bola besi hitam pekat lengkap dengan sumbu bakar di atasnya.", (85, 95, 120)),
    "Icons_32": ("Gasing Kayu Emas", "Koleksi", 52, "Mainan gasing kayu bulat berwarna emas dengan poros runcing.", (210, 165, 45)),
    "Icons_33": ("Kotak Mesin Listrik", "Koleksi", 105, "Perangkat logam biru unik dengan percikan listrik kuning di atasnya.", (70, 130, 210)),
    "Icons_34": ("Kunci Pas Kuning", "Koleksi", 64, "Perkakas kunci pas berwarna kuning untuk memperbaiki mesin.", (215, 165, 40)),
    "Icons_35": ("Botol Kaca Bening", "Koleksi", 42, "Botol kaca bening bersumbat gabus yang masih kosong dan bersih.", (165, 170, 175)),
    "Icons_36": ("Bongkahan Bijih Merah", "Koleksi", 85, "Gumpalan mineral merah pekat bertekstur kasar dari gua dalam.", (205, 55, 75)),
    "Icons_37": ("Gumpalan Awan Putih", "Koleksi", 66, "Gumpalan putih lembut menyerupai awan atau kapas halus.", (145, 165, 185)),
    "Icons_38": ("Sosis Asap", "Koleksi", 48, "Sosis asap cokelat kemerahan yang gurih sebagai bekal petualang.", (155, 80, 75)),
    "Icons_39": ("Kalung Sabuk Merah", "Koleksi", 65, "Sabuk kulit merah cerah dilengkapi gesper logam abu-abu.", (205, 60, 70)),
    "Icons_40": ("Helm Ksatria Bertanduk", "Koleksi", 105, "Helm besi berhias garis emas dan sepasang tanduk putih.", (185, 145, 50)),
}

_CATALOG_CACHE: Optional[Dict[str, Dict[str, Any]]] = None


def _build_badge_strings(atk: int, defense: int, potions: int, heal_hp: int) -> tuple:
    parts = []
    if atk > 0:
        parts.append(f"+{atk} ATK")
    if defense > 0:
        parts.append(f"+{defense} DEF")
    if potions > 0:
        parts.append(f"+{potions} Pot")
    if heal_hp > 0:
        parts.append(f"+{heal_hp} HP")
    stat_text = ", ".join(parts) if parts else "Artefak Koleksi"
    if atk > 0 and defense == 0:
        mini = f"+{atk} ATK"
    elif defense > 0 and atk == 0:
        mini = f"+{defense} DEF"
    elif atk > 0 and defense > 0:
        mini = f"+{atk}A/{defense}D"
    elif potions > 0:
        mini = f"+{potions} POT"
    elif heal_hp > 0:
        mini = f"+{heal_hp} HP"
    else:
        mini = "ITEM"
    return stat_text, mini


def get_full_item_catalog(force_reload: bool = False) -> Dict[str, Dict[str, Any]]:
    """Mengembalikan kamus lengkap semua item dari assets/ui/items dan assets/Icons."""
    global _CATALOG_CACHE
    if _CATALOG_CACHE is not None and not force_reload:
        return _CATALOG_CACHE

    catalog: Dict[str, Dict[str, Any]] = {}

    # 1. Semua item dari assets/ui/items/
    ui_items_dir = os.path.join(config.ASSET_DIR, "ui", "items")
    for item_id, meta in UI_ITEM_DEFS.items():
        catalog[item_id] = dict(meta)
    if os.path.isdir(ui_items_dir):
        for fn in sorted(os.listdir(ui_items_dir)):
            if not fn.lower().endswith(".png"):
                continue
            stem = os.path.splitext(fn)[0]
            if stem not in catalog:
                catalog[stem] = {
                    "id": stem,
                    "name": stem.replace("item_", "").replace("_", " ").title(),
                    "category": "Artefak",
                    "icon_path": f"ui/items/{fn}",
                    "atk_bonus": 2,
                    "def_bonus": 1,
                    "potions": 0,
                    "heal_hp": 0,
                    "base_price": 75,
                    "badge": "+2 ATK, +1 DEF",
                    "badge_mini": "+2A/1D",
                    "stat_text": "+2 ATK, +1 DEF",
                    "desc": f"Item petualangan langka ({stem}).",
                    "color": (205, 155, 45),
                }

    # 2. Semua item dari assets/Icons/ (tanpa efek stat tempur; murni koleksi / barang dagangan)
    icons_dir = os.path.join(config.ASSET_DIR, "Icons")
    if os.path.isdir(icons_dir):
        for fn in sorted(os.listdir(icons_dir)):
            if not fn.lower().endswith(".png"):
                continue
            stem = os.path.splitext(fn)[0]
            item_id = stem.lower()  # mis. "icons_01" .. "icons_40"
            spec = _ICON_SPEC.get(stem)
            if spec:
                name, cat, price, desc, col = spec
            else:
                name = f"Koleksi {stem.replace('_', ' ').title()}"
                cat, price = "Koleksi", 60
                desc = f"Barang koleksi unik ({fn})."
                col = (195, 145, 55)
            catalog[item_id] = {
                "id": item_id,
                "name": name,
                "category": cat,
                "icon_path": f"Icons/{fn}",
                "atk_bonus": 0,
                "def_bonus": 0,
                "potions": 0,
                "heal_hp": 0,
                "base_price": price,
                "badge": f"Koleksi ({price}G)",
                "badge_mini": f"{price}G",
                "stat_text": f"Barang Koleksi ({price}G)",
                "desc": desc,
                "color": col,
            }

    _CATALOG_CACHE = catalog
    return catalog


def get_all_loot_item_ids() -> List[str]:
    """Mengembalikan seluruh ID item yang tersedia sebagai loot acak (ui/items + Icons)."""
    return list(get_full_item_catalog().keys())


def pick_random_loot_item_id(exclude: Optional[List[str]] = None) -> str:
    """Memilih 1 ID item secara acak dari seluruh pool ui/items + Icons."""
    pool = get_all_loot_item_ids()
    if exclude:
        ex_set = set(exclude)
        filtered = [k for k in pool if k not in ex_set]
        if filtered:
            pool = filtered
    return random.choice(pool) if pool else "health_potion"


def get_item_meta(raw_key: str) -> Dict[str, Any]:
    """Mencari metadata item berdasarkan ID atau nama item."""
    catalog = get_full_item_catalog()
    if not raw_key:
        return dict(catalog.get("health_potion", {}))

    key_str = str(raw_key).strip()
    low = key_str.lower()
    if key_str in catalog:
        return dict(catalog[key_str])
    if low in catalog:
        return dict(catalog[low])

    # Cocokkan berdasarkan nama tampilan (misal: "Pedang Ksatria Oyen", "Kapak Perang Besi")
    for meta in catalog.values():
        if meta["name"].lower() == low:
            return dict(meta)

    # Alias legacy battle spoils
    legacy_map = {
        "pedang ksatria oyen": "item_sword",
        "busur presisi kuro": "item_bow",
        "belati bayangan kage": "item_dagger",
        "tongkat sihir shiro": "mega_potion",
        "perisai tempur kucing": "item_shield",
        "relik ikan emas": "mega_potion",
    }
    if low in legacy_map and legacy_map[low] in catalog:
        m = dict(catalog[legacy_map[low]])
        m["name"] = key_str
        return m

    return {
        "id": low,
        "name": key_str.replace("item_", "").replace("_", " ").title(),
        "category": "Artefak",
        "icon_path": "",
        "atk_bonus": 0,
        "def_bonus": 0,
        "potions": 0,
        "heal_hp": 0,
        "base_price": 60,
        "badge": "Item Petualangan",
        "badge_mini": "ITEM",
        "stat_text": "Item Petualangan",
        "desc": f"Item {key_str} dalam tas inventaris.",
        "color": (205, 160, 55),
    }


def apply_item_effect_to_player(player: Any, item_id: str) -> Dict[str, Any]:
    """Menerapkan efek stat item (ATK/DEF/HP/Potion) ke objek Player."""
    meta = get_item_meta(item_id)
    if not player:
        return meta
    atk_b = int(meta.get("atk_bonus", 0))
    def_b = int(meta.get("def_bonus", 0))
    pots = int(meta.get("potions", 0))
    heal = int(meta.get("heal_hp", 0))

    if atk_b:
        player.atk_bonus = int(getattr(player, "atk_bonus", 0)) + atk_b
    if def_b:
        player.def_bonus = int(getattr(player, "def_bonus", 0)) + def_b
    if pots:
        player.persistent_potions = int(getattr(player, "persistent_potions", 0)) + pots
    if heal:
        max_hp = getattr(config, "MAX_HP", 100)
        player.persistent_hp = min(max_hp, int(getattr(player, "persistent_hp", max_hp)) + heal)
    return meta
