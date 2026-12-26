"""DuckDB Medallion Data Engineering Engine (Bronze -> Silver -> Gold SQL).

Zero-hallucination deterministic analytics layer for DeckArchitect:
- Bronze: Accepts multi-sheet Excel (.xlsx/.xlsm), CSV/TSV, or JSON arrays.
- Silver: Cleans messy currency/percent strings (e.g. 'Rp 1.250.000', '18,5%', '$45,200.50')
          and normalizes identifiers into clean snake_case DuckDB tables.
- Gold:   Profiles columns, computes deterministic KPIs & Top-N group-bys, and runs
          strictly read-only SQL queries (blocking DDL/DML/filesystem functions).
"""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

import duckdb
from openpyxl import load_workbook

from app.core.config import get_settings
from app.schemas.deck import ChartType, DuckDbColumnProfile, DuckDbTableSummary

_NUMERIC_TYPES = {"DOUBLE", "FLOAT", "INTEGER", "BIGINT", "SMALLINT", "TINYINT", "HUGEINT", "DECIMAL"}

_FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b("
    r"DROP|DELETE|INSERT|UPDATE\s+\w+\s+SET|ALTER|CREATE|TRUNCATE|"
    r"ATTACH|DETACH|COPY\s+|EXPORT\s+|IMPORT\s+|PRAGMA|INSTALL\s+|LOAD\s+|"
    r"read_csv|read_parquet|read_json|httpfs|glob\("
    r")\b",
    re.IGNORECASE,
)


def _deck_db_path(deck_id: str) -> Path:
    settings = get_settings()
    settings.duckdb_dir.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", deck_id)[:64] or "default"
    return settings.duckdb_dir / f"{safe_id}.duckdb"


def sanitize_identifier(raw: str, fallback: str = "col") -> str:
    text = re.sub(r"[^a-zA-Z0-9]+", "_", (raw or "").strip().lower()).strip("_")
    if not text:
        text = fallback
    if text[0].isdigit():
        text = f"t_{text}"
    return text[:48]


def _dedupe_identifiers(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out: list[str] = []
    for idx, raw in enumerate(names):
        base = sanitize_identifier(raw, fallback=f"col_{idx + 1}")
        count = seen.get(base, 0)
        seen[base] = count + 1
        out.append(base if count == 0 else f"{base}_{count + 1}")
    return out


def _parse_clean_number(value: Any, column_has_grouping: bool = False) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if value != value:  # NaN check
            return None
        return float(value)

    text = str(value).strip()
    if not text or text.lower() in {"-", "n/a", "na", "null", "none", "#n/a", "#div/0!"}:
        return None

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1].strip()

    # Strip trailing ,- or /-
    text = re.sub(r"[,/]-$", "", text).strip()

    # Strip currency prefix and remember if it had one
    has_currency = False
    prefix_match = re.match(r"(?i)^(rp\.?\s*|idr\s*|usd\s*|\$\s*|eur\s*|€\s*)", text)
    if prefix_match:
        has_currency = True
        text = text[len(prefix_match.group(0)):].strip()

    text = text.replace("%", "").replace(" ", "").strip()
    if not text:
        return None
        
    if text.startswith("-"):
        negative = not negative
        text = text[1:]
    elif text.startswith("+"):
        text = text[1:]

    # Parse scale suffixes
    scale = 1.0
    suffix_match = re.search(r"(?i)(miliar|bn|b|m|juta|jt|mn|ribu|rb|k)$", text)
    if suffix_match:
        suf = suffix_match.group(1).lower()
        if suf in {"miliar", "bn", "b", "m"}:
            scale = 1e9
        elif suf in {"juta", "jt", "mn"}:
            scale = 1e6
        elif suf in {"ribu", "rb", "k"}:
            scale = 1e3
        text = text[:suffix_match.start()].strip()

    if not re.match(r"^[0-9.,]+$", text):
        return None

    if "." in text and "," in text:
        if text.rfind(",") > text.rfind("."):
            normalized = text.replace(".", "").replace(",", ".")
        else:
            normalized = text.replace(",", "")
    elif "." in text:
        parts = text.split(".")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and (column_has_grouping or has_currency)):
            normalized = text.replace(".", "")
        else:
            normalized = text
    elif "," in text:
        parts = text.split(",")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and len(parts[0]) >= 1 and (column_has_grouping or has_currency)):
            normalized = text.replace(",", "")
        else:
            normalized = text.replace(",", ".")
    else:
        normalized = text

    try:
        parsed = float(normalized) * scale
        return -parsed if negative else parsed
    except ValueError:
        return None


