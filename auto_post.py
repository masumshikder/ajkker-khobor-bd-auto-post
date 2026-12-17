import os
import sys
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from io import BytesIO
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageOps
TEMPLATE_PATH = "template_blue.png"
FONT_PATH = "HindSiliguri-Bold.ttf"
FALLBACK_FONT_PATH = "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
FB_PAGE_ID = os.environ.get("FB_PAGE_ID")
FB_ACCESS_TOKEN = os.environ.get("FB_ACCESS_TOKEN")
INPUT_TITLE = os.environ.get("INPUT_TITLE", "")
INPUT_URL = os.environ.get("INPUT_URL", "")
INPUT_IMAGE = os.environ.get("INPUT_IMAGE", "")


def get_session():
    s = requests.Session()
    retries = Retry(total=3, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504])
    s.mount("https://", HTTPAdapter(max_retries=retries))
    s.mount("http://", HTTPAdapter(max_retries=retries))
    s.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "bn-BD,bn;q=0.9,en-US;q=0.8,en;q=0.7",
        "Connection": "keep-alive"
    })
    return s


def get_bengali_date():
    en_to_bn = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
    months = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]
    now = datetime.now()
    return f"{str(now.day).translate(en_to_bn)} {months[now.month - 1]}, {str(now.year).translate(en_to_bn)}"


def load_font(size):
    for p in [FONT_PATH, FALLBACK_FONT_PATH]:
        if os.path.exists(p) and os.path.getsize(p) > 10000:
            return ImageFont.truetype(p, size)
    raise FileNotFoundError(f"Could not find a Bengali font at {FONT_PATH} or {FALLBACK_FONT_PATH}")


def wrap_text(text, font, max_width, draw):
    words = text.split()
    lines, current_line = [], ""
    for word in words:
        test_line = f"{current_line} {word}".strip()
        bbox = draw.textbbox((0, 0), test_line, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current_line = test_line
        else:
            if current_line: lines.append(current_line)
            current_line = word
    if current_line: lines.append(current_line)
    return lines[:3]


def generate_photocard(title, image_url, session, output_path="photocard.jpg"):
    base = Image.open(TEMPLATE_PATH).convert("RGBA").resize((1080, 1350), Image.Resampling.LANCZOS)
    icon_crop = base.crop((115, 225, 235, 345))
    box_x, box_y, box_w, box_h = 96, 207, 888, 526
    if image_url:
        resp = session.get(image_url, headers={"User-Agent": USER_AGENT}, timeout=30)
        resp.raise_for_status()
        news_img = Image.open(BytesIO(resp.content)).convert("RGBA")
        news_img = ImageOps.fit(news_img, (box_w, box_h), method=Image.Resampling.LANCZOS)
        mask = Image.new("L", (box_w, box_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, box_w, box_h), radius=24, fill=255)
        base.paste(news_img, (box_x, box_y), mask)
    base.paste(icon_crop, (115, 225), icon_crop)
    draw = ImageDraw.Draw(base)
    draw.text((138, 108), get_bengali_date(), font=load_font(25), fill="#FFFFFF")
    title_font = load_font(56)
    lines = wrap_text(title, title_font, 860, draw)
    y_text = 805
    for line in lines:
        draw.text((122, y_text), line, font=title_font, fill="#FACC15")
        y_text += 72
    base.convert("RGB").save(output_path, "JPEG", quality=95)
    return output_path


def post_to_facebook(image_path, title, article_url):
    fb_base = "https://graph.facebook" + ".com/v21.0"
    caption = f"{title}\n\nবিস্তারিত পড়ুন প্রথম কমেন্টের লিংকে 👇"
    with open(image_path, "rb") as img:
        response = requests.post(
            f"{fb_base}/{FB_PAGE_ID}/photos",
            data={"caption": caption, "access_token": FB_ACCESS_TOKEN},
            files={"source": img},
            timeout=30
        )
    response.raise_for_status()
    res = response.json()
    post_id = res.get("post_id") or res.get("id")
    if not post_id:
        raise Exception(f"Facebook API Error: {res}")
    comment_response = requests.post(
        f"{fb_base}/{post_id}/comments",
        data={"message": f"বিস্তারিত সংবাদ: {article_url}", "access_token": FB_ACCESS_TOKEN},
        timeout=20
    )
    comment_response.raise_for_status()
    print("SUCCESS! Posted to Facebook:", title)


if __name__ == "__main__":
    title = INPUT_TITLE.strip()
    article_url = INPUT_URL.strip()
    if not title or not article_url:
        print("INPUT_TITLE and INPUT_URL are required; skipping Facebook post.")
        sys.exit(0)

    card = generate_photocard(title, INPUT_IMAGE.strip(), get_session())
    post_to_facebook(card, title, article_url)
