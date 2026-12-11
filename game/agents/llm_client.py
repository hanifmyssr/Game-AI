"""LLMClient: Antarmuka non-blocking untuk Gemini / OpenAI-compatible API + Offline Fallback.

Berjalan dengan threading.Thread + queue.Queue sehingga game loop 60 FPS tidak terblokir.
"""

import json
import os
import queue
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from ..core import config


def _load_dotenv_vars() -> Dict[str, str]:
    env_vars: Dict[str, str] = {}
    candidates = [
        os.path.join(config.BASE_DIR, ".env"),
        os.path.join(os.path.dirname(config.BASE_DIR), ".env"),
    ]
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

    def _is_direct_gemini_only(self) -> bool:
        return bool(self.gemini_key and not self.openai_key)

    def _normalize_direct_gemini(self, model_id: str) -> str:
        m = str(model_id or "").strip()
        if m.startswith("gemini/"):
            return m.split("/", 1)[1]
        if "/" in m or not m:
            return "gemini-2.5-flash"
        return m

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

    @classmethod
    def format_model_label(cls, model_id: str) -> str:
        for mid, lbl in cls.CURATED_MODEL_OPTIONS:
            if mid == model_id:
                return lbl
        if "/" in model_id:
            prov, name = model_id.split("/", 1)
            return f"{name} ({prov})"
        return model_id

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

    def has_api_key(self) -> bool:
        return bool(self.gemini_key or self.openai_key)

    def set_mode(self, mode: str) -> str:
        m = str(mode).upper()
        if m == "ONLINE" and self.has_api_key():
            self.mode = "ONLINE"
            self.last_provider_note = f"Online API ({self.model_name})"
        else:
            self.mode = "OFFLINE"
            self.last_provider_note = "Offline Fallback (Siap tanpa API Key)" if not self.has_api_key() else "Offline Fallback (Manual)"
        return self.mode

    def toggle_mode(self) -> str:
        if self.mode == "OFFLINE":
            if self.has_api_key():
                return self.set_mode("ONLINE")
            self.last_provider_note = "Offline Fallback (Isi GEMINI_API_KEY / LLM_API_KEY di .env untuk Online)"
            return "OFFLINE"
        return self.set_mode("OFFLINE")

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
            try:
                return json.loads(txt[start : end + 1])
            except Exception:
                return None
        return None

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
        with urllib.request.urlopen(req, timeout=18.0) as resp:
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
            },
            method="POST",
        )
        content_parts: List[str] = []
        reason_parts: List[str] = []
        total_tok = 0
        reason_tok = 0
        with urllib.request.urlopen(req, timeout=18.0) as resp:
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
            except Exception:
                pass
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
            with urllib.request.urlopen(req, timeout=15.0) as resp:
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
            except Exception:
                pass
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
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15.0) as resp:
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
            except (urllib.error.URLError, Exception) as exc:
                self.last_provider_note = f"Fallback (API Err: {str(exc)[:28]})"
        out = fallback_fn()
        out.setdefault("_provider", "Offline Fallback")
        out.setdefault("_tokens_est", max(24, len((system_prompt + user_prompt + out.get("reply", "")).split())))
        out.setdefault("_latency_ms", int((time.perf_counter() - t0) * 1000))
        out.setdefault("_raw_text", json.dumps({k: v for k, v in out.items() if not str(k).startswith("_")}, ensure_ascii=False))
        out.setdefault("_reasoning_text", "")
        out.setdefault("_reasoning_tokens", 0)
        self.live_status["stage"] = "HARNESS_OK"
        return out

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
