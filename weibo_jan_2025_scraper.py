#!/usr/bin/env python3
import os
import json
import time
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List

import requests
import subprocess
from shutil import which

USER_ID = "2810373291"
CONTAINER_ID = f"107603{USER_ID}"
BASE_URL = "https://m.weibo.cn/api/container/getIndex"
EXTEND_URL = "https://m.weibo.cn/statuses/extend"
OUT_DIR = f"weibo_posts_{USER_ID}_2025-01"

CHINA_TZ = timezone(timedelta(hours=8))
START_DATE = datetime(2025, 1, 1, tzinfo=CHINA_TZ)
END_DATE = datetime(2025, 1, 31, 23, 59, 59, tzinfo=CHINA_TZ)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_2 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.2 Mobile/15E148 Safari/604.1"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": f"https://m.weibo.cn/u/{USER_ID}",
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
    "X-Requested-With": "XMLHttpRequest",
    "Origin": "https://m.weibo.cn",
}

COOKIE_JAR = os.path.join(os.path.dirname(__file__), ".weibo_cookies.txt")
USE_CURL = which("curl") is not None


def parse_weibo_created_at(value: str) -> Optional[datetime]:
    """Parse Weibo created_at to China local datetime (UTC+8)."""
    if not value:
        return None
    # Common format in m.weibo JSON
    fmts = [
        "%a %b %d %H:%M:%S %z %Y",  # Sun Oct 05 23:00:01 +0800 2025
        "%a %b %d %H:%M:%S %Y",     # without timezone (rare)
    ]
    for fmt in fmts:
        try:
            dt = datetime.strptime(value, fmt)
            if dt.tzinfo is None:
                # Assume Asia/Shanghai +0800 if tz missing
                dt = dt.replace(tzinfo=CHINA_TZ)
            # Normalize to China local time
            return dt.astimezone(CHINA_TZ)
        except ValueError:
            continue
    # If relative forms appear, skip them (they won't occur for older months typically)
    return None


def maybe_fetch_long_text(session: requests.Session, mblog: Dict[str, Any]) -> Optional[str]:
    if not mblog.get("isLongText"):
        return None
    post_id = mblog.get("id") or mblog.get("mid")
    if not post_id:
        return None
    try:
        resp = session.get(EXTEND_URL, params={"id": str(post_id)}, headers=HEADERS, timeout=20)
        data = resp.json()
        if data.get("ok") == 1:
            return data.get("data", {}).get("longTextContent")
    except Exception:
        return None
    return None


def fetch_page(session: requests.Session, since_id: Optional[str]) -> Dict[str, Any]:
    params = {"type": "uid", "value": USER_ID, "containerid": CONTAINER_ID}
    if since_id:
        params["since_id"] = since_id
    resp = session.get(BASE_URL, params=params, headers=HEADERS, timeout=30)
    # Guard against HTML/redirect or empty bodies
    try:
        return resp.json()
    except Exception:
        return {"ok": 0, "msg": "non-json response"}


def curl_fetch(page: Optional[int] = None, since_id: Optional[str] = None) -> Dict[str, Any]:
    if not USE_CURL:
        return {"ok": 0, "msg": "curl not available"}
    url = f"{BASE_URL}?type=uid&value={USER_ID}&containerid={CONTAINER_ID}"
    if page is not None:
        url += f"&page={page}"
    if since_id is not None:
        url += f"&since_id={since_id}"
    hdrs = []
    for k, v in HEADERS.items():
        hdrs += ["-H", f"{k}: {v}"]
    cmd = [
        "curl", "-sS", "-L",
        "-c", COOKIE_JAR,
        "-b", COOKIE_JAR,
        *hdrs,
        url,
    ]
    try:
        out = subprocess.check_output(cmd, timeout=40)
        text = out.decode("utf-8", errors="ignore")
        return json.loads(text)
    except Exception:
        return {"ok": 0, "msg": "curl fetch failed"}


def ensure_out_dir(path: str) -> None:
    if not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)


