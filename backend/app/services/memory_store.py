"""Cumulative AI Learning Memory Store (`public.agent_memory` — 100% Shared with App #2 AccountPilot).

Every KAK/TOR upload, Commercial BoQ/margin edit, architect note, and company profile update compounds
into institutional memory in Supabase so BOTH App #1 and App #2 get progressively smarter on every run.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from app.core.config import Settings, get_settings


class CumulativeMemoryStore:
    """Stores per-user AI learnings in local SQLite + syncs 2-way with Supabase `public.agent_memory`."""

    def __init__(self, db_path: Path | None = None, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db_path = db_path or self.settings.storage_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS agent_memory (
                    memory_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    account_id TEXT NOT NULL DEFAULT '',
                    company_name TEXT NOT NULL DEFAULT '',
                    industry TEXT NOT NULL DEFAULT '',
                    memory_type TEXT NOT NULL DEFAULT 'rfp_learning',
                    summary TEXT NOT NULL,
                    detail_json TEXT NOT NULL DEFAULT '{}',
                    pinned INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_local_agent_memory_user
                    ON agent_memory (user_id, created_at DESC);
                """
            )
            cols = {row['name'] for row in conn.execute('PRAGMA table_info(agent_memory)').fetchall()}
            if 'pinned' not in cols:
                conn.execute('ALTER TABLE agent_memory ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0')

    def _sb_headers(self, access_token: str) -> dict[str, str]:
        return {
            'apikey': self.settings.supabase_publishable_key,
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json',
            'Prefer': 'resolution=merge-duplicates,return=minimal',
        }

    def record_memory(
        self,
        user_id: str,
        memory_type: str,
        summary: str,
        *,
        account_id: str = '',
        company_name: str = '',
        industry: str = '',
        detail: dict[str, Any] | None = None,
        pinned: bool = False,
        access_token: str = '',
    ) -> dict[str, Any]:
        clean_summary = ' '.join((summary or '').split()).strip()[:600]
        if not clean_summary:
            return {}
        mem_id = f'mem-{uuid.uuid4().hex[:10]}'
        now = datetime.now(timezone.utc).isoformat()
        detail_obj = detail or {}

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_memory
                    (memory_id, user_id, account_id, company_name, industry, memory_type, summary, detail_json, pinned, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (mem_id, user_id, account_id, company_name, industry, memory_type, clean_summary, json.dumps(detail_obj, ensure_ascii=False), int(pinned), now),
            )

        synced = False
        if user_id != 'demo-public' and access_token and self.settings.supabase_configured:
            payload = {
                'memory_id': mem_id,
                'user_id': user_id,
                'account_id': account_id,
                'company_name': company_name,
                'industry': industry,
                'memory_type': memory_type,
                'summary': clean_summary,
                'detail_json': detail_obj,
                'pinned': bool(pinned),
                'created_at': now,
            }
            try:
                url = f'{self.settings.supabase_url.rstrip("/")}/rest/v1/agent_memory'
                with httpx.Client(timeout=5.0) as client:
                    resp = client.post(url, headers=self._sb_headers(access_token), json=payload)
                    if resp.status_code == 400:
                        payload.pop('pinned', None)
                        resp = client.post(url, headers=self._sb_headers(access_token), json=payload)
                    synced = resp.status_code in (200, 201, 204)
            except Exception:
                synced = False

        return {
            'memory_id': mem_id,
            'account_id': account_id,
            'company_name': company_name,
            'industry': industry,
            'memory_type': memory_type,
            'summary': clean_summary,
            'detail': detail_obj,
            'pinned': bool(pinned),
            'created_at': now,
            'synced_to_supabase': synced,
        }

    def pin_memory(self, user_id: str, memory_id: str, pinned: bool, access_token: str = '') -> dict[str, Any] | None:
        with self._connect() as conn:
            conn.execute('UPDATE agent_memory SET pinned = ? WHERE user_id = ? AND memory_id = ?', (int(pinned), user_id, memory_id))
            row = conn.execute('SELECT * FROM agent_memory WHERE user_id = ? AND memory_id = ?', (user_id, memory_id)).fetchone()
        
        if not row:
            return None
        
        if user_id != 'demo-public' and access_token and self.settings.supabase_configured:
            try:
                url = f'{self.settings.supabase_url.rstrip("/")}/rest/v1/agent_memory?memory_id=eq.{memory_id}'
                with httpx.Client(timeout=5.0) as client:
                    client.patch(url, headers=self._sb_headers(access_token), json={'pinned': bool(pinned)})
            except Exception:
                pass
        
        rd = dict(row)
        return {
            'memory_id': rd['memory_id'],
            'account_id': rd['account_id'],
            'company_name': rd['company_name'],
            'industry': rd['industry'],
            'memory_type': rd['memory_type'],
            'summary': rd['summary'],
            'detail': json.loads(rd['detail_json'] or '{}'),
            'pinned': bool(rd.get('pinned', False)),
            'created_at': rd['created_at'],
        }

    def add_manual_sop(self, user_id: str, summary: str, category: str = 'deck_rule', pinned: bool = True, access_token: str = '') -> dict[str, Any]:
        return self.record_memory(
            user_id=user_id,
            memory_type=category,
            summary=summary,
            pinned=pinned,
            access_token=access_token
        )

    def record_edit_diff_learning(self, user_id: str, deck_title: str, old_slides: list[Any], new_slides: list[Any], access_token: str = '') -> dict[str, Any] | None:
        def _as_dict(s: Any) -> dict[str, Any] | None:
            if isinstance(s, dict):
                return s
            if hasattr(s, "model_dump"):
                return s.model_dump()
            return None

        changes = []
        old_dicts = [d for d in (_as_dict(s) for s in (old_slides or [])) if d]
        new_dicts = [d for d in (_as_dict(s) for s in (new_slides or [])) if d]
        old_map = {d.get('slide_number'): d for d in old_dicts}
        for new_s in new_dicts:
            sn = new_s.get('slide_number')
            old_s = old_map.get(sn)
            if not old_s:
                continue
            
            if new_s.get('layout') != old_s.get('layout'):
                changes.append(f"Layout Slide {sn} diubah dari {old_s.get('layout')} ke {new_s.get('layout')}")
            if new_s.get('chart_type') != old_s.get('chart_type'):
                changes.append(f"Chart Slide {sn} diubah dari {old_s.get('chart_type')} ke {new_s.get('chart_type')}")
            
            old_title = str(old_s.get('action_title') or '')
            new_title = str(new_s.get('action_title') or '')
            if len(old_title) > 0 and len(new_title) < len(old_title) * 0.85:
                changes.append(f"Action Title Slide {sn} diringkas (>15% lebih pendek)")
            
            old_bullets = old_s.get('bullets') or []
            new_bullets = new_s.get('bullets') or []
            if len(new_bullets) < len(old_bullets):
                changes.append(f"Jumlah poin Slide {sn} dikurangi ({len(old_bullets)} -> {len(new_bullets)})")
            
            if not old_s.get('takeaway_callout') and new_s.get('takeaway_callout'):
                changes.append(f"Takeaway callout ditambahkan di Slide {sn}")

        if not changes:
            return None
            
        summary = f"Koreksi Deck ({deck_title[:48]}): " + "; ".join(changes[:4])
        return self.record_memory(
            user_id=user_id,
            memory_type='deck_correction',
            summary=summary,
            company_name=deck_title,
            access_token=access_token
        )

    def list_memories(
        self,
        user_id: str,
        access_token: str = '',
        limit: int = 30,
    ) -> tuple[list[dict[str, Any]], str]:
        with self._connect() as conn:
            rows = conn.execute(
                'SELECT * FROM agent_memory WHERE user_id = ? ORDER BY pinned DESC, created_at DESC LIMIT ?',
                (user_id, limit),
            ).fetchall()
        local_items = [
            {
                'memory_id': r['memory_id'],
                'account_id': r['account_id'],
                'company_name': r['company_name'],
                'industry': r['industry'],
                'memory_type': r['memory_type'],
                'summary': r['summary'],
                'detail': json.loads(r['detail_json'] or '{}'),
                'pinned': bool(r['pinned']),
                'created_at': r['created_at'],
            }
            for r in rows
        ]

        sync_status = 'demo_sandbox' if user_id == 'demo-public' else 'local_only'
        if user_id != 'demo-public' and access_token and self.settings.supabase_configured:
            try:
                base_url = f'{self.settings.supabase_url.rstrip("/")}/rest/v1/agent_memory'
                url = f'{base_url}?select=memory_id,account_id,company_name,industry,memory_type,summary,detail_json,pinned,created_at&order=pinned.desc,created_at.desc&limit={limit}'
                fallback_url = f'{base_url}?select=memory_id,account_id,company_name,industry,memory_type,summary,detail_json,created_at&order=created_at.desc&limit={limit}'
                with httpx.Client(timeout=6.0) as client:
                    resp = client.get(url, headers=self._sb_headers(access_token))
                    if resp.status_code == 400:
                        resp = client.get(fallback_url, headers=self._sb_headers(access_token))
                if resp.status_code == 200:
                    sync_status = 'supabase_live'
                    remote = resp.json() or []
                    seen = {m['memory_id'] for m in local_items}
                    for r in remote:
                        if r.get('memory_id') not in seen:
                            local_items.append(
                                {
                                    'memory_id': r['memory_id'],
                                    'account_id': r.get('account_id', ''),
                                    'company_name': r.get('company_name', ''),
                                    'industry': r.get('industry', ''),
                                    'memory_type': r.get('memory_type', 'rfp_learning'),
                                    'summary': r.get('summary', ''),
                                    'detail': r.get('detail_json') or {},
                                    'pinned': bool(r.get('pinned', False)),
                                    'created_at': r.get('created_at', ''),
                                }
                            )
                    local_items.sort(key=lambda x: (1 if x.get('pinned') else 0, x.get('created_at', '')), reverse=True)
                elif resp.status_code in (400, 404):
                    sync_status = 'schema_missing'
            except Exception:
                sync_status = 'local_only'

        return local_items[:limit], sync_status

    def delete_memory(self, user_id: str, memory_id: str, access_token: str = '') -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                'DELETE FROM agent_memory WHERE user_id = ? AND memory_id = ?',
                (user_id, memory_id),
            )
            deleted = cur.rowcount > 0
        if user_id != 'demo-public' and access_token and self.settings.supabase_configured:
            try:
                url = f'{self.settings.supabase_url.rstrip("/")}/rest/v1/agent_memory?memory_id=eq.{memory_id}'
                with httpx.Client(timeout=5.0) as client:
                    client.delete(url, headers=self._sb_headers(access_token))
            except Exception:
                pass
        return deleted

    def fetch_cross_app_accounts(self, user_id: str, access_token: str = '', limit: int = 6) -> list[dict[str, Any]]:
        if user_id == 'demo-public' or not (access_token and self.settings.supabase_configured):
            return []
        try:
            url = (
                f'{self.settings.supabase_url.rstrip("/")}/rest/v1/agent_accounts'
                f'?select=account_id,company_name,industry,objective,incumbent_competitor,updated_at'
                f'&order=updated_at.desc&limit={limit}'
            )
            with httpx.Client(timeout=6.0) as client:
                resp = client.get(url, headers=self._sb_headers(access_token))
            if resp.status_code == 200:
                return resp.json() or []
        except Exception:
            pass
        return []

    def build_unified_db_context(
        self,
        *,
        user_id: str,
        project_id: str,
        client_label: str,
        industry: str = '',
        access_token: str = '',
    ) -> tuple[str, list[str]]:
        memories, mem_src = self.list_memories(user_id, access_token=access_token, limit=24)
        app2_accounts = self.fetch_cross_app_accounts(user_id, access_token=access_token, limit=5)

        client_low = (client_label or '').lower()
        ind_low = (industry or '').lower()

        pinned_mems = [m for m in memories if m.get('pinned')]
        unpinned_mems = [m for m in memories if not m.get('pinned')]

        def _rank(m: dict[str, Any]) -> tuple[int, str]:
            if m.get('account_id') == project_id or (client_low and client_low in str(m.get('company_name', '')).lower()):
                tier = 0
            elif m.get('memory_type') in ('deck_correction', 'deck_preference', 'deck_pattern'):
                tier = 0
            elif m.get('memory_type') in ('sizing_correction', 'boq_correction', 'company_update'):
                tier = 1
            elif ind_low and ind_low[:5] in str(m.get('industry', '')).lower():
                tier = 2
            else:
                tier = 3
            return (tier, m.get('created_at', ''))

        ranked_mems = sorted(unpinned_mems, key=lambda m: m.get('created_at', ''), reverse=True)
        ranked_mems = sorted(ranked_mems, key=lambda m: _rank(m)[0])[:12]

        sections: list[str] = []
        sources_used: list[str] = []

        if pinned_mems:
            lines = [f'- [PERMANENT PLAYBOOK SOP] ({m.get("company_name") or "Umum"}): {m["summary"]}' for m in pinned_mems[:10]]
            sections.append('### Tier 0: Aturan Wajib Pinned SOP Playbook:\n' + '\n'.join(lines))
            sources_used.append(f'{len(pinned_mems)} Pinned SOPs')

        if ranked_mems:
            lines = [
                f'- [{m["memory_type"].upper()}] ({m.get("company_name") or "Umum"}): {m["summary"]}'
                for m in ranked_mems
            ]
            sections.append('### Pembelajaran & Koreksi Tersimpan (`agent_memory` — App #1 & #2):\n' + '\n'.join(lines))
            sources_used.append(f"{len(ranked_mems)} Learned Memories ({'Supabase' if mem_src == 'supabase_live' else 'Local DB'})")

        if app2_accounts:
            lines = [
                f'- {a.get("company_name")} ({a.get("industry")}): Fokus {a.get("objective")} | Incumbent: {a.get("incumbent_competitor")}'
                for a in app2_accounts[:4]
            ]
            sections.append('### Konteks Account Strategy dari App #2 (AccountPilot):\n' + '\n'.join(lines))
            sources_used.append(f'{min(4, len(app2_accounts))} AccountPilot Accounts')

        return '\n\n'.join(sections), sources_used
