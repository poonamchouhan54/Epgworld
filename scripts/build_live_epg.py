import gzip
import io
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

EPG_URLS = [
    "https://epgshare01.online/epgshare01/epg_ripper_ID1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_ALL_SOURCES1.xml.gz",
    "https://warningfm.github.io/x1/epg/guide.xml.gz",
    "https://raw.githubusercontent.com/AqFad2811/epg/refs/heads/main/indonesia.xml",
    "https://tinyurl.com/DrewLive002-epg",
    "https://raw.githubusercontent.com/dhasap/dhanytv/main/epg.xml",
    "https://avkb.short.gy/epg.xml.gz",
]

PLACEHOLDER_TITLES = {
    "the schedule is not available",
    "no schedule",
    "no information",
}

# Sirf title ke andar "Live", "LIVE:", "(L)", ya "[L]" check karega
LIVE_TITLE_RE = re.compile(r"(\blive\b|\(l\)|\[l\])", re.IGNORECASE)

DATE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})\s*([+-]\d{4})?$")


def clean_text(val: str) -> str:
    if not val:
        return ""
    val = val.replace("`", "").strip()
    val = re.sub(r'["\',]+$', "", val).strip()
    val = re.sub(r'^["\',]+', "", val).strip()
    return val


def parse_xmltv_dt(raw: str):
    if not raw:
        return None
    m = DATE_RE.match(raw.strip())
    if not m:
        return None
    y, mo, d, h, mi, s, tz = m.groups()
    iso = f"{y}-{mo}-{d}T{h}:{mi}:{s}"
    iso += f"{tz[:3]}:{tz[3:]}" if tz else "Z"
    try:
        return datetime.fromisoformat(iso).astimezone(IST)
    except ValueError:
        return None


def download_bytes(url: str, timeout: int = 45) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; PRTStream-EPG-Builder/1.0)",
            "Accept-Encoding": "identity",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
        encoding = (resp.headers.get("Content-Encoding") or "").lower()
        if url.lower().endswith(".gz") or "gzip" in encoding or data[:2] == b"\x1f\x8b":
            return gzip.decompress(data)
        return data


def parse_source(url: str, now_ist: datetime):
    channels = {}
    live_items = {}
    meta = {"url": url, "status": "ok", "liveCount": 0, "error": None}

    try:
        xml_bytes = download_bytes(url)
        stream = io.BytesIO(xml_bytes)

        for _, elem in ET.iterparse(stream, events=("end",)):
            if elem.tag == "channel":
                cid = (elem.attrib.get("id") or "").strip()
                dn = elem.findtext("display-name") or cid
                if cid:
                    channels[cid] = clean_text(dn) or cid
                elem.clear()

            elif elem.tag == "programme":
                cid = (elem.attrib.get("channel") or "").strip()
                start_dt = parse_xmltv_dt(elem.attrib.get("start", ""))
                stop_dt = parse_xmltv_dt(elem.attrib.get("stop", ""))

                if cid and start_dt and stop_dt and start_dt <= now_ist < stop_dt:
                    title = clean_text(elem.findtext("title") or "")
                    ch_name = channels.get(cid) or cid

                    # Sirf wahi jiske title mein Live / LIVE / (L) / [L] ho
                    if (
                        title
                        and title.lower() not in PLACEHOLDER_TITLES
                        and LIVE_TITLE_RE.search(title)
                    ):
                        norm_key = re.sub(r"[^a-z0-9]+", "", ch_name.lower())
                        key = norm_key or cid.lower()
                        live_items[key] = {
                            "channel": ch_name,
                            "title": title,
                            "status": "live",
                            "start_ist": start_dt.strftime("%Y-%m-%d %I:%M %p IST"),
                            "stop_ist": stop_dt.strftime("%Y-%m-%d %I:%M %p IST"),
                        }
                elem.clear()

        meta["liveCount"] = len(live_items)
    except Exception as exc:
        meta["status"] = "error"
        meta["error"] = str(exc)

    return meta, list(live_items.values())


def main():
    now_ist = datetime.now(IST)
    sources = []
    merged = {}

    for url in EPG_URLS:
        meta, items = parse_source(url, now_ist)
        sources.append(meta)
        for item in items:
            key = re.sub(r"[^a-z0-9]+", "", item["channel"].lower())
            if key not in merged:
                merged[key] = item

    channels_out = sorted(merged.values(), key=lambda x: x["channel"].lower())

    os.makedirs("docs", exist_ok=True)
    payload = {
        "checkedAt_ist": now_ist.strftime("%Y-%m-%d %I:%M:%S %p IST"),
        "timezone": "Asia/Kolkata (UTC+05:30)",
        "filter": "title_contains_LIVE_only",
        "totalSources": len(EPG_URLS),
        "liveChannelsCount": len(channels_out),
        "sources": sources,
        "channels": channels_out,
    }
    with open("docs/live-sports-epg.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
