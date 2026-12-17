import os
import re
import requests
from bs4 import BeautifulSoup
from io import BytesIO
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageOps
SITE_URL = "https://ajkerkhoborbd" + ".com"
TEMPLATE_PATH = "template_blue.png"
FONT_URL = "https://raw.githubusercontent" + ".com/google/fonts/main/ofl/hindsiliguri/HindSiliguri-Bold.ttf"
FONT_PATH = "HindSiliguri-Bold.ttf"
ID_FILE = "last_id.txt"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
FB_PAGE_ID = os.environ.get("FB_PAGE_ID")
FB_ACCESS_TOKEN = os.environ.get("FB_ACCESS_TOKEN")
if not os.path.exists(FONT_PATH):
    try:
        r = requests.get(FONT_URL, timeout=15)
        if r.status_code == 200 and len(r.content) > 10000:
            open(FONT_PATH, "wb").write(r.content)
    except Exception as e:
        print("Font download error:", e)
def get_bengali_date():
    en_to_bn = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
    months = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]
    now = datetime.now()
    return f"{str(now.day).translate(en_to_bn)} {months[now.month - 1]}, {str(now.year).translate(en_to_bn)}"
def load_font(size):
    for p in [FONT_PATH, "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf"]:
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
def generate_photocard(title, image_url, output_path="photocard.jpg"):
    base = Image.open(TEMPLATE_PATH).convert("RGBA").resize((1080, 1350), Image.Resampling.LANCZOS)
    icon_crop = base.crop((115, 225, 235, 345))
    box_x, box_y, box_w, box_h = 96, 207, 888, 526
    if image_url:
        try:
            resp = requests.get(image_url, headers=HEADERS, timeout=15)
            news_img = Image.open(BytesIO(resp.content)).convert("RGBA")
            news_img = ImageOps.fit(news_img, (box_w, box_h), method=Image.Resampling.LANCZOS)
            mask = Image.new("L", (box_w, box_h), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, box_w, box_h), radius=24, fill=255)
            base.paste(news_img, (box_x, box_y), mask)
        except Exception as e:
            print("News image error:", e)
    base.paste(icon_crop, (115, 225), icon_crop)
    draw = ImageDraw.Draw(base)
    draw.text((138, 108), get_bengali_date(), font=load_font(25), fill="#FFFFFF")
    title_font = load_font(56)
    lines = wrap_text(title, title_font, 860, draw)
    y_text = 805 if len(lines) == 3 else (835 if len(lines) == 2 else 870)
    for line in lines:
        draw.text((122, y_text), line, font=title_font, fill="#FACC15")
        y_text += 72
    base.convert("RGB").save(output_path, "JPEG", quality=95)
    return output_path
def find_newest_post():
    last_id = 0
    if os.path.exists(ID_FILE):
        val = open(ID_FILE).read().strip()
        if val.isdigit():
            last_id = int(val)
    res = requests.get(SITE_URL, headers=HEADERS, timeout=15)
    soup = BeautifulSoup(res.text, "html.parser")
    candidates = {}
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith("/"):
            href = SITE_URL + href
        m = re.search(r'/news/(\d+)/', href)
        if m and href.startswith(SITE_URL):
            pid = int(m.group(1))
            candidates[pid] = href
    if not candidates:
        return None
    max_id = max(candidates.keys())
    if max_id <= last_id:
        return None
    target_url = candidates[max_id]
    news_soup = BeautifulSoup(requests.get(target_url, headers=HEADERS, timeout=15).text, "html.parser")
    og_t = news_soup.find("meta", property="og:title")
    title = og_t["content"].strip() if og_t and og_t.get("content") else (news_soup.title.string.strip() if news_soup.title else "")
    og_i = news_soup.find("meta", property="og:image")
    img_url = og_i["content"].strip() if og_i and og_i.get("content") else ""
    if "1762782987" in img_url or "creativesoft" in img_url:
        img_url = ""
    return {"id": max_id, "title": title, "link": target_url, "image": img_url}
def post_to_facebook(image_path, title, article_url):
    fb_base = "https://graph.facebook" + ".com/v21.0"
    caption = f"{title}\n\nবিস্তারিত পড়ুন প্রথম কমেন্টের লিংকে 👇"
    with open(image_path, "rb") as img:
        res = requests.post(
            f"{fb_base}/{FB_PAGE_ID}/photos",
            data={"caption": caption, "access_token": FB_ACCESS_TOKEN},
            files={"source": img},
            timeout=20
        ).json()
    post_id = res.get("post_id") or res.get("id")
    if not post_id:
        raise Exception(f"Facebook API Error: {res}")
    requests.post(
        f"{fb_base}/{post_id}/comments",
        data={"message": f"বিস্তারিত সংবাদ: {article_url}", "access_token": FB_ACCESS_TOKEN},
        timeout=15
    )
    print("SUCCESS! Posted to Facebook:", title)
if __name__ == "__main__":
    post = find_newest_post()
    if not post:
        print("কোনো নতুন নিউজ নেই (সব আপডেট আছে)।")
    else:
        print(f"নতুন নিউজ পাওয়া গেছে (ID: {post['id']}):", post["title"])
        card = generate_photocard(post["title"], post["image"])
        post_to_facebook(card, post["title"], post["link"])
        open(ID_FILE, "w").write(str(post["id"]))