def _ensure_meta_table(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS _deck_meta_tables (
            table_name VARCHAR PRIMARY KEY,
            source_filename VARCHAR
        )
        """
    )


from datetime import datetime, date

_INDONESIAN_MONTHS = {
    "januari": "01", "jan": "01", "februari": "02", "feb": "02", "maret": "03", "mar": "03",
    "april": "04", "apr": "04", "mei": "05", "juni": "06", "jun": "06",
    "juli": "07", "jul": "07", "agustus": "08", "agu": "08", "september": "09", "sep": "09",
    "oktober": "10", "okt": "10", "november": "11", "nov": "11", "desember": "12", "des": "12"
}

def _parse_date(val: Any) -> str | None:
    if isinstance(val, (datetime, date)):
        return val.strftime("%Y-%m-%d")
    if not isinstance(val, str):
        return None
    s = val.strip().lower()
    if re.match(r"^\d{4}-\d{2}-\d{2}(t\d{2}:\d{2}:\d{2})?(z)?$", s):
        return s[:10]
    
    m = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
        
    m2 = re.match(r"^(\d{1,2})\s+([a-z]+)\s+(\d{4})$", s)
    if m2:
        mon = _INDONESIAN_MONTHS.get(m2.group(2))
        if mon:
            return f"{m2.group(3)}-{mon}-{int(m2.group(1)):02d}"
            
    return None

def _store_rows_as_table(
    conn: duckdb.DuckDBPyConnection,
    table_name: str,
    source_filename: str,
    raw_headers: list[str],
    raw_rows: list[list[Any]],
) -> int:
    if not raw_headers or not raw_rows:
        return 0

    clean_headers = _dedupe_identifiers(raw_headers)
    col_count = len(clean_headers)

    # Normalize row widths and filter completely blank rows
    normalized_rows: list[list[Any]] = []
    for r in raw_rows:
        padded = list(r[:col_count]) + [None] * max(0, col_count - len(r))
        if any(cell is not None and str(cell).strip() != "" for cell in padded):
            normalized_rows.append(padded)

    if not normalized_rows:
        return 0

    # Silver layer: infer numeric vs text vs date column types
    col_types: list[str] = []
    for ci in range(col_count):
        non_empty = 0
        numeric_ok = 0
        date_ok = 0
        for row in normalized_rows[:500]:
            val = row[ci]
            if val is None or str(val).strip() == "":
                continue
            non_empty += 1
            if _parse_clean_number(val, column_has_grouping=True) is not None:
                numeric_ok += 1
            elif _parse_date(val) is not None:
                date_ok += 1
        
        if non_empty > 0 and (date_ok / non_empty) >= 0.80:
            col_types.append("DATE")
        elif non_empty > 0 and (numeric_ok / non_empty) >= 0.80:
            # Check if all numerics are integers
            all_int = True
            for row in normalized_rows[:500]:
                val = row[ci]
                if val is not None and str(val).strip() != "":
                    num = _parse_clean_number(val, column_has_grouping=True)
                    if num is not None and int(num) != num:
                        all_int = False
                        break
            col_types.append("BIGINT" if all_int else "DOUBLE")
        else:
            col_types.append("VARCHAR")

    typed_rows: list[tuple[Any, ...]] = []
    for row in normalized_rows:
        converted: list[Any] = []
        for ci, ctype in enumerate(col_types):
            val = row[ci]
            if val is None or str(val).strip() == "":
                converted.append(None)
            elif ctype == "DATE":
                converted.append(_parse_date(val))
            elif ctype in ("DOUBLE", "BIGINT"):
                converted.append(_parse_clean_number(val, column_has_grouping=True))
            else:
                converted.append(str(val).strip()[:400])
        typed_rows.append(tuple(converted))

    cols_ddl = ", ".join(f'"{name}" {ctype}' for name, ctype in zip(clean_headers, col_types))
    conn.execute(f'CREATE OR REPLACE TABLE "{table_name}" ({cols_ddl})')
    placeholders = ", ".join(["?"] * col_count)
    conn.executemany(f'INSERT INTO "{table_name}" VALUES ({placeholders})', typed_rows)

    _ensure_meta_table(conn)
    conn.execute(
        "INSERT OR REPLACE INTO _deck_meta_tables (table_name, source_filename) VALUES (?, ?)",
        [table_name, source_filename],
    )
    return len(typed_rows)


def _extract_excel_sheets(raw_bytes: bytes, filename: str) -> list[tuple[str, list[str], list[list[Any]]]]:
    use_read_only = len(raw_bytes) > 8 * 1024 * 1024
    wb = load_workbook(io.BytesIO(raw_bytes), data_only=True, read_only=use_read_only)
    stem = sanitize_identifier(Path(filename).stem, fallback="excel")
    extracted: list[tuple[str, list[str], list[list[Any]]]] = []

    try:
        for sheet_name in wb.sheetnames[:12]:
            ws = wb[sheet_name]
            
            if not use_read_only and hasattr(ws, "merged_cells") and ws.merged_cells:
                for merged_range in list(ws.merged_cells.ranges):
                    min_col, min_row, max_col, max_row = merged_range.bounds
                    top_left_val = ws.cell(row=min_row, column=min_col).value
                    ws.unmerge_cells(str(merged_range))
                    for r in range(min_row, max_row + 1):
                        for c in range(min_col, max_col + 1):
                            ws.cell(row=r, column=c).value = top_left_val

            all_rows: list[list[Any]] = []
            for row in ws.iter_rows():
                row_vals = []
                for cell in row:
                    v = cell.value
                    if isinstance(v, float) and abs(v) <= 1.5 and cell.number_format and "%" in cell.number_format:
                        v = v * 100.0
                    row_vals.append(v)
                
                if any(c is not None and str(c).strip() != "" for c in row_vals):
                    # Check if total/summary row
                    non_empty_texts = [str(c).strip().lower() for c in row_vals if c is not None and str(c).strip() != ""]
                    if non_empty_texts:
                        first_two = non_empty_texts[:2]
                        is_total = any(re.match(r"^(total|subtotal|sub\s*total|grand\s*total|jumlah|total\s+keseluruhan)\b", text) for text in first_two)
                        if not is_total:
                            all_rows.append(row_vals)
                
                if len(all_rows) >= 50000:
                    break
            
            if len(all_rows) < 2:
                continue

            # Find best header row in first 15 non-empty rows
            header_idx = 0
            best_score = -1
            for idx, r in enumerate(all_rows[:15]):
                non_empty = [c for c in r if c is not None and str(c).strip() != ""]
                str_cells = [c for c in non_empty if isinstance(c, str) and len(str(c)) < 50]
                num_cells = [c for c in non_empty if isinstance(c, (int, float))]
                score = len(non_empty) + len(str_cells) - (len(num_cells) * 2)
                if len(non_empty) >= 3 and score > best_score:
                    best_score = score
                    header_idx = idx

            header_row = all_rows[header_idx]
            # Trim trailing empty header columns
            last_non_empty = max(
                (i for i, c in enumerate(header_row) if c is not None and str(c).strip() != ""),
                default=-1,
            )
            if last_non_empty < 0:
                continue
            headers = [
                str(header_row[i]).strip() if i < len(header_row) and header_row[i] is not None else f"col_{i + 1}"
                for i in range(last_non_empty + 1)
            ]
            data_rows = [r[: last_non_empty + 1] for r in all_rows[header_idx + 1 :]]
            if not data_rows:
                continue

            clean_sheet = sanitize_identifier(sheet_name, fallback="sheet")
            tbl_name = sanitize_identifier(
                clean_sheet if len(wb.sheetnames) > 1 else f"{stem}_{clean_sheet}",
                fallback="sheet_data",
            )
            extracted.append((tbl_name, headers, data_rows))
    finally:
        wb.close()

    return extracted


def _extract_csv_table(raw_bytes: bytes, filename: str) -> list[tuple[str, list[str], list[list[Any]]]]:
    text = ""
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if not text.strip():
        return []

    sample = text[:4096]
    delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        if sample.count(";") > sample.count(","):
            delimiter = ";"
        elif sample.count("\t") > sample.count(","):
            delimiter = "\t"

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [r for r in reader if any(c.strip() for c in r)]
    if len(rows) < 2:
        return []

    headers = [c.strip() or f"col_{i + 1}" for i, c in enumerate(rows[0])]
    tbl_name = sanitize_identifier(Path(filename).stem, fallback="csv_data")
    return [(tbl_name, headers, rows[1:50001])]


def _extract_json_table(raw_bytes: bytes, filename: str) -> list[tuple[str, list[str], list[list[Any]]]]:
    try:
        payload = json.loads(raw_bytes.decode("utf-8-sig", errors="replace"))
    except json.JSONDecodeError:
        return []

    records: list[dict[str, Any]] = []
    if isinstance(payload, list):
        records = [x for x in payload if isinstance(x, dict)]
    elif isinstance(payload, dict):
        for val in payload.values():
            if isinstance(val, list) and val and isinstance(val[0], dict):
                records = [x for x in val if isinstance(x, dict)]
                break
        if not records:
            records = [payload]

    if not records:
        return []

    headers: list[str] = []
    for rec in records[:200]:
        for k in rec.keys():
            if k not in headers:
                headers.append(str(k))
    rows = [
        [
            json.dumps(rec.get(h), ensure_ascii=False)
            if isinstance(rec.get(h), (dict, list))
            else rec.get(h)
            for h in headers
        ]
        for rec in records[:50000]
    ]
    tbl_name = sanitize_identifier(Path(filename).stem, fallback="json_data")
    return [(tbl_name, headers, rows)]


def ingest_tabular_file(
    deck_id: str,
    filename: str,
    raw_bytes: bytes,
    used_table_names: set[str] | None = None,
    multi_file: bool = False,
) -> tuple[list[str], int, str]:
    """Ingest Excel/CSV/JSON bytes into the deck's persistent DuckDB database."""
    ext = Path(filename).suffix.lower()
    if ext in {".xlsx", ".xlsm"}:
        sheets = _extract_excel_sheets(raw_bytes, filename)
    elif ext in {".csv", ".tsv"}:
        sheets = _extract_csv_table(raw_bytes, filename)
    elif ext == ".json":
        sheets = _extract_json_table(raw_bytes, filename)
    else:
        return [], 0, ""

    if not sheets:
        return [], 0, ""

    db_path = _deck_db_path(deck_id)
    ingested_names: list[str] = []
    total_rows = 0
    excerpt_lines: list[str] = []
    
    used_tables = used_table_names if used_table_names is not None else set()

    conn = duckdb.connect(str(db_path))
    try:
        _ensure_meta_table(conn)
        stem = sanitize_identifier(Path(filename).stem, fallback="data")
        for raw_tbl_name, headers, data_rows in sheets:
            tbl_name = raw_tbl_name
            if multi_file or tbl_name in used_tables:
                if not tbl_name.startswith(stem):
                    tbl_name = f"{stem}_{tbl_name}"
            
            # De-duplicate exactly
            orig = tbl_name
            idx = 1
            while tbl_name in used_tables:
                tbl_name = f"{orig}_{idx}"
                idx += 1
            
            used_tables.add(tbl_name)

            count = _store_rows_as_table(conn, tbl_name, filename, headers, data_rows)
            if count > 0:
                ingested_names.append(tbl_name)
                total_rows += count
                excerpt_lines.append(
                    f"Table `{tbl_name}` ({count} rows x {len(headers)} cols): {', '.join(headers[:8])}"
                )
    finally:
        conn.close()

    return ingested_names, total_rows, " | ".join(excerpt_lines)


def _fmt_compact_number(val: float | None) -> str:
    if val is None:
        return "-"
    abs_v = abs(val)
    if abs_v >= 1_000_000_000:
        return f"{val / 1_000_000_000:,.2f}B"
    if abs_v >= 1_000_000:
        return f"{val / 1_000_000:,.2f}M"
    if abs_v >= 10_000:
        return f"{val:,.0f}"
    if abs_v == int(abs_v):
        return f"{int(val):,}"
    return f"{val:,.2f}"


def profile_deck_tables(deck_id: str) -> list[DuckDbTableSummary]:
    db_path = _deck_db_path(deck_id)
    if not db_path.exists():
        return []

    conn = duckdb.connect(str(db_path), read_only=True)
    summaries: list[DuckDbTableSummary] = []
    try:
        tables = [
            row[0]
            for row in conn.execute("SHOW TABLES").fetchall()
            if row[0] != "_deck_meta_tables"
        ]
        meta_map: dict[str, str] = {}
        try:
            for tname, fname in conn.execute("SELECT table_name, source_filename FROM _deck_meta_tables").fetchall():
                meta_map[tname] = fname
        except Exception:
            pass
            
        all_table_cols = {}
        for tbl in tables:
            try:
                desc = conn.execute(f'DESCRIBE "{tbl}"').fetchall()
                all_table_cols[tbl] = set(str(r[0]) for r in desc)
            except Exception:
                all_table_cols[tbl] = set()

        for tbl in tables:
            row_count = int(conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0] or 0)
            desc_rows = conn.execute(f'DESCRIBE "{tbl}"').fetchall()
            columns: list[DuckDbColumnProfile] = []
            numeric_cols: list[str] = []
            cat_cols: list[str] = []

            for col_info in desc_rows:
                cname = str(col_info[0])
                ctype = str(col_info[1]).upper()
                is_num = any(ctype.startswith(nt) for nt in _NUMERIC_TYPES)
                if is_num:
                    numeric_cols.append(cname)
                else:
                    cat_cols.append(cname)

                null_cnt, dist_cnt = conn.execute(
                    f'SELECT COUNT(*) - COUNT("{cname}"), COUNT(DISTINCT "{cname}") FROM "{tbl}"'
                ).fetchone()
                null_pct = round((float(null_cnt) / max(1, row_count)) * 100.0, 1)

                samples_raw = conn.execute(
                    f'SELECT DISTINCT CAST("{cname}" AS VARCHAR) FROM "{tbl}" WHERE "{cname}" IS NOT NULL LIMIT 4'
                ).fetchall()
                samples = [str(s[0])[:60] for s in samples_raw]

                min_v = max_v = sum_v = avg_v = None
                if is_num and row_count > 0:
                    stats = conn.execute(
                        f'SELECT MIN("{cname}"), MAX("{cname}"), SUM("{cname}"), AVG("{cname}") FROM "{tbl}"'
                    ).fetchone()
                    if stats:
                        min_v = round(float(stats[0]), 2) if stats[0] is not None else None
                        max_v = round(float(stats[1]), 2) if stats[1] is not None else None
                        sum_v = round(float(stats[2]), 2) if stats[2] is not None else None
                        avg_v = round(float(stats[3]), 2) if stats[3] is not None else None

                columns.append(
                    DuckDbColumnProfile(
                        name=cname,
                        dtype=ctype,
                        null_pct=null_pct,
                        distinct_count=int(dist_cnt or 0),
                        sample_values=samples,
                        min_val=min_v,
                        max_val=max_v,
                        sum_val=sum_v,
                        avg_val=avg_v,
                    )
                )

            # Preview first 5 rows
            prev_cursor = conn.execute(f'SELECT * FROM "{tbl}" LIMIT 5')
            prev_cols = [d[0] for d in prev_cursor.description]
            preview_rows = [
                {prev_cols[i]: (round(v, 2) if isinstance(v, float) else v) for i, v in enumerate(r)}
                for r in prev_cursor.fetchall()
            ]

            # Auto KPIs
            auto_kpis: list[dict[str, str]] = [
                {"label": "Total Records", "value": f"{row_count:,}", "detail": f"{len(columns)} kolom terindeks"},
            ]
            if numeric_cols:
                primary_num = next((c for c in columns if c.name == numeric_cols[0]), None)
                if primary_num and primary_num.sum_val is not None:
                    # Ignore id/year cols for sum KPI
                    is_id = any(k in primary_num.name.lower() for k in ["id", "no", "nomor", "kode", "code", "tahun", "year", "bulan", "month", "nik", "npwp", "phone", "telp", "zip", "index", "idx", "row"])
                    if not is_id:
                        auto_kpis.append(
                            {
                                "label": f"Total {primary_num.name.replace('_', ' ').title()}",
                                "value": _fmt_compact_number(primary_num.sum_val),
                                "detail": f"Avg {_fmt_compact_number(primary_num.avg_val)} | Max {_fmt_compact_number(primary_num.max_val)}",
                            }
                        )
            if len(numeric_cols) >= 2:
                second_num = next((c for c in columns if c.name == numeric_cols[1]), None)
                if second_num and second_num.avg_val is not None:
                    is_id = any(k in second_num.name.lower() for k in ["id", "no", "nomor", "kode", "code", "tahun", "year", "bulan", "month", "nik", "npwp", "phone", "telp", "zip", "index", "idx", "row"])
                    if not is_id:
                        auto_kpis.append(
                            {
                                "label": f"Avg {second_num.name.replace('_', ' ').title()}",
                                "value": _fmt_compact_number(second_num.avg_val),
                                "detail": f"Range {_fmt_compact_number(second_num.min_val)} - {_fmt_compact_number(second_num.max_val)}",
                            }
                        )
            if cat_cols and numeric_cols:
                is_id = any(k in numeric_cols[0].lower() for k in ["id", "no", "nomor", "kode", "code", "tahun", "year", "bulan", "month", "nik", "npwp", "phone", "telp", "zip", "index", "idx", "row"])
                if not is_id:
                    top_row = conn.execute(
                        f'SELECT CAST("{cat_cols[0]}" AS VARCHAR) AS k, SUM("{numeric_cols[0]}") AS total '
                        f'FROM "{tbl}" WHERE "{cat_cols[0]}" IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 1'
                    ).fetchone()
                    if top_row and top_row[0] is not None:
                        auto_kpis.append(
                            {
                                "label": f"Top {cat_cols[0].replace('_', ' ').title()}",
                                "value": str(top_row[0])[:28],
                                "detail": f"{numeric_cols[0].replace('_', ' ')}: {_fmt_compact_number(float(top_row[1] or 0))}",
                            }
                        )

            # Contextual suggested analytical questions
            suggested: list[str] = []
            if cat_cols and numeric_cols:
                suggested.append(
                    f"Bandingkan total {numeric_cols[0].replace('_', ' ')} per {cat_cols[0].replace('_', ' ')}"
                )
            if len(cat_cols) >= 2 and numeric_cols:
                suggested.append(
                    f"Breakdown {numeric_cols[0].replace('_', ' ')} berdasarkan {cat_cols[1].replace('_', ' ')}"
                )
            if len(numeric_cols) >= 2 and cat_cols:
                suggested.append(
                    f"Tampilkan rata-rata {numeric_cols[1].replace('_', ' ')} dan total {numeric_cols[0].replace('_', ' ')} per {cat_cols[0].replace('_', ' ')}"
                )
            if not suggested:
                suggested.append(f"Tampilkan 10 baris teratas dari tabel {tbl}")

            # Analytics insights
            insights = {}
            if cat_cols and numeric_cols:
                is_id = any(k in numeric_cols[0].lower() for k in ["id", "no", "nomor", "kode", "code", "tahun", "year", "bulan", "month", "nik", "npwp", "phone", "telp", "zip", "index", "idx", "row"])
                if not is_id:
                    top_q = conn.execute(
                        f'SELECT CAST("{cat_cols[0]}" AS VARCHAR), SUM("{numeric_cols[0]}") '
                        f'FROM "{tbl}" WHERE "{cat_cols[0]}" IS NOT NULL '
                        f'GROUP BY 1 ORDER BY 2 DESC LIMIT 1'
                    ).fetchone()
                    tot_q = conn.execute(f'SELECT SUM("{numeric_cols[0]}") FROM "{tbl}"').fetchone()
                    if top_q and tot_q and tot_q[0] and float(tot_q[0]) != 0:
                        pct = (float(top_q[1] or 0) / float(tot_q[0])) * 100
                        insights["pareto"] = f"Kategori '{top_q[0]}' dari {cat_cols[0]} berkontribusi sebesar {pct:.1f}% terhadap total {numeric_cols[0]}."
            
            # trends
            date_col = next((c.name for c in columns if c.dtype == "DATE" or any(k in c.name.lower() for k in ["quarter", "month", "year", "tanggal", "date"])), None)
            if date_col and numeric_cols:
                is_id = any(k in numeric_cols[0].lower() for k in ["id", "no", "nomor", "kode", "code", "tahun", "year", "bulan", "month", "nik", "npwp", "phone", "telp", "zip", "index", "idx", "row"])
                if not is_id:
                    trend_q = conn.execute(
                        f'SELECT CAST("{date_col}" AS VARCHAR), SUM("{numeric_cols[0]}") '
                        f'FROM "{tbl}" WHERE "{date_col}" IS NOT NULL '
                        f'GROUP BY 1 ORDER BY 1 DESC LIMIT 2'
                    ).fetchall()
                    if len(trend_q) == 2 and trend_q[1][1] and float(trend_q[1][1]) != 0:
                        delta = ((float(trend_q[0][1] or 0) - float(trend_q[1][1])) / float(trend_q[1][1])) * 100
                        dir_str = "naik" if delta >= 0 else "turun"
                        insights["trends"] = f"{numeric_cols[0].title()} {dir_str} {abs(delta):.1f}% pada {trend_q[0][0]} dibandingkan periode sebelumnya ({trend_q[1][0]})."
            
            # anomalies
            if numeric_cols:
                n_col = numeric_cols[0]
                is_id = any(k in n_col.lower() for k in ["id", "no", "nomor", "kode", "code", "tahun", "year", "bulan", "month", "nik", "npwp", "phone", "telp", "zip", "index", "idx", "row"])
                if not is_id and row_count > 3:
                    try:
                        anom_q = conn.execute(
                            f'WITH stats AS (SELECT AVG("{n_col}") as mu, STDDEV_SAMP("{n_col}") as sigma FROM "{tbl}") '
                            f'SELECT COUNT(*) FROM "{tbl}", stats WHERE stats.sigma > 0 AND ABS("{n_col}" - stats.mu) / stats.sigma > 2.2'
                        ).fetchone()
                        if anom_q and anom_q[0] and int(anom_q[0]) > 0:
                            insights["anomalies"] = f"Terdapat {anom_q[0]} data anomali (outliers >2.2 std dev) pada kolom {n_col}."
                    except Exception:
                        pass
            
            # join_candidates
            joins = []
            for other_tbl, other_cols in all_table_cols.items():
                if other_tbl != tbl:
                    shared = set(c.name for c in columns).intersection(other_cols)
                    if shared:
                        joins.append(f"{other_tbl} ({', '.join(shared)})")
            if joins:
                insights["join_candidates"] = "Dapat di-join dengan tabel: " + "; ".join(joins)

            summaries.append(
                DuckDbTableSummary(
                    table_name=tbl,
                    source_filename=meta_map.get(tbl, f"{tbl}.csv"),
                    row_count=row_count,
                    col_count=len(columns),
                    columns=columns,
                    preview_rows=preview_rows,
                    auto_kpis=auto_kpis[:4],
                    suggested_questions=suggested[:3],
                    analytics_insights=insights,
                )
            )
    finally:
        conn.close()

    return summaries


