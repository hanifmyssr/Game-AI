"""LLMClient: Antarmuka non-blocking untuk Gemini / OpenAI-compatible API + Offline Fallback.

Berjalan dengan threading.Thread + queue.Queue sehingga game loop 60 FPS tidak terblokir.
"""

import json
import os
import queue
import threading
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional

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

    def __init__(self):
        self._result_queue: "queue.Queue[Dict[str, Any]]" = queue.Queue()
        self.pending_count: int = 0
        self.mode: str = "OFFLINE"  # "OFFLINE" atau "ONLINE"
        self.last_provider_note: str = "Deterministic Offline Fallback"
        self.refresh_credentials()

    def refresh_credentials(self) -> None:
        dotenv = _load_dotenv_vars()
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
        self.model_name = (
            os.environ.get("LLM_MODEL")
            or dotenv.get("LLM_MODEL")
            or ("gemini-2.5-flash" if self.gemini_key else "gpt-4o-mini")
        )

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

    def _invoke_online(self, system_prompt: str, user_prompt: str, max_output_tokens: int = 160) -> Optional[Dict[str, Any]]:
        if self.gemini_key:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{self.model_name}:generateContent?key={self.gemini_key}"
            )
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {
                    "temperature": 0.4,
                    "maxOutputTokens": max_output_tokens,
                    "responseMimeType": "application/json",
                },
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = self._extract_json_block(text)
            if parsed:
                parsed["_provider"] = f"Gemini ({self.model_name})"
                parsed["_tokens_est"] = len((system_prompt + user_prompt + text).split())
                return parsed

        if self.openai_key:
            url = f"{self.openai_base}/chat/completions"
            payload = {
                "model": self.model_name,
                "temperature": 0.4,
                "max_tokens": max_output_tokens,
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
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = data["choices"][0]["message"]["content"]
            parsed = self._extract_json_block(text)
            if parsed:
                parsed["_provider"] = f"API ({self.model_name})"
                parsed["_tokens_est"] = data.get("usage", {}).get("total_tokens", len((system_prompt + user_prompt + text).split()))
                return parsed
        return None

    def run_sync(
        self,
        system_prompt: str,
        user_prompt: str,
        fallback_fn: Callable[[], Dict[str, Any]],
        max_output_tokens: int = 160,
    ) -> Dict[str, Any]:
        if self.mode == "ONLINE" and self.has_api_key():
            try:
                res = self._invoke_online(system_prompt, user_prompt, max_output_tokens=max_output_tokens)
                if res:
                    self.last_provider_note = res.get("_provider", "Online API")
                    return res
            except (urllib.error.URLError, Exception) as exc:
                self.last_provider_note = f"Fallback (API Err: {str(exc)[:28]})"
        out = fallback_fn()
        out.setdefault("_provider", "Offline Fallback")
        out.setdefault("_tokens_est", max(24, len((system_prompt + user_prompt + out.get("reply", "")).split())))
        return out

    def submit_async(
        self,
        request_id: str,
        npc_id: str,
        system_prompt: str,
        user_prompt: str,
        fallback_fn: Callable[[], Dict[str, Any]],
        max_output_tokens: int = 160,
    ) -> None:
        self.pending_count += 1

        def _worker():
            res = self.run_sync(system_prompt, user_prompt, fallback_fn, max_output_tokens=max_output_tokens)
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
