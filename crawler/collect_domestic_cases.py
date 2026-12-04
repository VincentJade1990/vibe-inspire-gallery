#!/usr/bin/env python3
"""采集国内公开案例（掘金 / B站），默认只输出预览，不写库。

用法：
  python3 crawler/collect_domestic_cases.py --limit 20
  python3 crawler/collect_domestic_cases.py --limit 20 --apply

说明：
- 只调用公开搜索接口，低频请求，不绕过登录或验证码。
- 默认写入 draft，审核后再发布。
- 封面会转存到 Supabase Storage，避免平台外链过期。
"""
import argparse
import html
import io
import json
import os
import re
import sys
import time
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ENV_LOCAL = ROOT / "client" / ".env.local"
BUCKET = "inspiration-images"
FOLDER = "imported"

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

JUEJIN_KEYWORDS = ["AI 编程实战", "用 AI 做项目", "Cursor 做项目", "v0 做网站", "Claude Code 项目"]
BILI_KEYWORDS = [
    "B站AI创造公开赛", "我用AI做了", "我用AI做了个", "AI 做游戏", "AI 做网站",
    "AI 做工具", "AI 做网页", "AI 独立开发",
]

CASE_WORDS = [
    "我做", "做了", "做了一个", "开发", "搭建", "上线", "实战", "项目", "网站", "网页",
    "小程序", "游戏", "插件", "工具", "产品", "应用", "复刻", "独立开发", "创造", "作品",
]
FIRST_PERSON = ["我", "自己", "团队"]
NOISE_WORDS = [
    "教程", "评测", "对比", "盘点", "榜单", "面试", "原理", "入门", "课程", "训练营",
    "报名", "周报", "资讯", "横评", "如何", "推荐", "分享", "日报", "周刊", "心路",
    "有用吗", "探秘", "聚合", "签约", "开奖", "资讯",
]

TOOL_NAMES = [
    "Cursor", "Claude Code", "Claude", "v0", "Bolt", "Lovable", "Windsurf", "Trae",
    "ChatGPT", "Codex", "Copilot", "Gemini", "Kimi", "豆包", "即梦", "通义", "文心",
]

CATEGORY_RULES = [
    ("小游戏", ["游戏", "闯关", "消除", "射击", "解谜", "模拟器", "沙盒", "卡牌"]),
    ("萌宠", ["宠物", "猫", "狗", "仓鼠", "动物"]),
    ("数据可视化", ["可视化", "数据", "图表", "大屏", "地图"]),
    ("内容创作", ["写作", "文案", "视频", "音乐", "图片", "绘画", "海报", "剪辑"]),
    ("创意设计", ["设计", "创意", "3D", "三维", "动画", "交互", "艺术"]),
    ("生活助手", ["生活", "日程", "记账", "健康", "旅行", "美食", "收纳"]),
    ("效率工具", ["工具", "插件", "自动化", "效率", "待办", "笔记", "办公"]),
    ("传统文化", ["传统", "国风", "诗词", "书法", "历史", "非遗"]),
]


def load_env():
    env = {}
    if ENV_LOCAL.exists():
        for line in ENV_LOCAL.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip().strip('"').strip("'")
    url = os.environ.get("SUPABASE_URL") or env.get("VITE_SUPABASE_URL")
    key = (
        os.environ.get("SUPABASE_SERVICE_KEY")
        or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or env.get("SUPABASE_SERVICE_ROLE_KEY")
    )
    return url, key


def clean_text(value):
    if not value:
        return ""
    value = re.sub(r"<[^>]+>", "", value)
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def infer_category(text):
    for name, words in CATEGORY_RULES:
        if any(w in text for w in words):
            return name
    return "其他"


def infer_tools(text):
    return [name for name in TOOL_NAMES if name.lower() in text.lower()]


def score_case(title, summary):
    text = f"{title} {summary}".lower()
    score = 0
    if any(w in title for w in FIRST_PERSON):
        score += 1
    if any(w.lower() in text for w in ["做", "开发", "搭建", "上线", "构建", "复刻", "创作"]):
        score += 1
    if any(w.lower() in text for w in ["网站", "网页", "小程序", "游戏", "插件", "工具", "产品", "应用", "项目", "作品"]):
        score += 1
    if any(w in title.lower() for w in NOISE_WORDS):
        score -= 3
    if len(title) < 8:
        score -= 1
    return score


def is_curated(title):
    """只保留“自己动手做出来”的项目展示，过滤教程、评测和资讯。"""
    unwanted = NOISE_WORDS + [
        "零基础", "全流程", "工作流", "汉化", "内测", "体验版", "双周谈", "经验",
        "复盘", "神器", "替代", "额度", "读懂", "测评", "教程", "课程", "入门",
    ]
    if any(word in title.lower() for word in unwanted):
        return False
    signals = ["我把", "我做了", "我用", "我们", "自己动手", "自制", "做成", "复刻", "搬进", "搭", "手搓", "构建自己的", "做了一个"]
    return any(word in title for word in signals)


