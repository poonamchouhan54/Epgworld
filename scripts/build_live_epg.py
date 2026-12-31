import gzip
import hashlib
import io
import json
import math
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

IST = timezone(timedelta(hours=5, minutes=30))
LOGO_VERSION = "v3"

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

PLAYLIST_URLS = [
    os.getenv("PLAYLIST_URL", "https://mainplaylist.poonamchouhan076.workers.dev/"),
    os.getenv("WEBHIGH_PLAYLIST_URL", "https://prtstream.vercel.app/api/webhigh"),
    os.getenv(
        "SONY_PLAYLIST_URL",
        "https://raw.githubusercontent.com/sportlive18/Sonyliv-Playlist-Autoupdate/refs/heads/main/sony.m3u",
    ),
    os.getenv(
        "JIO_PLAYLIST_URL",
        "https://raw.githubusercontent.com/Prtstream820894/Jio-tv-playlist/refs/heads/main/playlist.m3u",
    ),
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
    "basketball", "nba", "fiba", "nfl", "mlb", "nhl", "mls", "iihf", "hockey",
    "f1", "formula 1", "motogp", "racing", "rally", "cycling", "baseball",
    "rugby", "table tennis", "swimming", "archery", "billiards", "snooker",
    "mutv", "barca tv", "real madrid tv", "lfc tv",
)

LIVE_PREFIX_RE = re.compile(r"^live\s*:", re.IGNORECASE)
DATE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})\s*([+-]\d{4})?$")

LOGO_DIR = Path("docs/logos")
EMOJI_CACHE_DIR = Path("/tmp/twemoji_cache")
RAW_LOGO_BASE = os.getenv(
    "RAW_LOGO_BASE",
    "https://raw.githubusercontent.com/poonamchouhan54/Star-epg/main/docs/logos",
)

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]

TOURNAMENT_RULES = [
    ("IIHF", "IIHF HOCKEY", (14, 72, 152), (145, 224, 255), [r"\biihf\b", r"world junior", r"ice hockey"]),
    ("NCAAF", "COLLEGE FB", (140, 28, 42), (255, 212, 82), [r"college football", r"\bncaaf\b", r"\bcfb\b"]),
    ("NBA", "NBA", (23, 64, 138), (235, 42, 62), [
        r"\bnba\b", r"\braptors\b", r"\blakers\b", r"\bceltics\b", r"\bwarriors\b",
        r"\bnuggets\b", r"\bbucks\b", r"\bheat\b", r"\bnicks\b", r"\bsuns\b", r"\bmavs\b",
    ]),
    ("NFL", "NFL", (16, 42, 92), (225, 40, 56), [r"\bnfl\b"]),
    ("NHL", "NHL", (24, 28, 36), (210, 222, 240), [r"\bnhl\b"]),
    ("MLB", "MLB", (16, 48, 110), (228, 36, 56), [r"\bmlb\b"]),
    ("MLS", "MLS", (24, 34, 68), (235, 55, 85), [r"\bmls\b", r"major league soccer"]),
    ("IPL", "IPL", (25, 65, 168), (255, 185, 28), [r"\bipl\b", r"indian premier league"]),
    ("WPL", "WPL", (112, 32, 148), (255, 200, 55), [r"\bwpl\b", r"women'?s premier league"]),
    ("BBL", "BBL", (0, 142, 204), (255, 224, 66), [r"\bbbl\b", r"big bash"]),
    ("PSL", "PSL", (15, 128, 72), (218, 255, 120), [r"\bpsl\b", r"pakistan super league"]),
    ("CPL", "CPL", (165, 32, 130), (255, 215, 70), [r"\bcpl\b", r"caribbean premier"]),
    ("PKL", "PKL", (214, 78, 20), (255, 226, 110), [r"\bpk[l]?\b", r"pro kabaddi"]),
    ("EPL", "EPL", (61, 25, 91), (0, 255, 135), [r"\bepl\b", r"premier league"]),
    ("UCL", "UCL", (12, 38, 128), (130, 210, 255), [r"\bucl\b", r"champions league"]),
    ("LALIGA", "LALIGA", (215, 32, 56), (255, 225, 90), [r"\bla liga\b", r"\blaliga\b"]),
    ("SERIEA", "SERIE A", (14, 76, 168), (85, 225, 255), [r"\bserie a\b"]),
    ("BUNDESLIGA", "BUNDES", (208, 18, 36), (255, 255, 255), [r"\bbundesliga\b"]),
    ("UFC", "UFC", (28, 28, 32), (224, 30, 42), [r"\bufc\b"]),
    ("WWE", "WWE", (20, 22, 28), (225, 28, 42), [r"\bwwe\b", r"\braw\b", r"\bsmackdown\b"]),
    ("F1", "F1", (30, 30, 36), (235, 24, 42), [r"\bf1\b", r"formula 1", r"grand prix"]),
    ("MOTOGP", "MOTOGP", (185, 24, 36), (255, 230, 70), [r"\bmotogp\b"]),
    ("ATP", "ATP", (14, 66, 135), (140, 230, 80), [r"\batp\b"]),
    ("WTA", "WTA", (98, 28, 140), (255, 195, 70), [r"\bwta\b"]),
    ("BWF", "BWF", (18, 115, 175), (255, 220, 70), [r"\bbwf\b", r"badminton"]),
]

