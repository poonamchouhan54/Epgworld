import gzip
import io
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin

IST = timezone(timedelta(hours=5, minutes=30))

EPG_URLS = [
    "https://epgshare01.online/epgshare01/epg_ripper_ID1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_ALL_SOURCES1.xml.gz",
    "https://warningfm.github.io/x1/epg/guide.xml.gz",
    "https://raw.githubusercontent.com/AqFad2811/epg/refs/heads/main/indonesia.xml",
    "https://tinyurl.com/DrewLive002-epg",
    "https://raw.githubusercontent.com/dhasap/dhanytv/main/epg.xml",
    "https://avkb.short.gy/tsepg.xml.gz",
    "https://avkb.short.gy/epg.xml.gz",
    "https://avkb.short.gy/jioepg.xml.gz",
    "https://vcicio.github.io/US-EPG/merged_epg.xml.gz",
]

PLACEHOLDER_TITLES = {
    "the schedule is not available",
    "no schedule",
    "no information",
}

SPORT_KEYWORDS = (
    "sport", "sports", "star sports", "sony ten", "sony six", "dd sports",
    "bein", "champions tv", "sportstars", "spotv", "espn", "fox sports",
    "sky sports", "tnt sports", "supersport", "astro arena", "ntv sport",
    "golf", "fight", "ufc", "mma", "boxing", "wrestling", "wwe", "aew",
    "soccer", "football", "premier league", "la liga", "serie a", "bundesliga",
    "ligue 1", "champions league", "europa league", "copa", "afc", "fifa", "isl",
    "cricket", "ipl", "wpl", "t20", "test match", "odi", "ashes", "ranji",
    "tennis", "atp", "wta", "davis cup", "australian open", "wimbledon", "us open",
    "badminton", "bwf", "volleyball", "v-league", "sea v cup", "pkl", "kabaddi",
    "basketball", "nba", "fiba", "nfl", "mlb", "nhl", "hockey",
    "f1", "formula 1", "motogp", "racing", "rally", "cycling",
    "mutv", "barca tv", "real madrid tv", "lfc tv",
)

# Sirf title ke aage (shuru mein) "live:" match karega
LIVE_PREFIX_RE = re.compile(r"^live\s*:", re.IGNORECASE)

DATE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})\s*([+-]\d{4})?$")


def clean_text(val: str) -> str:
    if not val:
        return ""
    val = val.replace("`", "").strip()
    val = re.sub(r'["\',]+$', "", val).strip()
    val = re.sub(r'^["\',]+', "", val).strip()
    return val


def is_sports_entry(channel_name: str, title: str, category: str = "") -> bool:
    haystack = f"{channel_name} {title} {category}".lower()
    return any(kw in haystack for kw in SPORT_KEYWORDS)


def extract_icon_url(elem: ET.Element, base_url: str) -> str:
    icon = elem.find("icon")
    if icon is None:
        return ""
    src = (icon.attrib.get("src") or icon.attrib.get("url") or "").strip()
    if not src:
        return ""
    if src.startswith("//"):
        return "https:" + src
    return urljoin(base_url, src)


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


def download_bytes(url: str, timeout: int = 60) -> bytes:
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
                logo = extract_icon_url(elem, url)
                if cid:
                    channels[cid] = {
                        "name": clean_text(dn) or cid,
                        "logo": logo,
                    }
                elem.clear()

            elif elem.tag == "programme":
                cid = (elem.attrib.get("channel") or "").strip()
                start_dt = parse_xmltv_dt(elem.attrib.get("start", ""))
                stop_dt = parse_xmltv_dt(elem.attrib.get("stop", ""))

                if cid and start_dt and stop_dt and start_dt <= now_ist < stop_dt:
                    title = clean_text(elem.findtext("title") or "")
                    category = clean_text(elem.findtext("category") or "")
                    ch_info = channels.get(cid) or {"name": cid, "logo": ""}
                    ch_name = ch_info["name"]
                    ch_logo = ch_info["logo"] or extract_icon_url(elem, url)

                    if (
                        title
                        and title.lower() not in PLACEHOLDER_TITLES
                        and LIVE_PREFIX_RE.match(title)
                        and is_sports_entry(ch_name, title, category)
                    ):
                        norm_key = re.sub(r"[^a-z0-9]+", "", ch_name.lower())
                        key = norm_key or cid.lower()
                        live_items[key] = {
                            "channel": ch_name,
                            "logo": ch_logo,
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
            elif not merged[key].get("logo") and item.get("logo"):
                merged[key]["logo"] = item["logo"]

    channels_out = sorted(merged.values(), key=lambda x: x["channel"].lower())

    os.makedirs("docs", exist_ok=True)
    payload = {
        "checkedAt_ist": now_ist.strftime("%Y-%m-%d %I:%M:%S %p IST"),
        "timezone": "Asia/Kolkata (UTC+05:30)",
        "filter": "sports_only_and_title_starts_with_live_colon",
        "totalSources": len(EPG_URLS),
        "liveChannelsCount": len(channels_out),
        "sources": sources,
        "channels": channels_out,
    }
    with open("docs/live-sports-epg.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
