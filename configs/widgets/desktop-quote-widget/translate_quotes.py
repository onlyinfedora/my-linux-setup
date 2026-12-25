#!/usr/bin/env python3
"""
Incremental & Batch Vietnamese Translator for ~/.local/share/desktop-quote-widget/quotes.db

- Supports `deep_translator` (if installed) or direct async neural translation via
  Google Translate's free endpoint (`translate.googleapis.com/translate_a/single`).
- Keeps `en_text` intact and populates `vi_text` with clean, natural Vietnamese (< 180 chars).
- Can be invoked anytime in the background / idle time to translate additional batches:
    python3 ~/.local/share/desktop-quote-widget/translate_quotes.py --limit 1000
"""

import argparse
import asyncio
import bz2
import html
import json
import re
import sqlite3
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
import httpx

DB_PATH = Path.home() / ".local/share/desktop-quote-widget/quotes.db"
MAX_LEN = 179

EXCLUDED_VI_WORDS = re.compile(
    r"(?<![\wÀ-ỹ])("
    r"chúa|thiên\s+chúa|đức\s+chúa|chúa\s+trời|chúa\s+giê-?su|giê-?su|jesus|"
    r"kitô|kito|cơ\s+đốc|công\s+giáo|tin\s+lành|kinh\s+thánh|nhà\s+thờ|thánh\s+giá|thập\s+giá|"
    r"giáo\s+hoàng|linh\s+mục|mục\s+sư|rửa\s+tội|cứu\s+rỗi|phúc\s+âm|tông\s+đồ|"
    r"thượng\s+đế|đấng\s+tối\s+cao|đấng\s+tạo\s+hóa|cầu\s+nguyện\s+chúa|amen|"
    r"allah|hồi\s+giáo|đạo\s+hồi|tín\s+đồ\s+hồi\s+giáo|kinh\s+quran|kinh\s+cô-?ran|quran|koran|"
    r"muhammad|mohammed|nhà\s+tiên\s+tri|thánh\s+đường"
    r")(?![\wÀ-ỹ])",
    re.IGNORECASE,
)

EXCLUDED_EN_WORDS = re.compile(
    r"\b("
    r"god|god's|gods|lord|jesus|christ|christian|christians|christianity|catholic|protestant|"
    r"bible|biblical|scripture|gospel|church|allah|islam|islamic|muslim|muslims|quran|koran|"
    r"muhammad|mohammed|mosque|satan|devil|almighty|savior|saviour|messiah|psalm|amen|"
    r"pope|pastor|preacher|sermon|sinner|sinners|salvation|pray|prayer|prayers"
    r")\b",
    re.IGNORECASE,
)

EXCLUDED_AUTHORS = {
    "c.s. lewis", "c. s. lewis", "billy graham", "charles spurgeon", "rick warren",
    "joel osteen", "joyce meyer", "mother teresa", "mẹ teresa", "saint augustine",
    "augustine of hippo", "thomas aquinas", "martin luther", "john calvin", "john wesley",
    "g.k. chesterton", "rumi", "jalaluddin rumi", "imam ali", "al-ghazali", "bible", "quran",
}

VI_DIACRITICS_RE = re.compile(
    r"[àáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ"
    r"ÀÁẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬÈÉẺẼẸÊẾỀỂỄỆÌÍỈĨỊÒÓỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÙÚỦŨỤƯỨỪỬỮỰỲÝỶỸỴĐ]"
)

# Canonical Vietnamese names for well-known historical/Eastern/Buddhist figures (optional polish)
AUTHOR_VI_MAP = {
    "buddha": "Đức Phật",
    "gautama buddha": "Đức Phật",
    "siddhartha gautama": "Đức Phật",
    "the buddha": "Đức Phật",
    "thich nhat hanh": "Thích Nhất Hạnh",
    "dalai lama": "Đạt Lai Lạt Ma",
    "14th dalai lama": "Đạt Lai Lạt Ma",
    "confucius": "Khổng Tử",
    "lao tzu": "Lão Tử",
    "laozi": "Lão Tử",
    "sun tzu": "Tôn Tử",
    "mencius": "Mạnh Tử",
    "zhuangzi": "Trang Tử",
    "chuang tzu": "Trang Tử",
    "ho chi minh": "Hồ Chí Minh",
    "vo nguyen giap": "Võ Nguyên Giáp",
}


def polish_vi_text(s: str) -> str:
    if not s:
        return ""
    s = html.unescape(s)
    s = unicodedata.normalize("NFC", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip(" \"'“”‘’«»—–-")
    # Fix spacing before punctuation
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r"([,.;:!?])([^\s\d\"'”’)])", r"\1 \2", s)
    s = re.sub(r"\s+", " ", s).strip()
    if s and s[0].islower():
        s = s[0].upper() + s[1:]
    return s


