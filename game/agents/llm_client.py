"""LLMClient: Antarmuka non-blocking untuk Gemini / OpenAI-compatible API + Offline Fallback.

Berjalan dengan threading.Thread + queue.Queue sehingga game loop 60 FPS tidak terblokir.
"""

import json
import os
import queue
import re
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from ..core import config


# dotenv, env, api key, konfigurasi, load_dotenv
# Membaca pasangan kunci=nilai dari file `.env` untuk mengambil API key, base URL, dan nama model.
# Dipanggil di `game/agents/llm_client.py` dari `LLMClient.refresh_credentials()`; memeriksa file `.env` di folder `Game-AI/` maupun induknya.
# Menentukan apakah fitur chat NPC dan negosiasi toko dapat memakai mode ONLINE atau hanya OFFLINE fallback.
def _load_dotenv_vars() -> Dict[str, str]:
    env_vars: Dict[str, str] = {}
    candidates = [
        os.path.join(config.BASE_DIR, ".env"),
        os.path.join(os.path.dirname(config.BASE_DIR), ".env"),
    ]
    # loop env, baca file env, parsing env
    # Mengecek setiap lokasi kandidat file `.env` yang ada di disk dan mem-parsing baris konfigurasi.
    # Berjalan di dalam `_load_dotenv_vars()` di `game/agents/llm_client.py` sebelum nilai dikembalikan ke `refresh_credentials()`.
    # Konfigurasi koneksi LLM dapat terbaca baik saat game dijalankan dari folder utama maupun subfolder.
    for path in candidates:
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                for raw in f:
                    line = raw.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    env_vars[k.strip()] = v.strip().strip('"').strip("'")
        except Exception:
            pass
    return env_vars


