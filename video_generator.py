"""
Auto Video Creator - 9:16 Viral Confession Posts (18s)
======================================================
Style: Blurred paparazzi/event background + white confession card
       + profile pic + blacked name + ultra-gigantic text
       + blue highlighted keywords + blue CTA button
Flow: Prompt -> Image -> 18s 9:16 Video + Free BGM
"""

import os, sys, time, subprocess, json, random, requests
from pathlib import Path
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

# ──── PATHS ───────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent.resolve()
INPUT_DIR  = BASE_DIR / "input_images"
OUTPUT_DIR = BASE_DIR / "videos"
BATCH_DIR  = BASE_DIR / "batch_videos"
MUSIC_DIR  = BASE_DIR / "music"
CACHE_DIR  = BASE_DIR / ".cache"
for d in [INPUT_DIR, OUTPUT_DIR, BATCH_DIR, MUSIC_DIR, CACHE_DIR]:
    d.mkdir(exist_ok=True)

WIDTH, HEIGHT = 1080, 1920
DURATION = 18
FPS = 30
PROMPT_FILE = CACHE_DIR / "last_prompt.txt"
PROMPTS_FILE = BASE_DIR / "prompts.txt"
CARD_M = 36
CARD_PAD = 44
CARD_CY = 80           # top Y: small top margin
CARD_CH = 1760         # card height: ~92% of screen for max text size

# ──── FFMPEG ──────────────────────────────────────────────────────────
def find_ffmpeg():
    import shutil
    for p in ["ffmpeg", os.path.join(os.environ.get("USERPROFILE",""),"ffmpeg_extracted","ffmpeg-7.1-full_build","bin","ffmpeg.exe"),"C:/ffmpeg/bin/ffmpeg.exe"]:
        if not p: continue
        try:
            r = subprocess.run([p, "-version"], capture_output=True, timeout=5)
            if r.returncode == 0: return p
        except: pass
    return shutil.which("ffmpeg")
FFMPEG = find_ffmpeg()

def check_deps():
    if FFMPEG is None:
        print("\n  ERROR: FFmpeg not found! Install: winget install Gyan.FFmpeg")
        sys.exit(1)
    try:
        from PIL import Image
    except:
        print("\n  ERROR: Pillow not installed! pip install Pillow requests")
        sys.exit(1)

# ──── FONT HELPERS ───────────────────────────────────────────────────
def load_font(size, bold=False):
    from PIL import ImageFont
    names = ["arialbd.ttf","verdanabd.ttf","calibrib.ttf"] if bold else ["arial.ttf","verdana.ttf","calibri.ttf"]
    for n in names:
        try: return ImageFont.truetype(f"C:/Windows/Fonts/{n}", size)
        except: pass
    try: return ImageFont.truetype("arial.ttf" if not bold else "arialbd.ttf", size)
    except: return ImageFont.load_default()

def font_h(f):
    try: return f.getbbox("Ag")[3]-f.getbbox("Ag")[1]
    except: return 40

def wrap(draw, text, max_w, font):
    words = text.split(); lines=[]; cur=[]
    for w in words:
        cur.append(w)
        if draw.textlength(" ".join(cur),font=font)>max_w:
            cur.pop(); lines.append(" ".join(cur)); cur=[w]
    if cur: lines.append(" ".join(cur))
    return lines

def parse(text):
    import re
    parts = re.split(r'(\*\*.*?\*\*)', text)
    segs=[]
    for p in parts:
        s=p.strip()
        if not s: continue
        hl = s.startswith('**') and s.endswith('**')
        segs.append({"t":s.replace('**',''), "hl":hl})
    return segs

def _fit_text_to_box(draw, text, max_w, max_h, base=50, min_sz=22, bold=True):
    """Find the largest font size that fills the text box as much as possible."""
    if draw is None:
        from PIL import Image
        img = Image.new("RGB", (max_w, max_h))
        draw = ImageDraw.Draw(img)
    # Start very large and shrink until it fits
    fs = min(200, max(max_h, base * 3))
    best_f = load_font(min_sz, bold=bold)
    while fs >= min_sz:
        f = load_font(fs, bold=bold)
        lines = wrap(draw, text, max_w, f)
        if not lines or len(lines) == 1:
            return f
        lh = font_h(f) + 8
        total_h = len(lines) * lh
        if total_h <= max_h:
            if fs >= best_f.size:
                best_f = f
            return f
        fs -= 2
    return best_f

# ──── BACKGROUND GENERATOR (Flow AI via Together) ─────────────────────
_flow_ai_cache = {}

def _gen_bg_prompt(text):
    """Generate a background prompt from confession text."""
    tl = text.lower()
    if any(w in tl for w in ["nurse","hospital","medical","doctor","patient","fda","clinic","telemetry"]):
        scene = "blurred hospital room interior out of focus patient bed iv drip medical equipment fluorescent ceiling lights dim lighting photography"
    elif any(w in tl for w in ["restaurant","food","cafeteria","meal","chicken","grocery","serving","cook","dining","catering","lunch"]):
        scene = "blurred dark restaurant kitchen interior out of focus stainless steel counters commercial cooking equipment dim warm lighting photography"
    elif any(w in tl for w in ["software","app","screen","data","server","developer","engineer","tech","algorithm","database","code","program"]):
        scene = "blurred dark server room out of focus rows of blinking servers blue glow ambient lighting dark photography"
    elif any(w in tl for w in ["school","child","children","teacher","classroom","student","campus","district"]):
        scene = "blurred school hallway interior out of focus lockers dim school building lighting photography"
    elif any(w in tl for w in ["space","rocket","nasa","aerial","flight","airplane","airport"]):
        scene = "blurred dark airport hangar out of focus aircraft silhouettes dim industrial lighting photography"
    elif any(w in tl for w in ["celebrity","actor","famous","hollywood","oscar","influencer","podcast","streaming","tv"]):
        scene = "blurred dark entertainment studio green screen set dim dramatic lighting out of focus photography"
    elif any(w in tl for w in ["hotel","resort","festival","cruise","travel","vacation","tourism"]):
        scene = "blurred out of focus nighttime waterfront luxury building exterior dark bokeh lights photography"
    elif any(w in tl for w in ["skincare","dermatologist","beauty","cosmetic","serum","lotion"]):
        scene = "blurred dark beauty spa interior out of focus aesthetic treatment room soft lighting photography"
    elif any(w in tl for w in ["animal","dog","shelter","veterinarian","pet"]):
        scene = "blurred dark animal shelter interior out of focus kennel cages dim fluorescent lighting photography"
    elif any(w in tl for w in ["car","traffic","road","driving","highway","truck","driver"]):
        scene = "blurred dark highway at night out of focus car headlights bokeh lights photography"
    else:
        scene = "blurred dark office interior out of focus desks computers dim overhead fluorescent lighting photography"
    return scene


def _pick_input_image():
    """Pick a random .jpeg background from input_images/, excluding generated post/prompt images."""
    import random
    bg_images = list(INPUT_DIR.glob("*.jpeg")) + list(INPUT_DIR.glob("*.jpg")) + list(INPUT_DIR.glob("*.JPG")) + list(INPUT_DIR.glob("*.JPEG"))
    if not bg_images:
        return None
    return str(random.choice(bg_images))

def _load_flow_key():
    try:
        with open(CACHE_DIR / "api_settings.json", "r") as f:
            cfg = json.load(f)
        return cfg.get("flow_key") or cfg.get("together_key") or ""
    except Exception:
        return ""

