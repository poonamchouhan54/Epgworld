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
    "basketball", "nba", "fiba", "nfl", "mlb", "nhl", "mls", "hockey",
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
    ("MLS", "MLS", (24, 34, 68), (235, 55, 85), [r"\bmls\b", r"major league soccer"]),
    ("NBA", "NBA", (23, 64, 138), (235, 42, 62), [r"\bnba\b"]),
    ("NFL", "NFL", (16, 42, 92), (225, 40, 56), [r"\bnfl\b"]),
    ("NHL", "NHL", (24, 28, 36), (210, 222, 240), [r"\bnhl\b"]),
    ("MLB", "MLB", (16, 48, 110), (228, 36, 56), [r"\bmlb\b"]),
    ("UFC", "UFC", (28, 28, 32), (224, 30, 42), [r"\bufc\b"]),
    ("WWE", "WWE", (20, 22, 28), (225, 28, 42), [r"\bwwe\b", r"\braw\b", r"\bsmackdown\b"]),
    ("F1", "F1", (30, 30, 36), (235, 24, 42), [r"\bf1\b", r"formula 1", r"grand prix"]),
    ("MOTOGP", "MOTOGP", (185, 24, 36), (255, 230, 70), [r"\bmotogp\b"]),
    ("ATP", "ATP", (14, 66, 135), (140, 230, 80), [r"\batp\b"]),
    ("WTA", "WTA", (98, 28, 140), (255, 195, 70), [r"\bwta\b"]),
    ("BWF", "BWF", (18, 115, 175), (255, 220, 70), [r"\bbwf\b", r"badminton"]),
]