SPORT_THEMES = {
    "hockey": {
        "label": "HOCKEY", "emoji": "🏒",
        "bg_inner": (26, 98, 168), "bg_outer": (8, 24, 52),
        "badge_fill": (22, 120, 204), "ring": (175, 230, 255), "pill_text": (165, 235, 255),
        "keywords": ["iihf", "hockey", "nhl", "fih"],
    },
    "basketball": {
        "label": "BASKETBALL", "emoji": "🏀",
        "bg_inner": (176, 86, 26), "bg_outer": (42, 18, 10),
        "badge_fill": (226, 102, 24), "ring": (255, 206, 110), "pill_text": (255, 214, 102),
        "keywords": ["basketball", "nba", "raptors", "fiba", "euroleague"],
    },
    "football": {
        "label": "FOOTBALL", "emoji": "🏈",
        "bg_inner": (124, 54, 30), "bg_outer": (34, 14, 10),
        "badge_fill": (178, 66, 32), "ring": (245, 200, 110), "pill_text": (255, 218, 120),
        "keywords": ["college football", "ncaaf", "cfb", "nfl", "rugby"],
    },
    "soccer": {
        "label": "SOCCER", "emoji": "⚽",
        "bg_inner": (24, 128, 96), "bg_outer": (7, 36, 34),
        "badge_fill": (22, 154, 98), "ring": (166, 240, 198), "pill_text": (130, 255, 190),
        "keywords": ["soccer", "fifa", "uefa", "premier league", "epl", "la liga", "serie a", "bundesliga", "ucl", "isl", "mls"],
    },
    "cricket": {
        "label": "CRICKET", "emoji": "🏏",
        "bg_inner": (88, 124, 168), "bg_outer": (16, 33, 64),
        "badge_fill": (212, 36, 52), "ring": (214, 178, 86), "pill_text": (255, 206, 26),
        "keywords": ["cricket", "t20", "odi", "test", "ipl", "wpl", "bbl", "psl", "cpl", "ashes", "wicket"],
    },
    "baseball": {
        "label": "BASEBALL", "emoji": "⚾",
        "bg_inner": (36, 78, 148), "bg_outer": (12, 22, 46),
        "badge_fill": (204, 34, 52), "ring": (240, 244, 252), "pill_text": (255, 220, 120),
        "keywords": ["baseball", "mlb"],
    },
    "kabaddi": {
        "label": "KABADDI", "emoji": "🤼",
        "bg_inner": (184, 76, 28), "bg_outer": (48, 15, 12),
        "badge_fill": (232, 92, 24), "ring": (255, 205, 92), "pill_text": (255, 220, 110),
        "keywords": ["kabaddi", "pkl", "pro kabaddi"],
    },
    "tennis": {
        "label": "TENNIS", "emoji": "🎾",
        "bg_inner": (34, 112, 148), "bg_outer": (10, 28, 52),
        "badge_fill": (154, 206, 38), "ring": (240, 250, 180), "pill_text": (215, 255, 90),
        "keywords": ["tennis", "atp", "wta", "wimbledon", "roland garros", "us open", "australian open"],
    },
    "badminton": {
        "label": "BADMINTON", "emoji": "🏸",
        "bg_inner": (28, 122, 134), "bg_outer": (9, 34, 42),
        "badge_fill": (24, 154, 156), "ring": (210, 250, 245), "pill_text": (175, 255, 235),
        "keywords": ["badminton", "bwf"],
    },
    "boxing": {
        "label": "BOXING", "emoji": "🥊",
        "bg_inner": (146, 28, 52), "bg_outer": (26, 8, 18),
        "badge_fill": (204, 34, 50), "ring": (245, 196, 64), "pill_text": (255, 206, 26),
        "keywords": ["boxing", "ufc", "mma", "fight"],
    },
    "wrestling": {
        "label": "WRESTLING", "emoji": "🤼",
        "bg_inner": (128, 26, 48), "bg_outer": (24, 8, 16),
        "badge_fill": (194, 32, 48), "ring": (245, 196, 64), "pill_text": (255, 206, 26),
        "keywords": ["wwe", "aew", "wrestling", "raw", "smackdown", "nxt"],
    },
    "motorsport": {
        "label": "MOTORSPORT", "emoji": "🏎️",
        "bg_inner": (152, 26, 36), "bg_outer": (24, 10, 14),
        "badge_fill": (214, 28, 42), "ring": (245, 245, 250), "pill_text": (255, 205, 90),
        "keywords": ["f1", "formula 1", "motogp", "racing", "rally", "grand prix"],
    },
    "default": {
        "label": "SPORTS", "emoji": "🏆",
        "bg_inner": (72, 76, 148), "bg_outer": (16, 20, 46),
        "badge_fill": (212, 36, 52), "ring": (214, 184, 112), "pill_text": (255, 206, 26),
        "keywords": [],
    },
}