def is_good_vi(s: str) -> bool:
    if not (12 <= len(s) <= MAX_LEN):
        return False
    if not VI_DIACRITICS_RE.search(s):
        return False
    if EXCLUDED_VI_WORDS.search(s):
        return False
    if any(tok in s for tok in ("[[", "]]", "{{", "}}", "http://", "https://", "'''", "\ufffd")):
        return False
    if len(s.split()) < 4:
        return False
    return True


async def translate_single(client: httpx.AsyncClient, text: str) -> str | None:
    params = {
        "client": "gtx",
        "sl": "en",
        "tl": "vi",
        "dt": "t",
        "q": text,
    }
    for attempt in range(3):
        try:
            r = await client.get(
                "https://translate.googleapis.com/translate_a/single",
                params=params,
                timeout=15.0,
            )
            if r.status_code == 200:
                data = r.json()
                if data and isinstance(data[0], list):
                    translated = "".join(seg[0] for seg in data[0] if seg and seg[0])
                    return polish_vi_text(translated)
            elif r.status_code == 429:
                await asyncio.sleep(1.5 * (attempt + 1))
        except Exception:
            await asyncio.sleep(0.5 * (attempt + 1))
    return None


async def translate_chunk(client: httpx.AsyncClient, rows: list[tuple[int, str, str]]) -> list[tuple[int, str | None, str]]:
    """
    Translate a chunk of up to 15 short quotes in a single HTTP call using numbered anchors,
    falling back to individual requests if line splitting mismatches.
    """
    joined = "\n".join(f"({idx + 1}) {en}" for idx, (_, en, _) in enumerate(rows))
    params = {
        "client": "gtx",
        "sl": "en",
        "tl": "vi",
        "dt": "t",
        "q": joined,
    }
    try:
        r = await client.get(
            "https://translate.googleapis.com/translate_a/single",
            params=params,
            timeout=20.0,
        )
        if r.status_code == 200:
            data = r.json()
            if data and isinstance(data[0], list):
                full_vi = "".join(seg[0] for seg in data[0] if seg and seg[0])
                lines = [ln.strip() for ln in full_vi.splitlines() if ln.strip()]
                if len(lines) == len(rows):
                    out = []
                    ok_all = True
                    for idx, (ln, (qid, _, auth)) in enumerate(zip(lines, rows)):
                        prefix_re = rf"^\(\s*{idx + 1}\s*\)\s*"
                        if not re.match(prefix_re, ln):
                            ok_all = False
                            break
                        cleaned = polish_vi_text(re.sub(prefix_re, "", ln))
                        out.append((qid, cleaned, auth))
                    if ok_all:
                        return out
    except Exception:
        pass

    # Fallback: translate individually within this chunk
    out = []
    for qid, en, auth in rows:
        vi = await translate_single(client, en)
        out.append((qid, vi, auth))
    return out


def strip_wikimarkup(s: str) -> str:
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.DOTALL | re.IGNORECASE)
    s = re.sub(r"<br\s*/?>", ", ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\{\{w\|([^|}]+)\|([^}]+)\}\}", r"\2", s)
    s = re.sub(r"\{\{w\|([^}]+)\}\}", r"\1", s)
    s = re.sub(r"\{\{[^}]*\}\}", "", s)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", s)
    s = s.replace("'''", "").replace("''", "")
    s = re.sub(r",\s*,+", ",", s)
    return polish_vi_text(s)


PERSON_WIKI_RE = re.compile(
    r"\[\[Thể[ _]loại:[^\]]*(Người|Nhân vật|Sinh |Mất |Nhà |Chính khách|Tướng|Triết gia|Doanh nhân|Tác giả|Vua |Hoàng đế|Thiền sư|Danh nhân)"
    r"|\(\d{3,4}\s*[–\-]\s*\d{3,4}\)",
    re.IGNORECASE,
)

GLUED_WORDS_RE = re.compile(
    r"[a-zàáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ]"
    r"[A-ZÀÁẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬÈÉẺẼẸÊẾỀỂỄỆÌÍỈĨỊÒÓỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÙÚỦŨỤƯỨỪỬỮỰỲÝỶỸỴĐ]"
)