class LLMClient:
    """Client hybrid: Online API (jika key tersedia & mode ONLINE) + Deterministic Offline Fallback."""

    CURATED_MODEL_OPTIONS: List[Tuple[str, str]] = [
        ("oc/deepseek-v4.1-flash-free", "DeepSeek v4.1 Flash (oc)"),
        ("gemini/gemini-3-flash-preview", "Gemini 3 Flash (gemini)"),
        ("oc/mimo-v2.6-flash-free", "MiMo v2.6 Flash (oc)"),
        ("oc/nemotron-3.5-lightning-free", "Nemotron 3.5 Lightning (oc)"),
        ("oc/hy4-flash-free", "HY4 Flash (oc)"),
        ("oc/big-pickle", "Big Pickle (oc)"),
    ]
    DIRECT_GEMINI_OPTIONS: List[Tuple[str, str]] = [
        ("gemini-2.5-flash", "Gemini 2.5 Flash (Direct)"),
        ("gemini-3-flash-preview", "Gemini 3 Flash (Direct)"),
        ("gemini-2.5-flash-lite", "Gemini 2.5 Flash Lite (Direct)"),
    ]

    # init llm, antrean async, mode offline, live status
    # Menyiapkan antrean hasil asinkron, status live streaming, mode awal OFFLINE, lalu memuat kredensial.
    # Dipanggil saat `PersonaAgentManager` di `game/agents/persona_agent.py` membuat instance `LLMClient()` ketika game mulai.
    # Game selalu siap berjalan di mode OFFLINE yang stabil sejak detik pertama tanpa mewajibkan API key.
    def __init__(self):
        self._result_queue: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self.pending_count: int = 0
        self.mode: str = "OFFLINE"  # "OFFLINE" atau "ONLINE"
        self.last_provider_note: str = "Deterministic Offline Fallback"
        self.live_status: Dict[str, Any] = {
            "stage": "IDLE",
            "model": "",
            "started_at": 0.0,
            "stream_preview": "",
            "reasoning_preview": "",
            "reasoning_tokens": 0,
        }
        self.refresh_credentials()

    # refresh key, reload env, gemini key, openai key, base url
    # Memuat ulang API key, endpoint URL, dan model default dari environment variable maupun file `.env`.
    # Dipanggil dari `LLMClient.__init__()` serta tombol toggle mode di `game/ui/tabs/tab_llm_agent.py` dan `tab_settings.py`.
    # Perubahan isi `.env` langsung terbaca saat menekan tombol ONLINE/OFFLINE tanpa perlu restart game.
    def refresh_credentials(self) -> None:
        dotenv = _load_dotenv_vars()
        self._dotenv = dotenv
        self.gemini_key = os.environ.get("GEMINI_API_KEY") or dotenv.get("GEMINI_API_KEY", "")
        self.openai_key = (
            os.environ.get("LLM_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
            or dotenv.get("LLM_API_KEY")
            or dotenv.get("OPENAI_API_KEY", "")
        )
        self.openai_base = (
            os.environ.get("LLM_API_BASE")
            or dotenv.get("LLM_API_BASE")
            or "https://api.openai.com/v1"
        ).rstrip("/")
        raw_model = (
            os.environ.get("LLM_MODEL")
            or dotenv.get("LLM_MODEL")
            or ("gemini-2.5-flash" if self.gemini_key else "gpt-4o-mini")
        )
        if self.gemini_key and not self.openai_key:
            raw_model = self._normalize_direct_gemini(raw_model)
        self.model_name = raw_model

    # cek gemini langsung, direct gemini
    # Mengecek apakah klien hanya memiliki Gemini API key langsung tanpa OpenAI-compatible key.
    # Dipanggil internal oleh `refresh_credentials()`, `resolve_model()`, `get_model_options()`, dan `_invoke_online()` di `llm_client.py`.
    # Menentukan apakah pilihan dropdown dan request API diarahkan langsung ke server Google Gemini.
    def _is_direct_gemini_only(self) -> bool:
        return bool(self.gemini_key and not self.openai_key)

    # format model gemini, normalisasi model, hapus prefix
    # Menyesuaikan format ID model (menghapus prefix `gemini/` atau mengganti ke default) agar valid untuk API Gemini langsung.
    # Dipanggil internal di `game/agents/llm_client.py` saat mode direct Gemini aktif sebelum request dikirim.
    # Mencegah error nama model tidak dikenal ketika pemain memakai `GEMINI_API_KEY` langsung tanpa 9Router.
    def _normalize_direct_gemini(self, model_id: str) -> str:
        m = str(model_id or "").strip()
        if m.startswith("gemini/"):
            return m.split("/", 1)[1]
        if "/" in m or not m:
            return "gemini-2.5-flash"
        return m

    # multi-model, resolve model, pilih model npc, model override
    # Menentukan ID model LLM yang dipakai oleh satu NPC berdasarkan urutan prioritas env, profil, lalu default global.
    # Dipanggil oleh `PersonaAgentManager.get_npc_model()` di `game/agents/persona_agent.py` saat menampilkan dropdown maupun mengirim chat.
    # Setiap NPC dapat memakai model LLM yang berbeda sesuai konfigurasi masing-masing.
    def resolve_model(self, npc_id: str = "", profile_model: str = "") -> str:
        """Menentukan model LLM per NPC: env LLM_MODEL_<NPC> -> profil NPC -> LLM_MODEL global."""
        chosen = ""
        if npc_id:
            env_key = f"LLM_MODEL_{npc_id.strip().upper()}"
            override = os.environ.get(env_key) or getattr(self, "_dotenv", {}).get(env_key, "")
            if override:
                chosen = override.strip()
        if not chosen and profile_model and str(profile_model).strip():
            chosen = str(profile_model).strip()
        if not chosen:
            chosen = self.model_name
        if self._is_direct_gemini_only():
            return self._normalize_direct_gemini(chosen)
        return chosen

    # label model, nama dropdown, format label
    # Mengubah ID model teknis menjadi label singkat yang mudah dibaca di antarmuka dropdown.
    # Dipanggil oleh `get_model_options()` di `game/agents/llm_client.py`.
    # Daftar model di dropdown Tab 8 (LLM Agent) tampil rapi dan mudah dikenali saat presentasi.
    @classmethod
    def format_model_label(cls, model_id: str) -> str:
        for mid, lbl in cls.CURATED_MODEL_OPTIONS:
            if mid == model_id:
                return lbl
        if "/" in model_id:
            prov, name = model_id.split("/", 1)
            return f"{name} ({prov})"
        return model_id

    # daftar model, opsi dropdown, curated models
    # Menyusun daftar opsi `(model_id, label)` tanpa duplikasi untuk pilihan dropdown model per NPC.
    # Dipanggil oleh `PersonaAgentManager.get_available_model_options()` lalu diteruskan ke `game/ui/tabs/tab_llm_agent.py`.
    # Pemain dapat mengganti model LLM tiap NPC langsung dari panel UI tanpa mengedit kode.
    def get_model_options(self, extra_models: Optional[Iterable[str]] = None) -> List[Tuple[str, str]]:
        """Daftar opsi (model_id, label) rapi untuk UI dropdown tanpa duplikasi."""
        base_list = self.DIRECT_GEMINI_OPTIONS if self._is_direct_gemini_only() else self.CURATED_MODEL_OPTIONS
        seen = set()
        options: List[Tuple[str, str]] = []
        for mid, lbl in base_list:
            seen.add(mid)
            options.append((mid, lbl))
        extras: List[str] = []
        if self.model_name and not self.model_name.startswith("grouter/"):
            extras.append(self.model_name)
        if extra_models:
            extras.extend(str(m).strip() for m in extra_models if m)
        for mid in extras:
            if self._is_direct_gemini_only():
                mid = self._normalize_direct_gemini(mid)
            if mid and mid not in seen:
                seen.add(mid)
                options.append((mid, self.format_model_label(mid)))
        return options

    # cek api key, has key
    # Memeriksa apakah setidaknya satu API key (Gemini atau OpenAI-compatible) tersedia.
    # Dipanggil oleh `set_mode()`, `toggle_mode()`, dan `run_sync()` di `llm_client.py`, serta `shop_mas.py` sebelum memanggil LLM toko.
    # Mencegah aplikasi memanggil jaringan jika belum ada API key dan menjaga fallback tetap aman.
    def has_api_key(self) -> bool:
        return bool(self.gemini_key or self.openai_key)

    # set mode, online, offline, status provider
    # Mengubah mode klien antara ONLINE dan OFFLINE serta memperbarui catatan status provider.
    # Dipanggil oleh `toggle_mode()` di `llm_client.py` maupun langsung saat pengujian di `scratch/verify_shop_m10_m11.py`.
    # Menentukan apakah dialog NPC dan negosiasi toko memakai API LLM sungguhan atau simulasi deterministik.
    def set_mode(self, mode: str) -> str:
        m = str(mode).upper()
        if m == "ONLINE" and self.has_api_key():
            self.mode = "ONLINE"
            self.last_provider_note = f"Online API ({self.model_name})"
        else:
            self.mode = "OFFLINE"
            self.last_provider_note = "Offline Fallback (Siap tanpa API Key)" if not self.has_api_key() else "Offline Fallback (Manual)"
        return self.mode

    # toggle mode, tombol online offline
    # Membalik status mode saat ini (OFFLINE ke ONLINE jika key ada, atau sebaliknya).
    # Dipanggil saat tombol mode diklik di `game/ui/tabs/tab_llm_agent.py` atau `game/ui/tabs/tab_settings.py`.
    # Mengaktifkan atau mematikan pemanggilan LLM online secara langsung ketika game sedang berjalan.
    def toggle_mode(self) -> str:
        if self.mode == "OFFLINE":
            if self.has_api_key():
                return self.set_mode("ONLINE")
            self.last_provider_note = "Offline Fallback (Isi GEMINI_API_KEY / LLM_API_KEY di .env untuk Online)"
            return "OFFLINE"
        return self.set_mode("OFFLINE")

    # parse json, extract json, format output llm
    # Mengambil dan mem-parsing blok JSON valid dari teks mentah balasan LLM (termasuk jika dibungkus markdown).
    # Dipanggil internal oleh `_invoke_gemini_stream()`, `_invoke_openai_stream()`, dan `_invoke_online()` di `llm_client.py`.
    # Memastikan balasan LLM dapat dibaca terstruktur (`reply`, `trust_delta`, `intent`, dll.) tanpa membuat game error.
    def _extract_json_block(self, raw_text: str) -> Optional[Dict[str, Any]]:
        txt = raw_text.strip()
        if "```" in txt:
            parts = txt.split("```")
            for p in parts:
                p_strip = p.strip()
                if p_strip.startswith("json"):
                    p_strip = p_strip[4:].strip()
                if p_strip.startswith("{") and p_strip.endswith("}"):
                    txt = p_strip
                    break
        start = txt.find("{")
        end = txt.rfind("}")
        if start != -1 and end > start:
            candidate = txt[start : end + 1]
            try:
                return json.loads(candidate)
            except Exception:
                # Perbaiki koma menggantung sebelum } atau ] bila format LLM sedikit kurang rapi
                try:
                    cleaned = re.sub(r",\s*([}\]])", r"\1", candidate)
                    return json.loads(cleaned)
                except Exception:
                    return None
        return None

    # gemini stream, sse streaming, thought, reasoning preview
    # Memanggil Google Gemini API secara streaming (SSE) agar potongan teks dan proses berpikir muncul bertahap.
    # Dipanggil oleh `_invoke_online()` di `llm_client.py` saat `gemini_key` tersedia dan nama model tidak mengandung `/`.
    # Mengisi `live_status["reasoning_preview"]` dan `stream_preview` yang tampil langsung di Tab 8 saat status THINKING.
    def _invoke_gemini_stream(
        self,
        active_model: str,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int,
    ) -> Optional[Dict[str, Any]]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{active_model}:streamGenerateContent?alt=sse&key={self.gemini_key}"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.4,
                "maxOutputTokens": max(max_output_tokens, 1024),
                "responseMimeType": "application/json",
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        content_parts: List[str] = []
        reason_parts: List[str] = []
        total_tok = 0
        reason_tok = 0
        with urllib.request.urlopen(req, timeout=35.0) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line.startswith("data:"):
                    continue
                chunk_str = line[5:].strip()
                if not chunk_str or chunk_str == "[DONE]":
                    continue
                try:
                    chunk = json.loads(chunk_str)
                except Exception:
                    continue
                um = chunk.get("usageMetadata", {})
                if um:
                    total_tok = int(um.get("totalTokenCount", total_tok) or total_tok)
                    reason_tok = int(um.get("thoughtsTokenCount", reason_tok) or reason_tok)
                for cand in chunk.get("candidates", []):
                    for part in cand.get("content", {}).get("parts", []):
                        txt = part.get("text", "")
                        if not txt:
                            continue
                        if part.get("thought"):
                            reason_parts.append(txt)
                            self.live_status["reasoning_preview"] = "".join(reason_parts)[-260:]
                        else:
                            content_parts.append(txt)
                            self.live_status["stream_preview"] = "".join(content_parts)[-260:]
        full_text = "".join(content_parts).strip()
        parsed = self._extract_json_block(full_text)
        if parsed:
            parsed["_provider"] = f"Gemini Stream ({active_model})"
            parsed["_tokens_est"] = total_tok or len((system_prompt + user_prompt + full_text).split())
            parsed["_raw_text"] = full_text
            parsed["_reasoning_text"] = "".join(reason_parts).strip()
            parsed["_reasoning_tokens"] = reason_tok
            return parsed
        return None

    # openai stream, 9router stream, sse, reasoning_content, streaming
    # Memanggil endpoint OpenAI-compatible (seperti 9Router atau Groq) secara streaming (SSE).
    # Dipanggil oleh `_invoke_online()` di `llm_client.py` saat `openai_key` tersedia; membaca `reasoning_content` dan `content` per potongan.
    # Menampilkan teks jawaban dan proses berpikir model secara real-time di Tab 8 tanpa menunggu seluruh balasan selesai.
    def _invoke_openai_stream(
        self,
        active_model: str,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int,
    ) -> Optional[Dict[str, Any]]:
        url = f"{self.openai_base}/chat/completions"
        payload = {
            "model": active_model,
            "stream": True,
            "stream_options": {"include_usage": True},
            "temperature": 0.4,
            "max_tokens": max(max_output_tokens, 1024),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.openai_key}",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Bakekok-Game/1.0",
            },
            method="POST",
        )
        content_parts: List[str] = []
        reason_parts: List[str] = []
        total_tok = 0
        reason_tok = 0
        with urllib.request.urlopen(req, timeout=35.0) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line.startswith("data:"):
                    continue
                chunk_str = line[5:].strip()
                if not chunk_str or chunk_str == "[DONE]":
                    continue
                try:
                    chunk = json.loads(chunk_str)
                except Exception:
                    continue
                usage = chunk.get("usage") or {}
                if usage:
                    total_tok = int(usage.get("total_tokens", total_tok) or total_tok)
                    det = usage.get("completion_tokens_details") or {}
                    reason_tok = int(det.get("reasoning_tokens", reason_tok) or reason_tok)
                for ch in chunk.get("choices", []):
                    delta = ch.get("delta") or {}
                    r_txt = delta.get("reasoning_content") or delta.get("reasoning") or ""
                    if r_txt:
                        reason_parts.append(r_txt)
                        self.live_status["reasoning_preview"] = "".join(reason_parts)[-260:]
                    c_txt = delta.get("content") or ""
                    if c_txt:
                        content_parts.append(c_txt)
                        self.live_status["stream_preview"] = "".join(content_parts)[-260:]
        full_text = "".join(content_parts).strip()
        parsed = self._extract_json_block(full_text)
        if parsed:
            parsed["_provider"] = f"Stream ({active_model})"
            parsed["_tokens_est"] = total_tok or len((system_prompt + user_prompt + full_text).split())
            parsed["_raw_text"] = full_text
            parsed["_reasoning_text"] = "".join(reason_parts).strip()
            parsed["_reasoning_tokens"] = reason_tok
            return parsed
        return None

    # panggil api, invoke online, fallback non-stream, timeout
    # Mengatur urutan percobaan pemanggilan LLM online (Gemini stream -> Gemini non-stream -> OpenAI stream -> OpenAI non-stream).
    # Dipanggil dari `run_sync()` di `llm_client.py` ketika `mode == "ONLINE"` dan API key tersedia.
    # Menjaga koneksi AI tetap tahan gagal dengan mencoba jalur non-stream bila jalur streaming bermasalah.
    def _invoke_online(
        self,
        system_prompt: str,
        user_prompt: str,
        max_output_tokens: int = 160,
        model_override: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        active_model = (model_override or "").strip() or self.model_name
        if self._is_direct_gemini_only():
            active_model = self._normalize_direct_gemini(active_model)
        self.live_status.update({
            "stage": "CALLING_LLM",
            "model": active_model,
            "started_at": time.perf_counter(),
            "stream_preview": "",
            "reasoning_preview": "",
            "reasoning_tokens": 0,
        })

        if self.gemini_key and "/" not in active_model:
            try:
                streamed = self._invoke_gemini_stream(active_model, system_prompt, user_prompt, max_output_tokens)
                if streamed:
                    return streamed
            except Exception as exc:
                print(f"[LLMClient] Stream error ({active_model}): {exc!r}")
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{active_model}:generateContent?key={self.gemini_key}"
            )
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {
                    "temperature": 0.4,
                    "maxOutputTokens": max(max_output_tokens, 1024),
                    "responseMimeType": "application/json",
                },
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=25.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = self._extract_json_block(text)
            if parsed:
                um = data.get("usageMetadata", {})
                parsed["_provider"] = f"Gemini ({active_model})"
                parsed["_tokens_est"] = um.get("totalTokenCount", len((system_prompt + user_prompt + text).split()))
                parsed["_raw_text"] = text
                parsed["_reasoning_text"] = ""
                parsed["_reasoning_tokens"] = int(um.get("thoughtsTokenCount", 0) or 0)
                return parsed

        if self.openai_key:
            try:
                streamed = self._invoke_openai_stream(active_model, system_prompt, user_prompt, max_output_tokens)
                if streamed:
                    return streamed
            except Exception as exc:
                print(f"[LLMClient] Stream error ({active_model}): {exc!r}")
            url = f"{self.openai_base}/chat/completions"
            payload = {
                "model": active_model,
                "stream": False,
                "temperature": 0.4,
                "max_tokens": max(max_output_tokens, 1024),
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.openai_key}",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Bakekok-Game/1.0",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=25.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            msg_obj = data["choices"][0]["message"]
            text = msg_obj.get("content", "")
            parsed = self._extract_json_block(text)
            if parsed:
                usage = data.get("usage") or {}
                det = usage.get("completion_tokens_details") or {}
                parsed["_provider"] = f"API ({active_model})"
                parsed["_tokens_est"] = usage.get("total_tokens", len((system_prompt + user_prompt + text).split()))
                parsed["_raw_text"] = text
                parsed["_reasoning_text"] = str(msg_obj.get("reasoning_content") or msg_obj.get("reasoning") or "").strip()
                parsed["_reasoning_tokens"] = int(det.get("reasoning_tokens", 0) or 0)
                return parsed
        return None

    # run sync, offline fallback, latensi, estimasi token
    # Menjalankan satu permintaan LLM secara sinkron (mencoba online jika aktif, lalu otomatis fallback bila gagal).
    # Dipanggil oleh `submit_async()` di thread terpisah, `PersonaAgentManager.send_player_message(sync=True)`, dan thread toko di `shop_mas.py`.
    # Menjamin dialog NPC dan negosiasi harga selalu menghasilkan dict JSON lengkap beserta latensi dan estimasi token.
    def run_sync(
        self,
        system_prompt: str,
        user_prompt: str,
        fallback_fn: Callable[[], Dict[str, Any]],
        max_output_tokens: int = 160,
        model_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        if self.mode == "ONLINE" and self.has_api_key():
            try:
                res = self._invoke_online(
                    system_prompt,
                    user_prompt,
                    max_output_tokens=max_output_tokens,
                    model_override=model_override,
                )
                if res:
                    res.setdefault("_latency_ms", int((time.perf_counter() - t0) * 1000))
                    self.live_status["reasoning_tokens"] = res.get("_reasoning_tokens", 0)
                    self.live_status["stage"] = "HARNESS_OK"
                    self.last_provider_note = res.get("_provider", "Online API")
                    return res
                print(f"[LLMClient] Fallback ({model_override or self.model_name}): respons kosong / JSON tidak valid")
                self.last_provider_note = "Fallback (JSON tidak valid)"
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    detail = exc.read().decode("utf-8", errors="ignore").strip()[:80]
                except Exception:
                    pass
                self.last_provider_note = f"Fallback (HTTP {exc.code})"
                print(f"[LLMClient] HTTP {exc.code} ({model_override or self.model_name}): {detail}")
            except (urllib.error.URLError, Exception) as exc:
                self.last_provider_note = f"Fallback (API Err: {str(exc)[:28]})"
                print(f"[LLMClient] Error ({model_override or self.model_name}): {exc!r}")
        out = fallback_fn()
        out.setdefault("_provider", "Offline Fallback")
        out.setdefault("_tokens_est", max(24, len((system_prompt + user_prompt + out.get("reply", "")).split())))
        out.setdefault("_latency_ms", int((time.perf_counter() - t0) * 1000))
        out.setdefault("_raw_text", json.dumps({k: v for k, v in out.items() if not str(k).startswith("_")}, ensure_ascii=False))
        out.setdefault("_reasoning_text", "")
        out.setdefault("_reasoning_tokens", 0)
        self.live_status["stage"] = "HARNESS_OK"
        return out

    # non-blocking, async, threading, queue, 60 fps
    # Menjalankan panggilan `run_sync()` di background thread terpisah lalu menaruh hasilnya ke `queue.Queue`.
    # Dipanggil oleh `PersonaAgentManager.send_player_message()` di `game/agents/persona_agent.py` saat pemain mengirim pesan di dialog `[C]`.
    # Game loop 60 FPS tetap berjalan mulus tanpa macet selama menunggu balasan dari server LLM.
    def submit_async(
        self,
        request_id: str,
        npc_id: str,
        system_prompt: str,
        user_prompt: str,
        fallback_fn: Callable[[], Dict[str, Any]],
        max_output_tokens: int = 160,
        model_override: Optional[str] = None,
    ) -> None:
        self.pending_count += 1

        def _worker():
            res = self.run_sync(
                system_prompt,
                user_prompt,
                fallback_fn,
                max_output_tokens=max_output_tokens,
                model_override=model_override,
            )
            self._result_queue.put({"request_id": request_id, "npc_id": npc_id, "result": res})

        t = threading.Thread(target=_worker, daemon=True)
        t.start()

    # poll results, ambil antrean, balasan async
    # Mengambil seluruh hasil balasan LLM yang sudah selesai dari antrean tanpa memblokir game loop.
    # Dipanggil setiap frame oleh `PersonaAgentManager.poll_async_replies()` yang dipanggil dari `App._update()` di `game/app.py`.
    # Balasan NPC langsung muncul di kotak dialog, bubble chat, dan panel inspeksi begitu server selesai merespons.
    def poll_results(self) -> list:
        items = []
        while True:
            try:
                it = self._result_queue.get_nowait()
                self.pending_count = max(0, self.pending_count - 1)
                items.append(it)
            except queue.Empty:
                break
        return items