def validate_readonly_sql(sql: str) -> str:
    cleaned = (sql or "").strip()
    cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    
    no_comments = re.sub(r"--.*?(?:\n|$)", "\n", cleaned)
    no_comments = re.sub(r"/\*.*?\*/", "", no_comments, flags=re.DOTALL)
    no_comments = no_comments.strip()
    
    if not no_comments:
        raise ValueError("Query SQL tidak boleh kosong.")
    if re.search(r";\s*\S", no_comments):
        raise ValueError("Multi-statement SQL diblokir demi keamanan (hanya 1 query SELECT/WITH).")
    if not re.match(r"^(SELECT|WITH)\b", no_comments, flags=re.IGNORECASE):
        raise ValueError("Hanya query read-only SELECT atau WITH yang diizinkan di DuckDB Explorer.")
    if _FORBIDDEN_SQL_PATTERN.search(no_comments):
        raise ValueError("Query ditolak: operasi DDL/DML/filesystem tidak diizinkan.")
    return cleaned


def execute_safe_readonly_sql(deck_id: str, sql: str, limit: int = 200) -> dict[str, Any]:
    validated = validate_readonly_sql(sql)
    db_path = _deck_db_path(deck_id)
    if not db_path.exists():
        raise ValueError("Belum ada dataset tabular (Excel/CSV/JSON) yang di-load pada deck ini.")

    # Enforce row limit cap safely via wrapper unless already limited tightly
    capped_sql = f"SELECT * FROM ({validated}) AS _q LIMIT {max(1, min(limit, 500))}"

    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        cursor = conn.execute(capped_sql)
        col_names = [d[0] for d in cursor.description]
        raw_rows = cursor.fetchall()
    finally:
        conn.close()

    rows: list[dict[str, Any]] = []
    for r in raw_rows:
        row_dict: dict[str, Any] = {}
        for i, cname in enumerate(col_names):
            val = r[i]
            if isinstance(val, float):
                row_dict[cname] = round(val, 2)
            elif val is None or isinstance(val, (int, str, bool)):
                row_dict[cname] = val
            else:
                row_dict[cname] = str(val)
        rows.append(row_dict)

    # Auto-infer chart_series and best chart_type from result shape
    label_col: str | None = None
    num_cols: list[str] = []
    if rows:
        for cname in col_names:
            sample_vals = [r.get(cname) for r in rows[:20] if r.get(cname) is not None]
            if sample_vals and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in sample_vals):
                num_cols.append(cname)
            elif label_col is None:
                label_col = cname

    chart_series: list[dict[str, Any]] = []
    chart_type: ChartType = "bar"
    if rows and num_cols:
        for idx, r in enumerate(rows[:12]):
            lbl = str(r.get(label_col, f"Row {idx + 1}")) if label_col else f"Row {idx + 1}"
            item: dict[str, Any] = {
                "label": lbl[:36],
                "value": round(float(r.get(num_cols[0]) or 0), 2),
            }
            if len(num_cols) >= 2:
                item["secondary_value"] = round(float(r.get(num_cols[1]) or 0), 2)
            chart_series.append(item)

        lbl_lower = (label_col or "").lower()
        if any(k in lbl_lower for k in ("quarter", "month", "bulan", "tahun", "year", "date", "tanggal", "q1", "week")):
            chart_type = "line"
        elif len(chart_series) <= 5 and len(num_cols) == 1 and all(x["value"] >= 0 for x in chart_series):
            chart_type = "bar"
        elif len(chart_series) > 6:
            chart_type = "horizontal_bar"
    else:
        chart_type = "none"

    return {
        "sql_executed": validated,
        "columns": col_names,
        "rows": rows,
        "row_count": len(rows),
        "chart_type": chart_type,
        "chart_series": chart_series,
    }