_bg_rot = 0
_BG_COLORS = [
    # Deep blue noir
    {"bg":"#060A12","colors":[(10,14,35),(8,20,40),(5,25,35),(0,15,42),(12,10,30)]},
    # Dark teal
    {"bg":"#040E0C","colors":[(6,25,20),(4,18,15),(2,30,24),(0,22,18),(3,35,28)]},
    # Dark purple
    {"bg":"#0C0614","colors":[(15,10,35),(20,8,25),(0,5,30),(18,0,28),(8,4,38)]},
    # Dark rose
    {"bg":"#140A10","colors":[(25,10,16),(5,5,28),(35,0,12),(30,10,20),(18,5,8)]},
    # Dark warm amber
    {"bg":"#0E0A04","colors":[(30,20,2),(25,12,5),(15,25,0),(35,15,0),(10,18,2)]},
    # Dark emerald
    {"bg":"#040E06","colors":[(5,30,10),(0,25,15),(2,18,20),(3,35,5),(8,20,2)]},
    # Deep navy
    {"bg":"#05081A","colors":[(10,12,45),(5,8,35),(12,5,50),(0,3,40),(8,15,42)]},
    # Midnight crimson
    {"bg":"#0E0408","colors":[(25,8,10),(30,5,8),(15,0,25),(5,0,30),(35,0,10)]},
]