SPORT_THEMES = {
    "cricket": {
        "label": "CRICKET", "emoji": "🏏",
        "bg_inner": (88, 124, 168), "bg_outer": (16, 33, 64),
        "badge_fill": (212, 36, 52), "ring": (214, 178, 86), "pill_text": (255, 206, 26),
        "keywords": ["cricket", "t20", "odi", "test", "ipl", "wpl", "bbl", "psl", "cpl", "ashes", "wicket"],
    },
    "football": {
        "label": "FOOTBALL", "emoji": "⚽",
        "bg_inner": (24, 128, 96), "bg_outer": (7, 36, 34),
        "badge_fill": (22, 154, 98), "ring": (166, 240, 198), "pill_text": (130, 255, 190),
        "keywords": ["football", "soccer", "fifa", "uefa", "premier league", "epl", "la liga", "serie a", "bundesliga", "ucl", "isl", "mls"],
    },
    "basketball": {
        "label": "BASKETBALL", "emoji": "🏀",
        "bg_inner": (176, 86, 26), "bg_outer": (42, 18, 10),
        "badge_fill": (226, 102, 24), "ring": (255, 206, 110), "pill_text": (255, 214, 102),
        "keywords": ["basketball", "nba", "fiba", "euroleague"],
    },
    "hockey": {
        "label": "HOCKEY", "emoji": "🏒",
        "bg_inner": (34, 92, 154), "bg_outer": (10, 24, 48),
        "badge_fill": (28, 116, 196), "ring": (185, 226, 255), "pill_text": (170, 232, 255),
        "keywords": ["hockey", "nhl", "fih"],
    },
    "baseball": {
        "label": "BASEBALL", "emoji": "⚾",
        "bg_inner": (36, 78, 148), "bg_outer": (12, 22, 46),
        "badge_fill": (204, 34, 52), "ring": (240, 244, 252), "pill_text": (255, 220, 120),
        "keywords": ["baseball", "mlb"],
    },
    "rugby": {
        "label": "RUGBY", "emoji": "🏈",
        "bg_inner": (124, 54, 30), "bg_outer": (34, 14, 10),
        "badge_fill": (178, 66, 32), "ring": (245, 200, 110), "pill_text": (255, 218, 120),
        "keywords": ["rugby", "nfl", "six nations"],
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
    "volleyball": {
        "label": "VOLLEYBALL", "emoji": "🏐",
        "bg_inner": (46, 102, 168), "bg_outer": (14, 28, 54),
        "badge_fill": (224, 178, 36), "ring": (245, 238, 190), "pill_text": (255, 232, 110),
        "keywords": ["volleyball", "v-league", "fivb"],
    },
    "golf": {
        "label": "GOLF", "emoji": "⛳",
        "bg_inner": (28, 112, 64), "bg_outer": (9, 34, 22),
        "badge_fill": (36, 148, 82), "ring": (225, 248, 210), "pill_text": (195, 255, 165),
        "keywords": ["golf", "pga", "masters", "lpga"],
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
    "cycling": {
        "label": "CYCLING", "emoji": "🚴",
        "bg_inner": (46, 118, 148), "bg_outer": (14, 32, 48),
        "badge_fill": (235, 178, 32), "ring": (240, 248, 255), "pill_text": (255, 224, 96),
        "keywords": ["cycling", "tour de france"],
    },
    "swimming": {
        "label": "AQUATICS", "emoji": "🏊",
        "bg_inner": (22, 114, 168), "bg_outer": (8, 30, 56),
        "badge_fill": (24, 152, 212), "ring": (190, 240, 255), "pill_text": (160, 240, 255),
        "keywords": ["swimming", "aquatics", "diving"],
    },
    "archery": {
        "label": "ARCHERY", "emoji": "🏹",
        "bg_inner": (118, 66, 36), "bg_outer": (32, 18, 12),
        "badge_fill": (196, 56, 44), "ring": (248, 220, 120), "pill_text": (255, 224, 110),
        "keywords": ["archery", "shooting"],
    },
    "billiards": {
        "label": "BILLIARDS", "emoji": "🎱",
        "bg_inner": (22, 98, 72), "bg_outer": (8, 28, 22),
        "badge_fill": (24, 28, 36), "ring": (240, 210, 90), "pill_text": (255, 224, 100),
        "keywords": ["billiards", "snooker", "pool"],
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
    "sri lanka": ("lk", "SRI LANKA"), "srilanka": ("lk", "SRI LANKA"), "sl": ("lk", "SRI LANKA"),
    "australia": ("au", "AUSTRALIA"), "aus": ("au", "AUSTRALIA"),
    "england": ("gb", "ENGLAND"), "eng": ("gb", "ENGLAND"),
    "pakistan": ("pk", "PAKISTAN"), "pak": ("pk", "PAKISTAN"),
    "new zealand": ("nz", "NEW ZEALAND"), "nz": ("nz", "NEW ZEALAND"),
    "south africa": ("za", "SOUTH AFRICA"), "sa": ("za", "SOUTH AFRICA"),
    "bangladesh": ("bd", "BANGLADESH"), "ban": ("bd", "BANGLADESH"),
    "afghanistan": ("af", "AFGHANISTAN"), "afg": ("af", "AFGHANISTAN"),
    "zimbabwe": ("zw", "ZIMBABWE"), "zim": ("zw", "ZIMBABWE"),
    "ireland": ("ie", "IRELAND"), "ire": ("ie", "IRELAND"),
    "west indies": ("jm", "WEST INDIES"), "wi": ("jm", "WEST INDIES"),
    "nepal": ("np", "NEPAL"), "uae": ("ae", "UAE"), "oman": ("om", "OMAN"),
    "scotland": ("gb", "SCOTLAND"), "netherlands": ("nl", "NETHERLANDS"), "namibia": ("na", "NAMIBIA"),
    "argentina": ("ar", "ARGENTINA"), "brazil": ("br", "BRAZIL"), "france": ("fr", "FRANCE"),
    "germany": ("de", "GERMANY"), "spain": ("es", "SPAIN"), "portugal": ("pt", "PORTUGAL"),
    "italy": ("it", "ITALY"), "japan": ("jp", "JAPAN"), "iran": ("ir", "IRAN"),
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
        t_code = t["code"]
        if t_code in ("IPL", "WPL", "BBL", "PSL", "CPL"):
            return "cricket"
        if t_code in ("EPL", "UCL", "LALIGA", "SERIEA", "BUNDESLIGA", "MLS"):
            return "football"
        if t_code == "PKL":
            return "kabaddi"
        if t_code == "NBA":
            return "basketball"
        if t_code == "NFL":
            return "rugby"
        if t_code == "NHL":
            return "hockey"
        if t_code == "MLB":
            return "baseball"
        if t_code == "UFC":
            return "boxing"
        if t_code == "WWE":
            return "wrestling"
        if t_code in ("F1", "MOTOGP"):
            return "motorsport"
        if t_code in ("ATP", "WTA"):
            return "tennis"
        if t_code == "BWF":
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


def _fetch_bytes(url: str, timeout: int = 25) -> bytes:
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
    digest = hashlib.md5(f"{sport}:{seed_text}".encode("utf-8")).digest()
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

    # Bada square emblem card (with outer glow/border)
    draw.rounded_rectangle((x0 - 12, y0 - 12, x1 + 12, y1 + 12), radius=54, fill=(10, 14, 24, 180))
    draw.rounded_rectangle((x0, y0, x1, y1), radius=46, fill=(*fill_rgb, 255), outline=(*ring_rgb, 255), width=10)

    # Top LIVE tag inside square
    tag_h = int(box_size * 0.14)
    draw.rounded_rectangle((x0 + 24, y0 + 20, x0 + 180, y0 + 20 + tag_h), radius=18, fill=(216, 34, 48, 255))
    lf = load_bold_font(int(tag_h * 0.56))
    lb = draw.textbbox((0, 0), "LIVE", font=lf)
    draw.text(
        (x0 + 24 + (156 - (lb[2] - lb[0])) / 2, y0 + 20 + (tag_h - (lb[3] - lb[1])) / 2 - 2),
        "LIVE", fill=(255, 255, 255, 255), font=lf,
    )

    # Sport emoji icon in center-top of square
    emoji_size = int(box_size * 0.34)
    emoji_img = fetch_emoji_image(cfg["emoji"], emoji_size)
    if emoji_img is not None:
        canvas.paste(emoji_img, (cx - emoji_size // 2, y0 + int(box_size * 0.20)), emoji_img)

    # Big tournament/sport label at bottom of square
    t_font, tb = fit_text_width(draw, badge_label, int(box_size * 0.86), int(box_size * 0.21), 34)
    tx = cx - (tb[2] - tb[0]) / 2
    ty = y1 - int(box_size * 0.26)
    draw.text((tx + 3, ty + 4), badge_label, fill=(8, 12, 22, 190), font=t_font)
    draw.text((tx, ty), badge_label, fill=(255, 255, 255, 255), font=t_font)


def draw_sport_badge(
    draw: ImageDraw.ImageDraw,
    canvas: Image.Image,
    cx: int,
    cy: int,
    size: int,
    sport: str,
    tournament: dict | None = None,
):
    cfg = SPORT_THEMES.get(sport, SPORT_THEMES["default"])
    r = int(size * 0.165)
    ring_pad = 10

    draw.ellipse(
        (cx - r - ring_pad, cy - r - ring_pad, cx + r + ring_pad, cy + r + ring_pad),
        fill=(248, 250, 255, 255),
    )
    draw.ellipse(
        (cx - r, cy - r, cx + r, cy + r),
        fill=(*(tournament["fill"] if tournament else cfg["badge_fill"]), 255),
        outline=(*(tournament["ring"] if tournament else cfg["ring"]), 255),
        width=8,
    )

    emoji_size = int(r * 1.28)
    emoji_img = fetch_emoji_image(cfg["emoji"], emoji_size)
    if emoji_img is not None:
        canvas.paste(emoji_img, (cx - emoji_size // 2, cy - emoji_size // 2), emoji_img)

    pill_w, pill_h = int(size * 0.54), int(size * 0.082)
    px0 = cx - pill_w // 2
    py0 = cy + r + int(size * 0.055)
    draw.rounded_rectangle(
        (px0, py0, px0 + pill_w, py0 + pill_h),
        radius=pill_h // 2,
        fill=(12, 14, 20, 240),
        outline=(*cfg["ring"], 255),
        width=4,
    )

    live_w = int(pill_w * 0.28)
    live_pad = 10
    lx0, ly0 = px0 + live_pad, py0 + live_pad
    lx1, ly1 = px0 + live_w, py0 + pill_h - live_pad
    draw.rounded_rectangle((lx0, ly0, lx1, ly1), radius=(ly1 - ly0) // 2, fill=(216, 34, 48, 255))

    live_font = load_bold_font(int((ly1 - ly0) * 0.56))
    lb = draw.textbbox((0, 0), "LIVE", font=live_font)
    draw.text(
        (lx0 + ((lx1 - lx0) - (lb[2] - lb[0])) / 2, ly0 + ((ly1 - ly0) - (lb[3] - lb[1])) / 2 - 2),
        "LIVE", fill=(255, 255, 255, 255), font=live_font,
    )

    label = tournament["label"] if tournament else cfg["label"]
    label_font, cb = fit_text_width(draw, label, int(pill_w * 0.62), int(pill_h * 0.44), 20)
    rem_cx = (lx1 + (px0 + pill_w)) / 2
    draw.text(
        (rem_cx - (cb[2] - cb[0]) / 2, py0 + (pill_h - (cb[3] - cb[1])) / 2 - 2),
        label, fill=(*cfg["pill_text"], 255), font=label_font,
    )


def fetch_flag(iso: str) -> Image.Image:
    raw = _fetch_bytes(f"https://flagcdn.com/w640/{iso}.png", timeout=20)
    img = Image.open(io.BytesIO(raw)).convert("RGBA")
    if img.width < 50 or img.height < 30:
        raise RuntimeError(f"Invalid flag image for {iso}")
    return img


def make_rounded_flag_with_shadow(flag: Image.Image, box_w: int, box_h: int) -> Image.Image:
    radius = max(18, int(min(box_w, box_h) * 0.14))
    border_w = max(5, int(box_w * 0.022))
    resized = flag.resize((box_w, box_h), Image.Resampling.LANCZOS)

    mask = Image.new("L", (box_w, box_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, box_w, box_h), radius=radius, fill=255)

    card = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    card.paste(resized, (0, 0), mask)

    border = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle(
        (border_w // 2, border_w // 2, box_w - border_w // 2, box_h - border_w // 2),
        radius=radius, outline=(245, 248, 255, 255), width=border_w,
    )
    card = Image.alpha_composite(card, border)

    pad = 24
    out = Image.new("RGBA", (box_w + pad * 2, box_h + pad * 2), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((0, 6, box_w, box_h + 6), radius=radius, fill=(5, 10, 20, 150))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=10))
    out.paste(shadow, (pad, pad), shadow)
    out.paste(card, (pad, pad), card)
    return out


def extract_teams(title: str):
    cleaned = re.sub(r"\[[^\]]*\]|\([^\)]*\)", " ", title)
    cleaned = re.sub(
        r"\b(live|hd|fhd|4k|t20|odi|test|match|stream|cricket|football|kabaddi|tennis|women|w|s-\d+)\b",
        " ", cleaned, flags=re.I,
    )
    m = re.search(
        r"([a-zA-Z .'-]{2,25}?)\s+(?:vs?\.?|v|@|-|–|—)\s+([a-zA-Z .'-]{2,25})(?:\s|$|:|\|)",
        cleaned, flags=re.I,
    )
    if not m:
        return None
    return m.group(1).strip().lower(), m.group(2).strip().lower()


def resolve_team(team: str):
    if team in COUNTRY_META:
        return COUNTRY_META[team]
    parts = team.split()
    for size in (2, 1):
        if len(parts) >= size:
            key = " ".join(parts[-size:])
            if key in COUNTRY_META:
                return COUNTRY_META[key]
    return None


def make_logo_filename(title: str, sport: str) -> str:
    norm = re.sub(r"\s+", " ", title).strip().lower()
    digest = hashlib.sha1(f"{sport}:{norm}".encode("utf-8")).hexdigest()[:12]
    slug = re.sub(r"[^a-z0-9]+", "-", norm).strip("-")[:42] or sport
    return f"{sport}-{slug}-{digest}.png"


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

    teams = extract_teams(title)
    m1 = resolve_team(teams[0]) if teams else None
    m2 = resolve_team(teams[1]) if teams else None

    if m1 and m2 and sport in ("cricket", "football", "kabaddi", "tennis", "boxing", "wrestling", "hockey", "basketball"):
        try:
            f1 = fetch_flag(m1[0])
            f2 = fetch_flag(m2[0])
            draw_sport_badge(draw, canvas, size // 2, int(size * 0.21), int(size * 0.72), sport, tournament)

            vs_font = load_bold_font(int(size * 0.062))
            vs_bbox = draw.textbbox((0, 0), "VS", font=vs_font)
            vs_w, vs_h = vs_bbox[2] - vs_bbox[0], vs_bbox[3] - vs_bbox[1]

            gap_vs = int(size * 0.03)
            side_margin = int(size * 0.05)
            flag_w = (size - side_margin * 2 - vs_w - gap_vs * 2) // 2
            flag_h = int(flag_w * 0.65)
            flag_y = int(size * 0.46)

            card1 = make_rounded_flag_with_shadow(f1, flag_w, flag_h)
            card2 = make_rounded_flag_with_shadow(f2, flag_w, flag_h)
            x1 = side_margin
            x2 = side_margin + flag_w + gap_vs * 2 + vs_w
            canvas.paste(card1, (x1 - 24, flag_y - 24), card1)
            canvas.paste(card2, (x2 - 24, flag_y - 24), card2)

            vs_x = side_margin + flag_w + gap_vs
            vs_y = flag_y + (flag_h - vs_h) // 2
            draw.text((vs_x + 2, vs_y + 3), "VS", fill=(10, 18, 36, 170), font=vs_font)
            draw.text((vs_x, vs_y), "VS", fill=(*cfg["pill_text"], 255), font=vs_font)

            label_y = flag_y + flag_h + int(size * 0.05)
            font1, b1 = fit_text_width(draw, m1[1], int(flag_w * 1.15), int(size * 0.052))
            font2, b2 = fit_text_width(draw, m2[1], int(flag_w * 1.15), int(size * 0.052))
            draw.text(((x1 + flag_w // 2) - (b1[2] - b1[0]) / 2, label_y), m1[1], fill=(248, 250, 255, 255), font=font1)
            draw.text(((x2 + flag_w // 2) - (b2[2] - b2[0]) / 2, label_y), m2[1], fill=(248, 250, 255, 255), font=font2)

            out_file.parent.mkdir(parents=True, exist_ok=True)
            canvas.save(out_file)
            return sport
        except Exception:
            pass

    # Square tournament/sport emblem in center
    draw_square_tournament_card(draw, canvas, size // 2, int(size * 0.41), int(size * 0.50), sport, tournament)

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
        return _fetch_bytes(url, timeout=25).decode("utf-8", errors="ignore")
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