def build_gold_context_summary(deck_id: str) -> str:
    """Deterministic Gold analytics summary injected into LLM prompts to eliminate math hallucination."""
    tables = profile_deck_tables(deck_id)
    if not tables:
        return ""

    db_path = _deck_db_path(deck_id)
    conn = duckdb.connect(str(db_path), read_only=True)
    blocks: list[str] = ["=== VERIFIED DUCKDB GOLD ANALYTICS (EXACT SQL FACTS — DO NOT FABRICATE NUMBERS) ==="]
    try:
        for t in tables[:4]:
            col_desc = ", ".join(f"{c.name} ({c.dtype})" for c in t.columns)
            blocks.append(f"\nTABLE `{t.table_name}` (source: {t.source_filename}, {t.row_count} rows): {col_desc}")
            num_cols = [c for c in t.columns if c.sum_val is not None]
            cat_cols = [c for c in t.columns if c.sum_val is None]

            for nc in num_cols[:5]:
                blocks.append(
                    f"  - Metric `{nc.name}`: SUM={nc.sum_val}, AVG={nc.avg_val}, MIN={nc.min_val}, MAX={nc.max_val}"
                )

            # Deterministic Gold Group-Bys (up to 2 dimensions x primary numeric col)
            if cat_cols and num_cols:
                primary_num = num_cols[0].name
                secondary_num = num_cols[1].name if len(num_cols) >= 2 else None
                for dc in cat_cols[:2]:
                    try:
                        if secondary_num:
                            q = (
                                f'SELECT CAST("{dc.name}" AS VARCHAR), '
                                f'ROUND(SUM("{primary_num}"), 2), ROUND(AVG("{secondary_num}"), 2) '
                                f'FROM "{t.table_name}" WHERE "{dc.name}" IS NOT NULL '
                                f'GROUP BY 1 ORDER BY 2 DESC LIMIT 8'
                            )
                            res = conn.execute(q).fetchall()
                            items = "; ".join(
                                f"{r[0]}: sum_{primary_num}={r[1]}, avg_{secondary_num}={r[2]}" for r in res
                            )
                        else:
                            q = (
                                f'SELECT CAST("{dc.name}" AS VARCHAR), ROUND(SUM("{primary_num}"), 2) '
                                f'FROM "{t.table_name}" WHERE "{dc.name}" IS NOT NULL '
                                f'GROUP BY 1 ORDER BY 2 DESC LIMIT 8'
                            )
                            res = conn.execute(q).fetchall()
                            items = "; ".join(f"{r[0]}: sum_{primary_num}={r[1]}" for r in res)
                        blocks.append(f"  - Breakdown by `{dc.name}`: {items}")
                    except Exception:
                        pass
    finally:
        conn.close()

    return "\n".join(blocks)


