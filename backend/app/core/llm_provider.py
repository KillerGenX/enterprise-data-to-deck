"""Unified Live BYOK LLM Provider for RFP Architect v5.0 (Vertex AI SA JSON + Gemini AI Studio + OpenAI-Compatible).

Features:
- Native Google Cloud Vertex AI OAuth2 RS256 JWT minting (PyJWT + cryptography, zero extra deps).
- Gemini Thinking / Reasoning model support (`thought: true` filter + `maxOutputTokens >= 16384`).
- Smart timeouts: 55s cap for web-search grounding (skipped on Vertex Gemini 4 preview models), 150s read timeout for deep reasoning.
- Live provider model discovery (`/models`) with SSRF guardrails on custom Base URLs.
- Pre-LLM PII redaction via `redact_pii` (emails, phones, IPv4, NPWP/NIK).
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import logging
import re
import socket
import time
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
import jwt

from app.core.config import Settings, get_settings
from app.services.pii_guardrail import redact_pii

logger = logging.getLogger("rfp_architect.llm")

_VERTEX_TOKEN_CACHE: dict[str, tuple[float, str]] = {}

_VERTEX_FALLBACK_MODELS: list[dict[str, str]] = [
    {"id": "gemini-2.5-flash", "label": "Gemini 2.5 Flash (Vertex AI)", "meta": "1M ctx · fast"},
    {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro (Vertex AI)", "meta": "1M ctx · reasoning"},
    {"id": "gemini-2.5-flash-lite", "label": "Gemini 2.5 Flash-Lite (Vertex AI)", "meta": "1M ctx · low cost"},
    {"id": "gemini-2.0-flash", "label": "Gemini 2.0 Flash (Vertex AI)", "meta": "1M ctx · stable"},
    {"id": "gemini-2.0-flash-lite", "label": "Gemini 2.0 Flash-Lite (Vertex AI)", "meta": "1M ctx"},
]

_NON_CHAT_KEYWORDS = (
    "embedding", "embed-", "whisper", "tts-", "dall-e", "moderation", "transcribe",
    "realtime", "audio-preview", "imagen", "veo-", "aqa", "rerank", "babbage", "davinci", "sora",
)


def _is_safe_public_url(raw_url: str) -> tuple[bool, str]:
    try:
        parsed = urlparse(raw_url.strip())
    except Exception:
        return False, "invalid URL format"
    if parsed.scheme not in ("http", "https"):
        return False, f"unsupported scheme '{parsed.scheme}'"
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "missing hostname"
    if host in ("localhost", "127.0.0.1", "0.0.0.0", "::1") or host.endswith(".local") or host.endswith(".internal"):
        return False, f"private/loopback host '{host}'"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            return False, f"non-public IP '{host}'"
        return True, "ok"
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, parsed.port or 443, proto=socket.IPPROTO_TCP)
        for info in infos:
            addr = ipaddress.ip_address(info[4][0])
            if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved:
                return False, f"host resolves to private IP '{addr}'"
    except Exception:
        pass
    return True, "ok"


def _is_safe_llm_endpoint_url(raw_url: str) -> tuple[bool, str]:
    """Allow public URLs plus ONLY the local Enterprise AI Gateway (:8004) for OpenAI-compatible calls."""
    try:
        parsed = urlparse(raw_url.strip())
    except Exception:
        return False, "invalid URL format"
    host = (parsed.hostname or "").strip().lower()
    if parsed.scheme == "http" and host in ("127.0.0.1", "localhost") and parsed.port == 8004:
        return True, "ok (local Enterprise AI Gateway :8004)"
    return _is_safe_public_url(raw_url)


def _fmt_ctx(tokens: Any) -> str:
    try:
        n = int(tokens)
    except (TypeError, ValueError):
        return ""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M ctx".replace(".0M", "M")
    if n >= 1_000:
        return f"{round(n / 1_000)}K ctx"
    return ""


def _model_rank(model_id: str, provider: str) -> tuple[int, str]:
    low = model_id.lower()
    if provider == "gemini":
        if "gemini-4" in low:
            return (0, low)
        if "gemini-3" in low:
            return (1, low)
        if "gemini-2.5-flash" in low and "lite" not in low:
            return (2, low)
        if "gemini-2.5-pro" in low:
            return (3, low)
        if "gemini-2.5" in low:
            return (4, low)
        if "gemini-2.0-flash" in low:
            return (5, low)
        return (6, low)
    for idx, prefix in enumerate(
        ("gpt-4.1", "gpt-4o", "o4", "o3", "claude-3.7", "claude-3.5", "gemini-2.5", "deepseek", "llama-3.3", "qwen")
    ):
        if prefix in low:
            return (idx, low)
    return (20, low)


def _vertex_host(location: str) -> tuple[str, str]:
    loc = (location or "global").strip().lower() or "global"
    if not re.fullmatch(r"[a-z0-9-]+", loc):
        raise ValueError("Invalid Google Cloud location (use e.g. 'global', 'us-central1', or 'asia-southeast1').")
    host = "aiplatform.googleapis.com" if loc == "global" else f"{loc}-aiplatform.googleapis.com"
    return loc, host


def mint_vertex_access_token(service_account_json: str, project_id_override: str = "") -> tuple[str, str, str]:
    raw = (service_account_json or "").strip()
    if not raw:
        raise ValueError("Google Cloud Service Account JSON is required.")
    try:
        sa = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid Service Account JSON file.") from exc
    if not isinstance(sa, dict):
        raise ValueError("Service Account JSON must be a JSON object.")

    client_email = str(sa.get("client_email") or "").strip()
    private_key = str(sa.get("private_key") or "").replace("\\n", "\n").strip()
    project_id = (project_id_override or "").strip() or str(sa.get("project_id") or "").strip()
    token_uri = str(sa.get("token_uri") or "https://oauth2.googleapis.com/token").strip()

    if not client_email or "PRIVATE KEY" not in private_key:
        raise ValueError("Service Account JSON must include valid `client_email` and `private_key`.")
    if not project_id:
        raise ValueError("GCP Project ID is missing. Provide `project_id` in the JSON or Project ID field.")

    cache_key = hashlib.sha256(f"{client_email}:{project_id}:{private_key[:64]}".encode("utf-8")).hexdigest()
    now = time.time()
    cached = _VERTEX_TOKEN_CACHE.get(cache_key)
    if cached and cached[0] > now:
        return cached[1], project_id, client_email

    iat = int(now)
    try:
        assertion = jwt.encode(
            {
                "iss": client_email,
                "sub": client_email,
                "scope": "https://www.googleapis.com/auth/cloud-platform",
                "aud": token_uri,
                "iat": iat,
                "exp": iat + 3600,
            },
            private_key,
            algorithm="RS256",
        )
    except Exception as exc:
        raise ValueError(f"Could not sign Service Account private key: {exc.__class__.__name__}") from exc

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                token_uri,
                data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
    except httpx.HTTPError as exc:
        raise ValueError(f"Could not reach Google OAuth2 endpoint: {exc.__class__.__name__}") from exc

    if resp.status_code != 200:
        err_msg = ""
        try:
            body = resp.json()
            err_msg = str(body.get("error_description") or body.get("error") or "")[:180]
        except Exception:
            pass
        raise ValueError(f"Google OAuth2 rejected Service Account (HTTP {resp.status_code}): {err_msg or 'check key/status'}")

    tok_data = resp.json()
    access_token = str(tok_data.get("access_token") or "")
    expires_in = int(tok_data.get("expires_in") or 3600)
    if not access_token:
        raise ValueError("Google OAuth2 response did not contain an access_token.")

    _VERTEX_TOKEN_CACHE[cache_key] = (now + max(60, expires_in - 300), access_token)
    return access_token, project_id, client_email


def discover_vertex_models(
    service_account_json: str,
    project_id: str = "",
    location: str = "global",
) -> list[dict[str, str]]:
    access_token, eff_project, _ = mint_vertex_access_token(service_account_json, project_id)
    loc, host = _vertex_host(location)
    headers = {"Authorization": f"Bearer {access_token}", "x-goog-user-project": eff_project}

    list_url = f"https://{host}/v1beta1/publishers/google/models?pageSize=100"
    results: list[dict[str, str]] = []
    seen: set[str] = set()
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(list_url, headers=headers)
        if resp.status_code == 200:
            raw_models = resp.json().get("publisherModels") or resp.json().get("models") or []
            for m in raw_models:
                if not isinstance(m, dict):
                    continue
                name = str(m.get("name") or "")
                mid = name.split("/models/")[-1].strip() if "/models/" in name else name.strip()
                if not mid or mid in seen:
                    continue
                low = mid.lower()
                if "gemini" not in low or any(bad in low for bad in _NON_CHAT_KEYWORDS):
                    continue
                seen.add(mid)
                label = str(m.get("displayName") or mid)
                results.append({"id": mid, "label": label, "meta": f"Vertex · {loc}"})
    except httpx.HTTPError:
        pass

    if results:
        results.sort(key=lambda item: _model_rank(item["id"], "gemini"))
        return results

    probe_url = (
        f"https://{host}/v1/projects/{eff_project}/locations/{loc}"
        f"/publishers/google/models/gemini-2.5-flash:countTokens"
    )
    try:
        with httpx.Client(timeout=15.0) as client:
            probe = client.post(
                probe_url,
                headers={**headers, "Content-Type": "application/json"},
                json={"contents": [{"role": "user", "parts": [{"text": "ping"}]}]},
            )
        if probe.status_code in (401, 403):
            detail = ""
            try:
                detail = str(probe.json().get("error", {}).get("message", ""))[:200]
            except Exception:
                pass
            raise ValueError(
                f"Service Account aktif, tetapi akses Vertex AI ditolak (HTTP {probe.status_code}). "
                f"Pastikan Vertex AI API sudah Enable di project '{eff_project}' dan SA punya role 'Vertex AI User'. {detail}"
            )
    except httpx.HTTPError as exc:
        raise ValueError(f"Could not reach Vertex AI endpoint ({host}): {exc.__class__.__name__}") from exc

    return [{**m, "meta": f"{m['meta']} · {loc}"} for m in _VERTEX_FALLBACK_MODELS]


def discover_available_models(
    provider: str,
    api_key: str,
    openai_base_url: str = "https://api.openai.com/v1",
    vertex_service_account_json: str = "",
    vertex_project_id: str = "",
    vertex_location: str = "global",
) -> list[dict[str, str]]:
    if provider == "vertex":
        return discover_vertex_models(
            service_account_json=vertex_service_account_json,
            project_id=vertex_project_id,
            location=vertex_location,
        )

    key = (api_key or "").strip()
    if not key:
        raise ValueError("API key is required to scan available models.")

    if provider == "gemini":
        url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=100"
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(url, headers={"x-goog-api-key": key})
        except httpx.HTTPError as exc:
            raise ValueError(f"Could not connect to Gemini API: {exc.__class__.__name__}") from exc

        if resp.status_code in (401, 403):
            raise ValueError("Gemini rejected the API key (401/403). Verify key validity and Gemini API access.")
        if resp.status_code != 200:
            raise ValueError(f"Gemini model scan returned HTTP {resp.status_code}.")

        raw_models = resp.json().get("models") or []
        results: list[dict[str, str]] = []
        seen: set[str] = set()
        for m in raw_models:
            methods = m.get("supportedGenerationMethods") or []
            if "generateContent" not in methods:
                continue
            mid = str(m.get("name") or "").removeprefix("models/").strip()
            if not mid or mid in seen or any(bad in mid.lower() for bad in _NON_CHAT_KEYWORDS):
                continue
            seen.add(mid)
            display = str(m.get("displayName") or mid)
            ctx = _fmt_ctx(m.get("inputTokenLimit"))
            results.append({"id": mid, "label": display, "meta": ctx or "generateContent"})

        results.sort(key=lambda item: _model_rank(item["id"], "gemini"))
        if not results:
            raise ValueError("Connected to Gemini API, but no generateContent models were returned.")
        return results

    base = (openai_base_url or "https://api.openai.com/v1").strip().rstrip("/")
    safe, reason = _is_safe_llm_endpoint_url(base)
    if not safe:
        raise ValueError(f"Blocked Base URL ({reason}). Provide a valid public https:// API endpoint.")

    models_url = base if base.endswith("/models") else f"{base}/models"
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(models_url, headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as exc:
        raise ValueError(f"Could not connect to endpoint: {exc.__class__.__name__}") from exc

    if resp.status_code in (401, 403):
        raise ValueError("Provider rejected the API key (401/403). Check your key and endpoint URL.")
    if resp.status_code != 200:
        raise ValueError(f"Endpoint returned HTTP {resp.status_code} when listing models.")

    body = resp.json()
    raw_items = body.get("data") if isinstance(body, dict) else (body if isinstance(body, list) else [])
    results = []
    seen = set()
    for m in raw_items or []:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("id") or "").strip()
        if not mid or mid in seen or any(bad in mid.lower() for bad in _NON_CHAT_KEYWORDS):
            continue
        seen.add(mid)
        label = str(m.get("name") or mid)
        meta = _fmt_ctx(m.get("context_length")) or str(m.get("owned_by") or "")
        results.append({"id": mid, "label": label, "meta": meta})

    results.sort(key=lambda item: _model_rank(item["id"], "openai"))
    if not results:
        raise ValueError("Connected to endpoint, but no chat models were returned.")
    return results


def _extract_gemini_text(data: dict[str, Any]) -> str:
    """Extract real answer text from Gemini candidates, skipping `thought: true` reasoning parts!"""
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    parts = (candidates[0].get("content") or {}).get("parts") or []
    answer_chunks = [
        str(p.get("text") or "")
        for p in parts
        if isinstance(p, dict) and p.get("text") and not p.get("thought")
    ]
    if answer_chunks:
        return "\n".join(answer_chunks).strip()
    all_chunks = [str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("text")]
    return "\n".join(all_chunks).strip()


def _extract_json_block(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    if not text:
        return None
    try:
        loaded = json.loads(text)
        if isinstance(loaded, dict):
            return loaded
    except json.JSONDecodeError:
        pass
    for match in reversed(list(re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL))):
        try:
            loaded = json.loads(match.group(1))
            if isinstance(loaded, dict):
                return loaded
        except json.JSONDecodeError:
            continue
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            loaded = json.loads(text[start : end + 1])
            if isinstance(loaded, dict):
                return loaded
        except json.JSONDecodeError:
            return None
    return None


class LiveLLMClient:
    """Calls Vertex AI / Gemini / OpenAI-compatible endpoints using user's BYOK credentials with PII redaction."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def resolve_provider(self, user_creds: dict[str, str] | None = None, tier: Literal["fast", "deep"] = "deep") -> tuple[str, str, str, str]:
        creds = user_creds or {}
        provider = creds.get("default_provider") or self.settings.llm_provider
        
        if provider == "vertex":
            sa_json = creds.get("vertex_service_account_json") or ""
            model = (creds.get("vertex_model") or "gemini-2.5-flash").removeprefix("models/").strip()
            project = (creds.get("vertex_project_id") or "").strip()
            location = (creds.get("vertex_location") or "global").strip()
            base_url = f"{project}|{location}"
        elif provider == "gemini":
            sa_json = creds.get("gemini_api_key") or self.settings.gemini_api_key
            model = (creds.get("gemini_model") or self.settings.gemini_model).removeprefix("models/").strip()
            base_url = ""
        else:
            sa_json = creds.get("openai_api_key") or self.settings.openai_api_key
            model = (creds.get("openai_model") or self.settings.openai_model).strip()
            base_url = (creds.get("openai_base_url") or self.settings.openai_base_url).rstrip("/")
        
        if creds.get("routing_mode", "smart_multi") == "smart_multi" and tier == "fast":
            fast_mod = creds.get("fast_model", "").strip()
            if fast_mod:
                model = fast_mod
            else:
                low = model.lower()
                if provider in ("vertex", "gemini"):
                    if "pro" in low or "gemini-4" in low or "gemini-3" in low:
                        model = "gemini-2.5-flash"
                elif provider == "openai":
                    if low in ("gpt-4o", "o3", "o4", "gpt-4.1"):
                        model = "gpt-4o-mini"
                        
        return (provider, sa_json, model, base_url)

    def is_live_ready(self, user_creds: dict[str, str] | None = None) -> bool:
        _, api_key, _, _ = self.resolve_provider(user_creds)
        return bool(api_key)

    def _generate_json_internal(
        self,
        provider: str,
        api_key: str,
        model: str,
        base_url: str,
        system_prompt: str,
        user_prompt: str,
        use_web_search: bool = False,
        max_tokens: int = 8192,
        temperature: float = 0.25,
        tier: Literal["fast", "deep"] = "deep",
    ) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        if not api_key:
            return None, {"mode": "free_python", "error": "No BYOK API key or Service Account saved in API Keys vault.", "pii_redacted": 0}

        sanitized = redact_pii(user_prompt)
        meta: dict[str, Any] = {
            "provider": provider,
            "model": model,
            "grounded_search": False,
            "pii_redacted": sanitized.report.total_redactions,
            "tier": tier,
        }

        try:
            if provider in ("gemini", "vertex"):
                if provider == "vertex":
                    proj_override, loc_raw = (base_url.split("|", 1) + ["global"])[:2]
                    access_token, eff_project, _ = mint_vertex_access_token(api_key, proj_override)
                    loc, host = _vertex_host(loc_raw)
                    url_v1 = (
                        f"https://{host}/v1/projects/{eff_project}/locations/{loc}"
                        f"/publishers/google/models/{model}:generateContent"
                    )
                    url_beta = (
                        f"https://{host}/v1beta1/projects/{eff_project}/locations/{loc}"
                        f"/publishers/google/models/{model}:generateContent"
                    )
                    headers = {
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json",
                        "x-goog-user-project": eff_project,
                    }
                    url = url_v1
                else:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                    url_beta = url
                    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}

                eff_max_tokens = max(max_tokens, 8192) if tier == "fast" else max(max_tokens, 16384)

                def _build_gemini_payload(with_search: bool, with_json_mime: bool) -> dict[str, Any]:
                    gen_cfg: dict[str, Any] = {"temperature": temperature, "maxOutputTokens": eff_max_tokens}
                    if with_json_mime and not with_search:
                        gen_cfg["responseMimeType"] = "application/json"
                    body: dict[str, Any] = {
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"role": "user", "parts": [{"text": sanitized.sanitized_text}]}],
                        "generationConfig": gen_cfg,
                    }
                    if with_search:
                        body["tools"] = [{"google_search": {}}]
                    return body

                def _post_with_version_fallback(client: httpx.Client, payload_obj: dict[str, Any]) -> tuple[httpx.Response, str]:
                    r = client.post(url, headers=headers, json=payload_obj)
                    used = url
                    if r.status_code == 404 and url_beta != url:
                        r = client.post(url_beta, headers=headers, json=payload_obj)
                        used = url_beta
                    if r.status_code == 429:
                        time.sleep(2.5)
                        r = client.post(used, headers=headers, json=payload_obj)
                    return r, used

                effective_search = use_web_search and not (provider == "vertex" and "gemini-4" in model.lower())
                t_llm = time.perf_counter()
                print(f"[DECK LLM CALL] {provider}:{model} tier={tier} search={effective_search} max_out={eff_max_tokens}", flush=True)
                if effective_search:
                    try:
                        with httpx.Client(timeout=httpx.Timeout(55.0, connect=15.0, write=15.0, pool=15.0)) as sc:
                            resp, active_url = _post_with_version_fallback(sc, _build_gemini_payload(True, False))
                    except httpx.TimeoutException:
                        resp = None
                        active_url = url
                    if resp is None or resp.status_code in (400, 404):
                        with httpx.Client(timeout=httpx.Timeout(150.0, connect=15.0, write=15.0, pool=15.0)) as client:
                            resp, active_url = _post_with_version_fallback(client, _build_gemini_payload(False, True))
                            if resp.status_code == 400:
                                resp = client.post(active_url, headers=headers, json=_build_gemini_payload(False, False))
                    else:
                        meta["grounded_search"] = resp.status_code == 200
                else:
                    with httpx.Client(timeout=httpx.Timeout(150.0, connect=15.0, write=15.0, pool=15.0)) as client:
                        resp, active_url = _post_with_version_fallback(client, _build_gemini_payload(False, True))
                        if resp.status_code == 400:
                            resp = client.post(active_url, headers=headers, json=_build_gemini_payload(False, False))

                if resp.status_code != 200:
                    err_detail = ""
                    try:
                        err_detail = str(resp.json().get("error", {}).get("message", ""))[:240]
                    except Exception:
                        pass
                    label_p = "Vertex AI" if provider == "vertex" else "Gemini"
                    meta["error"] = f"{label_p} HTTP {resp.status_code} ({model}): {err_detail or 'request rejected'}"
                    print(f"[DECK LLM ERROR] {meta['error']} tier={tier}", flush=True)
                    return None, meta

                data = resp.json()
                finish_reason = str((data.get("candidates") or [{}])[0].get("finishReason") or "")
                text = _extract_gemini_text(data)
                parsed = _extract_json_block(text)
                dt_llm = time.perf_counter() - t_llm
                if not parsed:
                    label_p = "Vertex AI" if provider == "vertex" else "Gemini"
                    meta["error"] = f"{label_p} ({model}) returned non-JSON ({len(text)} chars, finish={finish_reason or 'unknown'})."
                else:
                    print(f"[DECK LLM OK] {provider}:{model} tier={tier} {dt_llm:.1f}s chars={len(text)} finish={finish_reason or 'STOP'}", flush=True)
                meta["mode"] = "live_byok" if parsed else "fallback_free_python"
                return parsed, meta

            # OpenAI-compatible
            url = f"{base_url}/chat/completions"
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            payload: dict[str, Any] = {
                "model": model,
                "temperature": temperature,
                "max_tokens": min(max_tokens, 16384),
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": sanitized.sanitized_text},
                ],
            }
            with httpx.Client(timeout=httpx.Timeout(120.0, connect=15.0, write=15.0, pool=15.0)) as client:
                resp = client.post(url, headers=headers, json=payload)
                if resp.status_code == 400:
                    payload.pop("response_format", None)
                    resp = client.post(url, headers=headers, json=payload)
            if resp.status_code != 200:
                err_detail = ""
                try:
                    err_detail = str(resp.json().get("error", {}).get("message", ""))[:180]
                except Exception:
                    pass
                meta["error"] = f"Provider HTTP {resp.status_code} ({model}): {err_detail or 'request rejected'}"
                return None, meta
            text = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            parsed = _extract_json_block(text)
            if not parsed:
                meta["error"] = f"Model ({model}) returned non-JSON output."
            meta["mode"] = "live_byok" if parsed else "fallback_free_python"
            return parsed, meta
        except Exception as exc:
            meta["error"] = f"LLM error ({model}): {exc.__class__.__name__}: {str(exc)[:180]}"
            meta["mode"] = "fallback_free_python"
            print(f"[DECK LLM ERROR] {meta['error']} tier={tier}", flush=True)
            return None, meta

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        user_creds: dict[str, str] | None = None,
        use_web_search: bool = False,
        max_tokens: int = 8192,
        temperature: float = 0.25,
        tier: Literal["fast", "deep"] = "deep",
    ) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        provider, api_key, model, base_url = self.resolve_provider(user_creds, tier)
        parsed, meta = self._generate_json_internal(
            provider, api_key, model, base_url, system_prompt, user_prompt, use_web_search, max_tokens, temperature, tier
        )
        if tier == "fast" and not parsed and meta.get("error") and ("HTTP 404" in meta["error"] or "HTTP 400" in meta["error"]):
            print(f"[DECK LLM WARNING] Fast model {model} failed, retrying with deep tier...", flush=True)
            provider, api_key, model, base_url = self.resolve_provider(user_creds, "deep")
            parsed, meta = self._generate_json_internal(
                provider, api_key, model, base_url, system_prompt, user_prompt, use_web_search, max_tokens, temperature, "deep"
            )
        return parsed, meta

    def generate_json_strict(
        self,
        system_prompt: str,
        user_prompt: str,
        user_creds: dict[str, str] | None = None,
        use_web_search: bool = False,
        max_tokens: int = 16384,
        temperature: float = 0.25,
        tier: Literal["fast", "deep"] = "deep",
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        parsed, meta = self.generate_json(
            system_prompt,
            user_prompt,
            user_creds=user_creds,
            use_web_search=use_web_search,
            max_tokens=max_tokens,
            temperature=temperature,
            tier=tier,
        )
        if parsed and isinstance(parsed, dict):
            return parsed, meta

        err_first = str(meta.get("error") or "")
        is_timeout = "Timeout" in err_first or "timed out" in err_first.lower()
        if not is_timeout and "401" not in err_first and "403" not in err_first and "No BYOK" not in err_first:
            strict_sys = (
                system_prompt
                + "\nCRITICAL: Respond with ONE single valid JSON object ONLY. Keep every value crisp and concise. No text outside JSON."
            )
            parsed2, meta2 = self.generate_json(
                strict_sys,
                user_prompt,
                user_creds=user_creds,
                use_web_search=False,
                max_tokens=max(max_tokens, 20480),
                temperature=0.2,
                tier=tier,
            )
            if parsed2 and isinstance(parsed2, dict):
                return parsed2, meta2
            err_first = str(meta2.get("error") or err_first)

        raise RuntimeError(err_first or "Live AI did not return a valid JSON response.")

    def generate_vision_ocr(self, image_bytes: bytes, mime_type: str, prompt: str, user_creds: dict[str, str] | None = None) -> tuple[str, dict[str, Any]]:
        provider, api_key, model, base_url = self.resolve_provider(user_creds, "fast")
        if not api_key:
            return "", {"error": "No BYOK API key"}
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        meta = {"provider": provider, "model": model}
        if provider in ("gemini", "vertex"):
            if provider == "vertex":
                proj_override, loc_raw = (base_url.split("|", 1) + ["global"])[:2]
                access_token, eff_project, _ = mint_vertex_access_token(api_key, proj_override)
                loc, host = _vertex_host(loc_raw)
                url = f"https://{host}/v1/projects/{eff_project}/locations/{loc}/publishers/google/models/{model}:generateContent"
                headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
            else:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
            payload = {
                "contents": [{
                    "role": "user",
                    "parts": [
                        {"text": prompt},
                        {"inlineData": {"mimeType": mime_type, "data": b64}}
                    ]
                }],
                "generationConfig": {"temperature": 0.1}
            }
            try:
                with httpx.Client(timeout=45.0) as client:
                    resp = client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    text = _extract_gemini_text(resp.json())
                    return text, meta
                return "", {"error": f"HTTP {resp.status_code}"}
            except Exception as e:
                return "", {"error": str(e)}
        else:
            url = f"{base_url}/chat/completions"
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            payload = {
                "model": model,
                "temperature": 0.1,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}}
                    ]
                }]
            }
            try:
                with httpx.Client(timeout=45.0) as client:
                    resp = client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    text = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
                    return text, meta
                return "", {"error": f"HTTP {resp.status_code}"}
            except Exception as e:
                return "", {"error": str(e)}

    def generate_embedding_768(self, text: str, user_creds: dict[str, str] | None = None) -> list[float] | None:
        provider, api_key, model, base_url = self.resolve_provider(user_creds)
        if not api_key or provider == "openai":
            return None
        if provider in ("gemini", "vertex"):
            if provider == "vertex":
                proj_override, loc_raw = (base_url.split("|", 1) + ["global"])[:2]
                access_token, eff_project, _ = mint_vertex_access_token(api_key, proj_override)
                loc, host = _vertex_host(loc_raw)
                url = f"https://{host}/v1/projects/{eff_project}/locations/{loc}/publishers/google/models/text-embedding-004:predict"
                headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
                payload = {"instances": [{"content": text[:8000]}]}
            else:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent"
                headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
                payload = {"model": "models/text-embedding-004", "content": {"parts": [{"text": text[:8000]}]}}
            try:
                with httpx.Client(timeout=10.0) as client:
                    resp = client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    if provider == "vertex":
                        emb = data.get("predictions", [{}])[0].get("embeddings", {}).get("values", [])
                    else:
                        emb = data.get("embedding", {}).get("values", [])
                    if emb and len(emb) == 768:
                        return emb
            except Exception:
                pass
        return None

    def generate_image(
        self,
        prompt: str,
        style: str = "cinematic_photo",
        aspect_ratio: str = "16:9",
        user_creds: dict[str, str] | None = None,
    ) -> tuple[bytes | None, str, dict[str, Any]]:
        """Generate a high-resolution visual via Vertex AI Imagen/Gemini, Gemini AI Studio, or OpenAI-compatible API.

        Always returns `(image_bytes, mime_type, meta)` on success, or `(None, "", {"error": ..., "provider": ...})`
        gracefully without raising uncaught exceptions.
        """
        provider, api_key, _model, base_url = self.resolve_provider(user_creds, "deep")
        if not api_key:
            return None, "", {"error": "No BYOK API key or Service Account saved in API Keys vault.", "provider": provider}

        clean_prompt = redact_pii((prompt or "").strip()).sanitized_text
        if not clean_prompt:
            return None, "", {"error": "Empty image prompt.", "provider": provider}

        ratio = (aspect_ratio or "16:9").strip()
        if ratio not in ("16:9", "4:3", "3:2", "1:1", "9:16", "2:3", "3:4"):
            ratio = "16:9"

        t0 = time.perf_counter()
        meta: dict[str, Any] = {"provider": provider, "style": style, "aspect_ratio": ratio}
        print(f"[DECK IMG CALL] provider={provider} style={style} ratio={ratio} prompt_len={len(clean_prompt)}", flush=True)

        def _parse_imagen_response(data: dict[str, Any]) -> tuple[bytes | None, str]:
            preds = data.get("predictions") or []
            if not preds or not isinstance(preds[0], dict):
                return None, ""
            b64_data = str(preds[0].get("bytesBase64Encoded") or "")
            if not b64_data:
                return None, ""
            mime = str(preds[0].get("mimeType") or "image/png").strip() or "image/png"
            try:
                raw = base64.b64decode(b64_data)
                return (raw, mime) if raw else (None, "")
            except Exception:
                return None, ""

        def _parse_gemini_inline_image(data: dict[str, Any]) -> tuple[bytes | None, str]:
            for cand in data.get("candidates") or []:
                parts = (cand.get("content") or {}).get("parts") or []
                for part in parts:
                    if not isinstance(part, dict):
                        continue
                    inline = part.get("inlineData") or part.get("inline_data")
                    if not isinstance(inline, dict):
                        continue
                    b64_data = str(inline.get("data") or "")
                    if not b64_data:
                        continue
                    mime = str(inline.get("mimeType") or inline.get("mime_type") or "image/png").strip() or "image/png"
                    try:
                        raw = base64.b64decode(b64_data)
                        if raw:
                            return raw, mime
                    except Exception:
                        continue
            return None, ""

        def _extract_err(resp: httpx.Response) -> str:
            try:
                body = resp.json()
                err = body.get("error", {})
                if isinstance(err, dict):
                    return str(err.get("message") or err.get("status") or "")[:220]
                return str(err)[:220]
            except Exception:
                return (resp.text or "")[:180]

        errors: list[str] = []

        try:
            if provider == "vertex":
                proj_override, loc_raw = (base_url.split("|", 1) + ["global"])[:2]
                access_token, eff_project, _ = mint_vertex_access_token(api_key, proj_override)
                loc, host = _vertex_host(loc_raw)
                # Imagen models are most widely available on us-central1 if user picked 'global'
                candidate_locs = [(loc, host)]
                if loc == "global":
                    candidate_locs.append(("us-central1", "us-central1-aiplatform.googleapis.com"))
                headers = {
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                    "x-goog-user-project": eff_project,
                }
                imagen_payload = {
                    "instances": [{"prompt": clean_prompt}],
                    "parameters": {
                        "sampleCount": 1,
                        "aspectRatio": ratio,
                        "personGeneration": "allow_adult",
                        "safetySetting": "block_medium_and_above",
                    },
                }

                with httpx.Client(timeout=httpx.Timeout(65.0, connect=15.0, write=15.0, pool=15.0)) as client:
                    # 1. Try Imagen 3.0 & Fast
                    for img_model in ("imagen-3.0-generate-002", "imagen-3.0-fast-generate-001"):
                        for c_loc, c_host in candidate_locs:
                            url = (
                                f"https://{c_host}/v1/projects/{eff_project}/locations/{c_loc}"
                                f"/publishers/google/models/{img_model}:predict"
                            )
                            resp = client.post(url, headers=headers, json=imagen_payload)
                            if resp.status_code == 200:
                                img_bytes, mime = _parse_imagen_response(resp.json())
                                if img_bytes:
                                    dt = time.perf_counter() - t0
                                    meta.update({"model": img_model, "location": c_loc, "elapsed_s": round(dt, 2), "bytes": len(img_bytes)})
                                    print(f"[DECK IMG OK] vertex:{img_model} {dt:.1f}s bytes={len(img_bytes)} mime={mime}", flush=True)
                                    return img_bytes, mime, meta
                            errors.append(f"{img_model}@{c_loc} HTTP {resp.status_code}: {_extract_err(resp)}")
                            if resp.status_code in (401, 403):
                                break

                    # 2. Fallback to Gemini 2.5 Flash Image on Vertex AI
                    gem_payload = {
                        "contents": [{"role": "user", "parts": [{"text": clean_prompt}]}],
                        "generationConfig": {"responseModalities": ["IMAGE"]},
                    }
                    for api_ver in ("v1beta1", "v1"):
                        for c_loc, c_host in candidate_locs:
                            url = (
                                f"https://{c_host}/{api_ver}/projects/{eff_project}/locations/{c_loc}"
                                f"/publishers/google/models/gemini-2.5-flash-image:generateContent"
                            )
                            resp = client.post(url, headers=headers, json=gem_payload)
                            if resp.status_code == 200:
                                img_bytes, mime = _parse_gemini_inline_image(resp.json())
                                if img_bytes:
                                    dt = time.perf_counter() - t0
                                    meta.update({"model": "gemini-2.5-flash-image", "location": c_loc, "elapsed_s": round(dt, 2), "bytes": len(img_bytes)})
                                    print(f"[DECK IMG OK] vertex:gemini-2.5-flash-image {dt:.1f}s bytes={len(img_bytes)} mime={mime}", flush=True)
                                    return img_bytes, mime, meta
                            errors.append(f"gemini-2.5-flash-image@{c_loc}/{api_ver} HTTP {resp.status_code}: {_extract_err(resp)}")

            elif provider == "gemini":
                headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
                with httpx.Client(timeout=httpx.Timeout(65.0, connect=15.0, write=15.0, pool=15.0)) as client:
                    # 1. Try Gemini 2.5 Flash Image (responseModalities: ["IMAGE"])
                    gem_url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-image:generateContent"
                    gem_payload = {
                        "contents": [{"role": "user", "parts": [{"text": clean_prompt}]}],
                        "generationConfig": {"responseModalities": ["IMAGE"]},
                    }
                    resp = client.post(gem_url, headers=headers, json=gem_payload)
                    if resp.status_code == 200:
                        img_bytes, mime = _parse_gemini_inline_image(resp.json())
                        if img_bytes:
                            dt = time.perf_counter() - t0
                            meta.update({"model": "gemini-2.5-flash-image", "elapsed_s": round(dt, 2), "bytes": len(img_bytes)})
                            print(f"[DECK IMG OK] gemini:gemini-2.5-flash-image {dt:.1f}s bytes={len(img_bytes)} mime={mime}", flush=True)
                            return img_bytes, mime, meta
                    errors.append(f"gemini-2.5-flash-image HTTP {resp.status_code}: {_extract_err(resp)}")

                    # 2. Fallback to Imagen 3.0 predict endpoint on AI Studio
                    imagen_url = "https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict"
                    imagen_payload = {
                        "instances": [{"prompt": clean_prompt}],
                        "parameters": {"sampleCount": 1, "aspectRatio": ratio},
                    }
                    resp2 = client.post(imagen_url, headers=headers, json=imagen_payload)
                    if resp2.status_code == 200:
                        img_bytes, mime = _parse_imagen_response(resp2.json())
                        if img_bytes:
                            dt = time.perf_counter() - t0
                            meta.update({"model": "imagen-3.0-generate-002", "elapsed_s": round(dt, 2), "bytes": len(img_bytes)})
                            print(f"[DECK IMG OK] gemini:imagen-3.0-generate-002 {dt:.1f}s bytes={len(img_bytes)} mime={mime}", flush=True)
                            return img_bytes, mime, meta
                    errors.append(f"imagen-3.0-generate-002 HTTP {resp2.status_code}: {_extract_err(resp2)}")

            else:
                # OpenAI-compatible /images/generations
                base = (base_url or "https://api.openai.com/v1").strip().rstrip("/")
                safe, reason = _is_safe_llm_endpoint_url(base)
                if not safe:
                    msg = f"Blocked image Base URL ({reason})."
                    meta["error"] = msg
                    print(f"[DECK IMG ERROR] {provider}: {msg}", flush=True)
                    return None, "", meta

                url = f"{base}/images/generations"
                headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
                size_map_gpt = {"16:9": "1536x1024", "3:2": "1536x1024", "4:3": "1536x1024", "1:1": "1024x1024", "9:16": "1024x1536", "2:3": "1024x1536", "3:4": "1024x1536"}
                size_map_dalle = {"16:9": "1792x1024", "3:2": "1792x1024", "4:3": "1792x1024", "1:1": "1024x1024", "9:16": "1024x1792", "2:3": "1024x1792", "3:4": "1024x1792"}

                with httpx.Client(timeout=httpx.Timeout(75.0, connect=15.0, write=15.0, pool=15.0)) as client:
                    for img_model, size_str, include_resp_fmt in (
                        ("gpt-image-1", size_map_gpt.get(ratio, "1536x1024"), False),
                        ("gpt-image-1", size_map_gpt.get(ratio, "1536x1024"), True),
                        ("dall-e-3", size_map_dalle.get(ratio, "1792x1024"), True),
                    ):
                        payload: dict[str, Any] = {
                            "model": img_model,
                            "prompt": clean_prompt,
                            "n": 1,
                            "size": size_str,
                        }
                        if include_resp_fmt:
                            payload["response_format"] = "b64_json"
                        resp = client.post(url, headers=headers, json=payload)
                        if resp.status_code == 200:
                            items = resp.json().get("data") or []
                            if items and isinstance(items[0], dict):
                                b64_data = str(items[0].get("b64_json") or "")
                                if b64_data:
                                    raw = base64.b64decode(b64_data)
                                    if raw:
                                        dt = time.perf_counter() - t0
                                        meta.update({"model": img_model, "size": size_str, "elapsed_s": round(dt, 2), "bytes": len(raw)})
                                        print(f"[DECK IMG OK] {provider}:{img_model} {dt:.1f}s bytes={len(raw)}", flush=True)
                                        return raw, "image/png", meta
                        errors.append(f"{img_model} HTTP {resp.status_code}: {_extract_err(resp)}")
                        if resp.status_code in (401, 403):
                            break

        except Exception as exc:
            err_msg = f"{exc.__class__.__name__}: {str(exc)[:180]}"
            errors.append(err_msg)

        meta["error"] = " | ".join(errors[:3]) if errors else "Image generation did not return image bytes."
        print(f"[DECK IMG ERROR] provider={provider} err={meta['error']}", flush=True)
        return None, "", meta
