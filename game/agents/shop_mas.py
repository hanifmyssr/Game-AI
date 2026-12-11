"""ShopMultiAgentCoordinator (Materi 11): Sistem Multi-Agent Operasi Warung Bolu.

Mencakup:
- CashierAgent (melayani 1-2 pelanggan, RAG katalog, hitung komisi kontrak)
- StockerAgent (A* Pathfinding Gudang <-> Etalase, isi rak)
- MessageBoard & TaskLedger (komunikasi asinkron Kasir <-> Tukang Stok)
- Simulasi background (tetap berjalan saat Bolu bertualang di world map)
"""

import time
from typing import Any, Dict, List, Optional, Tuple

from ..world.shop_npc_entity import ShopNPCEntity


class ShopMultiAgentCoordinator:
    """Orkestrator Multi-Agent System untuk Warung Senjata & Artefak."""

    def __init__(self, app_ref: Any):
        self.app = app_ref
        self.message_board: List[Dict[str, Any]] = []
        self.task_ledger: List[Dict[str, Any]] = []
        self._task_seq = 0

        self.cashier_entity: Optional[ShopNPCEntity] = None
        self.stocker_entity: Optional[ShopNPCEntity] = None
        self.active_customers: List[Dict[str, Any]] = []
        self._customer_cursor = 0

        self.stocker_state = "IDLE"  # IDLE, TO_SHELF, TO_STORAGE
        self.stocker_target_item: Optional[str] = None
        self.stocker_active_task_id: Optional[str] = None
        self._shelf_idx = 0

        self._bg_timer = 0.0
        self._customer_spawn_timer = 1.5
        self._service_cooldown = 0.0
        self.last_rag_pitch: str = ""

    def reset(self) -> None:
        self.message_board = []
        self.task_ledger = []
        self._task_seq = 0
        self.cashier_entity = None
        self.stocker_entity = None
        self.active_customers = []
        self._customer_cursor = 0
        self.stocker_state = "IDLE"
        self.stocker_target_item = None
        self.stocker_active_task_id = None
        self._bg_timer = 0.0
        self._customer_spawn_timer = 1.5
        self._service_cooldown = 0.0
        self.last_rag_pitch = ""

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

    def request_restock(self, preferred_item_id: Optional[str] = None, silent_if_pending: bool = True) -> Optional[str]:
        econ = getattr(self.app, "shop_economy", None)
        if not econ or econ.total_warehouse_count() <= 0:
            return None
        if econ.total_display_count() >= econ.MAX_DISPLAY_SLOTS:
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

        self.post_message(
            cashier_name,
            stocker_name,
            "RESTOCK_REQUEST",
            f"Stok {item_name} di etalase perlu diisi dari gudang!",
        )
        if self.cashier_entity:
            self.cashier_entity.set_speech(f"Tolong restock {item_name}!", 4.0)
        return tid

    def _next_customer_profile(self) -> Optional[Dict[str, Any]]:
        pam = getattr(self.app, "persona_manager", None)
        profs = getattr(pam, "customer_profiles", []) if pam else []
        if not profs:
            return None
        prof = profs[self._customer_cursor % len(profs)]
        self._customer_cursor += 1
        return prof

    def _spawn_customer_if_needed(self) -> None:
        econ = getattr(self.app, "shop_economy", None)
        smap = getattr(self.app, "shop_map", None)
        max_cust = 2 if (econ and econ.hired_cashier is not None) else 1
        if not econ or not smap or len(self.active_customers) >= max_cust:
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
        queue_spots = [tuple(p) for p in poi.get("customer_queue", [[9, 7], [8, 8]])]
        slot_idx = len(self.active_customers)
        target = queue_spots[min(slot_idx, len(queue_spots) - 1)]

        ent = ShopNPCEntity(
            npc_id=prof["id"],
            name=prof["name"],
            role_label=prof["title"],
            map_data=smap,
            spawn_grid=entry,
            sprite_rel_dir=prof["sprite_dir"],
            kind="CUSTOMER",
        )
        ent.set_target_grid(target)
        ent.set_speech("Melihat-lihat barang...", 3.5)
        self.active_customers.append(
            {
                "entity": ent,
                "profile": prof,
                "state": "TO_COUNTER",
                "target": target,
            }
        )

    def customer_enter_from_world(self, customer_id: str) -> bool:
        """Memindahkan pelanggan yang masuk lewat pintu Warung di world map ke interior shop_map."""
        smap = getattr(self.app, "shop_map", None)
        if not smap or len(self.active_customers) >= 2:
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
        queue_spots = [tuple(p) for p in poi.get("customer_queue", [[9, 7], [8, 8]])]
        slot_idx = len(self.active_customers)
        target = queue_spots[min(slot_idx, len(queue_spots) - 1)]

        ent = ShopNPCEntity(
            npc_id=prof["id"],
            name=prof["name"],
            role_label=prof["title"],
            map_data=smap,
            spawn_grid=entry,
            sprite_rel_dir=prof["sprite_dir"],
            kind="CUSTOMER",
        )
        ent.set_target_grid(target)
        ent.set_speech("Halo! Baru masuk dari luar nih.", 4.0)
        self.active_customers.append(
            {
                "entity": ent,
                "profile": prof,
                "state": "TO_COUNTER",
                "target": target,
            }
        )
        self.post_message(prof["name"], "Kasir", "CUSTOMER_ARRIVED", f"{prof['name']} masuk lewat pintu Warung Bolu.")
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

    def _process_stocker_fsm(self, dt: float) -> None:
        econ = getattr(self.app, "shop_economy", None)
        if not self.stocker_entity or not econ:
            return
        self.stocker_entity.update(dt)
        poi = self._shop_poi()
        storage_pt = tuple(poi.get("storage_point", (8, 4)))
        shelves = [tuple(p) for p in poi.get("display_shelves", [[11, 10], [17, 10], [16, 4]])]

        if self.stocker_state == "IDLE":
            # Otomatis isi etalase jika masih kosong/menipis dan gudang ada barang
            if econ.total_display_count() < 2 and econ.total_warehouse_count() > 0:
                self.request_restock(silent_if_pending=True)

            pending = next((t for t in reversed(self.task_ledger) if t["status"] == "PENDING"), None)
            if pending:
                pending["status"] = "IN_PROGRESS"
                self.stocker_active_task_id = pending["task_id"]
                self.stocker_target_item = pending["item_id"]
                shelf = shelves[self._shelf_idx % len(shelves)]
                self._shelf_idx += 1
                self.stocker_entity.set_target_grid(shelf)
                self.stocker_entity.set_speech(f"Bawa {pending['item_name']} ke rak...", 4.5)
                self.stocker_state = "TO_SHELF"

        elif self.stocker_state == "TO_SHELF":
            if not self.stocker_entity.moving and not self.stocker_entity.path:
                moved_id = econ.move_warehouse_to_display(self.stocker_target_item, qty=1)
                if self.stocker_active_task_id:
                    for t in self.task_ledger:
                        if t["task_id"] == self.stocker_active_task_id:
                            t["status"] = "DONE"
                            break
                if moved_id:
                    info = econ.get_item_info(moved_id)
                    iname = info["name"] if info else moved_id
                    cashier_name = self.cashier_entity.name if self.cashier_entity else "Kasir"
                    self.post_message(
                        self.stocker_entity.name,
                        cashier_name,
                        "RESTOCK_DONE",
                        f"{iname} sudah dipajang di etalase.",
                    )
                    self.stocker_entity.set_speech(f"{iname} siap dijual!", 3.5)
                self.stocker_entity.set_target_grid(storage_pt)
                self.stocker_state = "TO_STORAGE"

        elif self.stocker_state == "TO_STORAGE":
            if not self.stocker_entity.moving and not self.stocker_entity.path:
                self.stocker_state = "IDLE"
                self.stocker_active_task_id = None
                self.stocker_target_item = None

    def _serve_front_customer(self, cust: Dict[str, Any]) -> None:
        econ = getattr(self.app, "shop_economy", None)
        ent: ShopNPCEntity = cust["entity"]
        if not econ or not self.cashier_entity:
            ent.set_speech("Belum ada kasir yang jaga ya. Nanti aku mampir lagi!", 3.5)
            self.post_message(ent.name, "Bolu", "BROWSE", f"{ent.name} mampir melihat etalase (belum ada Kasir aktif).")
            cust["state"] = "LEAVING"
            exit_door = tuple(self._shop_poi().get("exit_door", (8, 14)))
            ent.set_target_grid(exit_door)
            return
        prof = cust["profile"]
        pref_cats = prof.get("preferred_categories", ["Senjata", "Artefak"])

        # Pilih barang yang cocok di etalase
        chosen_id = None
        for iid, cnt in econ.display_stock.items():
            if cnt <= 0:
                continue
            info = econ.get_item_info(iid)
            if info and info.get("category") in pref_cats:
                chosen_id = iid
                break
        if not chosen_id and econ.display_stock:
            chosen_id = next(iter(econ.display_stock.keys()))

        if not chosen_id:
            if econ.total_warehouse_count() > 0:
                self.request_restock(silent_if_pending=True)
                ent.set_speech("Barang habis? Aku tunggu sebentar.", 3.5)
            else:
                ent.set_speech("Belum ada barang lagi ya, lain kali!", 3.5)
                cust["state"] = "LEAVING"
                exit_door = tuple(self._shop_poi().get("exit_door", (14, 14)))
                ent.set_target_grid(exit_door)
            return

        info = econ.get_item_info(chosen_id)
        mult = float(prof.get("max_price_ratio", 1.0)) if prof.get("is_special_llm") else 1.0
        if prof.get("is_special_llm") and info:
            # RAG Pitch dari deskripsi shop_catalog.json
            pam = getattr(self.app, "persona_manager", None)
            rag_docs = econ.retrieve_rag_context(info["name"], top_k=1)
            rag_line = rag_docs[0]["lore_rag"][:60] if rag_docs else info["lore_rag"][:60]
            self.last_rag_pitch = f"{self.cashier_entity.name} -> {ent.name}: {info['name']} ({rag_line}...)"
            self.cashier_entity.set_speech(f"Ini {info['name']}: {info['atk_stat']}!", 4.5)
            if pam and hasattr(pam, "llm") and pam.llm.mode == "ONLINE" and pam.llm.has_api_key():
                # Gunakan helper sync ringan atau fallback agar responsif
                pass

        sale = econ.complete_sale(chosen_id, buyer_name=ent.name, price_multiplier=mult, cashier_name=self.cashier_entity.name)
        if sale:
            self.post_message(
                self.cashier_entity.name,
                "Bolu",
                "SALE_COMPLETED",
                f"Terjual {sale['item_name']} ke {ent.name} (+{sale['net_gold']}G net, komisi -{sale['commission']}G).",
            )
            ent.set_speech(f"Keren! Beli {sale['item_name']}!", 4.0)
            if not prof.get("is_special_llm"):
                self.cashier_entity.set_speech(f"+{sale['net_gold']}G! Terima kasih {ent.name}!", 4.0)
            if hasattr(self.app, "overlay") and hasattr(self.app.overlay, "nav_rail"):
                self.app.overlay.nav_rail.set_badge(8, active=True, color=(42, 138, 76))
            if econ.total_display_count() == 0 and econ.total_warehouse_count() > 0:
                self.request_restock(silent_if_pending=True)

        cust["state"] = "LEAVING"
        exit_door = tuple(self._shop_poi().get("exit_door", (14, 14)))
        ent.set_target_grid(exit_door)

    def _process_customers(self, dt: float) -> None:
        if self._service_cooldown > 0:
            self._service_cooldown = max(0.0, self._service_cooldown - dt)

        self._customer_spawn_timer -= dt
        if self._customer_spawn_timer <= 0:
            self._customer_spawn_timer = 4.5
            self._spawn_customer_if_needed()

        poi = self._shop_poi()
        queue_spots = [tuple(p) for p in poi.get("customer_queue", [[15, 7], [14, 8]])]
        to_remove = []

        for idx, cust in enumerate(self.active_customers):
            ent: ShopNPCEntity = cust["entity"]
            ent.update(dt)
            if cust["state"] == "TO_COUNTER":
                if not ent.moving and not ent.path:
                    if idx == 0 and self._service_cooldown <= 0:
                        self._serve_front_customer(cust)
                        self._service_cooldown = 3.2
                    elif idx > 0 and cust["target"] != queue_spots[0] and self.active_customers[0]["state"] == "LEAVING":
                        cust["target"] = queue_spots[0]
                        ent.set_target_grid(queue_spots[0])
            elif cust["state"] == "LEAVING":
                if not ent.moving and not ent.path:
                    to_remove.append(cust)

        for c in to_remove:
            if c in self.active_customers:
                self.active_customers.remove(c)
                self._return_customer_to_world(c["profile"]["id"])

    def tick_background(self, dt: float) -> None:
        """Simulasi otomatis di background ketika Bolu berada di world map."""
        econ = getattr(self.app, "shop_economy", None)
        if not econ:
            return
        if econ.hired_cashier is None and econ.hired_stocker is None:
            return

        self._bg_timer += dt
        if self._bg_timer < 5.0:
            return
        self._bg_timer = 0.0

        changed = False
        # 1. Tukang stok memindahkan stok di background
        if econ.hired_stocker is not None and econ.total_display_count() < 2 and econ.total_warehouse_count() > 0:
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

        # 2. Kasir melayani pembeli di background jika etalase terisi
        if econ.hired_cashier is not None and econ.total_display_count() > 0:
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

    def update_in_shop(self, dt: float) -> None:
        if self.cashier_entity:
            self.cashier_entity.update(dt)
        self._process_stocker_fsm(dt)
        self._process_customers(dt)

    def get_render_entities(self) -> List[ShopNPCEntity]:
        res: List[ShopNPCEntity] = []
        if self.stocker_entity:
            res.append(self.stocker_entity)
        if self.cashier_entity:
            res.append(self.cashier_entity)
        for c in self.active_customers:
            res.append(c["entity"])
        return res