def save_post(out_dir: str, mblog: Dict[str, Any], created_at_local: datetime) -> str:
    mid = mblog.get("mid") or mblog.get("id") or str(int(created_at_local.timestamp()))
    # Filename using China local time for readability
    filename = f"{created_at_local.strftime('%Y-%m-%d_%H-%M-%S')}_{mid}.json"
    out_path = os.path.join(out_dir, filename)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(mblog, f, ensure_ascii=False, indent=2)
    return out_path


def main() -> None:
    ensure_out_dir(OUT_DIR)
    session = requests.Session()
    session.headers.update(HEADERS)

    since_id: Optional[str] = None
    pages_without_since: int = 0
    collected = 0
    seen_files: List[str] = []

    # Keep paginating until we pass the start of Jan 2025
    fail_count = 0
    pages = 0
    while True:
        # Prefer curl for reliability; when since_id becomes unavailable, retry page=1 to refresh
        if since_id is None or pages_without_since >= 3:
            data = curl_fetch(page=1)
            pages_without_since = 0
        else:
            data = curl_fetch(since_id=since_id)
        if data.get("ok") != 1:
            # Fallback to requests just in case
            data = fetch_page(session, since_id)
        if data.get("ok") != 1:
            fail_count += 1
            # Exponential backoff on transient blocks
            sleep_s = min(30.0, (2 ** min(fail_count, 5)) * 0.5)
            print(f"Transient block or empty (fail={fail_count}), sleeping {sleep_s:.1f}s ...")
            time.sleep(sleep_s)
            continue
        else:
            fail_count = 0

        payload = data.get("data") or {}
        cardlist_info = payload.get("cardlistInfo") or {}
        new_since_id = cardlist_info.get("since_id")

        cards = payload.get("cards") or []
        if not cards and not new_since_id:
            pages_without_since += 1
            time.sleep(1.0)
            continue

        reached_before_start = False

        # Flatten mblogs from cards and nested card_group
        mblogs: List[Dict[str, Any]] = []
        for card in cards:
            if not isinstance(card, dict):
                continue
            if isinstance(card.get("mblog"), dict):
                mblogs.append(card["mblog"])
            for sub in card.get("card_group") or []:
                if isinstance(sub, dict) and isinstance(sub.get("mblog"), dict):
                    mblogs.append(sub["mblog"])

        # Track min/max created_at for debugging
        min_dt = None
        max_dt = None

        for mblog in mblogs:

            created_at_raw = mblog.get("created_at")
            created_at_local = parse_weibo_created_at(created_at_raw)
            if created_at_local is None:
                continue

            if min_dt is None or created_at_local < min_dt:
                min_dt = created_at_local
            if max_dt is None or created_at_local > max_dt:
                max_dt = created_at_local

            if created_at_local < START_DATE:
                reached_before_start = True
                continue

            if created_at_local > END_DATE:
                # Newer than January 2025, skip but continue paginating
                continue

            # Inside January 2025 window
            long_text = maybe_fetch_long_text(session, mblog)
            if long_text:
                # Attach for convenience
                mblog["longTextContent"] = long_text

            out_path = save_post(OUT_DIR, mblog, created_at_local)
            seen_files.append(out_path)
            collected += 1

        # Simple progress print to help diagnose paging (sampled every ~20 pages)
        pages += 1
        if (max_dt or min_dt) and pages % 20 == 1:
            print(f"Page {pages} since_id={since_id} -> next={new_since_id} | window: {min_dt} .. {max_dt}")

        if reached_before_start:
            break

        # Use since_id pagination; stop if it does not advance
        if new_since_id and new_since_id != since_id:
            since_id = new_since_id
        else:
            pages_without_since += 1
            if pages_without_since > 5:
                break
        # be polite
        time.sleep(0.05)

        # Safety cap to avoid infinite loop
        if pages >= 3000:
            print("Reached page safety cap. Stopping.")
            break

    print(f"Saved {collected} posts to {OUT_DIR}")


if __name__ == "__main__":
    main()