def enrich_from_viwikiquote_dump(conn: sqlite3.Connection):
    """Download official 3MB viwikiquote XML dump to capture all G-Z Vietnamese & world pages."""
    dump_path = Path("/tmp/desktop_quote_raw/viwikiquote-latest-pages-articles.xml.bz2")
    dump_path.parent.mkdir(parents=True, exist_ok=True)
    if not dump_path.exists() or dump_path.stat().st_size < 100_000:
        url = "https://dumps.wikimedia.org/viwikiquote/latest/viwikiquote-latest-pages-articles.xml.bz2"
        print(f"[DOWN] Fetching complete viwikiquote dump: {url}")
        try:
            with httpx.Client(
                headers={"User-Agent": "DesktopQuoteWidgetBuilder/1.0 (Linux)"},
                follow_redirects=True,
                timeout=45.0,
            ) as client:
                with client.stream("GET", url) as r:
                    r.raise_for_status()
                    with open(dump_path, "wb") as f:
                        for chunk in r.iter_bytes(chunk_size=262144):
                            f.write(chunk)
            print(f"[OK]   Downloaded viwikiquote dump ({dump_path.stat().st_size / (1024*1024):.2f} MB)")
        except Exception as e:
            print(f"[WARN] Could not fetch viwikiquote dump: {e}")
            return

    cur = conn.cursor()
    existing_fps = {
        re.sub(r"[^\wÀ-ỹ]+", "", row[0].lower())
        for row in cur.execute("SELECT vi_text FROM quotes WHERE vi_text IS NOT NULL")
    }

    skip_titles = re.compile(
        r"^\d+$|:|\(phim|\(trò chơi|\(bài hát|\(album|\(tiểu thuyết|\(truyện|Danh sách|Trang Chính",
        re.IGNORECASE,
    )
    bad_sections = (
        "liên kết", "tham khảo", "xem thêm", "chú thích", "nói về", "nhận xét về",
        "tác phẩm", "sáng tác", "thư mục", "xuất bản", "tiểu sử", "sự nghiệp", "giải thưởng", "danh hiệu", "phim",
    )
    added = 0
    new_rows = []

    with bz2.open(dump_path, "rt", encoding="utf-8", errors="replace") as bz:
        for event, elem in ET.iterparse(bz, events=("end",)):
            if not elem.tag.endswith("page"):
                continue
            title_el = elem.find("./{*}title")
            ns_el = elem.find("./{*}ns")
            text_el = elem.find("./{*}revision/{*}text")
            redirect_el = elem.find("./{*}redirect")
            if ns_el is None or ns_el.text != "0" or redirect_el is not None or title_el is None or text_el is None:
                elem.clear()
                continue
            title = (title_el.text or "").strip()
            wikitext = text_el.text or ""
            elem.clear()

            if not title or skip_titles.search(title):
                continue
            is_person = bool(PERSON_WIKI_RE.search(wikitext))
            page_author = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip(" \"'—–-")

            lines = wikitext.splitlines()
            in_bad = False
            for i, raw_ln in enumerate(lines):
                ln = raw_ln.strip()
                if ln.startswith("=="):
                    sec = ln.strip("=").strip().lower()
                    in_bad = any(b in sec for b in bad_sections)
                    continue
                if in_bad:
                    continue
                if ln.startswith("* ") and not ln.startswith("**"):
                    vi_cand = strip_wikimarkup(ln[2:])
                    if not is_good_vi(vi_cand) or GLUED_WORDS_RE.search(vi_cand):
                        continue
                    if any(k in vi_cand for k in ("ISBN", "trang ", "Tập ", "Chương ")):
                        continue
                    en_cand = None
                    sub_author = None
                    for k in (1, 2):
                        if i + k < len(lines):
                            nxt = lines[i + k].strip()
                            if nxt.startswith(":") and not nxt.startswith("::") and en_cand is None:
                                c2 = strip_wikimarkup(nxt[1:])
                                if 20 <= len(c2) <= MAX_LEN and not EXCLUDED_EN_WORDS.search(c2):
                                    en_cand = c2
                            elif nxt.startswith("** ") and not nxt.startswith("***") and sub_author is None:
                                ca = strip_wikimarkup(nxt[3:]).split(",")[0].split("(")[0].strip()
                                if 3 <= len(ca) <= 50 and not any(x in ca.lower() for x in ("nguồn", "trích", "bài", "sách", "tập", "chương", "năm ")):
                                    sub_author = ca

                    author = page_author if is_person else sub_author
                    if not author or len(author) < 3 or len(author) > 60 or author.lower() in EXCLUDED_AUTHORS:
                        continue
                    if EXCLUDED_VI_WORDS.search(author) or EXCLUDED_EN_WORDS.search(author):
                        continue
                    if en_cand and EXCLUDED_EN_WORDS.search(en_cand):
                        continue
                    fp = re.sub(r"[^\wÀ-ỹ]+", "", vi_cand.lower())
                    if fp in existing_fps:
                        continue
                    existing_fps.add(fp)
                    new_rows.append((vi_cand, en_cand, author))
                    added += 1

    if new_rows:
        cur.executemany("INSERT INTO quotes (vi_text, en_text, author) VALUES (?, ?, ?)", new_rows)
        conn.commit()
    print(f"[OK]   Added {added} additional human-curated Vietnamese quotes from full vi.wikiquote dump!")


async def run_translation(db_path: Path, limit: int, concurrency: int, enrich_wiki: bool):
    # Fast network reachability check before starting batch
    try:
        async with httpx.AsyncClient(timeout=5.0) as probe:
            await probe.get("https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=vi&dt=t&q=hello")
    except Exception as e:
        print(f"[FATAL] Translation endpoint unreachable: {e}", file=sys.stderr)
        sys.exit(2)

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")

    if enrich_wiki:
        enrich_from_viwikiquote_dump(conn)

    cur = conn.cursor()
    rows = cur.execute(
        "SELECT id, en_text, author FROM quotes WHERE vi_text IS NULL AND en_text IS NOT NULL ORDER BY id ASC LIMIT ?",
        (limit,),
    ).fetchall()

    if not rows:
        print("[INFO] No untranslated quotes remaining!")
        conn.close()
        return

    print(f"[TRANS] Translating {len(rows)} English quotes to natural Vietnamese (concurrency={concurrency})...")
    t0 = time.time()

    chunk_size = 15
    chunks = [rows[i : i + chunk_size] for i in range(0, len(rows), chunk_size)]
    sem = asyncio.Semaphore(concurrency)

    limits = httpx.Limits(max_connections=concurrency + 5, max_keepalive_connections=concurrency)
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/124.0.0.0 Safari/537.36"}

    updated = 0
    dropped_over_len_or_rel = 0

    async with httpx.AsyncClient(limits=limits, headers=headers, timeout=20.0) as client:
        async def worker(chunk):
            async with sem:
                return await translate_chunk(client, chunk)

        batch_group_size = concurrency * 3
        for start in range(0, len(chunks), batch_group_size):
            group = chunks[start : start + batch_group_size]
            results = await asyncio.gather(*(worker(ch) for ch in group))

            to_update = []
            to_delete = []
            for chunk_res in results:
                for qid, vi_text, author in chunk_res:
                    if not vi_text:
                        continue
                    # Enforce < 180 chars and strict non-religious natural Vietnamese
                    if is_good_vi(vi_text):
                        mapped_author = AUTHOR_VI_MAP.get(author.lower(), author)
                        to_update.append((vi_text, mapped_author, qid))
                    else:
                        # Remove quotes whose Vietnamese translation exceeds 180 chars or hits excluded terms
                        to_delete.append((qid,))

            if to_update:
                cur.executemany("UPDATE quotes SET vi_text = ?, author = ? WHERE id = ?", to_update)
                updated += len(to_update)
            if to_delete:
                cur.executemany("DELETE FROM quotes WHERE id = ?", to_delete)
                dropped_over_len_or_rel += len(to_delete)
            conn.commit()

            done_chunks = min(start + batch_group_size, len(chunks))
            if done_chunks % 30 == 0 or done_chunks == len(chunks):
                elapsed = time.time() - t0
                print(
                    f"  ... {updated} valid Vietnamese quotes saved "
                    f"({dropped_over_len_or_rel} filtered >180/religious) in {elapsed:.1f}s"
                )

    conn.execute("ANALYZE;")
    conn.commit()
    total_vi = cur.execute("SELECT COUNT(*) FROM quotes WHERE vi_text IS NOT NULL").fetchone()[0]
    total_all = cur.execute("SELECT COUNT(*) FROM quotes").fetchone()[0]
    conn.close()
    print(f"[DONE] Translation batch finished in {time.time() - t0:.1f}s! Total VI ready: {total_vi:,} / {total_all:,} total rows.")


def main():
    parser = argparse.ArgumentParser(description="Translate English quotes in quotes.db to Vietnamese.")
    parser.add_argument("--db", type=Path, default=DB_PATH, help="Path to SQLite quotes.db")
    parser.add_argument("--limit", type=int, default=1000, help="Max untranslated quotes to translate in this run")
    parser.add_argument("--concurrency", type=int, default=12, help="Number of concurrent HTTP workers")
    parser.add_argument("--enrich-wikiquote", action="store_true", help="Also import full vi.wikiquote XML dump")
    args = parser.parse_args()

    asyncio.run(run_translation(args.db, args.limit, args.concurrency, args.enrich_wikiquote))


if __name__ == "__main__":
    main()
