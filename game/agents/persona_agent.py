"""PersonaAgentManager (Materi 10): Rekrutmen NPC berbasis NPCPersona, Read/Write Tools, Harness, & RAG.

Menjaga batas kata bubble chat (12-25 kata), Sliding Window (maks 6 pesan),
dan validasi nyata via Harness agar LLM tidak berhalusinasi.
"""

import json
import os
import re
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from ..core import config
from .llm_client import LLMClient


class PersonaAgentManager:
    """Mengelola percakapan rekrutmen (Materi 10) dan negosiasi pelanggan khusus dengan RAG."""

    MAX_SLIDING_WINDOW = 6

    # init persona, materi 10, state npc, trace
    # Menyiapkan klien LLM, memuat profil kandidat serta pelanggan dari JSON, dan mereset status awal agen.
    # Dipanggil di `game/app.py` saat game pertama kali dimulai untuk membuat `app.persona_manager`.
    # Seluruh 5 kandidat pegawai siap diajak bicara dan direkrut dengan nilai trust, gaji, dan komisi awal masing-masing.
    def __init__(self, app_ref: Any, llm_client: Optional[LLMClient] = None, profiles_path: Optional[str] = None):
        self.app = app_ref
        self.llm = llm_client or LLMClient()
        self.profiles_path = profiles_path or getattr(
            config, "NPC_PROFILES_FILE", os.path.join(config.DATA_DIR, "npc_profiles.json")
        )
        self.profiles: Dict[str, Dict[str, Any]] = {}
        self.customer_profiles: List[Dict[str, Any]] = []
        self.states: Dict[str, Dict[str, Any]] = {}
        self.model_overrides: Dict[str, str] = {}
        self.active_npc_id: Optional[str] = None
        self.pending_requests: Dict[str, str] = {}
        self.last_trace: Dict[str, Any] = {
            "npc_id": None,
            "npc_name": "-",
            "model": "-",
            "provider": "Offline Fallback",
            "tokens_est": 0,
            "reasoning_tokens": 0,
            "latency_ms": 0,
            "tools_summary": "",
            "read_tools": [],
            "llm_json": {},
            "raw_delta": 0,
            "clamped_delta": 0,
            "window_count": 0,
            "system_prompt": "",
            "user_prompt": "",
            "raw_text": "",
            "reasoning_text": "",
            "harness_verdict": "Belum ada percakapan di sesi ini.",
            "rag_snippets": [],
        }
        self.live_pipeline: Dict[str, Any] = {
            "npc_id": None,
            "npc_name": "-",
            "model": "-",
            "stage": "IDLE",
            "tools_summary": "",
            "rag_count": 0,
            "window_count": 0,
            "started_at": 0.0,
        }
        self._load_profiles()
        self.reset()

    # load json, npc_profiles, kandidat, pelanggan
    # Membaca file `data/npc_profiles.json` dan memisahkan data kandidat pegawai dengan profil pelanggan toko.
    # Dipanggil dari `PersonaAgentManager.__init__()` di `game/agents/persona_agent.py`.
    # Menentukan nama, sifat, syarat rekrutmen, gaji minimal, dan model LLM bawaan setiap NPC.
    def _load_profiles(self) -> None:
        if not os.path.exists(self.profiles_path):
            return
        with open(self.profiles_path, "r", encoding="utf-8") as f:
            doc = json.load(f)
        for p in doc.get("candidates", []):
            self.profiles[p["id"]] = p
        self.customer_profiles = list(doc.get("customers", []))

    # reset chat, reset trust, awal sesi
    # Mengembalikan seluruh status percakapan kandidat (trust, riwayat chat, memori episodik, status rekrut) ke kondisi awal.
    # Dipanggil dari `__init__()` serta saat game direset melalui `App.reset_game_state()` di `game/app.py`.
    # Memulai ulang sesi wawancara rekrutmen dari nol ketika permainan diulang.
    def reset(self) -> None:
        self.states = {}
        for nid, prof in self.profiles.items():
            self.states[nid] = {
                "trust": int(prof.get("initial_trust", 30)),
                "trust_threshold": int(prof.get("trust_threshold", 80)),
                "recruited": False,
                "assigned_role": None,
                "agreed_commission": float(prof.get("default_commission", 0.15)),
                "agreed_daily_wage": int(prof.get("default_daily_wage", 25)),
                "min_daily_wage": int(prof.get("min_daily_wage", 15)),
                "history": [{"sender": prof["name"], "text": prof.get("greeting", "Halo!")}],
                "episodic_memory": [],
                "backstage_promised": False,
                "last_reply": prof.get("greeting", "Halo!"),
            }
        self.active_npc_id = next(iter(self.profiles.keys()), None)
        self.pending_requests.clear()

    # ------------------------------------------------------------------ #
    # Read-Only Tools (Grounding ke state nyata Game)
    # ------------------------------------------------------------------ #
    # model npc, multi-model, get model
    # Mengambil model LLM aktif milik satu NPC (pilihan dropdown -> env -> profil JSON -> default).
    # Dipanggil oleh `send_player_message()`, `get_available_model_options()`, Tab 8 UI, dan `shop_mas.py` (kasir).
    # Memungkinkan setiap NPC memakai model AI berbeda sesuai pengaturan pemain.
    def get_npc_model(self, npc_id: str) -> str:
        if npc_id in self.model_overrides and self.model_overrides[npc_id]:
            return self.model_overrides[npc_id]
        prof = self.profiles.get(npc_id, {})
        return self.llm.resolve_model(npc_id, prof.get("llm_model", ""))

    # ganti model, dropdown model, set model
    # Menyimpan pilihan model LLM baru untuk satu NPC saat pemain mengganti dropdown di UI.
    # Dipanggil dari handler dropdown di `game/ui/tabs/tab_llm_agent.py`.
    # Pesan berikutnya ke NPC tersebut langsung memakai model baru yang dipilih.
    def set_npc_model(self, npc_id: str, model_id: str) -> str:
        """Mengubah model LLM untuk NPC tertentu secara dinamis dari UI."""
        cleaned = str(model_id or "").strip()
        if npc_id in self.profiles and cleaned:
            self.model_overrides[npc_id] = cleaned
        return self.get_npc_model(npc_id)

    # opsi dropdown, daftar model npc
    # Menggabungkan daftar model bawaan klien dengan model milik seluruh profil kandidat untuk dropdown UI.
    # Dipanggil dari `game/ui/tabs/tab_llm_agent.py` lalu meneruskannya ke `LLMClient.get_model_options()`.
    # Dropdown model menampilkan pilihan yang lengkap tanpa entri ganda.
    def get_available_model_options(self) -> List[Tuple[str, str]]:
        extras = [self.get_npc_model(nid) for nid in self.profiles]
        return self.llm.get_model_options(extra_models=extras)

    # read tool, profil kandidat, trust, gaji
    # Read Tool yang membaca identitas, trust, peran favorit, gaji, komisi, dan status rekrut satu kandidat.
    # Dipanggil dari sistem inspeksi atau UI untuk mengambil data nyata kandidat di `persona_agent.py`.
    # Menyediakan fakta akurat tentang kandidat agar tidak ada ketidaksesuaian antara status game dan dialog.
    def get_candidate_profile(self, npc_id: str) -> Dict[str, Any]:
        prof = self.profiles.get(npc_id, {})
        st = self.states.get(npc_id, {})
        return {
            "id": npc_id,
            "name": prof.get("name", npc_id),
            "title": prof.get("title", ""),
            "preferred_role": prof.get("preferred_role", "KASIR"),
            "trust": st.get("trust", 0),
            "trust_threshold": st.get("trust_threshold", 80),
            "recruited": st.get("recruited", False),
            "agreed_commission": st.get("agreed_commission", 0.15),
            "agreed_daily_wage": st.get("agreed_daily_wage", 25),
            "min_daily_wage": st.get("min_daily_wage", 15),
        }

    # read tool, inventaris, tas bolu, gudang, kunci rune
    # Read Tool yang membaca barang layak jual di tas Bolu dan isi gudang warung (mengecualikan Kunci Rune).
    # Dipanggil oleh `is_requirement_met()`, `_build_prompts()`, `_offline_fallback()`, dan `_apply_turn_result()` di `persona_agent.py`.
    # Mencegah NPC berhalusinasi tentang kepemilikan senjata dan menjadi bukti syarat rekrutmen Bram.
    def get_player_inventory(self) -> Dict[str, Any]:
        player = getattr(self.app, "player", None)
        econ = getattr(self.app, "shop_economy", None)
        raw_inv = list(getattr(player, "inventory", [])) if player else []
        sellable_items = []
        for item in raw_inv:
            if econ and econ.is_forbidden_item(str(item)):
                continue
            iid = econ.resolve_item_id(str(item)) if econ else None
            if iid:
                info = econ.get_item_info(iid)
                if info and info["name"] not in sellable_items:
                    sellable_items.append(info["name"])
        warehouse_names = []
        if econ:
            for iid, cnt in econ.warehouse_stock.items():
                if cnt > 0 and iid in econ.catalog:
                    warehouse_names.append(f"{econ.catalog[iid]['name']} x{cnt}")
        return {
            "inventory_sellable": sellable_items,
            "warehouse_items": warehouse_names,
            "has_weapon_or_artefact": bool(sellable_items or warehouse_names),
            "rune_keys_count": len(getattr(player, "rune_keys", [])) if player else 0,
        }

    # read tool, rekor duel, syarat raka
    # Read Tool yang membaca jumlah kemenangan duel Bolu melawan penjaga peta utama.
    # Dipanggil oleh `is_requirement_met()`, `_build_prompts()`, dan `_apply_turn_result()` di `persona_agent.py`.
    # Menjadi bukti nyata untuk syarat perekrutan Raka (minimal 1 kemenangan duel).
    def get_combat_record(self) -> Dict[str, Any]:
        wins = int(getattr(self.app, "duel_wins", 0))
        return {"duel_wins": wins, "has_duel_win": wins >= 1}

    # read tool, status toko, gold, slot pegawai
    # Read Tool yang membaca saldo Gold, keterisian slot Kasir/Tukang Stok/Orchestrator, serta jumlah stok gudang dan etalase.
    # Dipanggil oleh `is_requirement_met()`, `_build_prompts()`, dan `_apply_turn_result()` di `persona_agent.py`.
    # Menjadi acuan syarat rekrutmen Mandor Kiki dan konteks kondisi warung bagi LLM.
    def get_shop_status(self) -> Dict[str, Any]:
        econ = getattr(self.app, "shop_economy", None)
        if not econ:
            return {"cashier_filled": False, "stocker_filled": False, "orchestrator_filled": False, "gold": 0}
        return {
            "gold": econ.gold,
            "cashier_filled": econ.hired_cashier is not None,
            "stocker_filled": econ.hired_stocker is not None,
            "orchestrator_filled": getattr(econ, "hired_orchestrator", None) is not None,
            "warehouse_total": econ.total_warehouse_count(),
            "display_total": econ.total_display_count(),
        }

    # harness, syarat rekrut, validasi nyata, requirement
    # Memeriksa apakah syarat dunia nyata milik seorang kandidat sudah terpenuhi secara faktual di dalam game.
    # Dipanggil oleh Harness `recruit_npc()` dan `_apply_turn_result()` di `persona_agent.py`, serta tampilan UI Tab 8.
    # Memblokir rekrutmen jika syarat belum sah meski pemain mencoba merayu LLM lewat teks.
    def is_requirement_met(self, npc_id: str) -> Tuple[bool, str]:
        prof = self.profiles.get(npc_id, {})
        st = self.states.get(npc_id, {})
        req_key = prof.get("requirement_key", "")
        if req_key == "has_weapon_or_artefact":
            inv = self.get_player_inventory()
            if inv["has_weapon_or_artefact"]:
                return True, f"Terbukti punya barang ({len(inv['inventory_sellable'])} tas, {len(inv['warehouse_items'])} gudang)"
            return False, "Belum ada senjata/artefak nyata di tas atau gudang"
        if req_key == "reasonable_commission":
            comm = float(st.get("agreed_commission", 0.0))
            if 0.15 <= comm <= 0.25:
                return True, f"Komisi {int(round(comm * 100))}% sesuai kontrak (15%-25%)"
            return False, f"Tawarkan komisi 15%-25% (saat ini {int(round(comm * 100))}%)"
        if req_key == "backstage_assurance":
            if st.get("backstage_promised", False):
                return True, "Dijanjikan tugas gudang <-> etalase (belakang layar)"
            return False, "Yakinkan bekerja di belakang layar/gudang"
        if req_key == "min_duel_wins":
            rec = self.get_combat_record()
            if rec["has_duel_win"]:
                return True, f"Rekor menang duel: {rec['duel_wins']}x (Terverifikasi)"
            return False, "Butuh minimal 1 kemenangan duel melawan Oyen/Kuro/Shiro"
        if req_key == "has_at_least_one_staff":
            shp = self.get_shop_status()
            if shp.get("cashier_filled") or shp.get("stocker_filled"):
                return True, "Warung sudah punya pegawai aktif untuk diorkestrasi!"
            return False, "Rekrut minimal 1 Kasir atau Tukang Stok lebih dulu"
        return True, "Terpenuhi"

    # ------------------------------------------------------------------ #
    # Write Tool + Harness Guardrails
    # ------------------------------------------------------------------ #
    # write tool, recruit_npc, kontrak kerja, harness guardrail, komisi, gaji
    # Write Tool ber-Harness yang mengesahkan kontrak kerja pegawai setelah melewati seluruh validasi keamanan.
    # Dipanggil dari `_apply_turn_result()` saat LLM/fallback memberi `OFFER_RECRUIT` atau tombol Rekrut di `tab_llm_agent.py`; memanggil `app.on_npc_recruited()`.
    # Menyimpan kontrak gaji dan komisi ke `ShopEconomy` lalu memindahkan NPC bertugas di interior warung.
    def recruit_npc(
        self,
        npc_id: str,
        role: Optional[str] = None,
        agreed_commission: Optional[float] = None,
        agreed_daily_wage: Optional[int] = None,
    ) -> Tuple[bool, str]:
        prof = self.profiles.get(npc_id)
        st = self.states.get(npc_id)
        if not prof or not st:
            return False, "Kandidat tidak ditemukan."
        if st["recruited"]:
            return False, f"{prof['name']} sudah bekerja di Warung Bolu ({st['assigned_role']})."

        target_role = (role or prof.get("preferred_role", "KASIR")).upper()
        if target_role not in ("KASIR", "STOK", "ORCHESTRATOR"):
            target_role = prof.get("preferred_role", "KASIR")

        econ = getattr(self.app, "shop_economy", None)
        if econ:
            if target_role == "KASIR" and econ.hired_cashier is not None:
                return False, f"HARNESS: Slot Kasir sudah diisi {econ.hired_cashier['name']}."
            if target_role == "STOK" and econ.hired_stocker is not None:
                return False, f"HARNESS: Slot Tukang Stok sudah diisi {econ.hired_stocker['name']}."
            if target_role == "ORCHESTRATOR" and getattr(econ, "hired_orchestrator", None) is not None:
                return False, f"HARNESS: Slot Orchestrator sudah diisi {econ.hired_orchestrator['name']}."

        if st["trust"] < st["trust_threshold"]:
            return False, f"HARNESS: Trust {prof['name']} baru {st['trust']}/{st['trust_threshold']}."

        req_ok, req_msg = self.is_requirement_met(npc_id)
        if not req_ok:
            return False, f"HARNESS: Syarat nyata belum terpenuhi ({req_msg})."

        min_wage = int(prof.get("min_daily_wage", 15))
        raw_wage = agreed_daily_wage if agreed_daily_wage is not None else st.get("agreed_daily_wage", prof.get("default_daily_wage", 25))
        wage = max(10, min(120, int(raw_wage)))
        if wage < min_wage:
            return False, f"HARNESS: Gaji harian {wage}G/hari di bawah batas minimal {prof['name']} ({min_wage}G/hari)."

        comm = float(agreed_commission if agreed_commission is not None else st.get("agreed_commission", 0.15))
        if comm > 1.0:
            comm = comm / 100.0
        comm = max(0.10, min(0.30, comm))

        st["recruited"] = True
        st["assigned_role"] = target_role
        st["agreed_commission"] = comm
        st["agreed_daily_wage"] = wage
        contract = {
            "npc_id": npc_id,
            "name": prof["name"],
            "role": target_role,
            "commission": comm,
            "daily_wage": wage,
            "sprite_dir": prof["sprite_dir"],
        }
        if econ:
            if target_role == "KASIR":
                econ.hired_cashier = contract
            elif target_role == "ORCHESTRATOR":
                econ.hired_orchestrator = contract
            else:
                econ.hired_stocker = contract

        if hasattr(self.app, "on_npc_recruited"):
            self.app.on_npc_recruited(npc_id, contract)
        return True, f"SUKSES! {prof['name']} resmi direkrut sebagai {target_role} (gaji {wage}G/hari, komisi {int(round(comm * 100))}%)."

    def force_recruit_for_demo(self, npc_id: str, role: Optional[str] = None) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Merekrut kandidat NPC langsung untuk Mode Demo tanpa hambatan syarat/trust."""
        prof = self.profiles.get(npc_id)
        st = self.states.get(npc_id)
        if not prof or not st:
            return False, None
        target_role = (role or prof.get("preferred_role", "KASIR")).upper()
        if target_role not in ("KASIR", "STOK", "ORCHESTRATOR"):
            target_role = prof.get("preferred_role", "KASIR")
        econ = getattr(self.app, "shop_economy", None)
        if econ:
            if target_role == "KASIR" and econ.hired_cashier is not None:
                return False, None
            if target_role == "STOK" and econ.hired_stocker is not None:
                return False, None
            if target_role == "ORCHESTRATOR" and getattr(econ, "hired_orchestrator", None) is not None:
                return False, None

        st["trust"] = max(int(st.get("trust", 45)), int(st.get("trust_threshold", 65)))
        st["backstage_promised"] = True
        st["recruited"] = True
        st["assigned_role"] = target_role
        wage = int(st.get("agreed_daily_wage", prof.get("default_daily_wage", 25)))
        comm = float(st.get("agreed_commission", prof.get("default_commission", 0.15)))
        contract = {
            "npc_id": npc_id,
            "name": prof["name"],
            "role": target_role,
            "commission": comm,
            "daily_wage": wage,
            "sprite_dir": prof["sprite_dir"],
        }
        if econ:
            if target_role == "KASIR":
                econ.hired_cashier = contract
            elif target_role == "ORCHESTRATOR":
                econ.hired_orchestrator = contract
            else:
                econ.hired_stocker = contract
        if hasattr(self.app, "on_npc_recruited"):
            self.app.on_npc_recruited(npc_id, contract)
        return True, contract

    def unrecruit_for_demo(self, npc_id: str, role: Optional[str] = None) -> None:
        """Membatalkan rekrutmen NPC yang hanya dipasang oleh Mode Demo."""
        st = self.states.get(npc_id)
        if st:
            st["recruited"] = False
            st["assigned_role"] = None
        econ = getattr(self.app, "shop_economy", None)
        if econ:
            if (role == "KASIR" or (econ.hired_cashier and econ.hired_cashier.get("npc_id") == npc_id)):
                if econ.hired_cashier and econ.hired_cashier.get("npc_id") == npc_id:
                    econ.hired_cashier = None
            if (role == "STOK" or (econ.hired_stocker and econ.hired_stocker.get("npc_id") == npc_id)):
                if econ.hired_stocker and econ.hired_stocker.get("npc_id") == npc_id:
                    econ.hired_stocker = None
            if (role == "ORCHESTRATOR" or (getattr(econ, "hired_orchestrator", None) and econ.hired_orchestrator.get("npc_id") == npc_id)):
                if econ.hired_orchestrator and econ.hired_orchestrator.get("npc_id") == npc_id:
                    econ.hired_orchestrator = None
        cand = getattr(self.app, "world_shop_candidates", {}).get(npc_id)
        if cand:
            cand.visible = True

    # ------------------------------------------------------------------ #
    # Prompt & Deterministic Offline Fallback
    # ------------------------------------------------------------------ #
    # regex komisi, parse persen, negosiasi komisi
    # Mengekstrak tawaran angka persentase komisi (contoh `20%` -> `0.20`) dari kalimat pemain.
    # Dipanggil oleh `_offline_fallback()` di `game/agents/persona_agent.py`.
    # Memungkinkan negosiasi komisi tetap berfungsi akurat meskipun game berjalan di mode OFFLINE.
    def _parse_commission_from_text(self, text: str) -> Optional[float]:
        m = re.search(r"(\d{1,2})\s*(?:%|persen)", text.lower())
        if not m:
            return None
        val = int(m.group(1))
        return val / 100.0

    # regex gaji, parse gaji harian, negosiasi gaji
    # Mengekstrak tawaran angka gaji harian (contoh `30 koin/hari` -> `30`) dari kalimat pemain.
    # Dipanggil oleh `_offline_fallback()` dan `_apply_turn_result()` di `game/agents/persona_agent.py`.
    # Tawaran gaji dari percakapan pemain selalu tercatat rapi untuk dipotong setiap pergantian hari.
    def _parse_daily_wage_from_text(self, text: str) -> Optional[int]:
        low = text.lower()
        patterns = [
            r"(\d{1,3})\s*(?:koin|gold|g)(?:\s*/\s*hari|\s*per\s*hari|\b)",
            r"(?:gaji|upah|bayar(?:an)?|digaji|dibayar)\s*(?:harian)?\s*(?:sebesar|sebanyak)?\s*(\d{1,3})\b(?!\s*%|\s*persen)",
        ]
        for pat in patterns:
            m = re.search(pat, low)
            if m:
                return int(m.group(1))
        return None

    # system prompt, user prompt, rag, sliding window, format json
    # Menyusun System Prompt dan User Prompt berisi persona NPC, Read Tools, RAG katalog (top_k=2), dan sliding window (6 pesan).
    # Dipanggil oleh `send_player_message()` di `persona_agent.py` sebelum dikirim ke `LLMClient`.
    # Menjaga balasan LLM tetap sesuai karakter, sadar fakta game, dan tidak mengarang nama atau harga item.
    def _build_prompts(self, npc_id: str, player_text: str) -> Tuple[str, str, List[Dict[str, Any]]]:
        prof = self.profiles[npc_id]
        st = self.states[npc_id]
        inv = self.get_player_inventory()
        rec = self.get_combat_record()
        shop_st = self.get_shop_status()
        econ = getattr(self.app, "shop_economy", None)
        rag_items = econ.retrieve_rag_context(player_text, top_k=2) if econ else []

        history_slice = st["history"][-self.MAX_SLIDING_WINDOW :]
        hist_str = "\n".join(f"{h['sender']}: {h['text']}" for h in history_slice)
        rag_str = "\n".join(f"- {it['name']} ({it['base_price']}G): {it['lore_rag']}" for it in rag_items)

        system_prompt = (
            f"Kamu berperan sebagai {prof['name']} ({prof['title']}) di desa game Bakekok. "
            f"Sifat: {prof['tone']} Peran pilihan: {prof['preferred_role']}. "
            f"Gaji minimal harianmu: {prof.get('min_daily_wage', 15)} koin/hari. "
            f"Jika Bolu sopan, relevan, atau menawar gaji/komisi yang wajar, bersikaplah ramah dan berikan trust_delta positif yang royal (+18 sampai +35) agar negosiasi terasa lancar. "
            f"Jika Bolu menawar gaji harian (koin/G per hari), isi agreed_daily_wage dengan angka tawaran (10..120) jika wajar, dan naikkan/turunkan trust_delta sesuai kecukupan gaji. "
            f"Jawab singkat 12-25 kata (maks 2 kalimat) dalam Bahasa Indonesia. "
            f"KEMBALIKAN HANYA JSON VALID: "
            f'{{"reply": str, "trust_delta": int (-15..40), "intent": "NEUTRAL|INTERESTED|OFFER_RECRUIT|REJECT", "agreed_commission": float_or_null, "agreed_daily_wage": int_or_null}}'
        )
        user_prompt = (
            f"[STATE] Trust={st['trust']}/{st['trust_threshold']} | DailyWage={st['agreed_daily_wage']}G (Min={prof.get('min_daily_wage', 15)}G) "
            f"| Inv={inv['inventory_sellable'] + inv['warehouse_items']} "
            f"| DuelWins={rec['duel_wins']} | ShopCashier={shop_st['cashier_filled']} Stocker={shop_st['stocker_filled']}\n"
            f"[RAG KATALOG]\n{rag_str}\n"
            f"[SLIDING WINDOW]\n{hist_str}\n"
            f"Bolu berkata: {player_text}"
        )
        return system_prompt, user_prompt, rag_items

    # offline fallback, deterministik, kata kunci chat
    # Menghasilkan balasan JSON deterministik berbasis kata kunci ketika mode OFFLINE atau API LLM gagal/timeout.
    # Diberikan sebagai `fallback_fn` dari `send_player_message()` ke `LLMClient.run_sync()` / `submit_async()`.
    # Percakapan rekrutmen tetap bisa dimainkan sampai selesai meski tidak ada internet atau API key.
    def _offline_fallback(self, npc_id: str, player_text: str) -> Dict[str, Any]:
        prof = self.profiles[npc_id]
        st = self.states[npc_id]
        low = player_text.lower()
        inv = self.get_player_inventory()
        rec = self.get_combat_record()

        delta = 6
        intent = "NEUTRAL"
        comm_offer = self._parse_commission_from_text(player_text)
        wage_offer = self._parse_daily_wage_from_text(player_text)
        reply = ""

        # Penalti kata negatif (hindari false-positive substring misal "0%" di dalam "20%")
        is_negative = False
        for bad in prof.get("disliked_keywords", []):
            bad_l = str(bad).lower()
            if "%" in bad_l:
                if re.search(rf"(?<!\d){re.escape(bad_l)}", low):
                    is_negative = True
                    break
            elif re.search(rf"\b{re.escape(bad_l)}\b", low):
                is_negative = True
                break
        if is_negative:
            delta = -8
            intent = "REJECT"
            reply = "Wah, nada bicaramu bikin aku ragu. Warung butuh kerja sama yang adil, Bolu."
            return {"reply": reply, "trust_delta": delta, "intent": intent, "agreed_commission": None}

        req_key = prof.get("requirement_key", "")
        if req_key == "has_weapon_or_artefact":
            if any(k in low for k in ("tunjuk", "lihat", "punya", "senjata", "pedang", "artefak", "gudang", "item")):
                if inv["has_weapon_or_artefact"]:
                    first_item = (inv["inventory_sellable"] or inv["warehouse_items"])[0]
                    delta = 35
                    intent = "INTERESTED"
                    reply = f"Wah, {first_item}! Tempaannya mantap. Senjata seperti ini layak dipajang di etalase!"
                else:
                    delta = -3
                    reply = "Mana senjatanya? Buka peti atau kalahkan penjaga dulu biar gudangmu terisi nyata."
            elif any(k in low for k in prof.get("liked_keywords", [])):
                delta = 24
                intent = "INTERESTED"
                reply = "Aku suka semangatmu merawat kualitas senjata. Bawa barang bagus ke warung ya!"
        elif req_key == "reasonable_commission":
            if comm_offer is not None:
                if 0.15 <= comm_offer <= 0.25:
                    delta = 35
                    intent = "INTERESTED"
                    reply = f"Komisi {int(round(comm_offer * 100))}% masuk hitunganku! Aku siap jaga kasir dan catat setiap transaksi."
                elif comm_offer < 0.15:
                    delta = -6
                    intent = "REJECT"
                    reply = f"{int(round(comm_offer * 100))}% terlalu kecil untuk tanggung jawab kasir. Naikkan ke kisaran 15%-25%!"
                else:
                    delta = 24
                    reply = f"{int(round(comm_offer * 100))}% cukup tinggi, pastikan margin profit warungmu tetap aman, Bolu."
            elif any(k in low for k in prof.get("liked_keywords", [])):
                delta = 24
                intent = "INTERESTED"
                reply = "Soal bagi hasil kita bisa sepakat di 15%-25%. Coba ajukan angka komisinya!"
        elif req_key == "backstage_assurance":
            if any(k in low for k in ("belakang", "gudang", "etalase", "rapi", "tenang", "tidak bertemu")):
                st["backstage_promised"] = True
                delta = 35
                intent = "INTERESTED"
                reply = "Bagus kalau tugasnya merapikan gudang dan mengisi etalase. Aku jauh lebih nyaman bekerja di sana!"
            elif any(k in low for k in prof.get("liked_keywords", [])):
                delta = 24
                intent = "INTERESTED"
                reply = "Terima kasih sudah ramah. Selama tidak jadi kasir depan, aku siap bantu tata barang."
        elif req_key == "min_duel_wins":
            if any(k in low for k in ("menang", "duel", "kalahkan", "oyen", "kuro", "shiro", "rekor", "tunjuk")):
                if rec["has_duel_win"]:
                    delta = 35
                    intent = "INTERESTED"
                    reply = f"{rec['duel_wins']} kemenangan duel! Kamu petarung sejati. Aku bangga bisa mengawal warungmu!"
                else:
                    delta = -3
                    reply = "Catatan duelmu masih kosong. Kalahkan dulu Oyen, Kuro, atau Shiro agar aku yakin."
            elif any(k in low for k in prof.get("liked_keywords", [])):
                delta = 24
                intent = "INTERESTED"
                reply = "Semangat petualangmu bagus, tinggal buktikan dengan satu kemenangan duel di peta."
        elif req_key == "has_at_least_one_staff":
            shp = self.get_shop_status()
            if shp.get("cashier_filled") or shp.get("stocker_filled"):
                delta = 35
                intent = "INTERESTED"
                reply = "Kulihat warungmu sudah punya pegawai! Dengan orkestrasiku, Task Ledger & restok bakal otomatis rapi."
            elif any(k in low for k in prof.get("liked_keywords", [])):
                delta = 22
                reply = "Ide koordinasimu bagus, rekrut dulu 1 Kasir atau Tukang Stok supaya ada tim yang kuorkestrasi."

        if any(k in low for k in ("rekrut", "gabung", "kerja", "ayo", "ikut")):
            intent = "OFFER_RECRUIT"
            if not reply:
                delta = 22
                reply = "Menarik! Pastikan syarat dan kepercayaanku cukup sebelum kita teken kontrak kerja."

        if wage_offer is not None:
            min_w = int(prof.get("min_daily_wage", 15))
            if wage_offer < min_w:
                delta = -6
                intent = "REJECT"
                reply = f"Gaji {wage_offer}G/hari terlalu kecil! Minimal {min_w}G/hari agar aku mau ikut bekerja."
                return {
                    "reply": reply,
                    "trust_delta": max(-15, min(40, delta)),
                    "intent": intent,
                    "agreed_commission": comm_offer,
                    "agreed_daily_wage": wage_offer,
                }
            if not reply:
                delta = max(delta, 28)
                intent = "INTERESTED" if intent == "NEUTRAL" else intent
                reply = f"Kesepakatan gaji {wage_offer}G per hari masuk akal! Ayo lengkapi syarat supaya kita segera kerja bareng."

        if not reply:
            if any(k in low for k in prof.get("liked_keywords", [])):
                delta = 24
                intent = "INTERESTED"
                reply = f"Kedengarannya bagus, Bolu. Warung senjata dan artefakmu punya masa depan cerah."
            else:
                delta = 15
                reply = f"Ceritakan lebih jelas rencanamu untuk warung, biar aku makin yakin bergabung."

        return {
            "reply": reply,
            "trust_delta": max(-15, min(40, delta)),
            "intent": intent,
            "agreed_commission": comm_offer,
            "agreed_daily_wage": wage_offer,
        }

    # harness clamp, trust_delta, episodic memory, trace modal, batas 28 kata
    # Memvalidasi dan menerapkan output JSON LLM ke state NPC (Harness clamp, update memori, panggil `recruit_npc`, simpan trace).
    # Dipanggil dari `send_player_message()` (sync/offline) atau `poll_async_replies()` (async) di `game/agents/persona_agent.py`.
    # Memperbarui Trust, gaji, komisi, riwayat chat, bubble dialog, dan mengisi data modal Inspect Prompt & Trace.
    def _apply_turn_result(
        self,
        npc_id: str,
        player_text: str,
        raw_result: Dict[str, Any],
        rag_items: List[Dict[str, Any]],
        sys_prompt: str = "",
        usr_prompt: str = "",
    ) -> Dict[str, Any]:
        prof = self.profiles[npc_id]
        st = self.states[npc_id]

        # Clamp trust_delta (lebih ramah agar rekrutmen lancar tanpa memakan terlalu banyak giliran)
        raw_delta = int(raw_result.get("trust_delta", 0))
        if 1 <= raw_delta < 15:
            raw_delta += 8
        clamped_delta = max(-15, min(40, raw_delta))
        st["trust"] = max(0, min(100, st["trust"] + clamped_delta))

        comm = raw_result.get("agreed_commission")
        if comm is not None:
            try:
                cval = float(comm)
                if cval > 1.0:
                    cval /= 100.0
                if 0.05 <= cval <= 0.40:
                    st["agreed_commission"] = cval
            except Exception:
                pass

        wage_raw = raw_result.get("agreed_daily_wage")
        if wage_raw is None:
            wage_raw = self._parse_daily_wage_from_text(player_text)
        if wage_raw is not None:
            try:
                wval = max(10, min(120, int(round(float(wage_raw)))))
                st["agreed_daily_wage"] = wval
            except Exception:
                pass

        if any(k in player_text.lower() for k in ("belakang", "gudang", "etalase", "tenang")):
            st["backstage_promised"] = True

        # Batas panjang kata bubble chat (maks 28 kata)
        reply_words = str(raw_result.get("reply", "Baik, aku mengerti.")).split()
        reply = " ".join(reply_words[:28])

        intent = str(raw_result.get("intent", "NEUTRAL")).upper()
        harness_verdict = f"Trust {st['trust']}/{st['trust_threshold']} (delta {clamped_delta:+d})"
        recruited_now = False

        if intent == "OFFER_RECRUIT" or (st["trust"] >= st["trust_threshold"] and any(w in player_text.lower() for w in ("rekrut", "gabung", "kerja"))):
            ok, msg = self.recruit_npc(npc_id, prof.get("preferred_role"), st.get("agreed_commission"))
            harness_verdict = msg
            if ok:
                recruited_now = True
                reply = f"Deal! Aku resmi jadi {st['assigned_role']} di Warung Bolu. Sampai jumpa di toko!"
            elif st["trust"] >= st["trust_threshold"]:
                # Jangan sampai terlihat mentok tanpa alasan jelas
                req_ok, req_msg = self.is_requirement_met(npc_id)
                if not req_ok:
                    reply = f"Aku percaya padamu, tapi {req_msg}."

        st["last_reply"] = reply
        st["history"].append({"sender": "Bolu", "text": player_text})
        st["history"].append({"sender": prof["name"], "text": reply})
        if len(st["history"]) > self.MAX_SLIDING_WINDOW:
            st["history"] = st["history"][-self.MAX_SLIDING_WINDOW :]

        ep_fact = f"Turn({prof['name']}): delta={clamped_delta:+d}, trust={st['trust']}%"
        if ep_fact not in st["episodic_memory"]:
            st["episodic_memory"].append(ep_fact)
            st["episodic_memory"] = st["episodic_memory"][-4:]

        inv_tool = self.get_player_inventory()
        cbt_tool = self.get_combat_record()
        shp_tool = self.get_shop_status()
        tools_summary = (
            f"Bag={inv_tool.get('bag_count', 0)}, Gudang={shp_tool.get('warehouse_total', 0)}, "
            f"Duel={cbt_tool.get('duel_wins', 0)}, Gold={shp_tool.get('gold', 0)}G"
        )

        self.last_trace = {
            "npc_id": npc_id,
            "npc_name": prof["name"],
            "model": self.get_npc_model(npc_id),
            "provider": raw_result.get("_provider", self.llm.last_provider_note),
            "tokens_est": raw_result.get("_tokens_est", 32),
            "reasoning_tokens": raw_result.get("_reasoning_tokens", 0),
            "latency_ms": raw_result.get("_latency_ms", 0),
            "tools_summary": tools_summary,
            "read_tools": [
                "get_candidate_profile",
                "get_player_inventory",
                "get_combat_record",
                "get_shop_status",
            ],
            "llm_json": {
                "reply": reply,
                "trust_delta": clamped_delta,
                "intent": intent,
                "agreed_commission": st.get("agreed_commission"),
                "agreed_daily_wage": st.get("agreed_daily_wage"),
            },
            "raw_delta": raw_delta,
            "clamped_delta": clamped_delta,
            "window_count": len(st.get("history", [])),
            "system_prompt": sys_prompt,
            "user_prompt": usr_prompt,
            "raw_text": str(raw_result.get("_raw_text", "")),
            "reasoning_text": str(raw_result.get("_reasoning_text", "")),
            "harness_verdict": harness_verdict,
            "recruited_now": recruited_now,
            "rag_snippets": [f"{it['name']}: {it['lore_rag'][:64]}..." for it in rag_items],
        }
        self.live_pipeline.update({
            "npc_id": npc_id,
            "npc_name": prof["name"],
            "model": self.get_npc_model(npc_id),
            "stage": "HARNESS_OK",
            "tools_summary": tools_summary,
            "rag_count": len(rag_items),
            "window_count": len(st.get("history", [])),
        })
        return self.last_trace

    # kirim pesan, chat npc, pipeline 5 tahap, live pipeline
    # Titik masuk utama ketika Bolu mengirim satu pesan chat ke kandidat NPC.
    # Dipanggil dari `game/ui/shop_chat_ui.py` / `game/app.py`; menyusun prompt, memperbarui pipeline live, lalu memanggil `LLMClient`.
    # Memicu status THINKING di Tab 8 dan mengirim permintaan balasan NPC tanpa menghentikan animasi game.
    def send_player_message(self, npc_id: str, player_text: str, sync: bool = False) -> Optional[Dict[str, Any]]:
        txt = str(player_text or "").strip()[:200]
        if not txt or npc_id not in self.profiles:
            return None
        self.active_npc_id = npc_id
        sys_p, usr_p, rag_items = self._build_prompts(npc_id, txt)
        inv_tool = self.get_player_inventory()
        cbt_tool = self.get_combat_record()
        shp_tool = self.get_shop_status()
        npc_model = self.get_npc_model(npc_id)
        self.live_pipeline = {
            "npc_id": npc_id,
            "npc_name": self.profiles[npc_id]["name"],
            "model": npc_model,
            "stage": "CALLING_LLM",
            "tools_summary": f"Bag={inv_tool.get('bag_count', 0)}, Gudang={shp_tool.get('warehouse_total', 0)}, Duel={cbt_tool.get('duel_wins', 0)}, Gold={shp_tool.get('gold', 0)}G",
            "rag_count": len(rag_items),
            "window_count": len(self.states.get(npc_id, {}).get("history", [])),
            "started_at": time.perf_counter(),
        }

        def _fb():
            return self._offline_fallback(npc_id, txt)

        if sync or self.llm.mode == "OFFLINE":
            res = self.llm.run_sync(sys_p, usr_p, _fb, max_output_tokens=160, model_override=npc_model)
            return self._apply_turn_result(npc_id, txt, res, rag_items, sys_prompt=sys_p, usr_prompt=usr_p)

        req_id = str(uuid.uuid4())
        self.pending_requests[req_id] = (npc_id, txt, rag_items, sys_p, usr_p)  # type: ignore
        self.llm.submit_async(req_id, npc_id, sys_p, usr_p, _fb, max_output_tokens=160, model_override=npc_model)
        return None

    # polling async, ambil balasan llm, update frame
    # Memeriksa hasil balasan LLM yang sudah selesai di background thread lalu menerapkannya ke NPC terkait.
    # Dipanggil setiap frame dari `App._update()` di `game/app.py`; mengambil data dari `LLMClient.poll_results()`.
    # Menampilkan balasan NPC secara otomatis begitu selesai direspons oleh server LLM.
    def poll_async_replies(self) -> List[Dict[str, Any]]:
        completed = []
        for item in self.llm.poll_results():
            req_id = item["request_id"]
            meta = self.pending_requests.pop(req_id, None)
            if meta:
                npc_id, txt, rag_items, sys_p, usr_p = meta  # type: ignore
                trace = self._apply_turn_result(npc_id, txt, item["result"], rag_items, sys_prompt=sys_p, usr_prompt=usr_p)
                completed.append(trace)
        return completed
