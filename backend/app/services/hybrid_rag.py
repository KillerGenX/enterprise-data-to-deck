import sqlite3
import httpx
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings

class HybridRagStore:
    def __init__(self, db_path: Path | None = None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.db_path = db_path or self.settings.storage_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS deck_chunks_fts USING fts5(
                    deck_id UNINDEXED, user_id UNINDEXED,
                    filename UNINDEXED, page_number UNINDEXED, content
                )
                """
            )
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS kb_chunks_fts USING fts5(
                    user_id UNINDEXED, category UNINDEXED, section_title UNINDEXED,
                    filename UNINDEXED, page_number UNINDEXED, content
                )
                """
            )

    def index_deck_documents(self, deck_id: str, user_id: str, sources: list[dict[str, Any]], raw_corpus: str) -> int:
        chunks = []
        # Chunk logic: roughly 900 chars overlapping by 100 chars
        current_filename = "Unknown Source"
        current_page = 1
        
        # Split by blocks or lines to respect [Halaman X]
        lines = raw_corpus.splitlines()
        current_chunk = []
        current_len = 0
        
        for line in lines:
            line_stripped = line.strip()
            if line_stripped.startswith("=== DOCUMENT:") or line_stripped.startswith("=== TABULAR") or line_stripped.startswith("==="):
                current_filename = line_stripped.split("===")[1].strip()
                continue
            if line_stripped.startswith("[Halaman ") or line_stripped.startswith("[Page ") or line_stripped.startswith("[Slide "):
                import re
                m = re.search(r"\d+", line_stripped)
                if m:
                    current_page = int(m.group(0))
                continue
                
            current_chunk.append(line)
            current_len += len(line)
            
            if current_len >= 900:
                content = "\n".join(current_chunk)
                chunks.append((deck_id, user_id, current_filename, current_page, content))
                # Keep last 100 chars approx for overlap
                overlap = []
                ov_len = 0
                for c in reversed(current_chunk):
                    overlap.insert(0, c)
                    ov_len += len(c)
                    if ov_len > 100:
                        break
                current_chunk = overlap
                current_len = ov_len

        if current_chunk and current_len > 10:
            content = "\n".join(current_chunk)
            chunks.append((deck_id, user_id, current_filename, current_page, content))

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM deck_chunks_fts WHERE deck_id = ?", (deck_id,))
            if chunks:
                conn.executemany(
                    "INSERT INTO deck_chunks_fts(deck_id, user_id, filename, page_number, content) VALUES(?, ?, ?, ?, ?)",
                    chunks
                )
        return len(chunks)

    def search_deck_chunks(self, deck_id: str, query: str, top_k: int = 6) -> list[dict[str, Any]]:
        clean_q = "".join(c for c in query if c.isalnum() or c.isspace()).strip()
        q = " OR ".join(clean_q.split()) if clean_q else ""
        if not q:
            return []
            
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                f"""
                SELECT filename, page_number, content, bm25(deck_chunks_fts) as score
                FROM deck_chunks_fts
                WHERE deck_id = ? AND deck_chunks_fts MATCH ?
                ORDER BY score ASC LIMIT ?
                """, (deck_id, q, top_k)
            ).fetchall()
            
            if not rows:
                # Fallback to simple LIKE search if FTS gives no results
                rows = conn.execute(
                    """
                    SELECT filename, page_number, content, 0.0 as score
                    FROM deck_chunks_fts
                    WHERE deck_id = ? AND content LIKE ?
                    LIMIT ?
                    """, (deck_id, f"%{clean_q}%", top_k)
                ).fetchall()
                
            return [
                {
                    "filename": str(r["filename"]),
                    "page_number": int(r["page_number"]),
                    "content": str(r["content"]),
                    "score": abs(float(r["score"]))
                } for r in rows
            ]

    def sync_kb_chunks_local(self, user_id: str, chunks: list[dict[str, Any]]) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM kb_chunks_fts WHERE user_id = ?", (user_id,))
            if chunks:
                tupled = [
                    (user_id, c.get("category", ""), c.get("section_title", ""), c.get("filename", ""), c.get("page_number", 1), c.get("content", ""))
                    for c in chunks
                ]
                conn.executemany(
                    "INSERT INTO kb_chunks_fts(user_id, category, section_title, filename, page_number, content) VALUES(?, ?, ?, ?, ?, ?)",
                    tupled
                )

    def search_company_kb_hybrid(
        self, user_id: str, query: str, access_token: str = "", category: str = "",
        query_embedding: list[float] | None = None, top_k: int = 6, local_chunks: list[dict[str, Any]] | None = None
    ) -> list[dict[str, Any]]:
        # 1. Try Supabase RPC
        if access_token and self.settings.supabase_configured and query_embedding:
            url = f"{self.settings.supabase_url.rstrip('/')}/rest/v1/rpc/match_kb_chunks_hybrid"
            headers = {
                "apikey": self.settings.supabase_publishable_key,
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json"
            }
            payload = {
                "query_embedding": query_embedding,
                "query_text": query,
                "match_count": top_k,
                "filter_category": category or None
            }
            try:
                with httpx.Client(timeout=10.0) as client:
                    resp = client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    results = []
                    for r in data:
                        results.append({
                            "filename": str(r.get("filename", "")),
                            "page_number": int(r.get("page_number", 1)),
                            "section_title": str(r.get("section_title", "")),
                            "category": str(r.get("category", "")),
                            "content": str(r.get("content", "")),
                            "score": float(r.get("hybrid_score", r.get("similarity", 0.0)))
                        })
                    if results:
                        return results
            except Exception:
                pass
                
        # 2. Try Local SQLite FTS5 fallback
        if local_chunks is not None:
            self.sync_kb_chunks_local(user_id, local_chunks)

        clean_q = "".join(c for c in query if c.isalnum() or c.isspace()).strip()
        q = " OR ".join(clean_q.split()) if clean_q else ""
        if not q:
            return []
            
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cat_cond = "AND category = ?" if category else ""
            params = [user_id, q, category, top_k] if category else [user_id, q, top_k]
            
            rows = conn.execute(
                f"""
                SELECT filename, page_number, section_title, category, content, bm25(kb_chunks_fts) as score
                FROM kb_chunks_fts
                WHERE user_id = ? AND kb_chunks_fts MATCH ? {cat_cond}
                ORDER BY score ASC LIMIT ?
                """, params
            ).fetchall()
            
            return [
                {
                    "filename": str(r["filename"]),
                    "page_number": int(r["page_number"]),
                    "section_title": str(r["section_title"]),
                    "category": str(r["category"]),
                    "content": str(r["content"]),
                    "score": abs(float(r["score"]))
                } for r in rows
            ]