def seed_demo_duckdb(deck_id: str) -> list[DuckDbTableSummary]:
    """Pre-seed a realistic synthetic Enterprise B2B Q1-Q4 dataset for the Demo Sandbox."""
    db_path = _deck_db_path(deck_id)
    if db_path.exists():
        existing = profile_deck_tables(deck_id)
        if existing:
            return existing

    headers = [
        "quarter",
        "region",
        "product_line",
        "revenue_idr_miliar",
        "target_idr_miliar",
        "gross_margin_pct",
        "active_clients",
        "sla_uptime_pct",
    ]
    rows: list[list[Any]] = [
        ["Q1 2026", "Jabodetabek", "Managed SD-WAN & Fiber", 42.5, 40.0, 38.4, 68, 99.94],
        ["Q1 2026", "Jabodetabek", "Cloud & Sovereign DC", 29.8, 30.0, 44.2, 41, 99.97],
        ["Q1 2026", "Jawa Barat & Tengah", "Managed SD-WAN & Fiber", 24.1, 25.0, 35.8, 49, 99.91],
        ["Q1 2026", "Jawa Timur & Bali", "Cybersecurity SOC", 16.4, 15.5, 48.5, 33, 99.95],
        ["Q1 2026", "Sumatera", "Private LTE & IoT", 14.8, 16.0, 31.2, 22, 99.84],
        ["Q1 2026", "Kalimantan & Sulawesi", "Private LTE & IoT", 18.9, 17.5, 34.0, 25, 99.88],
        ["Q2 2026", "Jabodetabek", "Managed SD-WAN & Fiber", 46.2, 43.0, 39.1, 74, 99.95],
        ["Q2 2026", "Jabodetabek", "Cloud & Sovereign DC", 35.4, 33.0, 46.0, 48, 99.98],
        ["Q2 2026", "Jawa Barat & Tengah", "Managed SD-WAN & Fiber", 26.8, 26.5, 36.5, 53, 99.92],
        ["Q2 2026", "Jawa Timur & Bali", "Cybersecurity SOC", 19.8, 18.0, 50.2, 39, 99.96],
        ["Q2 2026", "Sumatera", "Private LTE & IoT", 16.2, 17.5, 30.8, 24, 99.81],
        ["Q2 2026", "Kalimantan & Sulawesi", "Private LTE & IoT", 22.4, 20.0, 36.2, 29, 99.90],
        ["Q3 2026", "Jabodetabek", "Managed SD-WAN & Fiber", 49.8, 46.5, 40.3, 80, 99.96],
        ["Q3 2026", "Jabodetabek", "Cloud & Sovereign DC", 41.2, 37.5, 47.8, 56, 99.98],
        ["Q3 2026", "Jawa Barat & Tengah", "Managed SD-WAN & Fiber", 28.9, 28.0, 37.2, 57, 99.93],
        ["Q3 2026", "Jawa Timur & Bali", "Cybersecurity SOC", 23.5, 21.0, 51.6, 46, 99.97],
        ["Q3 2026", "Sumatera", "Private LTE & IoT", 17.1, 19.0, 29.5, 25, 99.78],
        ["Q3 2026", "Kalimantan & Sulawesi", "Private LTE & IoT", 27.6, 23.5, 38.4, 34, 99.92],
        ["Q4 2026", "Jabodetabek", "Managed SD-WAN & Fiber", 55.4, 51.0, 41.5, 88, 99.97],
        ["Q4 2026", "Jabodetabek", "Cloud & Sovereign DC", 48.9, 43.0, 49.4, 65, 99.99],
        ["Q4 2026", "Jawa Barat & Tengah", "Managed SD-WAN & Fiber", 32.6, 31.0, 38.6, 63, 99.94],
        ["Q4 2026", "Jawa Timur & Bali", "Cybersecurity SOC", 28.2, 24.5, 53.1, 54, 99.98],
        ["Q4 2026", "Sumatera", "Private LTE & IoT", 18.4, 21.5, 28.9, 26, 99.74],
        ["Q4 2026", "Kalimantan & Sulawesi", "Private LTE & IoT", 33.8, 27.5, 40.1, 41, 99.93],
    ]

    conn = duckdb.connect(str(db_path))
    try:
        _store_rows_as_table(
            conn,
            "q1_q4_regional_performance",
            "FY2026_Enterprise_Revenue_Synthetic.xlsx",
            headers,
            rows,
        )
    finally:
        conn.close()

    return profile_deck_tables(deck_id)