COUNTRY_META = {
    "india": ("in", "INDIA"), "ind": ("in", "INDIA"),
    "sri lanka": ("lk", "SRI LANKA"), "australia": ("au", "AUSTRALIA"),
    "england": ("gb", "ENGLAND"), "pakistan": ("pk", "PAKISTAN"),
    "new zealand": ("nz", "NEW ZEALAND"), "south africa": ("za", "SOUTH AFRICA"),
    "bangladesh": ("bd", "BANGLADESH"), "argentina": ("ar", "ARGENTINA"),
    "brazil": ("br", "BRAZIL"), "france": ("fr", "FRANCE"),
    "germany": ("de", "GERMANY"), "spain": ("es", "SPAIN"),
    "usa": ("us", "USA"), "canada": ("ca", "CANADA"),
}


def clean_text(val: str) -> str:
    if not val:
        return ""
    val = val.replace("`", "").strip()
    val = re.sub(r'["\',]+$', "", val).strip()
    val = re.sub(r'^["\',]+', "", val).strip()
    return val


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s.lower())).strip()


def is_sports_entry(channel_name: str, title: str, category: str = "") -> bool:
    haystack = f"{channel_name} {title} {category}".lower()
    return any(kw in haystack for kw in SPORT_KEYWORDS)


def detect_tournament(title: str, channel_name: str = ""):
    haystack = f" {title} {channel_name} ".lower()
    for code, label, fill, ring, patterns in TOURNAMENT_RULES:
        if any(re.search(pat, haystack, flags=re.I) for pat in patterns):
            return {"code": code, "label": label, "fill": fill, "ring": ring}
    return None


def detect_sport(title: str, channel_name: str = "") -> str:
    text = f" {title} {channel_name} ".lower()
    t = detect_tournament(title, channel_name)
    if t:
        code = t["code"]
        if code == "IIHF" or code == "NHL":
            return "hockey"
        if code == "NBA":
            return "basketball"
        if code in ("NCAAF", "NFL"):
            return "football"
        if code in ("MLS", "EPL", "UCL", "LALIGA", "SERIEA", "BUNDESLIGA"):
            return "soccer"
        if code in ("IPL", "WPL", "BBL", "PSL", "CPL"):
            return "cricket"
        if code == "MLB":
            return "baseball"
        if code == "PKL":
            return "kabaddi"
        if code == "UFC":
            return "boxing"
        if code == "WWE":
            return "wrestling"
        if code in ("F1", "MOTOGP"):
            return "motorsport"
        if code in ("ATP", "WTA"):
            return "tennis"
        if code == "BWF":
            return "badminton"

    for sport, cfg in SPORT_THEMES.items():
        if sport == "default":
            continue
        if any(re.search(rf"\b{re.escape(kw)}\b", text, flags=re.I) for kw in cfg["keywords"]):
            return sport
    return "default"