def _fallback_bg(w, h):
    """Cinematic blurred dark scene background with bokeh and light streaks."""
    from PIL import Image, ImageDraw, ImageFilter
    global _bg_rot
    scheme = _BG_COLORS[_bg_rot % len(_BG_COLORS)]
    _bg_rot += 1
    bg = Image.new("RGB", (w, h), scheme["bg"])
    d = ImageDraw.Draw(bg)
    # Deep atmospheric color patches
    for _ in range(25):
        x,y,r=random.randint(0,w),random.randint(0,h),random.randint(100,450)
        c=random.choice([
            (10,10,30),(15,8,25),(20,8,15),(8,15,20),
            (12,12,25),(8,20,15),(15,10,18),(6,12,22),
            (18,12,25),(10,5,20),(5,15,18)
        ])
        d.ellipse([(x-r,y-r),(x+r,y+r)],fill=c)
    # Beautiful bokeh lights
    for _ in range(60):
        bx,by,br=random.randint(0,w),random.randint(0,h),random.randint(3,25)
        b=random.randint(60,180)
        d.ellipse([(bx-br,by-br),(bx+br,by+br)],fill=(b,b,b))
        # Subtle glow ring around larger bokeh
        if br > 8:
            d.ellipse([(bx-br-3,by-br-3),(bx+br+3,by+br+3)],fill=(b//3,b//3,b//3))
    # Diagonal light streaks
    for _ in range(8):
        x1=random.randint(0,w); y1=random.randint(0,h//3)
        x2=x1+random.randint(-200,200); y2=y1+random.randint(h//3,h)
        alpha=random.randint(10,40)
        d.line([(x1,y1),(x2,y2)],fill=(alpha,alpha,alpha+15),width=random.randint(3,12))
    return bg.filter(ImageFilter.GaussianBlur(20))

def _gen_bg(w, h, prompt=""):
    """Generate background using Together AI Flow, fallback to PIL."""
    key = _load_flow_key()
    if not key:
        print("  Flow AI key not in api_settings.json, using fallback background...")
        return _fallback_bg(w, h)
    return _generate_flow_image(w, h, prompt or "Dark paparazzi camera flash, blurred red carpet event, bokeh lights, atmospheric", key)

def _generate_flow_image(w, h, prompt, key):
    """Call the Together AI Flow API to generate a background image."""
    from PIL import Image
    from io import BytesIO
    cache_key = prompt[:80]
    if cache_key in _flow_ai_cache:
        return Image.open(_flow_ai_cache[cache_key])
    try:
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": "black-forest-labs/FLUX.1-schnell-Free",
            "prompt": prompt,
            "height": h,
            "width": w,
            "steps": 4,
            "n": 1,
        }
        resp = requests.post(
            "https://api.together.xyz/v1/images/generations",
            headers=headers,
            json=payload,
            timeout=60
        )
        if resp.status_code == 200:
            data = resp.json()
            if data.get("data") and len(data["data"]) > 0:
                img_data = data["data"][0]
                if img_data.get("url") and img_data["url"].startswith("http"):
                    dl = requests.get(img_data["url"], timeout=30)
                    if dl.status_code == 200:
                        img = Image.open(BytesIO(dl.content)).convert("RGB")
                        path = str(CACHE_DIR / "flow_bg.png")
                        img.save(path)
                        _flow_ai_cache[cache_key] = path
                        print("  Flow AI background generated!")
                        return img
                if img_data.get("b64_json"):
                    import base64
                    img = Image.open(BytesIO(base64.b64decode(img_data["b64_json"]))).convert("RGB")
                    path = str(CACHE_DIR / "flow_bg.png")
                    img.save(path)
                    _flow_ai_cache[cache_key] = path
                    print("  Flow AI background generated!")
                    return img
        err_text = resp.text[:200] if hasattr(resp, 'text') else ""
        print(f"  Flow API error: {resp.status_code} - {err_text}")
        return _fallback_bg(w, h)
    except Exception as e:
        print(f"  Flow AI exception: {e}")
        return _fallback_bg(w, h)

"""
CARD STYLES: Each video gets a unique visual style.
Style dict: {card_bg, text_color, btn_color, btn_text_color, dark_mode, border_color, overlay}
"""
_STYLES = [
    # Dark confession (classic)
    {"name":"dark","card_bg":"#1A1A1E", "text_color":"#F0F0F0", "accent":"#22C55E",
     "dark_mode":True, "avatar_bg":"#FFFFFF", "avatar_fg":"#B0B0B0"},
    # Twitter light
    {"name":"twitter-light","card_bg":"#FFFFFF", "text_color":"#0F1419", "accent":"#1D9BF0",
     "dark_mode":False, "avatar_bg":"#E7ECF0", "avatar_fg":"#8899A6"},
    # Dark Twitter
    {"name":"twitter-dark","card_bg":"#000000", "text_color":"#E7E9EA", "accent":"#1D9BF0",
     "dark_mode":True, "avatar_bg":"#FFFFFF", "avatar_fg":"#B0B0B0"},
    # Reddit light
    {"name":"reddit-light","card_bg":"#FFFFFF", "text_color":"#1A1A1B", "accent":"#EA4D07",
     "dark_mode":False, "avatar_bg":"#E7ECF0", "avatar_fg":"#8899A6"},
    # Reddit dark
    {"name":"reddit-dark","card_bg":"#1A1A1B", "text_color":"#D7DADC", "accent":"#EA4D07",
     "dark_mode":True, "avatar_bg":"#FFFFFF", "avatar_fg":"#B0B0B0"},
    # Blue corporate / tech
    {"name":"tech-blue","card_bg":"#0D1B2A", "text_color":"#E0E6ED", "accent":"#38BDF8",
     "dark_mode":True, "avatar_bg":"#38BDF8", "avatar_fg":"#0D1B2A"},
    # Amber / golden
    {"name":"amber","card_bg":"#18140D", "text_color":"#E8DCC8", "accent":"#FBBF24",
     "dark_mode":True, "avatar_bg":"#FBBF24", "avatar_fg":"#18140D"},
    # Light green
    {"name":"light-green","card_bg":"#F0FDF4", "text_color":"#14532D", "accent":"#16A34A",
     "dark_mode":False, "avatar_bg":"#16A34A", "avatar_fg":"#F0FDF4"},
    # Purple
    {"name":"purple","card_bg":"#1C1028", "text_color":"#E2D7F3", "accent":"#A855F7",
     "dark_mode":True, "avatar_bg":"#A855F7", "avatar_fg":"#1C1028"},
]

def _hex_to_rgb(h):
    """Convert hex color to RGB tuple."""
    h = h.lstrip('#')
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


# ──── STYLES ────────────────────────────────────────────────────────
"""
Each video gets a unique card style:
  card_bg, text_color, accent, avatar_bg, avatar_fg
All styles use semi-transparent backgrounds so background images show through.
"""
_STYLES = [
    {"name":"all", "card_bg":(0,0,0,128), "text_color":"#FFFFFF", "accent":"#22C55E", "avatar_bg":(255,255,255,200)},
    {"name":"all", "card_bg":(0,0,0,128), "text_color":"#E0F4FF", "accent":"#38BDF8", "avatar_bg":(56,189,248,200)},
    {"name":"all", "card_bg":(0,0,0,128), "text_color":"#F5E8FF", "accent":"#A855F7", "avatar_bg":(168,85,247,200)},
    {"name":"all", "card_bg":(0,0,0,128), "text_color":"#FFE8F0", "accent":"#FB7185", "avatar_bg":(251,113,133,200)},
    {"name":"all", "card_bg":(0,0,0,128), "text_color":"#FFF8E0", "accent":"#FBBF24", "avatar_bg":(251,191,36,200)},
    {"name":"all", "card_bg":(0,0,0,128), "text_color":"#E0FFE8", "accent":"#34D399", "avatar_bg":(52,211,153,200)},
]

def _pick_style():
    if not hasattr(_pick_style, '_idx'): _pick_style._idx = 0
    s = _STYLES[_pick_style._idx % len(_STYLES)]
    _pick_style._idx += 1
    return s


# ──── TEXT WITH HIGHLIGHT BACKGROUNDS ─────────────────────────────
def render_text_bg(draw, text, x, y, max_w, max_y, font, accent, text_color="#FFFFFF", spacing=6):
    """Render text with bold font, highlight backgrounds for **words**, and text glow."""
    if text_color is None: text_color = "#FFFFFF"
    try:
        bold_font = load_font(0, bold=True).font_variant(size=font.size)
    except:
        bold_font = font

    for seg in parse(text):
        for line in wrap(draw, seg['t'], max_w, bold_font if seg['hl'] else font):
            if y + 80 > max_y: break
            bw = draw.textlength(line, font=bold_font if seg['hl'] else font) + 20
            bh = font.size + 18
            if seg['hl']:
                pad = 8
                bx, by_rect = x - pad + 2, y - 4
                try:
                    draw.rounded_rectangle([(bx, by_rect), (bx + bw, by_rect + bh)],
                                           radius=8, fill=accent)
                except:
                    draw.rectangle([(bx, by_rect), (bx + bw, by_rect + bh)], fill=accent)
                draw.text((x, y), line, fill="#FFFFFF", font=bold_font if seg['hl'] else font)
            else:
                # Text outline for readability on any background
                for dx, dy in [(-1,-1),(1,-1),(-1,1),(1,1),(0,-1),(0,1),(-1,0),(1,0)]:
                    draw.text((x + dx, y + dy), line, fill="rgba(0,0,0,140)", font=bold_font if seg['hl'] else font)
                draw.text((x, y), line, fill=text_color, font=bold_font if seg['hl'] else font)
            y += font.size + spacing
    return y


# ──── CARD DRAWING (semi-transparent, big text, modern design) ────
def _draw_card_with_bg(img, text, cx, cy, cw, ch, style=None, highlights=None, accent=None):
    """Draw a modern confession card on an RGBA image with semi-transparent bg."""
    from PIL import Image, ImageDraw
    if style is None: style = _pick_style()
    if accent is not None: style = dict(style); style["accent"] = accent

    accent = style["accent"]
    draw = ImageDraw.Draw(img, 'RGBA')

    # Card: semi-transparent rounded rect with subtle border
    try:
        draw.rounded_rectangle([(cx, cy), (cx + cw, cy + ch)], radius=28, fill=style["card_bg"])
        draw.rounded_rectangle([(cx, cy), (cx + cw, cy + ch)],
                               radius=28, outline="rgba(255,255,255,30)", width=2)
    except:
        draw.rectangle([(cx, cy), (cx + cw, cy + ch)], fill=style["card_bg"])

    ix = cx + CARD_PAD
    tw = cw - CARD_PAD * 2

    # Decorative top bar (colored accent line)
    bar_h = 4
    try:
        draw.rounded_rectangle([(cx + 40, cy), (cx + cw - 40, cy + bar_h)],
                               radius=bar_h, fill=accent)
    except:
        draw.rectangle([(cx + 40, cy), (cx + cw - 40, cy + bar_h)], fill=accent)

    # Avatar circle
    py = cy + 24
    pr = 30
    av_x = cx + cw // 2
    av_fg = _hex_to_rgb(accent)
    try:
        draw.ellipse([(av_x - pr, py), (av_x + pr, py + pr * 2)], fill=style["avatar_bg"])
        # Simple person silhouette
        draw.ellipse([(av_x - 10, py + 10), (av_x + 10, py + 30)], fill=av_fg)
        draw.ellipse([(av_x - 18, py + 28), (av_x + 18, py + 52)], fill=av_fg)
    except:
        draw.rectangle([(av_x - pr, py), (av_x + pr, py + pr * 2)], fill=style["avatar_bg"])

    # BIG body text
    ty = py + pr * 2 + 16
    bot = cy + ch - CARD_PAD - 80
    bf = _fit_text_to_box(None, text, tw, bot - ty, base=95, min_sz=16, bold=True)

    # Wrap highlights with ** markers
    if highlights:
        t_wm = text
        for hl in highlights:
            t_wm = t_wm.replace(hl, f"**{hl}**")
    else:
        t_wm = text

    render_text_bg(draw, t_wm, ix, ty, tw, bot, bf, accent,
                   text_color=style["text_color"], spacing=6)

    # Modern gradient-style button
    by = cy + ch - CARD_PAD - 60
    btn_h = 52
    btn_r = 16
    try:
        # Button glow/shadow
        draw.rounded_rectangle([(ix - 2, by + 4), (ix + tw + 2, by + btn_h + 4)],
                               radius=btn_r, fill="rgba(0,0,0,50)")
        draw.rounded_rectangle([(ix, by), (ix + tw, by + btn_h)],
                               radius=btn_r, fill=accent)
        # Top highlight gradient line
        draw.line([(ix + btn_r + 20, by + 2), (ix + tw - btn_r - 20, by + 2)],
                  fill="rgba(255,255,255,40)", width=2)
    except:
        draw.rectangle([(ix, by), (ix + tw, by + btn_h)], fill=accent)

    try:
        fb = load_font(30, bold=True)
        bwt = draw.textlength("Read Full In Comment", font=fb)
        draw.text((cx + cw / 2 - bwt / 2, by + 11), "Read Full In Comment",
                  fill="#FFFFFF", font=fb)
    except:
        pass

    return accent

# ──── UNIVERSAL POST CREATOR ──────────────────────────────────────────
def _create_post(prompt_data, out_path):
    """Background image + 50% transparent black card + big bold text + highlights."""
    from PIL import Image as PILImage, ImageFilter
    if isinstance(prompt_data, dict):
        confession_text = prompt_data.get("text", "")
        highlights = prompt_data.get("highlights", None)
        accent = prompt_data.get("accent", "#22C55E")
        bg_prompt = prompt_data.get("bg_prompt", "blurred dark interior, dim lighting")
    else:
        confession_text = str(prompt_data)
        highlights = None
        accent = "#22C55E"
        bg_prompt = _gen_bg_prompt(confession_text)
    if not confession_text:
        print("  ERROR: no confession text found")
        return None
    _create_post._last_title = _make_title(confession_text)
    # Use dropped image from input_images/ if available, else generate
    img_path = _pick_input_image()
    if img_path:
        print(f"  Using background: {os.path.basename(img_path)}")
        bg = PILImage.open(img_path).convert("RGB")
        if bg.size != (WIDTH, HEIGHT):
            bg = bg.resize((WIDTH, HEIGHT), PILImage.LANCZOS)
    else:
        print(f"  Generating background image...")
        bg = _gen_bg(WIDTH, HEIGHT, prompt=bg_prompt)
        if bg.mode != "RGB":
            bg = bg.convert("RGB")
        if bg.size != (WIDTH, HEIGHT):
            bg = bg.resize((WIDTH, HEIGHT), PILImage.LANCZOS)
    # Slight blur on background for readability
    bg = bg.filter(ImageFilter.GaussianBlur(3)).convert("RGBA")

    # Draw card overlay on transparent layer
    card = PILImage.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    card_draw = ImageDraw.Draw(card)
    cx, cy, cw, ch = CARD_M, CARD_CY, WIDTH - CARD_M * 2, CARD_CH
    _draw_card_with_bg(card, confession_text, cx, cy, cw, ch, highlights=highlights, accent=accent)

    # Paste card onto background using card's alpha as mask = composite
    bg.paste(card, (0, 0), card)
    # Now bg has the properly flattened card with 50% transparency
    bg.convert("RGB").save(str(out_path), quality=92)
    print(f"  Image: {os.path.getsize(out_path)/1024:.0f}KB")
    return str(out_path)

# All platform aliases use the same confession card style
create_facebook_post = lambda t,s,p: _create_post(t, p)
def create_twitter_post(t,s,p,dark=True): return _create_post(t, p)
def create_reddit_post(t,s,p,sub=""): return _create_post(t, p)
create_threads_post = lambda t,s,p: _create_post(t, p)
create_tiktok_post  = lambda t,s,p: _create_post(t, p)

# ──── TEXT RENDERER ──────────────────────────────────────────────────
def render_text(draw, text, x, y, max_w, max_y, f_head, f_body, f_bold, accent, spacing=8, dark_mode=False, text_color=None):
    ty = y; first = True
    if text_color is None:
        text_color = "#f0f0f0" if dark_mode else "#111"
    for seg in parse(text):
        if ty >= max_y: break
        font = f_head if (first and not seg['hl']) else (f_bold if seg['hl'] else f_body)
        tc = accent if seg['hl'] else text_color
        for line in wrap(draw, seg['t'], max_w, font):
            lh = font_h(font)
            if ty+lh+spacing > max_y: break
            draw.text((x,ty),line,fill=tc,font=font)
            ty += lh+spacing
        first = False

# ──── PLATFORM DETECTION ──────────────────────────────────────────────
def auto_detect_platform(text):
    if isinstance(text, dict):
        text = text.get("text", "")
    tl = text.lower()
    if any(w in tl for w in ["streaming","data engineer","sec","shareholder","wall street"]): return random.choice(["twitter-dark","twitter-light"])
    if any(w in tl for w in ["cosmetics","makeup","blush","chemical burn","toxic dye"]): return random.choice(["reddit","reddit-aw"])
    if any(w in tl for w in ["podcast","true crime","fbi","voice actor","sheriff"]): return "threads"
    if any(w in tl for w in ["crypto","hack","ciso","cyberattack"]): return "twitter-dark"
    if any(w in tl for w in ["charity","tax evasion","irs","hollywood","actor","oscar"]): return "threads"
    if any(w in tl for w in ["delivery","gig worker","driver","tip","food"]): return "facebook"
    if any(w in tl for w in ["festival","island","edm","hostage","private jet"]): return "tiktok"
    if any(w in tl for w in ["sports","steroid","mvp","doping"]): return "twitter-light"
    if any(w in tl for w in ["hoa","towing","parking","neighborhood"]): return "facebook"
    if not hasattr(auto_detect_platform,'_c'): auto_detect_platform._c = 0
    p = ["facebook","twitter","reddit","threads","tiktok"][auto_detect_platform._c % 5]
    auto_detect_platform._c += 1
    return p

def create_post(text, platform=None, out_path=None):
    if platform is None: platform = auto_detect_platform(text)
    fn_map = {"facebook":create_facebook_post,"twitter-dark":create_twitter_post,"twitter-light":create_twitter_post,
              "reddit":create_reddit_post,"reddit-aw":create_reddit_post,"threads":create_threads_post,"tiktok":create_tiktok_post}
    return fn_map.get(platform, _create_post)(text, platform, out_path)

# ──── MUSIC ────────────────────────────────────────────────────────────
_music_files = []
def get_music():
    global _music_files
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    if not _music_files:
        _music_files = []
        for ext in ("*.mp3","*.wav","*.m4a"):
            _music_files.extend(list(MUSIC_DIR.glob(ext)))
    if not _music_files:
        return None
    track = random.choice(_music_files)
    print(f"  Music: {track.name}")
    return str(track)
    try:
        import requests
        r=requests.get("https://cdn.pixabay.com/audio/2022/01/18/audio_d0a13f69d2.mp3",timeout=30)
        if r.status_code==200:
            with open(path,'wb') as f: f.write(r.content)
        return str(path) if path.exists() else None
    except: return None

# ──── VIDEO RENDER ────────────────────────────────────────────────────
def _make_title(text, max_len=60):
    """Extract a short title from confession text."""
    clean = text.replace("**", "").strip()
    if len(clean) <= max_len:
        return clean
    # Find a good break point near max_len
    chunk = clean[:max_len]
    last_space = chunk.rfind(" ")
    if last_space > max_len * 0.5:
        return chunk[:last_space] + "..."
    return chunk + "..."

def _safe_filename(text, max_len=80):
    """Make a filesystem-safe filename from text."""
    import re
    name = text.replace("**", "").strip()
    name = re.sub(r'[\\/*?:"<>|]', "", name)  # remove illegal filename chars
    name = name[:max_len].rstrip(".")
    return name or "video"

def render(img_path, out_path, music=None, title=None):
    scale = f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT}"
    title_filter = ""
    if title:
        escaped = title.replace("'", "\\\\'").replace(":", "\\\\:")
        title_filter = f",drawtext=text='{escaped}':fontfile=C\\:/Windows/Fonts/arialbd.ttf:fontsize=42:fontcolor=white:x=(w-text_w)/2:y=60:box=1:boxcolor=black@0.7:boxborderw=12"
    if music and os.path.exists(music):
        cmd=[FFMPEG,"-y","-loop","1","-i",img_path,"-i",music,"-t",str(DURATION),
             "-filter_complex",f"[0:v]{scale}{title_filter}[v];[1:a]volume=0.25[a]",
             "-map","[v]","-map","[a]","-c:v","libx264","-preset","ultrafast","-crf","18",
             "-r",str(FPS),"-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-movflags","+faststart",out_path]
    else:
        cmd=[FFMPEG,"-y","-loop","1","-i",img_path,"-t",str(DURATION),
             "-vf",f"{scale}{title_filter}",
             "-c:v","libx264","-preset","ultrafast","-crf","18","-r",str(FPS),"-pix_fmt","yuv420p","-movflags","+faststart",out_path]
    r=subprocess.run(cmd,capture_output=True,text=True,timeout=160)
    if r.returncode==0:
        sz=os.path.getsize(out_path)/1024/1024
        print(f"  Done: {Path(out_path).name} ({sz:.1f}MB)"); return True
    # Fallback with audio if primary fails
    if music and os.path.exists(music):
        cmd2=[FFMPEG,"-y","-loop","1","-i",img_path,"-i",music,"-t",str(DURATION),"-vf",f"scale={WIDTH}:{HEIGHT}",
              "-c:v","libx264","-preset","ultrafast","-crf","18","-r",str(FPS),"-pix_fmt","yuv420p",
              "-c:a","aac","-b:a","128k","-shortest",out_path]
        if subprocess.run(cmd2,capture_output=True,text=True,timeout=160).returncode==0:
            print(f"  Done (basic+audio): {Path(out_path).name}"); return True
    cmd3=[FFMPEG,"-y","-loop","1","-i",img_path,"-t",str(DURATION),"-vf",f"scale={WIDTH}:{HEIGHT}",
          "-c:v","libx264","-preset","ultrafast","-crf","18","-r",str(FPS),"-pix_fmt","yuv420p",out_path]
    if subprocess.run(cmd3,capture_output=True,text=True,timeout=160).returncode==0:
        print(f"  Done (basic): {Path(out_path).name}"); return True
    print(f"  Error: {r.stderr[-400:]}"); return False

# ──── PROMPT GENERATION (free, no API) ────────────────────────────────
def ask_claude(count=10, base_prompt=""):
    """Free template-based prompt generator."""
    chars=["a forensic auditor","a senior data analyst","a lead accountant","an investigative reporter",
           "a former compliance officer","the chief financial officer","a whistleblower attorney",
           "an anonymous lab technician","a senior backend engineer","a former operations director",
           "the lead project manager","an internal affairs investigator","a former quality control supervisor"]
    settings=[{"p":"facebook","g":"City Council Watch Group"},{"p":"facebook","g":"Local Parents Network"},
              {"p":"twitter","g":""},{"p":"reddit","g":"r/TrueOffMyChest"},{"p":"reddit-aw","g":"r/antiwork"},
              {"p":"threads","g":""},{"p":"tiktok","g":""}]
    stories=[
        {"e":"the largest HOA management company in the state",
         "h":"they have been embezzling from the community reserve fund for years",
         "r":"**They deliberately raised maintenance fees by 40 percent, diverted funds into private offshore accounts registered to the board president family members, and used emergency reserves for luxury property purchases. This fund was supposed to cover flood repairs and every house in this neighborhood is now uninsured.**",
         "a":"Over 2 million dollars"},
        {"e":"the second largest electric vehicle manufacturer in America",
         "h":"they have been systematically falsifying battery fire safety test data",
         "r":"**Our engineering team identified a critical thermal runaway defect that causes spontaneous combustion at highway speeds six months ago. Instead of a recall, the board ordered us to reprogram the dashboard warning system to blame the driver and suppress all crash data to regulators. Three families have already died in cover-up-related fatalities.**",
         "a":"Over 6 billion in fraudulent stock valuation"},
        {"e":"the school district nutrition program",
         "h":"they have been serving expired and recalled cafeteria food to children for three years",
         "r":"**The superintendent signed a contract with the cheapest supplier ignoring forty health code violations and fourteen recall notices from the FDA. When parents complained they quietly changed the labels and served it anyway. The pediatric ward at the local hospital has seen a two hundred percent increase in food poisoning cases.**",
         "a":"Over 800000 in contracted fraud"},
        {"e":"a major pharmaceutical distributor",
         "h":"they have been knowingly shipping expired prescription medications to rural hospitals",
         "r":"**Instead of destroying three million expired units of critical heart medication, senior leadership ordered us to relabel the expiration dates and ship them to underserved hospitals least likely to test the potency. I watched the warehouse team remove old labels and print new ones with extended dates. Patients in six states are unknowingly taking medication that lost all therapeutic effectiveness.**",
         "a":"Over 12 million in expired product fraud"},
        {"e":"the largest home construction builder in the region",
         "h":"they have been secretly using substandard materials that fail every safety code",
         "r":"**Every new house in the Riverside development was built with cheaper concrete, recycled rebar from scrap yards, and electrical wiring that has not passed national safety certification since twenty nineteen. Quality assurance reports were forged to show passing grades and city inspectors were bribed with free luxury condos. When the next earthquake hits those houses are going to collapse.**",
         "a":"Over 45 million in fraudulent construction contracts"},
        {"e":"a nationwide water filtration company",
         "h":"we sell filters that do not actually remove the contaminants they claim to eliminate",
         "r":"**Internal lab tests prove our flagship filter removes less than ten percent of lead and bacteria while we advertise ninety nine percent purification and charge families premium prices. When I presented real test data to the VP he told me to delete the files and threatened my employment. Millions of families drink unsafe water paying us hundreds for false protection.**",
         "a":"Over 50 million in filter sales fraud"},
        {"e":"the largest online weight loss program in North America",
         "h":"the celebrity spokesperson achieved her results through a banned prescription medication",
         "r":"**The entire marketing campaign was built on the lie that she achieved her transformation through the meal plans and exercise program. In reality she has been receiving weekly injections of a dangerous unregulated appetite suppressant from a private clinic on the Swiss border. The company pays for her clinic visits to maintain the fraudulent public health facade. Thousands of teenagers use this product believing the impossible results are real.**",
         "a":"Over 30 million in deceptive advertising"},
        {"e":"a popular children streaming network",
         "h":"we collect children voice data without parental consent using built-in microphones",
         "r":"**Every smart device ships with a dormant voice recording application that activates when a child watches content. We sell their conversations and personal information to advertising companies in countries with no privacy regulations. The parental consent screen is legal fiction because recording starts before a parent can opt out. The entire FTC compliance team was deliberately bypassed.**",
         "a":"Over 15 million in illegal data sales"},
        {"e":"a viral luxury travel booking platform",
         "h":"the dream vacations advertised do not actually exist",
         "r":"**Every stunning resort photo on the website was stolen from hotels we have no partnership with. Customers pay four hundred dollar deposits for a seven day stay and there is no booking, no reservation, and no customer service department. When people arrive the hotel has never heard of them. We blame a booking partner and refuse every refund while posting fabricated apology videos.**",
         "a":"Over 3 million in deposit theft"},
        {"e":"a highly publicized disaster relief charity",
         "h":"less than two percent of donations actually reach the victims listed on our website",
         "r":"**The heartfelt photos of families receiving aid are paid actors hired to stage distribution events in empty parking lots. Real donation money goes to shell companies owned by the founders that purchase fleet vehicles and luxury properties. We hired a disaster relief logistics expert from the red cross just to learn how to stage convincing photos. Every viral video of us helping families is staged.**",
         "a":"Over eight million in stolen charitable donations"},
        {"e":"one of the largest nursing home chains in the country",
         "h":"the chain deliberately understaffs facilities to dangerous levels and falsifies care records",
         "r":"**Corporate headquarters set an annual healthcare spending cap of two hundred dollars per inmate and ordered every facility to cut nursing staff by thirty percent to improve profit margins. When inspectors visit we create temporary schedules with borrowed staff from neighboring facilities just to pass the paperwork audit. The real ratios sometimes leave one nurse responsible for over forty residents. In eighteen months preventable patient incidents have increased by four hundred percent.**",
         "a":"Over 18 million in fraudulently retained eldercare funding"},
        {"e":"a major national airline",
         "h":"we have been quietly operating flights with planes that skipped mandatory federal safety inspections",
         "r":"**We faked the digital maintenance logs on forty three planes past their required heavy maintenance checks due to a cost-cutting directive from the VP of operations. The software team changed date codes in the backend database to silently extend deadlines. Pilots see false clear certificates. Two planes currently flying passengers skipped the engine crack detection test entirely and the crash investigation will prove it.**",
         "a":"Over 90 million saved in skipped inspections"},
        {"e":"a viral at-home teeth whitening company",
         "h":"the product advertised as dentist approved is burning peoples gums",
         "r":"**The original formula that passed safety certification contained an expensive enamel protection compound. The CEO removed it to cut costs by seventy percent knowing people would suffer chemical burns. The dental board approval stamp was obtained by submitting the original formula for testing and then secretly manufacturing the cheap dangerous version. The viral video of a woman crying about her burned mouth after using the product is one hundred percent accurate.**",
         "a":"Over 12 million in unsafe product sales"},
        {"e":"a massive Silicon Valley fintech startup",
         "h":"the 800 million dollar crypto hack was an inside job",
         "r":"**The CEO personally drained customer accounts to pay off his own stock market debts then ordered the cybersecurity team to fabricate evidence of a sophisticated external cyberattack. He wanted the insurance payout to cover his personal losses. The transaction ledgers prove everything and the entire security team witnessed the fund transfer happen from inside the server room. The foreign syndicate story went to three major newspapers before the SEC could stop it.**",
         "a":"Over 800 million in inside job theft"},
        {"e":"the largest professional sports league",
         "h":"the entire clean testing system is a multi-billion dollar illusion",
         "r":"**Three weeks ago the league biggest star MVP failed a comprehensive blood test for highly illegal synthetic performance-enhancing peptides. If the test went public it would destroy billions in broadcasting contracts and merchandise sales. The league commissioner personally flew to the anti-doping facility, handed the lab director a 5 million dollar offshore wire transfer, and ordered all blood samples destroyed. The MVP is playing in the championship tonight fueled by illegal black-market chemistry.**",
         "a":"Over 5 million in bribery and cover-up"},
        {"e":"a beloved Oscar-winning actor charity foundation",
         "h":"it is the most elaborate tax evasion scheme in Hollywood history",
         "r":"**Last year the foundation received over 50 million in donations from working-class fans and not a single school has been built. He uses the charity as a personal slush fund, classifying his private jet fuel, luxury European vacations, and massive estate renovations as charitable operational expenses. Less than one percent of the money goes to the children and the IRS investigators already have the unredacted financial ledgers.**",
         "a":"Over 50 million in charitable tax fraud"},
        {"e":"the largest pet food brand in America",
         "h":"our premium organic dog food was made from rendering plant waste unfit for consumption",
         "r":"**The manufacturing plant substituted human grade organic ingredients with rejected slaughterhouse waste and contaminated carcasses from animal shelters. The premium price and beautiful packaging were deliberately designed to hide the disgusting truth from three million pet owners who trusted the brand. When veterinarians began reporting organ failures and blood test anomalies in dogs the executive team hired a PR firm to discredit the studies instead of issuing a recall.**",
         "a":"Over 35 million in false premium pet food sales"},
        {"e":"a major national food chain",
         "h":"we have been knowingly selling products containing undeclared dangerous allergens",
         "r":"**The manufacturing line shares equipment with facilities processing the top eight allergens but the labeling department was instructed to remove warning labels because the FDA compliance team was deliberately bypassed. When families experienced severe allergic reactions quality assurance documented forty seven separate hospitalizations and the CEO ordered the reports destroyed. Hundreds of families are still unknowingly purchasing products that could kill their children with one bite.**",
         "a":"Over 80 million in unlabeled product sales"},
        {"e":"a popular meal kit delivery service",
         "h":"ingredients that caused mass food illness outbreaks have been quietly shipped to customers for over a year",
         "r":"**The warehouse temperature monitoring system has been logging false readings for sixteen months. Sensors report refrigerated inventory as safely stored when the actual warehouse has been sitting at room temperatures allowing rapid bacteria growth. When customers reported getting violently sick the customer service department was instructed to blame improper home cooking instead of recalling a single order. The food safety violations alone would shut down every distribution center in the country.**",
         "a":"Over 40 million in fraudulent meal sales"},
        {"e":"a highly popular online language learning platform",
         "h":"the AI tutor everyone swears by is actually just scripted responses that do not work",
         "r":"**The AI language assessment tool that charges fifty dollars per month was personally promoted by several A-list celebrities and does not actually evaluate pronunciation or grammar. It runs randomized encouragement algorithms that tell users they are making progress regardless of what they input because the engineering team was told it was cheaper to fake the AI than to actually develop it. The adaptive learning algorithm shuffles the same basic vocabulary sets.**",
         "a":"Over 70 million in fake AI subscription revenue"},
        {"e":"a private prison healthcare contractor",
         "h":"medical emergency calls are systematically ignored to keep healthcare costs below budget",
         "r":"**Corporate set an annual healthcare spending cap of two hundred dollars per inmate and instructed the nursing staff to triage every single medical complaint with basic over-the-counter painkillers regardless of severity. When inmates experience heart attack symptoms or diabetic emergencies we are told to fill out a request form and wait thirty days for a doctor visit that never happens. Three inmates have died from entirely treatable conditions this year alone.**",
         "a":"Over 8 million in unfulfilled healthcare contracts"},
        {"e":"a major nationwide trucking company",
         "h":"we force drivers to exceed federal hours limits with falsified electronic logging systems",
         "r":"**The government mandated rest break system has been remotely bypassed by the dispatch team using a hidden override code from the regional operations manager. We programmed the system to add fake rest periods while drivers continue driving on the Interstate. Three crashes this year involved drivers awake for sixteen consecutive hours and the company saved millions in avoided delays and fines while risking thousands of lives on public highways.**",
         "a":"Over 7 million in falsified safety compliance fraud"},
        {"e":"a luxury EDM music festival organizer",
         "h":"tickets cost ten thousand dollars but there is zero infrastructure on the island",
         "r":"**The organizer spent the entire forty million dollar budget on private jets and superyachts for himself. There is no plumbing, no drinking water, and the luxury villas are literal disaster relief tents left over from a hurricane. The local militia has blockaded the airport demanding ransom money and the organizer fled to Switzerland via private helicopter three hours ago. If you fly there you will be stranded in an international hostage situation.**",
         "a":"Over 40 million in festival scam proceeds"},
        {"e":"a top food delivery app in America",
         "h":"millions of customers tip their drivers but the company steals it through a hidden algorithm",
         "r":"**The executive board deployed a shadow algorithm called Dynamic Compensation Adjuster. When a customer leaves a large tip through the checkout portal the algorithm automatically lowers the driver base pay for that delivery by the exact same amount. The company is quietly pocketing hundreds of millions of dollars in stolen digital tips to artificially inflate quarterly earnings reports before the upcoming IPO. The drivers are making nothing and always tip in physical cash.**",
         "a":"Over 300 million in stolen driver tips"},
        {"e":"one of the top three national grocery chains",
         "h":"they have been swapping expiration date labels on thousands of perishable products",
         "r":"**Store managers in over six hundred locations were instructed through encrypted internal messaging to extend the sell-by dates on dairy, meat, and prepared foods by up to two weeks. When health inspectors found evidence of systematic relabeling the district supervisor ordered all affected inventory moved to neighboring state markets where the same labels would not be recognized. Customers are consuming products that spoiled days ago and the hospital data from food-related illness spikes proves the connection.**",
         "a":"Over 120 million in expired grocery product fraud"},
    ]
    generated=[]; used=set()
    for i in range(count):
        idx=i%len(stories)
        while idx in used: idx=(idx+1)%len(stories)
        used.add(idx); s=stories[idx]
        ch=random.choice(chars); st=settings[i%len(settings)]
        intros={"facebook":f"Posting to {st['g']}: ","twitter":f"To everyone listening: ",
                "reddit":f"To the {st['g']} community: ","reddit-aw":f"For the {st['g']} subreddit: ",
                "threads":f"I have to share this before I get silenced: ","tiktok":f"Listen carefully: "}
        intro=intros.get(st["p"],"")
        generated.append(f"{intro}I work for {s['e']} and {s['h']}. {s['r']} {s['a']} has been stolen.")
    return generated

# ──── BUILT-IN PROMPTS (from user's 9 examples) ──────────────────────
BUILTIN=['To everyone in the gated Lakeview Estates community: You all think it is just bad luck that your guests are having their cars towed from visitor parking. **I am a forensic auditor.** I pulled the public business records. **Our HOA President Robert is the silent 100 percent majority owner** of that towing corporation. He deliberately obscured the street signs to create an illegal entrapment scheme. **He is personally pocketing the 400 dollar cash fees** every time one of our guests is towed. **He has stolen over 300000 from our families this year.** I called the state attorney general.',
'I am a senior data engineer for the biggest streaming platform. The media reports our new 300 million dollar show broke every record. But it is a complete lie. **It is a spectacular fabricated lie.** The completion rate is less than four percent. To save the executives from a shareholder revolt, **they ordered my team to rewrite the backend analytics algorithm.** If a user auto-plays the trailer for three seconds, we log it as a completed series view. **We are lying to the creators, the advertisers, and Wall Street.** I leak the real dashboards to the SEC tomorrow.',
'I am the lead quality assurance chemist for a billion dollar cosmetics empire founded by a massive A-list pop star. **Here is the terrifying truth.** To cut manufacturing costs by 80 percent, the CEO secretly outsourced production to an unregulated chemical plant in Eastern Europe. **The reason the blush is so pigmented is because it contains industrial grade toxic red dye strictly used for manufacturing automotive paint.** It causes severe chemical burns and localized nerve damage. **The legal team is quietly settling dozens of disfigurement lawsuits under NDAs** while claiming the product is safe.',
'I am a senior lab technician for the anti-doping agency contracted by the largest professional sports league. **The entire clean testing system is a multi-billion dollar illusion.** Three weeks ago the league biggest MVP failed a blood test for synthetic performance-enhancing peptides. If public it would destroy billions in contracts. **The league commissioner personally flew to our facility, handed our lab director a 5 million dollar offshore wire transfer, and ordered us to incinerate the blood samples and falsify the database.** The MVP plays tonight fueled by illegal black-market chemistry.',
'I am the former financial controller for the global charity foundation run by a beloved Oscar-winning actor. The public adores him for building schools. **It is the most elaborate tax evasion scheme in Hollywood history.** Last year the foundation received over 50 million in donations. **Not a single school has been built.** He uses the charity as a personal slush fund, classifying his private jet fuel and luxury vacations as charitable expenses. **Less than one percent of the money goes to the children.** I printed the unredacted ledgers and I am walking into the IRS right now.',
'I am the CISO for a massive Silicon Valley fintech startup. **The 800 million dollar crypto hack was an inside job.** Our 28-year-old CEO personally drained customer accounts to pay off personal stock market debts. **He ordered me to fabricate evidence that a foreign syndicate was responsible for the sophisticated cyberattack.** He wanted the insurance payout to cover personal losses. The transaction ledgers prove everything and I handed them to the SEC this morning.',
'I am a senior backend developer for one of the top food delivery apps in America. For the last year, **millions of customers have generously tipped their drivers through our checkout portal.** The executive board ordered us to deploy a hidden algorithm. **When a customer leaves a large tip, the algorithm automatically lowers the driver base pay by the exact same amount.** The company is quietly pocketing hundreds of millions in stolen digital tips to inflate earnings before their IPO. The drivers make nothing. Always tip in cash.',
'I am the lead logistics coordinator for the luxury EDM festival on a remote private island. Tickets cost 10000 dollars and top influencers promised luxury. **Dont get on your flights. It is a catastrophic dangerous scam.** The 25-year-old organizer spent the entire 40 million budget on superyachts and drugs. **There is zero infrastructure on the island. There is no plumbing, no drinking water, and the villas are hurricane relief tents.** The local militia blockaded the airport demanding ransom. The organizer fled to Switzerland via helicopter. If you fly there you will be stranded.',
'I am the lead audio producer for the number-one true crime podcast on the charts. The host is praised as a brilliant investigative journalist for supposedly uncovering a police cover-up in a 30-year-old murder case. **It is a complete malicious fraud.** She has not investigated a single thing. When the evidence did not fit her dramatic narrative, **she paid a struggling voice actor 500 dollars to record a fake incriminating anonymous tip call in our studio.** She deliberately framed an innocent elderly man to secure a 15 million dollar streaming network deal. I have the unedited outtakes and I am sending them to the FBI tonight.']

# ──── WORKFLOW ───────────────────────────────────────────────────────
_platform_rot=0
def make_video(prompt_text, output_dir=None):
    if not output_dir: output_dir=OUTPUT_DIR
    output_dir.mkdir(exist_ok=True); ts=int(time.time()*1000)
    platforms=["facebook","twitter-dark","reddit","threads","tiktok","twitter-light","reddit-aw"]
    platform=platforms[_platform_rot%len(platforms)]; _plat_rot_add(1)
    img=str(INPUT_DIR/f"post_{ts}.png")
    print(f"  Platform: {platform.upper()}"); print(f"  Creating confession card image...")
    create_post(prompt_text, platform, Path(img)); music=get_music()
    title = _create_post._last_title
    out=str(output_dir/f"video_{ts}.mp4"); print(f"  Rendering 18s 9:16 video...")
    render(img, out, music, title); return out

def _plat_rot_add(v): global _platform_rot; _platform_rot+=v

def make_single(pt):
    print(f"\n  [1/3] Creating confession card image..."); print(f"  [2/3] Getting background music..."); print(f"  [3/3] Rendering 18s 9:16 video...")
    r=make_video(pt)
    if r: print(f"\n  Saved: {r}")

def make_batch(count=10, bp=""):
    BATCH_DIR.mkdir(exist_ok=True); ts=datetime.now().strftime("%Y%m%d_%H%M%S")
    bo=BATCH_DIR/f"batch_{ts}"; bo.mkdir(exist_ok=True)
    print(f"\n  Generating {count} viral prompts...")
    prompts=ask_claude(count,bp)
    if not prompts:
        print("  Using built-in prompts..."); prompts=BUILTIN[:count]
        if len(prompts)<count: prompts.extend(BUILTIN*(count-len(prompts))); prompts=prompts[:count]
    print(f"  Got {len(prompts)} prompts!\n"); music=get_music()
    platforms=["facebook","twitter-dark","reddit","threads","tiktok","twitter-light","reddit-aw"]
    for i,p in enumerate(prompts):
        platform=platforms[(i+_platform_rot)%len(platforms)]; _plat_rot_add(1)
        print(f"\n  [{i+1}/{count}] [{platform.upper()}] {p[:70]}...")
        create_post(p, platform, Path(img:=str(INPUT_DIR/f"post_{int(time.time()*1000)+i}.png")))
        title = _safe_filename(_create_post._last_title)
        out = str(bo / f"{title}.mp4")
        render(img, out, music, _create_post._last_title)
    print(f"\n  {'='*55}"); print(f"  All {len(prompts)} videos saved: {bo}"); print(f"  {'='*55}")

def save_prompt(p): PROMPT_FILE.write_text(p)
def load_prompt(): return PROMPT_FILE.read_text().strip() if PROMPT_FILE.exists() else ""

def load_prompts_from_file():
    """Read prompts from prompts.txt, extract confession text from full descriptions."""
    if not PROMPTS_FILE.exists():
        print(f"  File not found: {PROMPTS_FILE}")
        return []
    text = PROMPTS_FILE.read_text().strip()
    if not text:
        print("  prompts.txt is empty!")
        return []
    import re
    prompt_blocks = re.split(r'\n\s*\n', text)
    results = []
    for block in prompt_blocks:
        block = block.strip()
        if not block:
            continue
        # Extract confession text after "reading:" or "reading: "..."
        m = re.search(r'reading:\s*"(.*?)\s*"', block, re.DOTALL)
        confession_text = m.group(1).strip() if m else block

        # Extract highlighted phrases: The words "X" and "Y" are highlighted
        hl = re.findall(r'The words\s+"([^"]+)"\s+(?:and|or)\s+"([^"]+)"\s+are highlighted', block)
        highlights = [h for pair in hl for h in pair] if hl else []
        if not highlights:
            hl2 = re.search(r'The words?\s+"([^"]+)"\s+is highlighted?', block)
            if hl2:
                highlights = [hl2.group(1)]

        # Extract accent color
        accent_map = {
            "twitter blue": "#1D9BF0", "reddit orange": "#FF4500",
            "facebook blue": "#1877F2", "neon pink": "#FF1493",
            "yellow": "#FBBF24", "green": "#22C55E",
        }
        accent = "#22C55E"  # default green
        block_lower = block.lower()
        for label, color in accent_map.items():
            if label in block_lower:
                accent = color
                break

        # Build AI background prompt from keywords
        scene_map = [
            (["nurse","hospital","medical","doctor","patient"], "blurred hospital interior, out of focus patient bed, iv drip, medical equipment, dim fluorescent lighting"),
            (["restaurant","food","cafeteria","meal","chicken","grocery","cooking"], "blurred dark commercial kitchen, out of focus stainless counters, cooking equipment, dim warm lighting"),
            (["software","app","screen","data","server","developer","engineer","algorithm"], "blurred dark server room, out of focus blinking servers, blue ambient glow, dim lighting"),
            (["school","child","children","teacher","classroom"], "blurred school hallway, out of focus lockers, dim school building interior lighting"),
            (["space","rocket","nasa","aerial"], "blurred dark airport hangar, out of focus aircraft silhouettes, dim industrial lighting"),
            (["celebrity","actor","hollywood","influencer","podcast","streaming","tv"], "blurred dark entertainment studio, out of focus, dim dramatic lighting"),
            (["hotel","resort","festival","cruise","travel"], "blurred dark nighttime waterfront, luxury building exterior, bokeh lights"),
            (["skincare","dermatologist","beauty","cosmetic"], "blurred dark beauty spa interior, out of focus treatment room, soft lighting"),
            (["animal","dog","shelter","veterinarian","pet"], "blurred dark animal room, out of focus cages, dim lighting"),
        ]
        bg_desc = "blurred dark office interior, out of focus desks, dim overhead lighting"
        for keywords, scene in scene_map:
            if any(kw in block_lower for kw in keywords):
                bg_desc = scene
                break

        results.append({
            "text": confession_text,
            "highlights": highlights,
            "accent": accent,
            "bg_prompt": bg_desc,
            "raw": block,
        })
    return results

def make_prompts_batch(output_dir=None):
    """Generate videos from all prompts in prompts.txt, one by one."""
    if not output_dir: output_dir = BATCH_DIR
    BATCH_DIR.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    bo = BATCH_DIR / f"batch_{ts}"
    bo.mkdir(exist_ok=True)
    platforms = ["facebook","twitter-dark","reddit","threads","tiktok","twitter-light","reddit-aw"]
    prompts = load_prompts_from_file()
    if not prompts:
        print("  No prompts found in prompts.txt!")
        return
    print(f"\n  Found {len(prompts)} prompts in prompts.txt\n")
    for i, p in enumerate(prompts):
        platform = platforms[(i + _platform_rot) % len(platforms)]
        _plat_rot_add(1)
        img = str(INPUT_DIR / f"prompt_{i+1:02d}.png")
        confession = p.get("text", "")[:60]
        music = get_music()
        print(f"\n  [{i+1}/{len(prompts)}] [{platform.upper()}] {confession}...")
        # Call _create_post directly with the parsed dict
        _create_post(p, Path(img))
        title = _safe_filename(_create_post._last_title)
        out = str(bo / f"{title}.mp4")
        render(img, out, music, _create_post._last_title)
    print(f"\n  {'='*55}")
    print(f"  All {len(prompts)} videos saved: {bo}")
    print(f"  {'='*55}")

# ──── INTERACTIVE ────────────────────────────────────────────────────
def main():
    check_deps()
    # Auto-detect prompts.txt and run immediately
    prompts_file = BASE_DIR / "prompts.txt"
    if prompts_file.exists():
        ptext = prompts_file.read_text().strip()
        if ptext:
            print(f"\n  Found prompts.txt ({ptext.count(chr(10))+1} prompts detected)")
            print(f"  Starting auto-generation...\n")
            make_prompts_batch()
            print(f"\n  Done! Press ENTER for interactive mode, or type 'exit' to quit.\n")
            while True:
                try: ui=input("  > ").strip()
                except (EOFError,KeyboardInterrupt): print(f"\n  Bye!"); break
                if not ui: continue
                if ui.lower() in ("exit","quit","q"): print("  Bye!"); break
                if ui.lower() == "prompts":
                    make_prompts_batch()
                elif "more" in ui.lower():
                    parts=ui.lower().split(); num=10
                    for p in parts:
                        if p.isdigit(): num=int(p); break
                    old=load_prompt()
                    if not old: print("  No previous prompt. Paste a prompt first!")
                    else: make_batch(num, old)
                else:
                    save_prompt(ui); make_single(ui)
            return
    # No prompts.txt, interactive mode
    print(f"\n  {'='*55}")
    print(f"  Auto Video Creator - 9:16 Viral Confession Posts (18s)")
    print(f"  {'='*55}")
    print(f"\n  Paste a prompt  -> 1 video in videos/")
    print(f"  Type 'prompts'  -> auto-generate from prompts.txt (all prompts, one by one)")
    print(f"  Type '10 more'  -> 10 viral confession videos in batch_videos/")
    print(f"  Type 'exit'     -> quit\n")
    while True:
        try: ui=input("  > ").strip()
        except (EOFError,KeyboardInterrupt): print(f"\n  Bye!"); break
        if not ui: continue
        if ui.lower() in ("exit","quit","q"): print("  Bye!"); break
        if ui.lower() == "prompts":
            make_prompts_batch()
        elif "more" in ui.lower():
            parts=ui.lower().split(); num=10
            for p in parts:
                if p.isdigit(): num=int(p); break
            old=load_prompt()
            if not old: print("  No previous prompt. Paste a prompt first!")
            else: make_batch(num, old)
        else:
            save_prompt(ui); make_single(ui)

if __name__ == "__main__":
    main()
