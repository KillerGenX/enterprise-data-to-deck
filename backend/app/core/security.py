"""Multi-User Supabase Auth Verification & Shared AES-256 BYOK Credential Vault (Vertex AI + Gemini + OpenAI)."""

from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import httpx
import jwt
from cryptography.fernet import Fernet
from fastapi import Header, HTTPException

from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: str
    email: str
    is_authenticated: bool
    access_token: str = ""


_TOKEN_CACHE: dict[str, tuple[float, AuthenticatedUser]] = {}


def _get_fernet(settings: Settings) -> Fernet:
    raw_secret = settings.vault_master_key or "enterprise-rfp-local-dev-master-key-change-in-prod"
    digest = hashlib.sha256(raw_secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def mask_secret(secret: str) -> str:
    s = secret.strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "••••" + s[-2:]
    return f"{s[:4]}••••{s[-4:]}"


async def resolve_user(
    authorization: str | None = Header(default=None),
    x_workspace_user: str | None = Header(default=None),
) -> AuthenticatedUser:
    """Verify Supabase Bearer JWT via /auth/v1/user (supports ES256 & HS256)."""
    settings = get_settings()

    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        now = time.time()
        cached = _TOKEN_CACHE.get(token)
        if cached and cached[0] > now:
            return cached[1]

        if settings.supabase_configured:
            auth_url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(
                        auth_url,
                        headers={
                            "apikey": settings.supabase_publishable_key,
                            "Authorization": f"Bearer {token}",
                        },
                    )
                if resp.status_code == 200:
                    data = resp.json()
                    uid = str(data.get("id") or "")
                    email = str(data.get("email") or "supabase-user")
                    if uid:
                        user = AuthenticatedUser(
                            user_id=uid,
                            email=email,
                            is_authenticated=True,
                            access_token=token,
                        )
                        _TOKEN_CACHE[token] = (now + 60.0, user)
                        return user
                raise HTTPException(status_code=401, detail="Invalid or expired Supabase session token.")
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(status_code=502, detail=f"Supabase Auth unreachable: {exc}") from exc

        if settings.supabase_jwt_secret:
            try:
                claims = jwt.decode(
                    token,
                    settings.supabase_jwt_secret,
                    algorithms=["HS256"],
                    options={"verify_aud": False},
                )
                sub = str(claims.get("sub") or "")
                if not sub:
                    raise HTTPException(status_code=401, detail="JWT missing subject.")
                return AuthenticatedUser(
                    user_id=sub,
                    email=str(claims.get("email") or "user"),
                    is_authenticated=True,
                    access_token=token,
                )
            except jwt.PyJWTError as exc:
                raise HTTPException(status_code=401, detail=f"Invalid JWT: {exc}") from exc

        raise HTTPException(status_code=401, detail="Supabase Auth verification not configured on server.")

    if x_workspace_user and not settings.supabase_jwt_secret:
        clean_uid = "".join(ch for ch in x_workspace_user.strip() if ch.isalnum() or ch in "-_@.")[:64]
        if clean_uid:
            return AuthenticatedUser(user_id=clean_uid, email=clean_uid, is_authenticated=True)

    return AuthenticatedUser(user_id="demo-public", email="demo@public.sandbox", is_authenticated=False)


class CredentialVault:
    """Per-user AES-256 Fernet encrypted BYOK Vault synced 2-way with shared Supabase `user_credentials`."""

    def __init__(self, db_path: Path | None = None, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db_path = db_path or self.settings.storage_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.fernet = _get_fernet(self.settings)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_credentials (
                    user_id TEXT PRIMARY KEY,
                    encrypted_blob TEXT NOT NULL,
                    default_provider TEXT NOT NULL DEFAULT 'gemini',
                    embedding_mode TEXT NOT NULL DEFAULT 'local_free',
                    updated_at TEXT NOT NULL
                )
                """
            )

    def _supabase_headers(self, access_token: str) -> dict[str, str]:
        return {
            "apikey": self.settings.supabase_publishable_key,
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates,return=minimal",
        }

    def _pull_from_supabase(self, user_id: str, access_token: str) -> dict[str, str] | None:
        if not (self.settings.supabase_configured and access_token):
            return None
        url = f"{self.settings.supabase_url.rstrip('/')}/rest/v1/user_credentials?user_id=eq.{user_id}&select=*"
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.get(url, headers=self._supabase_headers(access_token))
            if resp.status_code == 200:
                rows = resp.json()
                if rows:
                    row = rows[0]
                    decrypted = json.loads(
                        self.fernet.decrypt(row["encrypted_blob"].encode("utf-8")).decode("utf-8")
                    )
                    decrypted["default_provider"] = row.get("default_provider", "gemini")
                    decrypted["embedding_mode"] = row.get("embedding_mode", "local_free")
                    return decrypted
        except Exception:
            return None
        return None

    def _push_to_supabase(
        self,
        user_id: str,
        access_token: str,
        encrypted_blob: str,
        default_provider: str,
        embedding_mode: str,
        now: str,
    ) -> bool:
        if not (self.settings.supabase_configured and access_token):
            return False
        url = f"{self.settings.supabase_url.rstrip('/')}/rest/v1/user_credentials"
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.post(
                    url,
                    headers=self._supabase_headers(access_token),
                    json={
                        "user_id": user_id,
                        "encrypted_blob": encrypted_blob,
                        "default_provider": default_provider,
                        "embedding_mode": embedding_mode,
                        "updated_at": now,
                    },
                )
            return resp.status_code in (200, 201, 204)
        except Exception:
            return False

    def save_credentials(
        self,
        user_id: str,
        access_token: str = "",
        default_provider: Literal["gemini", "vertex", "openai"] = "gemini",
        embedding_mode: Literal["local_free", "byok_api"] = "local_free",
        routing_mode: Literal["single", "smart_multi"] = "smart_multi",
        fast_model: str | None = None,
        gemini_api_key: str | None = None,
        openai_api_key: str | None = None,
        openai_base_url: str | None = None,
        gemini_model: str | None = None,
        openai_model: str | None = None,
        vertex_service_account_json: str | None = None,
        vertex_project_id: str | None = None,
        vertex_location: str | None = None,
        vertex_model: str | None = None,
    ) -> dict[str, str | bool]:
        existing = self.get_decrypted_credentials(user_id, access_token=access_token)

        sa_json_clean = existing.get("vertex_service_account_json", "")
        inferred_project = existing.get("vertex_project_id", "")
        if vertex_service_account_json is not None and vertex_service_account_json.strip():
            raw_sa = vertex_service_account_json.strip()
            try:
                sa_obj = json.loads(raw_sa)
            except json.JSONDecodeError as exc:
                raise ValueError("Invalid Google Cloud Service Account JSON format.") from exc
            if not isinstance(sa_obj, dict) or not sa_obj.get("client_email") or "PRIVATE KEY" not in str(sa_obj.get("private_key", "")):
                raise ValueError("Service Account JSON must contain valid `client_email` and `private_key` fields.")
            sa_json_clean = raw_sa
            if sa_obj.get("project_id"):
                inferred_project = str(sa_obj["project_id"]).strip()

        eff_project = (
            vertex_project_id.strip()
            if vertex_project_id is not None and vertex_project_id.strip()
            else inferred_project
        )

        payload = {
            "routing_mode": routing_mode,
            "fast_model": fast_model.strip() if fast_model is not None else existing.get("fast_model", ""),
            "gemini_api_key": gemini_api_key.strip() if gemini_api_key is not None else existing.get("gemini_api_key", ""),
            "openai_api_key": openai_api_key.strip() if openai_api_key is not None else existing.get("openai_api_key", ""),
            "openai_base_url": (
                openai_base_url.strip()
                if openai_base_url is not None
                else existing.get("openai_base_url", "https://api.openai.com/v1")
            ),
            "gemini_model": gemini_model.strip() if gemini_model is not None else existing.get("gemini_model", "gemini-2.5-flash"),
            "openai_model": openai_model.strip() if openai_model is not None else existing.get("openai_model", "gpt-4o-mini"),
            "vertex_service_account_json": sa_json_clean,
            "vertex_project_id": eff_project,
            "vertex_location": (
                vertex_location.strip()
                if vertex_location is not None and vertex_location.strip()
                else existing.get("vertex_location", "global")
            ),
            "vertex_model": (
                vertex_model.strip()
                if vertex_model is not None and vertex_model.strip()
                else existing.get("vertex_model", "gemini-2.5-flash")
            ),
        }
        token = self.fernet.encrypt(json.dumps(payload).encode("utf-8")).decode("utf-8")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_credentials (user_id, encrypted_blob, default_provider, embedding_mode, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    encrypted_blob = excluded.encrypted_blob,
                    default_provider = excluded.default_provider,
                    embedding_mode = excluded.embedding_mode,
                    updated_at = excluded.updated_at
                """,
                (user_id, token, default_provider, embedding_mode, now),
            )
        synced = self._push_to_supabase(user_id, access_token, token, default_provider, embedding_mode, now)
        summary = self.get_masked_summary(user_id, access_token=access_token)
        summary["supabase_synced"] = synced
        return summary

    def get_decrypted_credentials(self, user_id: str, access_token: str = "") -> dict[str, str]:
        if access_token:
            cloud = self._pull_from_supabase(user_id, access_token)
            if cloud:
                cloud.setdefault("vertex_service_account_json", "")
                cloud.setdefault("vertex_project_id", "")
                cloud.setdefault("vertex_location", "global")
                cloud.setdefault("vertex_model", "gemini-2.5-flash")
                cloud.setdefault("routing_mode", "smart_multi")
                cloud.setdefault("fast_model", "")
                return cloud
        with self._connect() as conn:
            row = conn.execute(
                "SELECT encrypted_blob, default_provider, embedding_mode FROM user_credentials WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if not row:
            return {
                "default_provider": "gemini",
                "embedding_mode": "local_free",
                "gemini_api_key": "",
                "openai_api_key": "",
                "openai_base_url": "https://api.openai.com/v1",
                "gemini_model": "gemini-2.5-flash",
                "openai_model": "gpt-4o-mini",
                "vertex_service_account_json": "",
                "vertex_project_id": "",
                "vertex_location": "global",
                "vertex_model": "gemini-2.5-flash",
            }
        decrypted = json.loads(self.fernet.decrypt(row["encrypted_blob"].encode("utf-8")).decode("utf-8"))
        decrypted["default_provider"] = row["default_provider"]
        decrypted["embedding_mode"] = row["embedding_mode"]
        decrypted.setdefault("vertex_service_account_json", "")
        decrypted.setdefault("vertex_project_id", "")
        decrypted.setdefault("vertex_location", "global")
        decrypted.setdefault("vertex_model", "gemini-2.5-flash")
        decrypted.setdefault("routing_mode", "smart_multi")
        decrypted.setdefault("fast_model", "")
        return decrypted

    def get_masked_summary(self, user_id: str, access_token: str = "") -> dict[str, str | bool]:
        creds = self.get_decrypted_credentials(user_id, access_token=access_token)
        sa_email = ""
        raw_sa = creds.get("vertex_service_account_json", "")
        if raw_sa:
            try:
                sa_email = str(json.loads(raw_sa).get("client_email") or "")
            except Exception:
                sa_email = "service-account-configured"
        return {
            "user_id": user_id,
            "default_provider": creds["default_provider"],
            "embedding_mode": creds["embedding_mode"],
            "has_gemini_key": bool(creds["gemini_api_key"]),
            "gemini_key_masked": mask_secret(creds["gemini_api_key"]),
            "gemini_model": creds["gemini_model"],
            "has_openai_key": bool(creds["openai_api_key"]),
            "openai_key_masked": mask_secret(creds["openai_api_key"]),
            "openai_base_url": creds["openai_base_url"],
            "openai_model": creds["openai_model"],
            "has_vertex_key": bool(raw_sa),
            "vertex_service_account_email": sa_email,
            "vertex_project_id": creds.get("vertex_project_id", ""),
            "vertex_location": creds.get("vertex_location", "global"),
            "vertex_model": creds.get("vertex_model", "gemini-2.5-flash"),
            "routing_mode": creds.get("routing_mode", "smart_multi"),
            "fast_model": creds.get("fast_model", ""),
            "shared_suite_vault": bool(access_token and self.settings.supabase_configured),
        }

    def delete_credentials(self, user_id: str, access_token: str = "") -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM user_credentials WHERE user_id = ?", (user_id,))
        if access_token and self.settings.supabase_configured:
            url = f"{self.settings.supabase_url.rstrip('/')}/rest/v1/user_credentials?user_id=eq.{user_id}"
            try:
                with httpx.Client(timeout=6.0) as client:
                    client.delete(url, headers=self._supabase_headers(access_token))
            except Exception:
                pass