def load_bold_font(size: int) -> ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def fit_text_width(draw: ImageDraw.ImageDraw, text: str, max_w: int, start_size: int, min_size: int = 22):
    size = start_size
    while size >= min_size:
        font = load_bold_font(size)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_w:
            return font, bbox
        size -= 2
    font = load_bold_font(min_size)
    return font, draw.textbbox((0, 0), text, font=font)


def _fetch_bytes(url: str, timeout: int = 35) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; PRTStream-EPG-Builder/1.0)",
            "Accept-Encoding": "identity",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_emoji_image(emoji_char: str, target_size: int):
    cps = [f"{ord(ch):x}" for ch in emoji_char if ord(ch) != 0xFE0F]
    code = "-".join(cps)
    if not code:
        return None
    EMOJI_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = EMOJI_CACHE_DIR / f"{code}.png"
    try:
        if cache_file.exists():
            raw = cache_file.read_bytes()
        else:
            url = f"https://cdnjs.cloudflare.com/ajax/libs/twemoji/14.0.2/72x72/{code}.png"
            raw = _fetch_bytes(url, timeout=12)
            cache_file.write_bytes(raw)
        img = Image.open(io.BytesIO(raw)).convert("RGBA")
        return img.resize((target_size, target_size), Image.Resampling.LANCZOS)
    except Exception:
        return None


