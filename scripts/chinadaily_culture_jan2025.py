#!/usr/bin/env python3
import os
import re
import sys
import time
import json
import math
from datetime import datetime
from typing import List, Dict, Optional, Tuple

import requests
from bs4 import BeautifulSoup

# Optional import guards for reportlab
try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.units import mm
    from reportlab.lib.enums import TA_LEFT
except Exception:
    colors = None

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9"
})

BASE = "https://www.chinadaily.com.cn"
CULTURE = f"{BASE}/culture"
RAW_DIR = "/workspace/data/raw"
PARSED_DIR = "/workspace/data/parsed"
OUTPUT_DIR = "/workspace/output"

os.makedirs(RAW_DIR, exist_ok=True)
os.makedirs(PARSED_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

JAN_2025_REGEX = re.compile(r"/a/202501/\d{2}/WS[0-9a-f]+\.html", re.IGNORECASE)


def fetch(url: str, out_path: Optional[str] = None, timeout: int = 20) -> Optional[str]:
    try:
        resp = SESSION.get(url, timeout=timeout)
        if resp.status_code != 200:
            return None
        text = resp.text
        if out_path:
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(text)
        return text
    except Exception:
        return None


def discover_culture_pages(max_pages: int = 60) -> List[str]:
    pages = [CULTURE]
    # Many China Daily channels support /page_N.html; probe a reasonable range
    for i in range(2, max_pages + 1):
        pages.append(f"{CULTURE}/page_{i}.html")
    return pages


def extract_article_links(html: str) -> List[str]:
    soup = BeautifulSoup(html, "lxml")
    links: List[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        # Normalize protocol-relative URLs
        if href.startswith("//"):
            href = "https:" + href
        elif href.startswith("/"):
            href = BASE + href
        # Filter for Jan 2025 article pattern
        if JAN_2025_REGEX.search(href):
            links.append(href)
    return list(dict.fromkeys(links))  # de-dup preserve order


def parse_article(url: str, html: str) -> Dict:
    soup = BeautifulSoup(html, "lxml")

    # Title
    title = None
    if soup.title and soup.title.text:
        title = soup.title.text.strip()
    og_title = soup.find("meta", attrs={"property": "og:title"})
    if og_title and og_title.get("content"):
        title = og_title["content"].strip()

    # Date
    # Prefer explicit date nodes; fallback to URL
    date_text = None
    time_el = soup.find("time")
    if time_el and (time_el.get("datetime") or time_el.text.strip()):
        date_text = time_el.get("datetime") or time_el.text.strip()
    if not date_text:
        # Common China Daily span class patterns
        for cls in ["date", "pubTime", "time"]:
            el = soup.find(["span", "div"], class_=cls)
            if el and el.text.strip():
                date_text = el.text.strip()
                break
    pub_date = None
    if date_text:
        # Attempt multiple formats
        for fmt in [
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d",
            "%b %d, %Y",
            "%B %d, %Y",
            "%Y/%m/%d %H:%M:%S",
            "%Y/%m/%d",
        ]:
            try:
                pub_date = datetime.strptime(date_text.replace("\xa0", " ").strip(), fmt)
                break
            except Exception:
                continue
    if not pub_date:
        # Fallback: derive from URL
        m = re.search(r"/a/(\d{4})(\d{2})/(\d{2})/", url)
        if m:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            try:
                pub_date = datetime(y, mo, d)
            except Exception:
                pub_date = None

    # Body text
    paragraphs: List[str] = []
    for sel in [
        ("div", {"id": "Content"}),
        ("div", {"class": "content"}),
        ("div", {"id": "content"}),
        ("div", {"class": re.compile(r"article|left|main|text", re.I)}),
        ("article", {}),
    ]:
        node = soup.find(sel[0], attrs=sel[1])
        if node:
            for p in node.find_all(["p", "div" ]):
                t = p.get_text(" ", strip=True)
                if t and len(t) > 30:
                    paragraphs.append(t)
            if paragraphs:
                break
    if not paragraphs:
        # fallback: all paragraphs
        for p in soup.find_all("p"):
            t = p.get_text(" ", strip=True)
            if t and len(t) > 30:
                paragraphs.append(t)

    body = "\n".join(paragraphs)[:20000]

    # Images info
    image_alts: List[str] = []
    for img in soup.find_all("img"):
        alt = (img.get("alt") or "").strip()
        if alt:
            image_alts.append(alt)

    return {
        "url": url,
        "title": title or "",
        "date": pub_date.strftime("%Y-%m-%d") if pub_date else None,
        "body": body,
        "image_alts": image_alts,
    }


# Classification heuristics
T_PATTERNS = {
    "T1": [
        r"heritage|tradition|traditional|ancient|dynasty|relic|museum|temple|pagoda|calligraphy|opera|festival|ritual|classical|confucian|unesco",
    ],
    "T2": [
        r"film|movie|cinema|box office|actor|actress|singer|tv|drama|idol|comic|animation|anime|game|gaming|entertainment|pop|celebrity|concert",
    ],
    "T3": [
        r"ai|artificial intelligence|digital|technology|innovation|platform|app|internet|5g|vr|metaverse|blockchain|robot|quantum|algorithm|big data",
    ],
    "T4": [
        r"exchange|cooperation|collaboration|international|global|overseas|abroad|partnership|joint|bilateral|multilateral|unesco|exhibition abroad|cultural ties",
    ],
    "T5": [
        r"aid|donation|relief|assistance|humanitarian|support|help|charity|rebuild|disaster",
    ],
    "T6": [
        r"misinformation|smear|criticism|refute|deny|debunk|false claim|allegation|sanction|propaganda|bias",
    ],
}

R_PATTERNS = {
    "R1": [r"boost|record|milestone|success|celebrate|win|award|honor|landmark|breakthrough|thriving|flourish|achieve"],
    "R2": [r"according to|said|report|announced|held|opened|will|is|are|was|were|yesterday|today|tomorrow"],
    "R3": [r"refute|reject|deny|dispel|counter|push back|debunk|misinformation|smear|allegation"],
    "R4": [r"heritage|values|tradition|culture|civilization|ethics|virtue|community|harmony"],
}

V_PATTERNS = {
    "V1": [r"flag|national emblem|red flag|patriotic|national day|emblem"],
    "V2": [r"leader|president|minister|official|audience|crowd|ceremony|opening|exhibition|festival|parade|winners|performers|participants"],
    "V3": [r"artifact|relic|temple|opera|calligraphy|painting|monument|robot|vr|screen|infographic|statue|pagoda"],
}


def score_patterns(text: str, patterns: Dict[str, List[str]]) -> Dict[str, int]:
    text_l = text.lower()
    scores: Dict[str, int] = {k: 0 for k in patterns.keys()}
    for label, exprs in patterns.items():
        for expr in exprs:
            matches = re.findall(expr, text_l, flags=re.IGNORECASE)
            scores[label] += len(matches)
    return scores


def pick_max(scores: Dict[str, int], default: Optional[str] = None) -> Optional[str]:
    if not scores:
        return default
    best = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    if best[0][1] == 0:
        return default
    return best[0][0]


def classify_article(article: Dict) -> Dict:
    combined_text = (article.get("title") or "") + "\n" + (article.get("body") or "")
    images_text = "\n" + "\n".join(article.get("image_alts") or [])

    t_scores = score_patterns(combined_text, T_PATTERNS)
    r_scores = score_patterns(combined_text, R_PATTERNS)
    v_scores = score_patterns(combined_text + images_text, V_PATTERNS)

    t_label = pick_max(t_scores, default="T2")  # default to pop-culture if unclear
    r_label = pick_max(r_scores, default="R2")
    v_label = pick_max(v_scores, default="V2")

    article_out = dict(article)
    article_out.update({
        "T": t_label,
        "R": r_label,
        "V": v_label,
        "scores": {
            "T": t_scores,
            "R": r_scores,
            "V": v_scores,
        }
    })
    return article_out


def aggregate_labels(articles: List[Dict]) -> Tuple[Dict[str, int], Dict[str, int], Dict[str, int]]:
    t_counts = {k: 0 for k in ["T1", "T2", "T3", "T4", "T5", "T6"]}
    r_counts = {k: 0 for k in ["R1", "R2", "R3", "R4"]}
    v_counts = {k: 0 for k in ["V1", "V2", "V3"]}

    for a in articles:
        if a.get("T") in t_counts:
            t_counts[a["T"]] += 1
        if a.get("R") in r_counts:
            r_counts[a["R"]] += 1
        if a.get("V") in v_counts:
            v_counts[a["V"]] += 1
    return t_counts, r_counts, v_counts


def build_pdf(t_counts: Dict[str, int], r_counts: Dict[str, int], v_counts: Dict[str, int], out_path: str, total: int):
    if colors is None:
        raise RuntimeError("reportlab is not installed")

    doc = SimpleDocTemplate(out_path, pagesize=A4, title="ChinaDaily Culture - January 2025 Analysis")
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("ChinaDaily Culture — Январь 2025", styles["Title"]))
    story.append(Spacer(1, 6*mm))

    def table_from_counts(title: str, counts: Dict[str, int], order: List[str], labels: Dict[str, str]):
        data = [["Код", "Категория", "Количество", "%"]]
        for k in order:
            cnt = counts.get(k, 0)
            pct = (cnt / total * 100.0) if total else 0.0
            data.append([k, labels.get(k, k), cnt, f"{pct:.1f}%"])
        tbl = Table(data, hAlign='LEFT')
        tbl.setStyle(TableStyle([
            ('GRID', (0,0), (-1,-1), 0.3, colors.grey),
            ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
            ('ALIGN', (2,1), (3,-1), 'RIGHT'),
            ('LEFTPADDING', (0,0), (-1,-1), 6),
            ('RIGHTPADDING', (0,0), (-1,-1), 6),
            ('TOPPADDING', (0,0), (-1,-1), 4),
            ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ]))
        story.append(Paragraph(title, styles["Heading2"]))
        story.append(tbl)
        story.append(Spacer(1, 6*mm))

    T_LABELS = {
        "T1": "Культурное наследие и традиционные ценности",
        "T2": "Поп-культура и медиа",
        "T3": "Технологии и инновации",
        "T4": "Международное сотрудничество",
        "T5": "Гуманитарная помощь / PR",
        "T6": "Контрдискурс / опровержение критики",
    }
    R_LABELS = {
        "R1": "Позитивная",
        "R2": "Информативная / нейтральная",
        "R3": "Контрдискурс / оборонительная",
        "R4": "Культурная / ценностная",
    }
    V_LABELS = {
        "V1": "Символика",
        "V2": "Люди и события",
        "V3": "Культура и технологии",
    }

    table_from_counts("Тематика", t_counts, ["T1","T2","T3","T4","T5","T6"], T_LABELS)
    table_from_counts("Тональность и риторика", r_counts, ["R1","R2","R3","R4"], R_LABELS)
    table_from_counts("Визуальные маркеры", v_counts, ["V1","V2","V3"], V_LABELS)

    doc.build(story)


def main():
    # 1) Discover pages
    pages = discover_culture_pages(max_pages=60)

    # 2) Collect article links for Jan 2025
    jan_links: List[str] = []
    for i, page_url in enumerate(pages, 1):
        html = fetch(page_url, out_path=os.path.join(RAW_DIR, f"culture_page_{i}.html"), timeout=20)
        if not html:
            continue
        links = extract_article_links(html)
        for link in links:
            if link not in jan_links:
                jan_links.append(link)
        # Early stop heuristic: if we already found many, continue probing but allow sleep
        time.sleep(0.3)

    # 3) Fetch and parse each article
    articles: List[Dict] = []
    for idx, url in enumerate(jan_links, 1):
        html = fetch(url, out_path=os.path.join(RAW_DIR, "articles", f"{idx:04d}.html"), timeout=20)
        if not html:
            continue
        art = parse_article(url, html)
        # Filter to Jan 2025 based on parsed date or URL
        if art.get("date") and not art["date"].startswith("2025-01"):
            continue
        if not art.get("date") and not re.search(r"/a/202501/", url):
            continue
        articles.append(art)
        time.sleep(0.2)

    # 4) Classify
    classified = [classify_article(a) for a in articles]

    # 5) Save JSON
    json_path = os.path.join(PARSED_DIR, "chinadaily_culture_jan2025.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(classified, f, ensure_ascii=False, indent=2)

    # 6) Aggregate and PDF
    t_counts, r_counts, v_counts = aggregate_labels(classified)
    total = len(classified)

    # Console summary
    print(f"Collected {total} January 2025 articles")
    print("T counts:", t_counts)
    print("R counts:", r_counts)
    print("V counts:", v_counts)

    # Build PDF
    pdf_path = os.path.join(OUTPUT_DIR, "chinadaily_culture_jan2025.pdf")
    try:
        build_pdf(t_counts, r_counts, v_counts, pdf_path, total)
    except RuntimeError as e:
        print("PDF generation skipped:", e)
        return 0
    print("PDF written to:", pdf_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
