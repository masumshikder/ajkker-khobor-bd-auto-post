import os
import re
import requests
import feedparser
from io import BytesIO
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageOps
SITE_URL = "https://ajkerkhoborbd.com"
RSS_URL = f"{SITE_URL}/rss"
TEMPLATE_PATH = "template_blue.png"
FONT_BOLD = "HindSiliguri-Bold.ttf"
STATE_FILE = "last_post.txt"
FB_PAGE_ID = os.environ.get("FB_PAGE_ID")
FB_ACCESS_TOKEN = os.environ.get("FB_ACCESS_TOKEN")
def get_bengali_date():
    en_to_bn = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
    months = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]
    now = datetime.now()
    return f"{str(now.day).translate(en_to_bn)} {months[now.month - 1]}, {str(now.year).translate(en_to_bn)}"
def load_font(path, size):
    for p in [path, f"fonts/{path}", "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()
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
def generate_photocard(title, image_url, output_path="output_card.jpg"):
    base = Image.open(TEMPLATE_PATH).convert("RGBA").resize((1080, 1350), Image.Resampling.LANCZOS)
    icon_crop = base.crop((115, 225, 235, 345))
    resp = requests.get(image_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
    news_img = Image.open(BytesIO(resp.content)).convert("RGBA")
    box_x, box_y, box_w, box_h = 96, 207, 888, 526
    news_img = ImageOps.fit(news_img, (box_w, box_h), method=Image.Resampling.LANCZOS)
    mask = Image.new("L", (box_w, box_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, box_w, box_h), radius=24, fill=255)
    base.paste(news_img, (box_x, box_y), mask)
    base.paste(icon_crop, (115, 225), icon_crop)
    draw = ImageDraw.Draw(base)
    draw.text((138, 108), get_bengali_date(), font=load_font(FONT_BOLD, 25), fill="#FFFFFF")
    title_font = load_font(FONT_BOLD, 56)
    lines = wrap_text(title, title_font, 860, draw)
    y_text = 805 if len(lines) == 3 else (835 if len(lines) == 2 else 870)
    for line in lines:
        draw.text((122, y_text), line, font=title_font, fill="#FACC15")
        y_text += 72
    base.convert("RGB").save(output_path, "JPEG", quality=95)
    return output_path
def fetch_latest_article():
    env_title = os.environ.get("INPUT_TITLE", "").strip()
    env_url = os.environ.get("INPUT_URL", "").strip()
    env_img = os.environ.get("INPUT_IMAGE", "").strip()
    if env_title and env_url and env_img:
        return {"title": env_title, "link": env_url, "image": env_img}
    feed = feedparser.parse(RSS_URL)
    posted_urls = set()
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            posted_urls = set(line.strip() for line in f if line.strip())
    for entry in feed.entries:
        link = entry.link.strip()
        if link in posted_urls: continue
        try:
            page = requests.get(link, headers={"User-Agent": "Mozilla/5.0"}, timeout=15).text
            og_match = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', page) or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', page)
            if og_match:
                img_url = og_match.group(1)
                if "1762782987" not in img_url and "creativesoft" not in img_url:
                    return {"title": entry.title.strip(), "link": link, "image": img_url}
        except Exception as e:
            print(f"Error: {e}")
    return None
def post_to_facebook(image_path, title, article_url):
    post_url = f"https://facebook.com{FB_PAGE_ID}/photos"
    caption = f"{title}\n\nবিস্তারিত পড়ুন প্রথম কমেন্টের লিংকে 👇"
    with open(image_path, "rb") as img_file:
        resp = requests.post(post_url, data={"caption": caption, "access_token": FB_ACCESS_TOKEN}, files={"source": img_file})
    res_json = resp.json()
    if "id" not in res_json: raise Exception(f"Facebook Post Failed: {res_json}")
    post_id = res_json.get("post_id") or res_json.get("id")
    requests.post(f"https://facebook.com{post_id}/comments", data={"message": f"বিস্তারিত সংবাদ: {article_url}", "access_token": FB_ACCESS_TOKEN})
    print(f"Successfully posted: {article_url}")
if __name__ == "__main__":
    article = fetch_latest_article()
    if not article:
        print("কোনো নতুন নিউজ পাওয়া যায়নি।")
    else:
        card = generate_photocard(article["title"], article["image"])
        post_to_facebook(card, article["title"], article["link"])
        with open(STATE_FILE, "a", encoding="utf-8") as f: f.write(article["link"] + "\n")