def _shift_rgb(rgb: tuple[int, int, int], shift: int) -> tuple[int, int, int]:
    return (
        max(0, min(255, rgb[0] + shift)),
        max(0, min(255, rgb[1] + shift // 2)),
        max(0, min(255, rgb[2] - shift // 2)),
    )


def make_radial_bg(size: int, sport: str, seed_text: str = "") -> Image.Image:
    cfg = SPORT_THEMES.get(sport, SPORT_THEMES["default"])
    digest = hashlib.md5(f"{LOGO_VERSION}:{sport}:{seed_text}".encode("utf-8")).digest()
    shift = (digest[0] % 37) - 18
    cx_mul = 0.36 + (digest[1] % 29) / 100.0
    cy_mul = 0.34 + (digest[2] % 25) / 100.0

    c_inner = _shift_rgb(cfg["bg_inner"], shift)
    c_outer = _shift_rgb(cfg["bg_outer"], shift // 2)

    img = Image.new("RGBA", (size, size), (*c_outer, 255))
    px = img.load()
    cx, cy = size * cx_mul, size * cy_mul
    max_r = math.hypot(size * 0.68, size * 0.68)

    for y in range(size):
        dy = y - cy
        for x in range(size):
            t = min(1.0, math.hypot(x - cx, dy) / max_r)
            t = t * t * (3 - 2 * t)
            px[x, y] = (
                int(c_inner[0] + (c_outer[0] - c_inner[0]) * t),
                int(c_inner[1] + (c_outer[1] - c_inner[1]) * t),
                int(c_inner[2] + (c_outer[2] - c_inner[2]) * t),
                255,
            )

    overlay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    angle_offset = (digest[3] % 220) + 80
    od.line((0, size - angle_offset, size, angle_offset), fill=(255, 255, 255, 18), width=140)
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=36))
    img = Image.alpha_composite(img, overlay)
    return img.filter(ImageFilter.GaussianBlur(radius=2))


def draw_square_tournament_card(
    draw: ImageDraw.ImageDraw,
    canvas: Image.Image,
    cx: int,
    cy: int,
    box_size: int,
    sport: str,
    tournament: dict | None,
):
    cfg = SPORT_THEMES.get(sport, SPORT_THEMES["default"])
    half = box_size // 2
    x0, y0, x1, y1 = cx - half, cy - half, cx + half, cy + half

    fill_rgb = tournament["fill"] if tournament else cfg["badge_fill"]
    ring_rgb = tournament["ring"] if tournament else cfg["ring"]
    badge_label = tournament["label"] if tournament else cfg["label"]

    draw.rounded_rectangle((x0 - 12, y0 - 12, x1 + 12, y1 + 12), radius=54, fill=(10, 14, 24, 180))
    draw.rounded_rectangle((x0, y0, x1, y1), radius=46, fill=(*fill_rgb, 255), outline=(*ring_rgb, 255), width=10)

    tag_h = int(box_size * 0.14)
    draw.rounded_rectangle((x0 + 24, y0 + 20, x0 + 180, y0 + 20 + tag_h), radius=18, fill=(216, 34, 48, 255))
    lf = load_bold_font(int(tag_h * 0.56))
    lb = draw.textbbox((0, 0), "LIVE", font=lf)
    draw.text(
        (x0 + 24 + (156 - (lb[2] - lb[0])) / 2, y0 + 20 + (tag_h - (lb[3] - lb[1])) / 2 - 2),
        "LIVE", fill=(255, 255, 255, 255), font=lf,
    )

    emoji_size = int(box_size * 0.34)
    emoji_img = fetch_emoji_image(cfg["emoji"], emoji_size)
    if emoji_img is not None:
        canvas.paste(emoji_img, (cx - emoji_size // 2, y0 + int(box_size * 0.20)), emoji_img)

    t_font, tb = fit_text_width(draw, badge_label, int(box_size * 0.86), int(box_size * 0.21), 34)
    tx = cx - (tb[2] - tb[0]) / 2
    ty = y1 - int(box_size * 0.26)
    draw.text((tx + 3, ty + 4), badge_label, fill=(8, 12, 22, 190), font=t_font)
    draw.text((tx, ty), badge_label, fill=(255, 255, 255, 255), font=t_font)


def make_logo_filename(title: str, tag: str) -> str:
    norm = re.sub(r"\s+", " ", title).strip().lower()
    digest = hashlib.sha1(f"{LOGO_VERSION}:{tag}:{norm}".encode("utf-8")).hexdigest()[:12]
    slug = re.sub(r"[^a-z0-9]+", "-", norm).strip("-")[:38] or tag
    return f"{LOGO_VERSION}-{tag}-{slug}-{digest}.png"


def build_sport_logo(title: str, out_file: Path, channel_name: str = "", size: int = 1024) -> str:
    sport = detect_sport(title, channel_name)
    tournament = detect_tournament(title, channel_name)
    canvas = make_radial_bg(size, sport, seed_text=f"{channel_name}|{title}")
    draw = ImageDraw.Draw(canvas)

    pad = int(size * 0.045)
    cfg = SPORT_THEMES.get(sport, SPORT_THEMES["default"])
    draw.rounded_rectangle(
        (pad, pad, size - pad, size - pad),
        radius=48, outline=(*cfg["ring"], 220), width=5,
    )

    draw_square_tournament_card(draw, canvas, size // 2, int(size * 0.41), int(size * 0.52), sport, tournament)

    clean_title = re.sub(r"\s+", " ", title).strip().upper()
    font, bbox = fit_text_width(draw, clean_title, int(size * 0.86), 64, 32)
    x = (size - (bbox[2] - bbox[0])) // 2
    y = int(size * 0.82) - (bbox[3] - bbox[1]) // 2
    draw.text((x + 4, y + 5), clean_title, fill=(8, 16, 32, 210), font=font)
    draw.text((x, y), clean_title, fill=(250, 252, 255, 255), font=font)

    out_file.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_file)
    return sport


def cleanup_unused_logos(used_files: set[str]) -> None:
    if not LOGO_DIR.exists():
        return
    for p in LOGO_DIR.iterdir():
        if p.is_file() and p.name not in used_files:
            try:
                p.unlink()
            except Exception:
                pass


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
    data = _fetch_bytes(url, timeout=timeout)
    if url.lower().endswith(".gz") or data[:2] == b"\x1f\x8b":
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
                    category = clean_text(elem.findtext("category") or "")
                    ch_name = channels.get(cid) or cid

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


def parse_playlist_blocks(text: str) -> list[str]:
    if not text:
        return []
    parts = re.split(r"(?=#EXTINF:)", text)
    return [b.strip() for b in parts if b.strip().startswith("#EXTINF:")]


def fetch_text_safe(url: str) -> str:
    if not url:
        return ""
    try:
        return _fetch_bytes(url, timeout=40).decode("utf-8", errors="ignore")
    except Exception:
        return ""


def extract_extinf_name(block: str) -> str:
    first_line = block.splitlines()[0] if block.splitlines() else ""
    comma_idx = first_line.rfind(",")
    return (first_line[comma_idx + 1 :] if comma_idx != -1 else first_line).strip()


def find_matching_block(blocks: list[str], candidate_name: str, exclude_digital: bool = False):
    norm_target = norm_text(candidate_name)
    if not norm_target:
        return None
    for block in blocks:
        ch_name = extract_extinf_name(block).lower()
        if exclude_digital and "digital" in ch_name:
            continue
        norm_ch = norm_text(ch_name)
        if norm_target == norm_ch or (len(norm_target) >= 5 and norm_target in norm_ch):
            return block
    return None


def rewrite_m3u_block(block: str, clean_title: str, logo_url: str) -> str:
    modified = block.strip()
    modified = re.sub(
        r'group-title="[^"]*"', 'group-title="✨✦ʟɪᴠᴇ ᴇᴠᴇɴᴛꜱ✦✨"',
        modified, count=1, flags=re.IGNORECASE,
    )
    if re.search(r'tvg-logo="[^"]*"', modified, flags=re.IGNORECASE):
        modified = re.sub(
            r'tvg-logo="[^"]*"', f'tvg-logo="{logo_url}"',
            modified, count=1, flags=re.IGNORECASE,
        )
    else:
        modified = re.sub(r"^(#EXTINF:[^\r\n]*?)(,)", rf'\1 tvg-logo="{logo_url}"\2', modified, count=1)

    first_nl = modified.find("\n")
    meta_line = modified[:first_nl] if first_nl != -1 else modified
    rest = modified[len(meta_line) :]

    comma_idx = meta_line.rfind(",")
    logo_idx = meta_line.find("tvg-logo")
    kodiprop_idx = meta_line.find("#KODIPROP")

    if comma_idx != -1 and (logo_idx == -1 or comma_idx > logo_idx):
        new_meta = meta_line[: comma_idx + 1] + clean_title
    elif kodiprop_idx != -1:
        new_meta = meta_line[:kodiprop_idx] + "," + clean_title + meta_line[kodiprop_idx:]
    else:
        new_meta = meta_line + "," + clean_title

    return new_meta + rest


def main():
    now_ist = datetime.now(IST)
    LOGO_DIR.mkdir(parents=True, exist_ok=True)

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
    used_logos: set[str] = set()

    playlist_pools = [parse_playlist_blocks(fetch_text_safe(u)) for u in PLAYLIST_URLS]
    m3u_blocks = ["#EXTM3U"]
    matched_m3u = 0

    for item in channels_out:
        sport = detect_sport(item["title"], item["channel"])
        tournament = detect_tournament(item["title"], item["channel"])
        tag = tournament["code"].lower() if tournament else sport
        filename = make_logo_filename(f"{item['channel']} {item['title']}", tag)
        logo_file = LOGO_DIR / filename

        if not logo_file.exists():
            try:
                build_sport_logo(item["title"], logo_file, channel_name=item["channel"], size=1024)
            except Exception:
                pass

        if logo_file.exists():
            used_logos.add(filename)
            item["logo"] = f"{RAW_LOGO_BASE.rstrip('/')}/{urllib.parse.quote(filename)}"
        else:
            item["logo"] = ""

        item["sport"] = sport
        item["tournament"] = tournament["label"] if tournament else ""

        matched_block = None
        for pool in playlist_pools:
            matched_block = find_matching_block(pool, item["channel"], exclude_digital=True) or find_matching_block(
                pool, item["channel"], exclude_digital=False
            )
            if matched_block:
                break

        if matched_block and item["logo"]:
            m3u_blocks.append(rewrite_m3u_block(matched_block, item["title"], item["logo"]))
            item["m3u_matched"] = True
            matched_m3u += 1
        else:
            item["m3u_matched"] = False

    cleanup_unused_logos(used_logos)

    os.makedirs("docs", exist_ok=True)
    payload = {
        "checkedAt_ist": now_ist.strftime("%Y-%m-%d %I:%M:%S %p IST"),
        "timezone": "Asia/Kolkata (UTC+05:30)",
        "filter": "sports_only_and_title_starts_with_live_colon",
        "totalSources": len(EPG_URLS),
        "liveChannelsCount": len(channels_out),
        "m3uMatchedCount": matched_m3u,
        "m3uUrl": "docs/live-sports-epg.m3u",
        "sources": sources,
        "channels": channels_out,
    }
    with open("docs/live-sports-epg.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    with open("docs/live-sports-epg.m3u", "w", encoding="utf-8") as f:
        f.write("\n\n".join(m3u_blocks) + "\n")


if __name__ == "__main__":
    main()
