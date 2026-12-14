"""ShopMultiAgentCoordinator (Materi 11): Sistem Multi-Agent Operasi Warung Bolu.

Mencakup:
- CashierAgent (melayani 1-2 pelanggan, RAG katalog, hitung komisi kontrak)
- StockerAgent (A* Pathfinding Gudang <-> Etalase, isi rak)
- MessageBoard & TaskLedger (komunikasi asinkron Kasir <-> Tukang Stok)
- Simulasi background (tetap berjalan saat Bolu bertualang di world map)
"""

import os
import random
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from ..core import config
from ..world.shop_npc_entity import ShopNPCEntity


class ShopMultiAgentCoordinator:
    """Orkestrator Multi-Agent System untuk Warung Senjata & Artefak."""

    # init mas, materi 11, message board, task ledger, orchestrator
    # Menyiapkan papan pesan bersama (`message_board`), papan tugas (`task_ledger`), entitas staf, dan status awal toko.
    # Dipanggil di `game/app.py` saat game mulai untuk membuat `app.shop_mas`.
    # Menginisialisasi sistem Multi-Agent Warung dalam mode awal `OFFLINE_MANUAL` sebelum Mandor Kiki direkrut.
    def __init__(self, app_ref: Any):
        self.app = app_ref
        self.message_board: List[Dict[str, Any]] = []
        self.task_ledger: List[Dict[str, Any]] = []
        self._task_seq = 0

        self.cashier_entity: Optional[ShopNPCEntity] = None
        self.stocker_entity: Optional[ShopNPCEntity] = None
        self.orchestrator_entity: Optional[ShopNPCEntity] = None
        self.active_customers: List[Dict[str, Any]] = []
        self._customer_cursor = 0

        self.stocker_state = "IDLE"  # IDLE, PICKING, TO_SHELF, PLACING, TO_STORAGE
        self.stocker_target_item: Optional[str] = None
        self.stocker_active_task_id: Optional[str] = None
        self.stocker_timer: float = 0.0
        self.orchestrator_state = "OFFLINE_MANUAL"  # OFFLINE_MANUAL, MONITORING, DISPATCH_STOCKER, DISPATCH_CASHIER, COORDINATING
        self.last_orchestrator_decision = "Mandor Kiki belum direkrut. Rekrut via [C] setelah ada >=1 staf (Restock manual via Tab 8)."
        self.orchestrator_pulse_timer: float = 0.0
        self._shelf_idx = 0

        self._bg_timer = 0.0
        self._customer_spawn_timer = 2.0
        self._service_cooldown = 0.0
        self.last_rag_pitch: str = ""
        self.shop_fx_popups: List[Dict[str, Any]] = []

    # mandor kiki, sprite orchestrator, entitas orchestrator
    # Membuat entitas visual Mandor Kiki (Orchestrator) di dalam peta toko dengan sprite khusus atau fallback.
    # Dipanggil oleh `spawn_staff()` di `game/agents/shop_mas.py` saat kontrak Orchestrator disahkan.
    # Karakter Mandor Kiki berlencana emas `ORCHESTRATOR` muncul di pos `(8,5)` dalam warung.
    def _ensure_orchestrator_entity(self, contract: Optional[Dict[str, Any]] = None) -> None:
        smap = getattr(self.app, "shop_map", None)
        if not smap:
            return
        poi = self._shop_poi()
        spot = tuple(poi.get("orchestrator_spot", (8, 5)))
        custom_dir = os.path.join(config.ASSET_DIR, "characters", "shop_orchestrator")
        default_dir = (
            "characters/shop_orchestrator"
            if os.path.isdir(custom_dir)
            else "characters/shop_candidates/Pixel_Merchant_Adventure_Sprite_Sheet_frames"
        )
        npc_id = contract.get("npc_id", "kiki") if contract else "mandor_orchestrator"
        npc_name = contract.get("name", "Mandor Kiki") if contract else "Mandor Kiki"
        rel_dir = default_dir if os.path.isdir(custom_dir) else (contract.get("sprite_dir", default_dir) if contract else default_dir)
        ent = ShopNPCEntity(
            npc_id=npc_id,
            name=npc_name,
            role_label="Orchestrator",
            map_data=smap,
            spawn_grid=spot,
            sprite_rel_dir=rel_dir,
            kind="ORCHESTRATOR",
        )
        ent.set_speech("Memantau stok & antrean...", 4.0)
        self.orchestrator_entity = ent

    # status orchestrator, diagram orkestrasi, bubble mandor
    # Memperbarui label status, teks keputusan terakhir, dan bubble chat Mandor Kiki untuk tampilan diagram orkestrasi.
    # Dipanggil dari `request_restock()`, `_begin_serving_customer()`, `_finalize_bargain_customer()`, dan `_finalize_serving_customer()` di `shop_mas.py`.
    # Diagram orkestrasi di Tab 9 ikut menyala dan bubble Mandor Kiki menampilkan ringkasan aktivitas toko.
    def _set_orchestrator_event(self, state: str, decision: str, bubble: Optional[str] = None) -> None:
        if not self.orchestrator_entity:
            return
        self.orchestrator_state = state
        self.last_orchestrator_decision = decision
        self.orchestrator_pulse_timer = 2.6
        self.orchestrator_entity.set_speech(bubble or decision[:58], 3.8)

    # reset mas, reset toko, offline_manual
    # Menghapus seluruh entitas staf, pelanggan aktif, antrean tugas, dan log pesan saat sesi diulang.
    # Dipanggil dari `App.reset_game_state()` di `game/app.py` atau pengujian di `scratch/verify_shop_m10_m11.py`.
    # Warung kembali kosong dan status kembali ke `OFFLINE_MANUAL` pada awal permainan baru.
    def reset(self) -> None:
        self.message_board = []
        self.task_ledger = []
        self._task_seq = 0
        self.cashier_entity = None
        self.stocker_entity = None
        self.orchestrator_entity = None
        self.active_customers = []
        self._customer_cursor = 0
        self.stocker_state = "IDLE"
        self.stocker_target_item = None
        self.stocker_target_table_idx = None
        self.stocker_active_task_id = None
        self.stocker_timer = 0.0
        self.orchestrator_state = "OFFLINE_MANUAL"
        self.last_orchestrator_decision = "Mandor Kiki belum direkrut. Rekrut via [C] setelah ada >=1 staf (Restock manual via Tab 8)."
        self.orchestrator_pulse_timer = 0.0
        self._bg_timer = 0.0
        self._customer_spawn_timer = 2.0
        self._service_cooldown = 0.0
        self.last_rag_pitch = ""
        self.shop_fx_popups = []

    def toggle_demo_mode(self) -> Tuple[bool, str]:
        """Mengaktifkan / menonaktifkan Mode Demo di Tab 11 (3 NPC otomatis bekerja + chest penuh item)."""
        econ = getattr(self.app, "shop_economy", None)
        pam = getattr(self.app, "persona_manager", None)
        if not econ or not pam:
            return False, "Sistem ekonomi atau persona belum siap."

        if not getattr(econ, "demo_mode_active", False):
            # Simpan snapshot sebelum demo agar dapat dikembalikan saat Mode Demo dimatikan
            econ._demo_snapshot = {
                "chests": {
                    cid: {
                        "unlocked": bool(st.get("unlocked", False)),
                        "items": list(st.get("items", [])),
                    }
                    for cid, st in econ.warehouse_chests_state.items()
                },
                "shop_is_open": bool(econ.shop_is_open),
                "shop_opened_today": bool(getattr(econ, "shop_opened_today", False)),
                "demo_hired": [],
            }

            demo_hired: List[Tuple[str, str]] = []
            for role, default_id in (("KASIR", "sari"), ("STOK", "bram"), ("ORCHESTRATOR", "kiki")):
                ok, contract = pam.force_recruit_for_demo(default_id, role=role)
                if ok and contract:
                    demo_hired.append((default_id, role))
            econ._demo_snapshot["demo_hired"] = demo_hired

            # Pastikan entitas staf yang sudah direkrut sebelumnya juga ter-spawn
            if econ.hired_cashier and not self.cashier_entity:
                self.spawn_staff("KASIR", econ.hired_cashier)
            if econ.hired_stocker and not self.stocker_entity:
                self.spawn_staff("STOK", econ.hired_stocker)
            if getattr(econ, "hired_orchestrator", None) and not self.orchestrator_entity:
                self.spawn_staff("ORCHESTRATOR", econ.hired_orchestrator)

            added = econ.fill_all_warehouse_chests_full()
            econ.shop_is_open = True
            econ.shop_opened_today = True
            econ.demo_mode_active = True

            self.request_restock(silent_if_pending=True)
            self._set_orchestrator_event(
                "DISPATCH_STOCKER",
                "Mode Demo AKTIF: 3 NPC bekerja & seluruh peti gudang terisi penuh!",
                "Mode Demo aktif! Ayo kerja!",
            )
            self.post_message(
                "Sistem",
                "Semua",
                "DEMO_ON",
                f"Mode Demo aktif: 3 NPC bekerja & +{added} item memenuhi peti gudang.",
            )
            return True, f"Mode Demo AKTIF! 3 NPC bekerja & peti gudang penuh ({econ.total_warehouse_count()} item)."

        # Nonaktifkan Mode Demo dan kembalikan state sebelum demo
        snap = getattr(econ, "_demo_snapshot", None) or {}
        for cid, cdata in snap.get("chests", {}).items():
            st = econ.warehouse_chests_state.get(cid)
            if st:
                st["unlocked"] = bool(cdata.get("unlocked", cid == "storage_vault"))
                cap = int(st.get("capacity", econ.WAREHOUSE_CHEST_BASE_CAP))
                st["items"] = list(cdata.get("items", []))[:cap]
        econ._rebuild_warehouse_stock_from_chests()

        for nid, role in snap.get("demo_hired", []):
            pam.unrecruit_for_demo(nid, role=role)
            if role == "KASIR":
                self.cashier_entity = None
            elif role == "STOK":
                self.stocker_entity = None
                self.stocker_state = "IDLE"
                self.stocker_target_item = None
                self.stocker_active_task_id = None
            elif role == "ORCHESTRATOR":
                self.orchestrator_entity = None
                self.orchestrator_state = "OFFLINE_MANUAL"
                self.last_orchestrator_decision = (
                    "Mandor Kiki belum direkrut. Rekrut via [C] setelah ada >=1 staf (Restock manual via Tab 8)."
                )

        econ.shop_is_open = bool(snap.get("shop_is_open", False))
        econ.shop_opened_today = bool(snap.get("shop_opened_today", False))
        econ.demo_mode_active = False
        econ._demo_snapshot = None
        self.post_message("Sistem", "Semua", "DEMO_OFF", "Mode Demo dinonaktifkan, kondisi awal dipulihkan.")
        return False, "Mode Demo NONAKTIF."

    def spawn_fx_popup(
        self,
        pos: Tuple[int, int],
        text: str,
        icon_path: str = "ui/shop_icons/coin/a_shining_gold_coin_with_a_cat/rotations/south.png",
        color: Tuple[int, int, int] = (255, 225, 85),
        duration: float = 2.2,
    ) -> None:
        self.shop_fx_popups.append(
            {
                "pos": tuple(pos),
                "text": text,
                "icon_path": icon_path,
                "color": color,
                "elapsed": 0.0,
                "duration": duration,
            }
        )

    # message board, log komunikasi agen, kirim pesan agen
    # Mencatat satu pesan komunikasi antar agen ke `message_board` (dibatasi 30 pesan terbaru).
    # Dipanggil di seluruh alur `shop_mas.py` saat staf direkrut, restok dimulai/selesai, pembeli menawar, atau transaksi selesai.
    # Daftar log komunikasi antar agen tampil secara real-time di bagian Message Board pada Tab 9.
    def post_message(self, sender: str, receiver: str, msg_type: str, summary: str) -> None:
        self.message_board.insert(
            0,
            {
                "sender": sender,
                "receiver": receiver,
                "type": msg_type,
                "summary": summary,
                "time": time.strftime("%H:%M:%S"),
            },
        )
        if len(self.message_board) > 30:
            self.message_board = self.message_board[:30]

    def _shop_poi(self) -> Dict[str, Any]:
        smap = getattr(self.app, "shop_map", None)
        return getattr(smap, "shop_poi", {}) if smap else {}

    # spawn staf, kasir, tukang stok, orchestrator
    # Memunculkan entitas staf baru (`KASIR`, `STOK`, atau `ORCHESTRATOR`) di titik kerjanya di interior toko.
    # Dipanggil dari `App.on_npc_recruited()` di `game/app.py` segera setelah `PersonaAgentManager.recruit_npc()` berhasil.
    # NPC yang baru direkrut langsung berpindah bertugas ke dalam warung sesuai perannya.
    def spawn_staff(self, role: str, contract: Dict[str, Any]) -> None:
        smap = getattr(self.app, "shop_map", None)
        if not smap:
            return
        poi = self._shop_poi()
        if role == "KASIR":
            spot = tuple(poi.get("cashier_spot", (17, 6)))
            ent = ShopNPCEntity(
                npc_id=contract["npc_id"],
                name=contract["name"],
                role_label=f"Kasir ({int(round(contract['commission']*100))}%)",
                map_data=smap,
                spawn_grid=spot,
                sprite_rel_dir=contract["sprite_dir"],
                kind="CASHIER",
            )
            ent.set_speech("Siap melayani pelanggan!", 5.0)
            self.cashier_entity = ent
            self.post_message("Sistem", contract["name"], "HIRED", f"{contract['name']} bertugas sebagai Agen Kasir.")
        elif role == "ORCHESTRATOR":
            self._ensure_orchestrator_entity(contract)
            self.orchestrator_state = "MONITORING"
            self.last_orchestrator_decision = f"{contract['name']} aktif! Auto-restock TaskLedger & simulasi background menyala."
            self.post_message("Sistem", contract["name"], "HIRED", f"{contract['name']} bertugas sebagai Orchestrator Warung.")
        else:
            spot = tuple(poi.get("storage_point", (8, 4)))
            ent = ShopNPCEntity(
                npc_id=contract["npc_id"],
                name=contract["name"],
                role_label="Tukang Stok",
                map_data=smap,
                spawn_grid=spot,
                sprite_rel_dir=contract["sprite_dir"],
                kind="STOCKER",
            )
            ent.set_speech("Siap memindahkan stok!", 5.0)
            self.stocker_entity = ent
            self.post_message("Sistem", contract["name"], "HIRED", f"{contract['name']} bertugas sebagai Agen Tukang Stok.")

    # task ledger, request restock, tsk, auto-restock
    # Membuat tugas restok baru (`TSK-XX`) berstatus `PENDING` di `task_ledger` (maks 20 entri) untuk Tukang Stok.
    # Dipanggil otomatis saat Mandor Kiki aktif atau manual lewat tombol `Picu Restock A*` di Tab 9 (`tab_multi_agent.py`) dan Peti Gudang `[E]`.
    # Memicu Tukang Stok bergerak dari gudang ke meja etalase tanpa menimbulkan tugas ganda.
    def request_restock(self, preferred_item_id: Optional[str] = None, silent_if_pending: bool = True) -> Optional[str]:
        econ = getattr(self.app, "shop_economy", None)
        if not econ or not self.stocker_entity or econ.hired_stocker is None:
            return None
        if econ.total_warehouse_count() <= 0:
            return None
        if econ.total_display_count() >= econ.get_max_display_slots():
            return None
        if silent_if_pending and any(t["status"] in ("PENDING", "IN_PROGRESS") for t in self.task_ledger):
            return None

        iid = preferred_item_id
        if not iid or econ.warehouse_stock.get(iid, 0) <= 0:
            avail = [k for k, v in econ.warehouse_stock.items() if v > 0]
            if not avail:
                return None
            iid = avail[0]

        info = econ.get_item_info(iid)
        item_name = info["name"] if info else iid
        self._task_seq += 1
        tid = f"TSK-{self._task_seq:02d}"
        cashier_name = self.cashier_entity.name if self.cashier_entity else "Kasir"
        stocker_name = self.stocker_entity.name if self.stocker_entity else "Tukang Stok"

        self.task_ledger.insert(
            0,
            {
                "task_id": tid,
                "item_id": iid,
                "item_name": item_name,
                "assigned_to": stocker_name,
                "status": "PENDING",
            },
        )
        if len(self.task_ledger) > 20:
            self.task_ledger = self.task_ledger[:20]

        requester_name = (
            self.orchestrator_entity.name
            if (getattr(econ, "hired_orchestrator", None) and self.orchestrator_entity)
            else cashier_name
        )
        self.post_message(
            requester_name,
            stocker_name,
            "RESTOCK_REQUEST",
            f"Stok {item_name} di etalase perlu diisi dari gudang!",
        )
        if self.cashier_entity:
            self.cashier_entity.set_speech(f"Tolong restock {item_name}!", 4.0)
        self._set_orchestrator_event(
            "DISPATCH_STOCKER",
            f"Buat {tid}: tugaskan {stocker_name} ambil {item_name} (A*).",
            bubble=f"Tugas {tid}: isi {item_name}!",
        )
        return tid

    def _next_customer_profile(self) -> Optional[Dict[str, Any]]:
        pam = getattr(self.app, "persona_manager", None)
        profs = getattr(pam, "customer_profiles", []) if pam else []
        if not profs:
            return None
        econ = getattr(self.app, "shop_economy", None)
        if econ and econ.get_cashier_stats().get("vip_boost") and (self._customer_cursor % 2 == 1):
            vips = [p for p in profs if p.get("is_special_llm")]
            if vips:
                prof = vips[(self._customer_cursor // 2) % len(vips)]
                self._customer_cursor += 1
                return prof
        prof = profs[self._customer_cursor % len(profs)]
        self._customer_cursor += 1
        return prof

    # intensi pelanggan, window_shop, bargain, direct, haggle_chance
    # Menentukan maksud kunjungan seorang pelanggan (`WINDOW_SHOP` 25%, `BARGAIN` 35%-55% dari `haggle_chance`, sisanya `DIRECT`).
    # Dipanggil oleh `_create_customer_record()` di `game/agents/shop_mas.py` ketika pelanggan baru masuk warung.
    # Membuat perilaku pelanggan bervariasi antara hanya melihat-lihat, menawar harga, atau langsung membeli.
    def _choose_visit_intent(self, prof: Dict[str, Any], intent_override: Optional[str] = None) -> str:
        if intent_override in ("WINDOW_SHOP", "BARGAIN", "DIRECT"):
            return intent_override
        haggle_chance = float(prof.get("haggle_chance", 0.45))
        bargain_span = min(0.55, max(0.35, haggle_chance * 0.78))
        roll = random.random()
        if roll < 0.25:
            return "WINDOW_SHOP"
        if roll < 0.25 + bargain_span:
            return "BARGAIN"
        return "DIRECT"

    def _create_customer_record(
        self,
        ent: ShopNPCEntity,
        prof: Dict[str, Any],
        shelf_target: Tuple[int, int],
        unlocked_shelves: List[Tuple[int, int]],
        intent_override: Optional[str] = None,
        budget_override: Optional[int] = None,
    ) -> Dict[str, Any]:
        intent = self._choose_visit_intent(prof, intent_override=intent_override)
        browse_left = 2 if (intent == "WINDOW_SHOP" and len(unlocked_shelves) > 1) else 1
        return {
            "entity": ent,
            "profile": prof,
            "state": "TO_SHELF",
            "target": shelf_target,
            "phase_timer": 0.0,
            "visit_intent": intent,
            "browse_left": browse_left,
            "chosen_id": None,
            "base_price": 0,
            "buyer_offer": 0,
            "buyer_max_budget": 0,
            "budget_override": budget_override,
            "offer_msg": "",
            "haggle_res": None,
            "llm_pitch_res": None,
        }

    def _send_customer_to_exit(self, cust: Dict[str, Any]) -> None:
        econ = getattr(self.app, "shop_economy", None)
        if econ and hasattr(econ, "unreserve_display_slot"):
            econ.unreserve_display_slot(cust["entity"].npc_id)
        cust["state"] = "LEAVING"
        exit_door = tuple(self._shop_poi().get("exit_door", (8, 14)))
        cust["entity"].set_target_grid(exit_door)

    def _spawn_customer_if_needed(self) -> None:
        econ = getattr(self.app, "shop_economy", None)
        smap = getattr(self.app, "shop_map", None)
        # Pelanggan hanya masuk jika toko sedang BUKA (Moonlighter Open/Close)
        if not econ or not smap or not getattr(econ, "shop_is_open", False) or len(self.active_customers) >= 1:
            return
        prof = self._next_customer_profile()
        if not prof:
            return
        # Hindari duplikat jika pelanggan ini sedang berada di toko atau sedang menuju pintu
        if any(c["profile"]["id"] == prof["id"] for c in self.active_customers):
            return
        w_cust = getattr(self.app, "world_shop_customers", {}).get(prof["id"])
        if w_cust and w_cust.visible:
            w_cust.visible = False
            w_cust.in_shop = True
            w_cust.heading_to_shop = False
            w_cust.path = []
        poi = self._shop_poi()
        entry = tuple(poi.get("exit_door", (8, 14)))
        shelves = [tuple(p) for p in poi.get("display_shelves", [[5, 10], [11, 10], [11, 5]])]
        unlocked_shelves = shelves[: max(1, econ.get_unlocked_table_count())]
        shelf_target = unlocked_shelves[self._shelf_idx % len(unlocked_shelves)]
        self._shelf_idx += 1

        ent = ShopNPCEntity(
            npc_id=prof["id"],
            name=prof["name"],
            role_label=prof["title"],
            map_data=smap,
            spawn_grid=entry,
            sprite_rel_dir=prof["sprite_dir"],
            kind="CUSTOMER",
        )
        ent.set_target_grid(shelf_target)
        ent.set_speech("Melihat meja etalase...", 3.5)
        self.active_customers.append(self._create_customer_record(ent, prof, shelf_target, unlocked_shelves))

    def customer_enter_from_world(
        self,
        customer_id: str,
        intent_override: Optional[str] = None,
        budget_override: Optional[int] = None,
    ) -> bool:
        """Memindahkan pelanggan yang masuk lewat pintu Warung di world map ke interior shop_map (1 orang bergantian)."""
        smap = getattr(self.app, "shop_map", None)
        econ = getattr(self.app, "shop_economy", None)
        if not smap or (econ and not getattr(econ, "shop_is_open", False)) or len(self.active_customers) >= 1:
            return False
        if any(c["profile"]["id"] == customer_id for c in self.active_customers):
            return False
        pam = getattr(self.app, "persona_manager", None)
        profs = getattr(pam, "customer_profiles", []) if pam else []
        prof = next((p for p in profs if p["id"] == customer_id), None)
        if not prof:
            return False

        poi = self._shop_poi()
        entry = tuple(poi.get("exit_door", (8, 14)))
        shelves = [tuple(p) for p in poi.get("display_shelves", [[5, 10], [11, 10], [11, 5]])]
        unlocked_shelves = shelves[: max(1, econ.get_unlocked_table_count())] if econ else shelves
        shelf_target = unlocked_shelves[self._shelf_idx % len(unlocked_shelves)]
        self._shelf_idx += 1

        ent = ShopNPCEntity(
            npc_id=prof["id"],
            name=prof["name"],
            role_label=prof["title"],
            map_data=smap,
            spawn_grid=entry,
            sprite_rel_dir=prof["sprite_dir"],
            kind="CUSTOMER",
        )
        ent.set_target_grid(shelf_target)
        ent.set_speech("Halo! Mau lihat barang dulu...", 4.0)
        self.active_customers.append(
            self._create_customer_record(
                ent,
                prof,
                shelf_target,
                unlocked_shelves,
                intent_override=intent_override,
                budget_override=budget_override,
            )
        )
        self.post_message(prof["name"], "Kasir", "CUSTOMER_ARRIVED", f"{prof['name']} masuk ke Warung menuju etalase.")
        return True

    def _return_customer_to_world(self, customer_id: str) -> None:
        """Mengembalikan pelanggan ke world map di depan pintu keluar setelah selesai belanja."""
        world_custs = getattr(self.app, "world_shop_customers", {})
        w_ent = world_custs.get(customer_id)
        if not w_ent:
            return
        wmap = getattr(self.app, "world_map", None)
        door_cfg = getattr(wmap, "world_shop_door", {"return": [15, 44]}) if wmap else {"return": [15, 44]}
        ret = tuple(door_cfg.get("return", (15, 44)))
        w_ent.teleport(ret)
        w_ent.visible = True
        w_ent.in_shop = False
        w_ent.heading_to_shop = False
        w_ent.shop_reentry_cooldown = 12.0
        w_ent.wander_timer = 0.05
        w_ent.set_speech("Baru keluar dari Warung Bolu!", 5.0)

    # fsm tukang stok, stocker a*, pathfinding toko, angkut barang
    # Menjalankan FSM (state machine) Tukang Stok: `IDLE -> PICKING -> TO_SHELF -> PLACING -> TO_STORAGE`.
    # Dipanggil setiap frame dari `update_in_shop()` di `game/agents/shop_mas.py` selama Bolu berada di dalam toko.
    # Tukang Stok mengambil barang dari gudang, berjalan dengan A* ke meja etalase, menaruh barang, lalu melapor selesai.
    def _process_stocker_fsm(self, dt: float) -> None:
        econ = getattr(self.app, "shop_economy", None)
        if not self.stocker_entity or not econ:
            return
        s_stats = econ.get_stocker_stats()
        self.stocker_entity.step_duration = float(s_stats["step_duration"])
        wait_sec = float(s_stats["wait_sec"])
        carry_cap = int(s_stats["carry"])
        self.stocker_entity.update(dt)
        poi = self._shop_poi()
        storage_pt = tuple(poi.get("storage_point", (2, 4)))
        shelves = [tuple(p) for p in poi.get("display_shelves", [[5, 10], [11, 10], [11, 5]])]
        unlocked_shelves = shelves[: max(1, econ.get_unlocked_table_count())]
        max_slots = econ.get_max_display_slots()

        if self.stocker_state == "IDLE":
            # Jika masih ada tunggakan gaji, pegawai stok mogok sementara sampai dilunasi
            if getattr(econ, "unpaid_wages", 0) > 0:
                if not self.stocker_entity.speech_bubble:
                    self.stocker_entity.set_speech(f"Menunggu pelunasan gaji ({econ.unpaid_wages}G)...", 3.0)
                return

            # Otomatis isi etalase hanya jika Manajer Toko (Orchestrator) sudah direkrut
            if econ.hired_orchestrator is not None and econ.total_display_count() < max_slots and econ.total_warehouse_count() > 0:
                self.request_restock(silent_if_pending=True)

            pending = next((t for t in reversed(self.task_ledger) if t["status"] == "PENDING"), None)
            if pending:
                pending["status"] = "IN_PROGRESS"
                self.stocker_active_task_id = pending["task_id"]
                self.stocker_target_item = pending["item_id"]
                self.stocker_timer = wait_sec
                self.stocker_entity.set_speech(f"Ambil {pending['item_name']} dari gudang...", 2.5)
                self.stocker_state = "PICKING"

        elif self.stocker_state == "PICKING":
            self.stocker_timer -= dt
            if self.stocker_timer <= 0:
                target_table = econ.get_next_empty_table_index()
                if econ.total_warehouse_count() <= 0 or target_table is None:
                    # Gudang kosong atau etalase penuh saat picking -> batalkan tugas agar tidak jalan kosong
                    if self.stocker_active_task_id:
                        for t in self.task_ledger:
                            if t["task_id"] == self.stocker_active_task_id:
                                t["status"] = "DONE"
                                break
                    self.stocker_state = "IDLE"
                    self.stocker_active_task_id = None
                    self.stocker_target_item = None
                    self.stocker_target_table_idx = None
                    return
                target_table = min(target_table, len(unlocked_shelves) - 1)
                self.stocker_target_table_idx = target_table
                shelf = unlocked_shelves[target_table]
                self.stocker_entity.set_target_grid(shelf)
                info = econ.get_item_info(self.stocker_target_item or "")
                iname = info["name"] if info else "barang"
                self.stocker_entity.set_speech(f"Antar {iname} ke Meja {target_table + 1}...", 4.5)
                self.stocker_state = "TO_SHELF"

        elif self.stocker_state == "TO_SHELF":
            # Jika meja tujuan terlanjur penuh saat di jalan (misal diisi manual), arahkan ke meja lain yang kosong
            t_idx = getattr(self, "stocker_target_table_idx", None)
            if t_idx is not None:
                t_start = t_idx * econ.MAX_ITEMS_PER_TABLE
                t_end = min(max_slots, t_start + econ.MAX_ITEMS_PER_TABLE)
                table_has_space = any(econ.display_slots[i] is None for i in range(t_start, t_end))
                if not table_has_space:
                    new_t = econ.get_next_empty_table_index()
                    if new_t is None or econ.total_warehouse_count() <= 0:
                        if self.stocker_active_task_id:
                            for t in self.task_ledger:
                                if t["task_id"] == self.stocker_active_task_id:
                                    t["status"] = "DONE"
                                    break
                        self.stocker_entity.set_target_grid(storage_pt)
                        self.stocker_state = "TO_STORAGE"
                        self.stocker_target_table_idx = None
                        return
                    new_t = min(new_t, len(unlocked_shelves) - 1)
                    self.stocker_target_table_idx = new_t
                    self.stocker_entity.set_target_grid(unlocked_shelves[new_t])
                    self.stocker_entity.set_speech(f"Meja penuh, pindah ke Meja {new_t + 1}...", 3.5)
                    return

            if not self.stocker_entity.moving and not self.stocker_entity.path:
                self.stocker_timer = wait_sec
                info = econ.get_item_info(self.stocker_target_item or "")
                iname = info["name"] if info else "barang"
                lbl_t = f"Meja {(t_idx + 1) if t_idx is not None else 1}"
                self.stocker_entity.set_speech(f"Menata {iname} di {lbl_t}...", 2.5)
                self.stocker_state = "PLACING"

        elif self.stocker_state == "PLACING":
            self.stocker_timer -= dt
            if self.stocker_timer <= 0:
                t_idx = getattr(self, "stocker_target_table_idx", None)
                moved_ids: List[str] = []
                first_id = econ.move_warehouse_to_display(
                    self.stocker_target_item, qty=1, preferred_table_idx=t_idx
                )
                if first_id:
                    moved_ids.append(first_id)
                while len(moved_ids) < carry_cap and econ.total_display_count() < max_slots and econ.total_warehouse_count() > 0:
                    nxt_id = econ.move_warehouse_to_display(None, qty=1, preferred_table_idx=t_idx)
                    if not nxt_id:
                        break
                    moved_ids.append(nxt_id)

                if self.stocker_active_task_id:
                    for t in self.task_ledger:
                        if t["task_id"] == self.stocker_active_task_id:
                            t["status"] = "DONE"
                            break
                if moved_ids:
                    info = econ.get_item_info(moved_ids[0])
                    iname = info["name"] if info else moved_ids[0]
                    cashier_name = self.cashier_entity.name if self.cashier_entity else "Kasir"
                    lbl_t = f"Meja {(t_idx + 1) if t_idx is not None else 1}"
                    if len(moved_ids) > 1:
                        msg_sum = f"{len(moved_ids)} barang ditata di {lbl_t} (Logistik Lv.{econ.get_upgrade_level('stocker_tier')})."
                    else:
                        msg_sum = f"{iname} sudah ditata di {lbl_t}."
                    report_to = (
                        self.orchestrator_entity.name
                        if (getattr(econ, "hired_orchestrator", None) and self.orchestrator_entity)
                        else cashier_name
                    )
                    self.post_message(
                        self.stocker_entity.name,
                        report_to,
                        "RESTOCK_DONE",
                        msg_sum,
                    )
                    self.stocker_entity.set_speech(f"+{len(moved_ids)} barang siap dijual!", 3.2)
                    self.spawn_fx_popup(
                        self.stocker_entity.grid,
                        f"+{len(moved_ids)} Etalase",
                        icon_path=info.get("icon_path", "Icons/Icons_23.png") if info else "Icons/Icons_23.png",
                        color=(120, 220, 255),
                        duration=1.8,
                    )
                self.stocker_entity.set_target_grid(storage_pt)
                self.stocker_state = "TO_STORAGE"

        elif self.stocker_state == "TO_STORAGE":
            if not self.stocker_entity.moving and not self.stocker_entity.path:
                self.stocker_state = "IDLE"
                self.stocker_active_task_id = None
                self.stocker_target_item = None
                self.stocker_target_table_idx = None

    # vip rag pitch, pelanggan vip, llm kasir
    # Memanggil LLM Kasir secara non-blocking di thread terpisah untuk membuat kalimat promosi RAG ke pelanggan VIP.
    # Dipanggil oleh `_begin_serving_customer()` saat pelanggan VIP (`is_special_llm`) memilih beli langsung di mode ONLINE.
    # Kasir mempromosikan barang memakai `lore_rag` dari `shop_catalog.json` dengan pengali harga yang dibatasi Harness.
    def _launch_special_llm_pitch(self, cust: Dict[str, Any], info: Dict[str, Any], base_price: int) -> None:
        """Memanggil LLM non-blocking untuk Special Customer agar Kasir melakukan negosiasi RAG."""
        pam = getattr(self.app, "persona_manager", None)
        econ = getattr(self.app, "shop_economy", None)
        if not pam or not getattr(pam, "llm", None) or pam.llm.mode != "ONLINE" or not pam.llm.has_api_key():
            return
        cashier_id = econ.hired_cashier.get("npc_id", "") if econ and econ.hired_cashier else ""
        model_id = pam.get_npc_model(cashier_id) if cashier_id else pam.llm.model_name
        prof = cust["profile"]
        max_r = float(prof.get("max_price_ratio", 1.25))
        sys_p = (
            f"Kamu adalah Kasir Warung Senjata & Artefak Bolu bernama {self.cashier_entity.name if self.cashier_entity else 'Kasir'}. "
            f"Tugas: promosikan barang ke {prof['name']} ({prof['title']}) memakai data RAG berikut (maks 18 kata). "
            f"Balas HANYA JSON: {{\"pitch\": \"...\", \"multiplier\": {max_r:.2f}}}"
        )
        usr_p = f"Barang: {info['name']} ({info['atk_stat']}), harga dasar {base_price}G. Lore RAG: {info['lore_rag']}"

        def _fb():
            return {"pitch": f"{info['name']} ({info['atk_stat']}): {info['lore_rag'][:55]}...", "multiplier": max_r}

        def _worker():
            res = pam.llm.run_sync(sys_p, usr_p, _fb, max_output_tokens=160, model_override=model_id)
            cust["llm_pitch_res"] = res

        threading.Thread(target=_worker, daemon=True).start()

    # offline haggle, fallback tawar menawar, titik tengah
    # Menghitung balasan tawar-menawar titik tengah secara deterministik saat mode OFFLINE atau LLM gagal/timeout.
    # Dipanggil oleh `_launch_a2a_haggle()` dan `_begin_bargain_counter()` di `game/agents/shop_mas.py`.
    # Negosiasi harga tetap berjalan rapi walau tanpa koneksi API.
    def _build_offline_haggle(
        self,
        info: Dict[str, Any],
        base_price: int,
        buyer_offer: int,
        prof: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Fallback utilitas harga saat OFFLINE atau LLM timeout agar tawar-menawar tetap berjalan."""
        min_floor = max(1, int(round(base_price * 0.85)))
        max_ceil = max(min_floor, int(round(base_price * float(prof.get("max_price_ratio", 1.15)))))
        if buyer_offer >= int(round(base_price * 0.90)):
            return {
                "decision": "ACCEPT",
                "counter_price": max(min_floor, buyer_offer),
                "reply": f"Boleh! {buyer_offer}G pas untuk {info['name']} ini.",
                "_provider": "Offline-Utility",
            }
        mid = int(round((base_price + buyer_offer) * 0.5))
        counter_p = max(min_floor, min(max_ceil, mid))
        lore = str(info.get("lore_rag", ""))[:46]
        return {
            "decision": "COUNTER",
            "counter_price": counter_p,
            "reply": f"{counter_p}G ya, {info['name']}: {lore}...",
            "_provider": "Offline-Utility",
        }

    # a2a haggle, negosiasi 2 ronde, pembeli vs kasir, harness harga
    # Menjalankan negosiasi Agent-to-Agent (A2A) 2 ronde di background thread antara LLM Pembeli dan LLM Kasir.
    # Dipanggil oleh `_begin_serving_customer()` di `shop_mas.py` ketika pelanggan berintensi `BARGAIN` tiba di meja kasir.
    # Pembeli mengajukan tawaran sesuai batas anggaran, lalu Kasir membalas dengan argumen RAG dan batas modal Harness.
    def _launch_a2a_haggle(
        self,
        cust: Dict[str, Any],
        info: Dict[str, Any],
        base_price: int,
        buyer_offer: int,
        buyer_max_budget: int,
    ) -> None:
        """Dialog A2A 2-ronde ringan: Pembeli mengajukan tawaran dinamis -> Kasir memberi counter-offer berbasis RAG."""
        pam = getattr(self.app, "persona_manager", None)
        econ = getattr(self.app, "shop_economy", None)
        prof = cust["profile"]
        if not pam or not getattr(pam, "llm", None) or pam.llm.mode != "ONLINE" or not pam.llm.has_api_key():
            cust["haggle_res"] = self._build_offline_haggle(info, base_price, buyer_offer, prof)
            return

        cashier_id = econ.hired_cashier.get("npc_id", "") if econ and econ.hired_cashier else ""
        cashier_name = self.cashier_entity.name if self.cashier_entity else "Kasir"
        cashier_model = pam.get_npc_model(cashier_id) if cashier_id else pam.llm.model_name
        buyer_model = str(prof.get("llm_model") or pam.llm.model_name)
        min_floor = max(1, int(round(base_price * 0.85)))
        max_ceil = max(min_floor, int(round(base_price * float(prof.get("max_price_ratio", 1.2)))))

        def _worker():
            # Ronde 1: Buyer LLM mengajukan tawaran pembuka sesuai kepribadian & max budget
            b_sys = (
                f"Kamu pembeli {prof['name']} ({prof['title']}) berkepribadian: {prof.get('personality', prof.get('dialogue_style', 'hemat'))}. "
                f"Tawar barang secara singkat (maks 16 kata). Balas HANYA JSON: "
                f"{{\"offer_price\": <int {max(1, int(base_price * 0.65))}..{buyer_max_budget}>, \"message\": \"...\"}}"
            )
            b_usr = f"Barang: {info['name']}, harga label {base_price}G. Anggaran maksimalmu: {buyer_max_budget}G."

            def _b_fb():
                return {"offer_price": buyer_offer, "message": f"Boleh kurang jadi {buyer_offer}G untuk {info['name']}?"}

            b_res = pam.llm.run_sync(b_sys, b_usr, _b_fb, max_output_tokens=130, model_override=buyer_model)
            try:
                raw_offer = int(b_res.get("offer_price", buyer_offer))
            except Exception:
                raw_offer = buyer_offer
            validated_offer = max(max(1, int(round(base_price * 0.65))), min(buyer_max_budget, raw_offer))
            cust["buyer_offer"] = validated_offer
            b_msg = str(b_res.get("message", "")).strip() or f"Boleh {validated_offer}G aja?"
            cust["offer_msg"] = b_msg[:80]
            if cust.get("state") == "BARGAIN_OFFER":
                cust["entity"].set_speech(f"Nawar {validated_offer}G: {b_msg}"[:82], 3.0)

            # Ronde 2: Cashier LLM membaca tawaran & RAG katalog lalu memberi counter-offer ber-guardrail Harness
            rag_docs = econ.retrieve_rag_context(info["name"], top_k=1) if econ else []
            rag_txt = rag_docs[0]["lore_rag"] if rag_docs else info.get("lore_rag", "")
            c_sys = (
                f"Kamu Kasir Warung Bolu bernama {cashier_name}. Jawab singkat (maks 18 kata) memakai argumen RAG. "
                f"Aturan modal: harga final harus >= {min_floor}G dan <= {max_ceil}G. "
                f"Balas HANYA JSON: {{\"decision\": \"ACCEPT|COUNTER|REJECT\", \"counter_price\": <int>, \"reply\": \"...\"}}"
            )
            c_usr = (
                f"Pembeli {prof['name']} menawar {validated_offer}G untuk {info['name']} "
                f"(harga label {base_price}G, {info['atk_stat']}). Lore RAG: {rag_txt}"
            )

            def _c_fb():
                return self._build_offline_haggle(info, base_price, validated_offer, prof)

            c_res = pam.llm.run_sync(c_sys, c_usr, _c_fb, max_output_tokens=160, model_override=cashier_model)
            dec = str(c_res.get("decision", "COUNTER")).upper()
            if dec not in ("ACCEPT", "COUNTER", "REJECT"):
                dec = "COUNTER"
            try:
                cp = int(c_res.get("counter_price", max(min_floor, validated_offer)))
            except Exception:
                cp = max(min_floor, validated_offer)
            cp = max(min_floor, min(max_ceil, cp))
            if dec == "ACCEPT" and validated_offer < min_floor:
                dec = "COUNTER"
                cp = min_floor
            elif dec == "ACCEPT":
                cp = max(min_floor, validated_offer)
            cust["haggle_res"] = {
                "decision": dec,
                "counter_price": cp,
                "reply": str(c_res.get("reply", "")).strip() or f"{cp}G sudah paling pas untuk kualitas {info['name']}.",
                "_provider": c_res.get("_provider", b_res.get("_provider", "LLM")),
            }

        threading.Thread(target=_worker, daemon=True).start()

    def get_waiting_player_customer(self) -> Optional[Dict[str, Any]]:
        """Mengembalikan pelanggan yang sedang antre di kasir menunggu dilayani manual oleh Bolu."""
        for c in self.active_customers:
            if c.get("state") == "WAIT_PLAYER_CASHIER":
                return c
        return None

    # kasir manual, bolu kasir, tombol e x, wait_player_cashier
    # Menangani transaksi kasir manual oleh Bolu (menerima atau menolak tawaran pelanggan) ketika Kasir AI belum direkrut.
    # Dipanggil saat Bolu menekan `[E]` atau `[X]` di depan meja kasir melalui `game/app.py`.
    # Bolu tetap bisa berjualan dan mendapat Gold meski belum merekrut NPC Kasir.
    def serve_waiting_customer_by_player(self, accept_bargain: bool = True) -> Tuple[bool, str]:
        """Bolu melayani langsung pembeli di meja kasir ([E] Terima / [X] Tolak tawaran)."""
        cust = self.get_waiting_player_customer()
        econ = getattr(self.app, "shop_economy", None)
        if not cust or not econ:
            return False, "Tidak ada pembeli yang menunggu di kasir."

        ent: ShopNPCEntity = cust["entity"]
        chosen_id = cust.get("chosen_id")
        slot_idx = cust.get("slot_idx")
        info = econ.get_item_info(chosen_id) if chosen_id else None
        is_bargain = bool(cust.get("manual_bargain_offer"))

        if is_bargain and not accept_bargain:
            ent.set_speech("Yaah, ditolak. Lain kali deh!", 3.2)
            self.post_message(ent.name, "Bolu", "WALK_AWAY", f"Bolu menolak tawaran {cust['manual_bargain_offer']}G dari {ent.name}.")
            self._send_customer_to_exit(cust)
            self._service_cooldown = 1.5
            return True, f"Menolak tawaran {ent.name}."

        final_p = int(cust["manual_bargain_offer"]) if is_bargain else int(cust.get("base_price", econ.get_sell_price(chosen_id)))
        note = f"Tawar diterima manual ({final_p}G)" if is_bargain else f"Dilayani Bolu ({final_p}G)"
        sale = econ.complete_sale(
            chosen_id,
            buyer_name=ent.name,
            final_price_override=final_p,
            negotiation_note=note,
            slot_idx=slot_idx,
            manual_by_player=True,
        )
        if sale:
            ent.set_speech(f"Terima kasih! Beli {sale['item_name']} ({sale['net_gold']}G)!", 3.6)
            cashier_spot = tuple(self._shop_poi().get("cashier_spot", (11, 6)))
            self.spawn_fx_popup(cashier_spot, f"+{sale['net_gold']}G", icon_path=econ.COIN_ICON_PATH, color=(255, 225, 85), duration=2.4)
            self.post_message("Bolu", "Ledger", "SALE_COMPLETED", f"Bolu menjual {sale['item_name']} ke {ent.name} (+{sale['net_gold']}G, 0% komisi).")
            if hasattr(self.app, "audio") and self.app.audio and hasattr(self.app.audio, "play_chest_win"):
                try:
                    self.app.audio.play_chest_win()
                except Exception:
                    pass
            if hasattr(self.app, "overlay") and hasattr(self.app.overlay, "nav_rail"):
                self.app.overlay.nav_rail.set_badge(8, active=True, color=(42, 138, 76))
            self._send_customer_to_exit(cust)
            self._service_cooldown = 1.5
            return True, f"Terjual {sale['item_name']} (+{sale['net_gold']}G) ke {ent.name}!"

        self._send_customer_to_exit(cust)
        return False, "Barang sudah tidak tersedia di meja."

    # mulai layani, meja kasir, dispatch cashier, antrean kasir
    # Memulai pelayanan saat pelanggan tiba di meja kasir (pilih barang, arahkan ke mode manual, A2A bargain, VIP pitch, atau direct).
    # Dipanggil oleh `_process_customers()` di `game/agents/shop_mas.py` saat pelanggan selesai antre di `TO_COUNTER`.
    # Mengubah state pelanggan menjadi `WAIT_PLAYER_CASHIER`, `BARGAIN_OFFER`, atau `SERVING` sesuai kondisi toko.
    def _begin_serving_customer(self, cust: Dict[str, Any]) -> None:
        econ = getattr(self.app, "shop_economy", None)
        ent: ShopNPCEntity = cust["entity"]
        if not econ:
            self._send_customer_to_exit(cust)
            return

        prof = cust["profile"]
        chosen_id = cust.get("chosen_id")
        slot_idx = cust.get("slot_idx")
        asking_price = cust.get("base_price")

        # Fallback jika belum dipilih saat browsing
        if not chosen_id:
            pref_cats = prof.get("preferred_categories", ["Senjata", "Artefak"])
            for s_idx, slot in enumerate(econ.display_slots[: econ.get_max_display_slots()]):
                if not slot:
                    continue
                if slot.get("reserved_by") not in (None, ent.npc_id):
                    continue
                info = econ.get_item_info(slot["item_id"])
                if info and info.get("category") in pref_cats:
                    chosen_id = slot["item_id"]
                    slot_idx = s_idx
                    asking_price = int(slot["price"])
                    break
            if not chosen_id:
                for s_idx, slot in enumerate(econ.display_slots[: econ.get_max_display_slots()]):
                    if slot and slot.get("reserved_by") in (None, ent.npc_id):
                        chosen_id = slot["item_id"]
                        slot_idx = s_idx
                        asking_price = int(slot["price"])
                        break

        if not chosen_id:
            if econ.total_warehouse_count() > 0:
                if econ.hired_orchestrator is not None:
                    self.request_restock(silent_if_pending=True)
                ent.set_speech("Barang kosong, aku tunggu sebentar...", 3.0)
                cust["phase_timer"] = 1.5
            else:
                ent.set_speech("Belum ada barang lagi ya, lain kali!", 3.5)
                self._send_customer_to_exit(cust)
            return

        info = econ.get_item_info(chosen_id)
        base_price = int(asking_price) if asking_price else econ.get_sell_price(chosen_id)
        cust["chosen_id"] = chosen_id
        cust["slot_idx"] = slot_idx
        cust["base_price"] = base_price

        # Mode Kasir Manual oleh Bolu (ketika belum ada Kasir AI yang direkrut)
        if not self.cashier_entity:
            cust["state"] = "WAIT_PLAYER_CASHIER"
            cust["phase_timer"] = 25.0
            if cust.get("visit_intent") == "BARGAIN":
                offer = max(1, int(round(base_price * 0.85)))
                cust["manual_bargain_offer"] = offer
                ent.set_speech(f"Agak mahal, boleh {offer}G? ([E] Ya / [X] Tidak)", 8.0)
            else:
                cust["manual_bargain_offer"] = None
                ent.set_speech(f"Beli {info['name'] if info else chosen_id} ({base_price}G)! [E] Layani", 8.0)
            return

        if cust.get("visit_intent") == "BARGAIN" and info:
            min_r = float(prof.get("min_budget_ratio", 0.72))
            max_r = float(prof.get("max_price_ratio", 1.15))
            if cust.get("budget_override") is not None:
                max_budget = max(1, int(cust["budget_override"]))
            else:
                low_b = max(0.75, min_r + 0.05)
                max_budget = max(1, int(round(base_price * random.uniform(low_b, max(low_b + 0.04, max_r)))))
            raw_offer = int(round(base_price * random.uniform(min_r, min(0.95, max(min_r + 0.04, max_r)))))
            buyer_offer = max(1, min(max_budget, raw_offer))
            cust["buyer_max_budget"] = max_budget
            cust["buyer_offer"] = buyer_offer
            cust["offer_msg"] = f"Boleh {buyer_offer}G untuk {info['name']}?"
            cust["haggle_res"] = None
            cust["state"] = "BARGAIN_OFFER"
            cust["phase_timer"] = 2.4
            ent.set_speech(f"Nawar {buyer_offer}G nih! (label {base_price}G)", 3.0)
            self.post_message(
                ent.name,
                self.cashier_entity.name,
                "BARGAIN_OFFER",
                f"{ent.name} menawar {info['name']} di {buyer_offer}G (label {base_price}G).",
            )
            self._set_orchestrator_event(
                "DISPATCH_CASHIER",
                f"Negosiasi A2A: {ent.name} menawar {buyer_offer}G -> {self.cashier_entity.name} evaluasi RAG.",
                bubble=f"Pantau nego {ent.name}!",
            )
            self._launch_a2a_haggle(cust, info, base_price, buyer_offer, max_budget)
            return

        cust["phase_timer"] = float(econ.get_cashier_stats()["serve_sec"])
        cust["state"] = "SERVING"
        cust["llm_pitch_res"] = None

        if prof.get("is_special_llm") and info:
            rag_docs = econ.retrieve_rag_context(info["name"], top_k=1)
            rag_line = rag_docs[0]["lore_rag"][:60] if rag_docs else info["lore_rag"][:60]
            self.last_rag_pitch = f"{self.cashier_entity.name} -> {ent.name}: {info['name']} ({rag_line}...)"
            self.cashier_entity.set_speech(f"Ini {info['name']} ({info['atk_stat']})!", 3.0)
            ent.set_speech(f"Hmm, boleh cek {info['name']} ini?", 2.6)
            self._set_orchestrator_event(
                "DISPATCH_CASHIER",
                f"VIP {ent.name} tiba -> arahkan {self.cashier_entity.name} lakukan RAG Pitch!",
                bubble=f"{self.cashier_entity.name}, layani VIP {ent.name}!",
            )
            self._launch_special_llm_pitch(cust, info, base_price)
        else:
            self.cashier_entity.set_speech(f"Proses {info['name']} ({base_price}G)...", 2.6)
            ent.set_speech(f"Saya mau beli {info['name']}!", 2.6)
            self._set_orchestrator_event(
                "DISPATCH_CASHIER",
                f"Antrean kasir -> {self.cashier_entity.name} proses {info['name']}.",
                bubble=f"{self.cashier_entity.name}, proses {ent.name}!",
            )

    # bargain counter, balasan kasir, ronde 2
    # Menampilkan balasan counter-offer dari Kasir ke pelanggan setelah Ronde 1 negosiasi selesai.
    # Dipanggil oleh `_process_customers()` saat timer fase `BARGAIN_OFFER` habis.
    # Bubble chat Kasir muncul, log `BARGAIN_COUNTER` dicatat di Message Board, dan state masuk `BARGAIN_COUNTER`.
    def _begin_bargain_counter(self, cust: Dict[str, Any]) -> None:
        econ = getattr(self.app, "shop_economy", None)
        chosen_id = cust.get("chosen_id") or ""
        info = econ.get_item_info(chosen_id) if econ else None
        if not info or not self.cashier_entity:
            self._send_customer_to_exit(cust)
            return
        res = cust.get("haggle_res") or self._build_offline_haggle(
            info, int(cust.get("base_price", 10)), int(cust.get("buyer_offer", 10)), cust["profile"]
        )
        cust["haggle_res"] = res
        cp = int(res.get("counter_price", cust.get("base_price", 10)))
        reply = str(res.get("reply", f"Counter {cp}G ya!")).strip()
        prov = res.get("_provider", "RAG")
        self.last_rag_pitch = f"{self.cashier_entity.name} ({prov}): {reply[:68]}"
        self.cashier_entity.set_speech(f"{cp}G: {reply}"[:82], 3.2)
        self.post_message(
            self.cashier_entity.name,
            cust["entity"].name,
            "BARGAIN_COUNTER",
            f"Counter {cp}G untuk {info['name']} [{prov}]: {reply[:60]}",
        )
        cust["state"] = "BARGAIN_COUNTER"
        cust["phase_timer"] = 2.6

    # hasil negosiasi, deal, walk away, selesai tawar
    # Menentukan hasil akhir negosiasi A2A (Deal jika harga counter masuk budget pembeli, atau Batal/Walk Away).
    # Dipanggil oleh `_process_customers()` saat timer `BARGAIN_COUNTER` habis; memanggil `ShopEconomy.complete_sale()`.
    # Gold warung bertambah saat Deal (dengan efek popup koin) atau pelanggan keluar tanpa membeli saat Batal.
    def _finalize_bargain_customer(self, cust: Dict[str, Any]) -> None:
        econ = getattr(self.app, "shop_economy", None)
        ent: ShopNPCEntity = cust["entity"]
        prof = cust["profile"]
        chosen_id = cust.get("chosen_id")
        if not econ or not self.cashier_entity or not chosen_id:
            self._send_customer_to_exit(cust)
            return
        info = econ.get_item_info(chosen_id) or {"name": chosen_id, "lore_rag": ""}
        base_price = int(cust.get("base_price", econ.get_sell_price(chosen_id)))
        res = cust.get("haggle_res") or self._build_offline_haggle(
            info, base_price, int(cust.get("buyer_offer", base_price)), prof
        )
        min_floor = max(1, int(round(base_price * 0.85)))
        max_ceil = max(min_floor, int(round(base_price * float(prof.get("max_price_ratio", 1.2)))))
        dec = str(res.get("decision", "COUNTER")).upper()
        cp = max(min_floor, min(max_ceil, int(res.get("counter_price", base_price))))
        max_budget = int(cust.get("buyer_max_budget", base_price))
        prov = str(res.get("_provider", "RAG"))

        if dec != "REJECT" and cp <= max_budget:
            note = f"Tawar {cust['buyer_offer']}G -> Deal {cp}G ({prov})"
            sale = econ.complete_sale(
                chosen_id,
                buyer_name=ent.name,
                cashier_name=self.cashier_entity.name,
                final_price_override=cp,
                negotiation_note=note,
                slot_idx=cust.get("slot_idx"),
            )
            if sale:
                self.post_message(
                    self.cashier_entity.name,
                    "Bolu",
                    "SALE_COMPLETED",
                    f"Deal A2A {sale['item_name']} ke {ent.name} ({note}, +{sale['net_gold']}G net).",
                )
                ent.set_speech(f"Deal di {cp}G! Bungkus!", 3.8)
                self.cashier_entity.set_speech(f"+{sale['net_gold']}G! Terima kasih {ent.name}!", 3.8)
                cashier_spot = tuple(self._shop_poi().get("cashier_spot", (11, 6)))
                self.spawn_fx_popup(cashier_spot, f"+{sale['net_gold']}G", icon_path=econ.COIN_ICON_PATH, color=(255, 225, 85), duration=2.4)
                self._set_orchestrator_event(
                    "COORDINATING",
                    f"Deal A2A {sale['item_name']} @ {cp}G (+{sale['net_gold']}G) tercatat.",
                    bubble=f"Deal {cp}G!",
                )
                if hasattr(self.app, "overlay") and hasattr(self.app.overlay, "nav_rail"):
                    self.app.overlay.nav_rail.set_badge(8, active=True, color=(42, 138, 76))
                if econ.hired_orchestrator is not None and econ.total_display_count() <= 1 and econ.total_warehouse_count() > 0:
                    if self.orchestrator_entity:
                        self.post_message(
                            self.cashier_entity.name,
                            self.orchestrator_entity.name,
                            "STOCK_LOW",
                            f"Etalase tersisa {econ.total_display_count()} barang setelah terjual, mohon jadwalkan restok.",
                        )
                    self.request_restock(silent_if_pending=True)
        else:
            ent.set_speech(f"Waduh {cp}G kemahalan buatku ({max_budget}G). Batal!", 3.6)
            self.cashier_entity.set_speech("Maaf belum masuk modalnya ya!", 3.0)
            self.post_message(
                ent.name,
                self.cashier_entity.name,
                "WALK_AWAY",
                f"{ent.name} batal beli {info['name']}: tawar {cust['buyer_offer']}G vs counter {cp}G (budget {max_budget}G).",
            )
            self._set_orchestrator_event(
                "MONITORING",
                f"{ent.name} batal transaksi (counter {cp}G > budget {max_budget}G).",
                bubble="Nego batal, lanjut pantau!",
            )

        self._send_customer_to_exit(cust)

    # selesai beli, direct sale, vip deal, komisi kasir
    # Menyelesaikan pembelian langsung (`DIRECT` atau VIP RAG Pitch) dan mencatat omzet serta komisi kasir.
    # Dipanggil oleh `_process_customers()` saat timer `SERVING` habis; memanggil `ShopEconomy.complete_sale()`.
    # Barang terjual dari etalase, Gold masuk kas, dan Orchestrator memicu restok ulang jika stok menipis.
    def _finalize_serving_customer(self, cust: Dict[str, Any]) -> None:
        econ = getattr(self.app, "shop_economy", None)
        ent: ShopNPCEntity = cust["entity"]
        prof = cust["profile"]
        chosen_id = cust.get("chosen_id")
        if not econ or not self.cashier_entity or not chosen_id:
            self._send_customer_to_exit(cust)
            return

        max_mult = float(prof.get("max_price_ratio", 1.0)) if prof.get("is_special_llm") else 1.0
        mult = max_mult
        pitch_tag = ""
        llm_res = cust.get("llm_pitch_res")
        if isinstance(llm_res, dict):
            try:
                raw_m = float(llm_res.get("multiplier", max_mult))
                mult = max(1.0, min(max_mult, raw_m))
            except Exception:
                mult = max_mult
            pitch_txt = str(llm_res.get("pitch", "")).strip()
            if pitch_txt:
                self.last_rag_pitch = f"{self.cashier_entity.name} ({llm_res.get('_provider', 'RAG')}): {pitch_txt[:68]}"
                self.cashier_entity.set_speech(pitch_txt[:80], 3.8)
                pitch_tag = f" [{llm_res.get('_provider', 'RAG')}]"

        sale = econ.complete_sale(
            chosen_id,
            buyer_name=ent.name,
            price_multiplier=mult,
            cashier_name=self.cashier_entity.name,
            final_price_override=int(round(cust.get("base_price", econ.get_sell_price(chosen_id)) * mult)),
            slot_idx=cust.get("slot_idx"),
        )
        if sale:
            self.post_message(
                self.cashier_entity.name,
                "Bolu",
                "SALE_COMPLETED",
                f"Terjual {sale['item_name']} ke {ent.name} (+{sale['net_gold']}G net, komisi -{sale['commission']}G){pitch_tag}.",
            )
            ent.set_speech(f"Deal! Beli {sale['item_name']}!", 3.8)
            if not pitch_tag:
                self.cashier_entity.set_speech(f"+{sale['net_gold']}G! Terima kasih {ent.name}!", 3.8)
            cashier_spot = tuple(self._shop_poi().get("cashier_spot", (11, 6)))
            self.spawn_fx_popup(cashier_spot, f"+{sale['net_gold']}G", icon_path=econ.COIN_ICON_PATH, color=(255, 225, 85), duration=2.4)
            self._set_orchestrator_event(
                "COORDINATING",
                f"Transaksi {sale['item_name']} (+{sale['net_gold']}G) tercatat ke Ledger.",
                bubble=f"+{sale['net_gold']}G masuk Ledger!",
            )
            if hasattr(self.app, "overlay") and hasattr(self.app.overlay, "nav_rail"):
                self.app.overlay.nav_rail.set_badge(8, active=True, color=(42, 138, 76))
            if econ.hired_orchestrator is not None and econ.total_display_count() <= 1 and econ.total_warehouse_count() > 0:
                if self.orchestrator_entity:
                    self.post_message(
                        self.cashier_entity.name,
                        self.orchestrator_entity.name,
                        "STOCK_LOW",
                        f"Etalase tersisa {econ.total_display_count()} barang setelah terjual, mohon jadwalkan restok.",
                    )
                self.request_restock(silent_if_pending=True)

        self._send_customer_to_exit(cust)

    # siklus pelanggan, antrean tunggal, serving_busy, maks 1 pembeli
    # Mengatur siklus hidup seluruh pelanggan di dalam toko (spawn, melihat rak, antre tunggal `serving_busy`, negosiasi, dan keluar).
    # Dipanggil setiap frame oleh `update_in_shop()` di `game/agents/shop_mas.py`.
    # Menjaga pelanggan masuk bergantian (maks 1 pembeli aktif) sehingga bubble chat di toko tidak bertumpuk.
    def _process_customers(self, dt: float) -> None:
        if self._service_cooldown > 0:
            self._service_cooldown = max(0.0, self._service_cooldown - dt)

        self._customer_spawn_timer -= dt
        if self._customer_spawn_timer <= 0:
            self._customer_spawn_timer = 6.5
            self._spawn_customer_if_needed()

        poi = self._shop_poi()
        queue_spots = [tuple(p) for p in poi.get("customer_queue", [[9, 7], [8, 8], [7, 9]])]
        shelves = [tuple(p) for p in poi.get("display_shelves", [[5, 10], [11, 10], [11, 5]])]
        econ = getattr(self.app, "shop_economy", None)
        unlocked_shelves = shelves[: max(1, econ.get_unlocked_table_count())] if econ else shelves
        to_remove = []

        for idx, cust in enumerate(self.active_customers):
            ent: ShopNPCEntity = cust["entity"]
            ent.update(dt)
            state = cust["state"]
            if state == "TO_SHELF":
                if not ent.moving and not ent.path:
                    cust["state"] = "BROWSING"
                    cust["phase_timer"] = 2.6 if cust.get("visit_intent") == "WINDOW_SHOP" else 2.4
                    disp_name = "barang etalase"
                    if econ and econ.display_stock:
                        first_id = next(iter(econ.display_stock.keys()))
                        info = econ.get_item_info(first_id)
                        if info:
                            disp_name = info["name"]
                    ent.set_speech(f"Mengamati {disp_name}...", 2.4)
            elif state == "BROWSING":
                cust["phase_timer"] -= dt
                if cust["phase_timer"] <= 0:
                    picked_slot_idx = None
                    picked_slot = None
                    if econ:
                        max_s = econ.get_max_display_slots()
                        candidates = [
                            (si, sl)
                            for si, sl in enumerate(econ.display_slots[:max_s])
                            if sl is not None and sl.get("reserved_by") is None
                        ]
                        if candidates:
                            pref_cats = cust["profile"].get("preferred_categories", [])
                            pref_cands = [
                                (si, sl)
                                for si, sl in candidates
                                if (econ.get_item_info(sl["item_id"]) or {}).get("category") in pref_cats
                            ]
                            picked_slot_idx, picked_slot = random.choice(pref_cands or candidates)

                    if picked_slot is None:
                        ent.set_speech("Meja penjualan masih kosong ya, nanti balik lagi!", 3.2)
                        self._send_customer_to_exit(cust)
                    else:
                        iid = picked_slot["item_id"]
                        sell_p = econ.get_sell_price(iid)
                        info = econ.get_item_info(iid)
                        iname = info["name"] if info else iid
                        picked_slot["reserved_by"] = ent.npc_id
                        cust["chosen_id"] = iid
                        cust["slot_idx"] = picked_slot_idx
                        cust["base_price"] = sell_p
                        ent.set_speech(f"Aku mau beli {iname}! Ke meja kasir...", 3.0)
                        q_slot = queue_spots[min(idx, len(queue_spots) - 1)]
                        cust["target"] = q_slot
                        cust["state"] = "TO_COUNTER"
                        ent.set_target_grid(q_slot)
            elif state == "TO_COUNTER":
                if not ent.moving and not ent.path:
                    serving_busy = any(
                        c["state"] in ("SERVING", "BARGAIN_OFFER", "BARGAIN_COUNTER", "WAIT_PLAYER_CASHIER")
                        for c in self.active_customers
                    )
                    if not serving_busy and self._service_cooldown <= 0:
                        self._begin_serving_customer(cust)
                    elif cust["target"] != queue_spots[0] and not serving_busy:
                        cust["target"] = queue_spots[0]
                        ent.set_target_grid(queue_spots[0])
            elif state == "WAIT_PLAYER_CASHIER":
                # Jika Kasir AI baru saja direkrut saat pembeli menunggu, langsung serahkan ke Kasir AI
                if self.cashier_entity:
                    self._begin_serving_customer(cust)
                else:
                    cust["phase_timer"] -= dt
                    if cust["phase_timer"] <= 0:
                        ent.set_speech("Lama banget nunggu kasir... aku pergi dulu!", 3.2)
                        self._send_customer_to_exit(cust)
            elif state == "BARGAIN_OFFER":
                cust["phase_timer"] -= dt
                if cust["phase_timer"] <= 0:
                    self._begin_bargain_counter(cust)
            elif state == "BARGAIN_COUNTER":
                cust["phase_timer"] -= dt
                if cust["phase_timer"] <= 0:
                    self._finalize_bargain_customer(cust)
                    self._service_cooldown = 2.0
            elif state == "SERVING":
                cust["phase_timer"] -= dt
                if cust["phase_timer"] <= 0:
                    self._finalize_serving_customer(cust)
                    self._service_cooldown = 2.0
            elif state == "LEAVING":
                if not ent.moving and not ent.path:
                    to_remove.append(cust)

        for c in to_remove:
            if c in self.active_customers:
                self.active_customers.remove(c)
                self._return_customer_to_world(c["profile"]["id"])

    # tick_background, simulasi latar, world map, syarat orchestrator
    # Menjalankan simulasi otomatis toko setiap 5 detik ketika Bolu berada di luar toko (World Map).
    # Dipanggil dari `App._update()` di `game/app.py`; langsung berhenti jika Mandor Kiki (`hired_orchestrator`) belum direkrut.
    # Warung tetap merestok (jika tidak ada tunggakan gaji) dan berjualan di latar belakang saat Bolu bertualang.
    def tick_background(self, dt: float) -> None:
        """Simulasi otomatis di background ketika Bolu berada di world map."""
        econ = getattr(self.app, "shop_economy", None)
        if not econ:
            return
        if econ.hired_orchestrator is None:
            return
        if econ.hired_cashier is None and econ.hired_stocker is None:
            return

        self._bg_timer += dt
        if self._bg_timer < 5.0:
            return
        self._bg_timer = 0.0

        changed = False
        # 1. Tukang stok memindahkan stok di background (berhenti sementara jika ada tunggakan gaji)
        if getattr(econ, "unpaid_wages", 0) <= 0 and econ.hired_stocker is not None and econ.total_display_count() < 2 and econ.total_warehouse_count() > 0:
            moved = econ.move_warehouse_to_display(qty=1)
            if moved:
                info = econ.get_item_info(moved)
                iname = info["name"] if info else moved
                self._task_seq += 1
                self.task_ledger.insert(
                    0,
                    {
                        "task_id": f"TSK-{self._task_seq:02d}",
                        "item_id": moved,
                        "item_name": iname,
                        "assigned_to": econ.hired_stocker["name"],
                        "status": "DONE",
                    },
                )
                self.post_message(
                    econ.hired_stocker["name"],
                    econ.hired_cashier["name"] if econ.hired_cashier else "Bolu",
                    "RESTOCK_DONE",
                    f"[BG] {iname} dipindah dari Gudang ke Etalase.",
                )
                changed = True

        # 2. Kasir melayani pembeli di background hanya jika toko sedang BUKA & etalase terisi
        if getattr(econ, "shop_is_open", False) and econ.hired_cashier is not None and econ.total_display_count() > 0:
            prof = self._next_customer_profile()
            buyer = prof["name"] if prof else "Warga Desa"
            iid = next(iter(econ.display_stock.keys()))
            sale = econ.complete_sale(iid, buyer_name=buyer, cashier_name=econ.hired_cashier["name"])
            if sale:
                self.post_message(
                    econ.hired_cashier["name"],
                    "Bolu",
                    "SALE_COMPLETED",
                    f"[BG] Terjual {sale['item_name']} ke {buyer} (+{sale['net_gold']}G).",
                )
                changed = True

        if changed and hasattr(self.app, "overlay") and hasattr(self.app.overlay, "nav_rail"):
            self.app.overlay.nav_rail.set_badge(8, active=True, color=(42, 138, 76))

    # update_in_shop, loop dalam toko, efek koin
    # Memperbarui seluruh entitas di dalam warung (Orchestrator, Kasir, Tukang Stok, Pelanggan, dan efek popup koin).
    # Dipanggil setiap frame oleh `App._update()` di `game/app.py` ketika `active_map_id == "shop"`.
    # Menggerakkan seluruh animasi, A* pathfinding, transaksi, dan diagram orkestrasi di dalam interior warung.
    def update_in_shop(self, dt: float) -> None:
        if self.orchestrator_entity:
            self.orchestrator_entity.update(dt)
        if self.orchestrator_pulse_timer > 0.0:
            self.orchestrator_pulse_timer = max(0.0, self.orchestrator_pulse_timer - dt)
            if self.orchestrator_pulse_timer <= 0.0:
                self.orchestrator_state = "MONITORING"
        if self.cashier_entity:
            self.cashier_entity.update(dt)
        self._process_stocker_fsm(dt)
        self._process_customers(dt)
        alive_fx = []
        for fx in self.shop_fx_popups:
            fx["elapsed"] += dt
            if fx["elapsed"] < fx.get("duration", 2.2):
                alive_fx.append(fx)
        self.shop_fx_popups = alive_fx

    def get_render_entities(self) -> List[ShopNPCEntity]:
        res: List[ShopNPCEntity] = []
        if self.orchestrator_entity:
            res.append(self.orchestrator_entity)
        if self.stocker_entity:
            res.append(self.stocker_entity)
        if self.cashier_entity:
            res.append(self.cashier_entity)
        for c in self.active_customers:
            res.append(c["entity"])
        return res