def to_webp(data):
    image = Image.open(io.BytesIO(data))
    image.load()
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (10, 12, 24))
        background.paste(rgba, mask=rgba.split()[-1])
        image = background
    else:
        image = image.convert("RGB")
    image.thumbnail((1200, 1200), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "WEBP", quality=82, method=6)
    return buffer.getvalue()


def upload_image(url, referer, slug, sb_url, sb_key):
    try:
        response = requests.get(
            url,
            headers={"User-Agent": UA, "Referer": referer, "Accept": "image/*,*/*;q=0.8"},
            timeout=25,
        )
        response.raise_for_status()
        if not response.headers.get("content-type", "").lower().startswith("image/"):
            return None, "不是图片"
        webp = to_webp(response.content)
        filename = f"domestic_{slug}.webp"
        upload = requests.post(
            f"{sb_url}/storage/v1/object/{BUCKET}/{FOLDER}/{filename}",
            headers={
                "apikey": sb_key,
                "Authorization": f"Bearer {sb_key}",
                "Content-Type": "image/webp",
                "x-upsert": "true",
            },
            data=webp,
            timeout=30,
        )
        upload.raise_for_status()
        return f"{sb_url}/storage/v1/object/public/{BUCKET}/{FOLDER}/{filename}", None
    except Exception as exc:
        return None, str(exc)[:160]


def fetch_existing(sb_url, key):
    response = requests.get(
        f"{sb_url}/rest/v1/inspirations",
        params={"select": "title,source_url", "limit": "2000"},
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        timeout=20,
    )
    response.raise_for_status()
    return response.json()