def export_tables_snapshot(deck_id: str, max_rows_per_table: int = 2000) -> dict[str, list[dict[str, Any]]]:
    db_path = _deck_db_path(deck_id)
    if not db_path.exists():
        return {}
    
    snapshot: dict[str, list[dict[str, Any]]] = {}
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        tables = [
            row[0] for row in conn.execute("SHOW TABLES").fetchall()
            if row[0] != "_deck_meta_tables"
        ]
        for tbl in tables:
            rows_raw = conn.execute(f'SELECT * FROM "{tbl}" LIMIT {max_rows_per_table}').fetchall()
            cols = [d[0] for d in conn.execute(f'SELECT * FROM "{tbl}" LIMIT 0').description]
            tbl_rows = []
            for r in rows_raw:
                row_dict = {}
                for i, v in enumerate(r):
                    if isinstance(v, float):
                        row_dict[cols[i]] = round(v, 2)
                    elif hasattr(v, "isoformat"):
                        row_dict[cols[i]] = v.isoformat()
                    else:
                        row_dict[cols[i]] = v
                tbl_rows.append(row_dict)
            snapshot[tbl] = tbl_rows
    except Exception:
        pass
    finally:
        conn.close()
    return snapshot

def ensure_deck_duckdb_hydrated(deck_id: str, snapshot: dict[str, list[dict[str, Any]]] | None) -> bool:
    if not snapshot:
        return False
    db_path = _deck_db_path(deck_id)
    if db_path.exists():
        return True

    conn = duckdb.connect(str(db_path))
    try:
        _ensure_meta_table(conn)
        for tbl, rows in snapshot.items():
            if not rows:
                continue
            cols = list(rows[0].keys())
            _store_rows_as_table(
                conn, tbl, f"{tbl}_snapshot.csv", cols, 
                [[r.get(c) for c in cols] for r in rows]
            )
        return True
    except Exception:
        return False
    finally:
        conn.close()
def delete_deck_duckdb(deck_id: str) -> None:
    db_path = _deck_db_path(deck_id)
    for p in (db_path, Path(f"{db_path}.wal")):
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass
