"""Buoc 1: lay bai viet tu Zendesk Help Center -> file Markdown sach.

Chay:
    python scraper.py              # lay tat ca bai
    python scraper.py --limit 40   # chi lay 40 bai (khi dang thu)
    python scraper.py --id 58353855836307 https://support.optisigns.com/hc/en-us/articles/57946980891027-Zoom
                                   # chi lay cac bai chi dinh (id hoac URL)
    python scraper.py --check      # kiem tra chat luong tat ca file da luu
"""
import argparse
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from markdownify import markdownify as to_markdown

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
BASE_URL = os.getenv("HELP_CENTER_URL", "https://support.optisigns.com")
LOCALE = os.getenv("HELP_CENTER_LOCALE", "en-us")
OUT_DIR = Path(os.getenv("OUT_DIR", "articles"))
if not OUT_DIR.is_absolute():
    OUT_DIR = ROOT / OUT_DIR

# Cac the khong thuoc noi dung bai viet (menu, quang cao, script...)
NOISE_TAGS = ["script", "style", "nav", "aside", "footer", "header",
              "iframe", "form", "noscript", "button", "svg"]


def make_session():
    s = requests.Session()
    s.headers["User-Agent"] = "kb-sync/1.0 (take-home test)"
    return s


def get_json(session, url, retries=3):
    """GET co thu lai khi loi mang hoac bi gioi han toc do (429)."""
    for attempt in range(1, retries + 1):
        try:
            r = session.get(url, timeout=30)
            if r.status_code == 404:
                return None
            if r.status_code == 429:
                time.sleep(int(r.headers.get("Retry-After", 5)))
                continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            if attempt == retries:
                raise
            print(f"  loi ({e}), thu lai lan {attempt}...", file=sys.stderr)
            time.sleep(2 * attempt)


def fetch_articles(session, limit=0):
    """Duyet qua tat ca cac trang cua API, theo truong next_page."""
    url = f"{BASE_URL}/api/v2/help_center/{LOCALE}/articles.json?per_page=100"
    articles = []
    while url:
        data = get_json(session, url)
        articles.extend(data.get("articles", []))
        print(f"  da lay {len(articles)} bai...")
        if limit and len(articles) >= limit:
            break
        url = data.get("next_page")
    return articles[:limit] if limit else articles


def parse_id(value):
    """Nhan id (123) hoac URL bai viet (.../articles/123-ten-bai) -> 123."""
    m = re.search(r"articles/(\d+)", value) or re.fullmatch(r"\s*(\d+)\s*", value)
    return int(m.group(1)) if m else None


def fetch_articles_by_id(session, values):
    """Lay tung bai theo id. Bai khong ton tai se duoc bao va bo qua."""
    articles = []
    for value in values:
        art_id = parse_id(value)
        if art_id is None:
            print(f"  ! '{value}' khong phai id hoac URL bai viet", file=sys.stderr)
            continue
        url = f"{BASE_URL}/api/v2/help_center/{LOCALE}/articles/{art_id}.json"
        data = get_json(session, url)
        if not data or "article" not in data:
            print(f"  ! khong tim thay bai id {art_id}", file=sys.stderr)
            continue
        articles.append(data["article"])
        print(f"  da lay bai {art_id}: {data['article']['title']}")
    return articles


CALLOUT_LABELS = {"NOTE", "TIP", "IMPORTANT", "WARNING", "CAUTION"}
BOILERPLATE_HEADINGS = {"related articles"}          # muc dieu huong, bo di
FOOTER_HEADINGS = {"that's all!", "that\u2019s all!"}  # loi ket quang cao cuoi bai
CODE_SPAN_RE = re.compile(r"(```.*?```|`[^`\n]*`)", re.DOTALL)
LITERAL_TAG_RE = re.compile(r"<(?!https?://)(/?[A-Za-z][A-Za-z0-9:_-]*\b[^>\n]*)>")


def _text(tag):
    return tag.get_text(" ", strip=True)


def _convert_callouts(soup):
    """Hop NOTE/TIP/IMPORTANT cua Zendesk (bang 2 dong) -> doan trich dan."""
    for fig in soup.find_all("figure"):
        table = fig.find("table")
        if not table:
            continue
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        label = _text(rows[0]).upper()
        if label not in CALLOUT_LABELS:
            continue
        body = " ".join(_text(r) for r in rows[1:])
        bq = soup.new_tag("blockquote")
        strong = soup.new_tag("strong")
        strong.string = f"{label.capitalize()}:"
        bq.append(strong)
        bq.append(" " + body)
        fig.replace_with(bq)


def _remove_fragment_toc(soup):
    """Bo muc luc dau bai: danh sach chi toan link noi bo (#...) -> link chet."""
    for ul in soup.find_all("ul"):
        links = ul.find_all("a")
        if links and all((a.get("href") or "").startswith("#") for a in links):
            ul.decompose()


def _remove_section(soup, headings, whole_rest=False):
    """Xoa heading co tieu de nam trong `headings` va cac the ngay sau no."""
    for h in soup.find_all(["h2", "h3", "h4"]):
        if _text(h).lower() in headings:
            level = int(h.name[1])
            for sib in list(h.find_next_siblings()):
                if not whole_rest and sib.name and sib.name[0] == "h" \
                        and sib.name[1:].isdigit() and int(sib.name[1:]) <= level:
                    break
                sib.decompose()
            h.decompose()


def clean_html(html):
    """Bo nhieu, giu lai heading, danh sach, code, link."""
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(NOISE_TAGS + ["video", "hr"]):
        tag.decompose()
    _convert_callouts(soup)
    _remove_fragment_toc(soup)
    _remove_section(soup, BOILERPLATE_HEADINGS)
    _remove_section(soup, FOOTER_HEADINGS, whole_rest=True)
    # Anchor rong <a name="..."></a> (diem neo cho muc luc) -> bo
    for a in soup.find_all("a"):
        if not a.get_text(strip=True) and not a.find("img") and not a.get("href"):
            a.decompose()
    # Link noi bo con sot (#abc) -> giu chu, bo link
    for a in soup.find_all("a", href=True):
        if a["href"].startswith("#"):
            a.unwrap()
    # Bo the rong (vd <p>&nbsp;</p>)
    for tag in soup.find_all(["p", "div", "span"]):
        if not tag.get_text(strip=True) and not tag.find(["img", "pre", "code"]):
            tag.decompose()
    return str(soup)


def html_to_markdown(html):
    md = to_markdown(clean_html(html), heading_style="ATX", bullets="-")
    md = md.replace("\xa0", " ")
    md = _escape_literal_tags(md)
    md = re.sub(r"[ \t]+\n", "\n", md)       # bo khoang trang cuoi dong
    md = re.sub(r"\n{3,}", "\n\n", md)       # toi da 1 dong trong lien tiep
    return md.strip()


def _escape_literal_tags(markdown):
    """Escape raw tag-like examples outside code so Markdown displays them as text."""
    parts = CODE_SPAN_RE.split(markdown)
    for index in range(0, len(parts), 2):
        parts[index] = LITERAL_TAG_RE.sub(
            lambda match: f"&lt;{match.group(1)}&gt;", parts[index]
        )
    return "".join(parts)


def slug_for(article):
    """<id>-<slug>: lay phan cuoi cua html_url, neu khong co thi tu tao."""
    last = urlparse(article.get("html_url", "")).path.rstrip("/").split("/")[-1]
    if last:
        return last
    title = re.sub(r"[^a-z0-9]+", "-", article["title"].lower()).strip("-")
    return f"{article['id']}-{title}"[:80]


def render_file(article):
    title = article["title"].strip().replace('"', "'")
    url = article["html_url"]
    body = html_to_markdown(article.get("body"))
    return (
        "---\n"
        f"id: {article['id']}\n"
        f'title: "{title}"\n'
        f"url: {url}\n"
        f"updated_at: {article.get('updated_at', '')}\n"
        "---\n\n"
        f"Article URL: {url}\n\n"
        f"# {title}\n\n"
        f"{body}\n\n"
        f"Article URL: {url}\n"   # lap lai o cuoi, vi chunk dau co the khong chua dong dau
    )


def save_articles(articles):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    saved, skipped = [], 0
    for a in articles:
        # bo bai nhap hoac bai khong co noi dung
        if a.get("draft") or not (a.get("body") or "").strip():
            skipped += 1
            continue
        path = OUT_DIR / f"{slug_for(a)}.md"
        path.write_text(render_file(a), encoding="utf-8")
        saved.append(path)
    print(f"Da luu {len(saved)} file vao {OUT_DIR}/ (bo qua {skipped} bai rong/nhap)")
    return saved


def _mask_code(text):
    """Thay noi dung code bang khoang trang (giu nguyen xuong dong) de so dong van dung."""
    def blank(match):
        return re.sub(r"[^\n]", " ", match.group(0))

    text = re.sub(r"```.*?```", blank, text, flags=re.DOTALL)
    return re.sub(r"`[^`\n]*`", blank, text)


def check_quality(files=None):
    """Quet file Markdown de tim loi; chi ro the HTML nao, o dong nao."""
    files_all = not files
    files = sorted(files) if files else sorted(OUT_DIR.glob("*.md"))
    note = " (de yeu cau: >= 30)" if files_all else ""
    print(f"Tong so file kiem tra: {len(files)}{note}")
    tag_re = re.compile(r"<(?!https?://)([a-zA-Z][a-zA-Z0-9]*)\b[^>]*>")
    attr_re = re.compile(r'(?:data-[\w-]+|style|class)="[^"]*"')
    tag_files, tag_count = {}, {}
    problems = 0

    def snippet(text, m):
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.end())
        line = text[line_start: line_end if line_end != -1 else len(text)].strip()
        return line[:90] + ("..." if len(line) > 90 else "")

    for f in files:
        text = f.read_text(encoding="utf-8")
        prose = _mask_code(text)
        found = []   # (so dong, loai, noi dung)
        for m in tag_re.finditer(prose):
            name = m.group(1).lower()
            found.append((prose.count("\n", 0, m.start()) + 1, f"<{name}>", snippet(text, m)))
            tag_count[name] = tag_count.get(name, 0) + 1
            tag_files.setdefault(name, set()).add(f.name)
        for m in attr_re.finditer(prose):
            found.append((prose.count("\n", 0, m.start()) + 1, "thuoc tinh", snippet(text, m)))
        other = []
        if len(text) < 300:
            other.append("file qua ngan")
        if text.count("Article URL:") < 2:
            other.append("thieu dong Article URL")
        if text.count("```") % 2:
            other.append("code block khong dong")
        if found or other:
            problems += 1
            print(f"\n! {f.name}" + (f"  [{'; '.join(other)}]" if other else ""))
            for line_no, kind, snip in found[:8]:
                print(f"    dong {line_no:<4} {kind:<10} {snip}")
            if len(found) > 8:
                print(f"    ... con {len(found) - 8} cho nua")

    if tag_count:
        print("\nTONG HOP THE HTML CON SOT (the: so lan / so file):")
        for name in sorted(tag_count, key=tag_count.get, reverse=True):
            print(f"  <{name}>: {tag_count[name]} lan / {len(tag_files[name])} file")
        top = max(tag_count, key=tag_count.get)
        print("\nTim nhanh (PowerShell):")
        print(f"  Select-String -Path {OUT_DIR}\\*.md -Pattern '<{top}[ >]'")
        print("Cach xu ly: them ten the vao NOISE_TAGS (xoa han) hoac xu ly rieng trong clean_html().")
    print("\nOK, khong co van de" if not problems else f"\n{problems} file can xem lai")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--limit", type=int, default=0, help="chi lay N bai dau tien")
    p.add_argument("--id", nargs="+", metavar="ID_HOAC_URL",
                   help="chi lay cac bai nay (id hoac URL bai viet)")
    p.add_argument("--check", action="store_true",
                   help="chi kiem tra cac file da luu, khong cao du lieu")
    args = p.parse_args()
    if args.check:
        return check_quality()
    session = make_session()
    if args.id:
        articles = fetch_articles_by_id(session, args.id)
    else:
        articles = fetch_articles(session, args.limit)
    saved = save_articles(articles)
    check_quality(saved)


if __name__ == "__main__":
    main()