def collect_juejin(limit):
    items, session = [], requests.Session()
    headers = {
        "User-Agent": UA,
        "Content-Type": "application/json",
        "Referer": "https://juejin.cn/search",
        "Origin": "https://juejin.cn",
    }
    for keyword in JUEJIN_KEYWORDS:
        try:
            response = session.post(
                "https://api.juejin.cn/search_api/v1/search",
                json={"key_word": keyword, "search_type": 0, "cursor": "0", "limit": 10},
                headers=headers,
                timeout=20,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            print(f"  [掘金] 搜索失败 {keyword}: {exc}")
            continue

        for row in payload.get("data") or []:
            model = row.get("result_model") or {}
            article = model.get("article_info") or {}
            author = model.get("author_user_info") or {}
            title = clean_text(article.get("title"))
            summary = clean_text(article.get("brief_content"))
            if not title or not article.get("article_id"):
                continue
            if score_case(title, summary) < 2 or not is_curated(title):
                continue
            article_id = str(article["article_id"])
            items.append(
                {
                    "platform": "juejin",
                    "title": title,
                    "summary": summary or None,
                    "source_url": f"https://juejin.cn/post/{article_id}",
                    "author_name": author.get("user_name"),
                    "author_url": f"https://juejin.cn/user/{author['user_id']}" if author.get("user_id") else None,
                    "cover": article.get("cover_image"),
                    "likes": article.get("digg_count"),
                    "slug": f"juejin-{article_id}",
                    "referer": "https://juejin.cn/",
                }
            )
            if sum(1 for x in items if x["platform"] == "juejin") >= limit:
                break
        print(f"  [掘金] {keyword}: 累计 {sum(1 for x in items if x['platform'] == 'juejin')} 条")
        if sum(1 for x in items if x["platform"] == "juejin") >= limit:
            break
        time.sleep(2.5)
    return items


def collect_bilibili(limit):
    items = []
    session = requests.Session()
    headers = {"User-Agent": UA, "Referer": "https://search.bilibili.com/"}
    try:
        session.get("https://search.bilibili.com/all?keyword=AI", headers=headers, timeout=20)
        time.sleep(1.5)
    except Exception:
        pass

    for keyword in BILI_KEYWORDS:
        payload = None
        for attempt in range(2):
            try:
                response = session.get(
                    "https://api.bilibili.com/x/web-interface/search/type",
                    params={"search_type": "video", "keyword": keyword, "page": 1},
                    headers=headers,
                    timeout=20,
                )
                payload = response.json()
                break
            except Exception as exc:
                print(f"  [B站] 搜索失败 {keyword} (第{attempt + 1}次): {exc}")
                time.sleep(4)

        for video in ((payload or {}).get("data") or {}).get("result") or []:
            title = clean_text(video.get("title"))
            summary = clean_text(video.get("description"))
            if not title or not video.get("bvid"):
                continue
            if score_case(title, summary) < 2 or not is_curated(title):
                continue
            pic = video.get("pic") or ""
            if pic.startswith("//"):
                pic = "https:" + pic
            items.append(
                {
                    "platform": "bilibili",
                    "title": title,
                    "summary": summary or None,
                    "source_url": f"https://www.bilibili.com/video/{video['bvid']}",
                    "author_name": video.get("author"),
                    "author_url": f"https://space.bilibili.com/{video['mid']}" if video.get("mid") else None,
                    "cover": pic,
                    "likes": video.get("like"),
                    "slug": f"bili-{video['bvid']}",
                    "referer": "https://www.bilibili.com/",
                }
            )
            if sum(1 for x in items if x["platform"] == "bilibili") >= limit:
                break
        print(f"  [B站] {keyword}: 累计 {sum(1 for x in items if x['platform'] == 'bilibili')} 条")
        if sum(1 for x in items if x["platform"] == "bilibili") >= limit:
            break
        time.sleep(2.5)
    return items


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=20, help="每个平台最多抓取条数")
    parser.add_argument("--platform", choices=["all", "juejin", "bilibili"], default="all")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--publish", action="store_true", help="直接发布，默认 draft")
    args = parser.parse_args()

    sb_url, sb_key = load_env()
    if not sb_url or not sb_key:
        sys.exit("缺少 SUPABASE_URL 或 SUPABASE_SERVICE_KEY")

    print("采集国内公开案例...")
    raw = []
    if args.platform in ("all", "juejin"):
        raw += collect_juejin(args.limit)
    if args.platform in ("all", "bilibili"):
        raw += collect_bilibili(args.limit)

    existing = fetch_existing(sb_url, sb_key)
    seen_urls = {(x.get("source_url") or "").strip().rstrip("/") for x in existing}
    seen_titles = {(x.get("title") or "").strip().lower() for x in existing}

    picked, skipped = [], []
    for item in raw:
        key = item["source_url"].rstrip("/")
        if key in seen_urls or item["title"].lower() in seen_titles:
            skipped.append((item["title"], "已存在"))
            continue
        seen_urls.add(key)
        seen_titles.add(item["title"].lower())
        picked.append(item)

    print(f"\n候选 {len(raw)} 条，去重后 {len(picked)} 条，跳过 {len(skipped)} 条")

    status = "published" if args.publish else "draft"
    headers = {
        "apikey": sb_key,
        "Authorization": f"Bearer {sb_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }
    inserted = 0
    for index, item in enumerate(picked, 1):
        category = infer_category(item["title"] + " " + (item["summary"] or ""))
        tags = [category] if category != "其他" else []
        tags.append("AI 编程")
        tools = infer_tools(item["title"] + " " + (item["summary"] or ""))

        cover_url = None
        if args.apply and item.get("cover"):
            cover_url, error = upload_image(item["cover"], item["referer"], item["slug"], sb_url, sb_key)
            if error:
                print(f"  [封面失败] {item['title'][:30]}: {error}")

        payload = {
            "title": item["title"],
            "slug": item["slug"],
            "summary": item["summary"],
            "description": None,
            "source_url": item["source_url"],
            "source_platform": item["platform"],
            "author_name": item.get("author_name"),
            "author_url": item.get("author_url"),
            "cover_image_url": cover_url,
            "gallery_images": [cover_url] if cover_url else None,
            "project_type": "other",
            "tags": list(dict.fromkeys(tags)),
            "tools": tools or None,
            "like_count": item.get("likes"),
            "status": status,
            "is_featured": False,
            "allow_random": True,
        }

        if args.apply:
            response = requests.post(
                f"{sb_url}/rest/v1/inspirations",
                headers=headers,
                data=json.dumps(payload, ensure_ascii=False),
                timeout=20,
            )
            if response.status_code in (200, 201):
                inserted += 1
                print(f"  [{index}/{len(picked)}] 写入 {item['title'][:40]}")
            else:
                print(f"  [{index}/{len(picked)}] 失败 {item['title'][:30]}: {response.status_code} {response.text[:120]}")
        else:
            print(f"  [{index}/{len(picked)}] {item['platform']} | {category} | {item['title'][:60]}")
        time.sleep(0.6)

    preview = {"items": picked, "skipped": skipped}
    preview_path = ROOT / "crawler" / "data" / "domestic_preview.json"
    preview_path.write_text(json.dumps(preview, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n预览文件: {preview_path}")
    if args.apply:
        print(f"写入完成：{inserted} 条，状态 {status}")
    else:
        print("dry-run 完成，未写库。确认后加 --apply。")


if __name__ == "__main__":
    main()
