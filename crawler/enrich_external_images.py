#!/usr/bin/env python3
"""为已导入的外网案例补抓封面图。

流程：产品页 og:image → 下载 → 压缩为 WebP → 上传 Supabase Storage
→ 回写 inspirations.cover_image_url / gallery_images。

默认 dry-run，不下载、不写库；确认后加 --apply。
"""
import argparse
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ENV_LOCAL = ROOT / "client" / ".env.local"
BUCKET = "inspiration-images"
FOLDER = "imported"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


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


def norm_url(url):
    if not url:
        return ""
    value = url.strip().lower()
    value = re.sub(r"^https?://", "", value)
    value = re.sub(r"^www\.", "", value)
    return value.split("?")[0].split("#")[0].rstrip("/")


def extract_image(page_url, html):
    soup = BeautifulSoup(html, "html.parser")
    candidates = []
    for attr in ("property", "name", "itemprop"):
        for key in ("og:image", "og:image:url", "twitter:image", "twitter:image:src", "image"):
            tag = soup.find("meta", attrs={attr: key})
            if tag and tag.get("content"):
                candidates.append(tag["content"])
    link = soup.find("link", rel=lambda value: value and "image_src" in value)
    if link and link.get("href"):
        candidates.append(link["href"])

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "{}")
        except Exception:
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                if node.get("image"):
                    image = node["image"]
                    if isinstance(image, str):
                        candidates.append(image)
                    elif isinstance(image, list):
                        candidates.extend([x for x in image if isinstance(x, str)])
                    elif isinstance(image, dict) and image.get("url"):
                        candidates.append(image["url"])
                stack.extend(v for v in node.values() if isinstance(v, (dict, list)))
            elif isinstance(node, list):
                stack.extend(x for x in node if isinstance(x, (dict, list)))

    for raw in candidates:
        url = urljoin(page_url, raw.strip())
        if url.startswith("http://") or url.startswith("https://"):
            return url
    return None


def fetch_page(url):
    response = requests.get(url, headers={"User-Agent": UA}, timeout=20)
    response.raise_for_status()
    return response.text


def fetch_image(url, referer):
    response = requests.get(
        url,
        headers={"User-Agent": UA, "Referer": referer, "Accept": "image/*,*/*;q=0.8"},
        timeout=25,
    )
    response.raise_for_status()
    content_type = response.headers.get("content-type", "").split(";")[0].lower()
    if not content_type.startswith("image/"):
        raise ValueError(f"不是图片: {content_type}")
    data = response.content
    if len(data) > 15 * 1024 * 1024:
        raise ValueError("图片超过 15MB")
    return data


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
    return buffer.getvalue(), image.size


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default="crawler/data/vibebubble_cases_50.json")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--force", action="store_true", help="已有封面的草稿也重新抓取")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    source_path = ROOT / args.file
    items = json.loads(source_path.read_text(encoding="utf-8"))["items"]
    if args.limit:
        items = items[: args.limit]

    url, service_key = load_env()
    if not url or not service_key:
        sys.exit("缺少 SUPABASE_URL 或 SUPABASE_SERVICE_KEY")
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
    }
    response = requests.get(
        f"{url}/rest/v1/inspirations",
        params={
            "select": "id,title,product_url,slug,cover_image_url",
            "status": "eq.draft",
            "source_platform": "in.(builtbyvibe,vibecoding)",
            "limit": "200",
        },
        headers=headers,
        timeout=20,
    )
    response.raise_for_status()
    drafts = response.json()
    by_product = {norm_url(row.get("product_url")): row for row in drafts}
    by_title = {row["title"]: row for row in drafts}

    report = {
        "total": len(items),
        "matched": 0,
        "page_ok": 0,
        "image_found": 0,
        "image_ok": 0,
        "uploaded": 0,
        "updated": 0,
        "skipped": [],
        "failed": [],
        "results": [],
    }

    for index, item in enumerate(items, 1):
        title = item.get("title_zh") or item.get("name") or "?"
        row = by_product.get(norm_url(item.get("product_url"))) or by_title.get(title)
        if not row:
            report["skipped"].append({"title": title, "reason": "数据库里没有对应草稿"})
            continue
        report["matched"] += 1
        if row.get("cover_image_url") and not args.force:
            report["skipped"].append({"title": title, "reason": "已有封面"})
            continue

        product_url = row.get("product_url") or item.get("product_url")
        try:
            html = fetch_page(product_url)
            report["page_ok"] += 1
            image_url = extract_image(product_url, html)
            if not image_url:
                report["skipped"].append({"title": title, "reason": "页面没有 og:image"})
                continue
            if "apps.apple.com" in image_url and "app-store.png" in image_url:
                report["skipped"].append({"title": title, "reason": "只有 App Store 通用分享图"})
                continue
            report["image_found"] += 1
        except Exception as exc:
            report["failed"].append({"title": title, "stage": "page", "error": str(exc)[:160]})
            print(f"  [{index}/{len(items)}] 页面失败 {title}: {exc}")
            continue

        if not args.apply:
            report["results"].append({"title": title, "image_url": image_url})
            print(f"  [{index}/{len(items)}] {title} -> {image_url[:90]}")
            time.sleep(0.4)
            continue

        try:
            raw = fetch_image(image_url, product_url)
            webp, size = to_webp(raw)
            report["image_ok"] += 1
        except Exception as exc:
            report["failed"].append({"title": title, "stage": "image", "error": str(exc)[:160]})
            print(f"  [{index}/{len(items)}] 图片失败 {title}: {exc}")
            continue

        filename = f"ext_{row['slug'].replace('/', '-')}.webp"
        try:
            upload = requests.post(
                f"{url}/storage/v1/object/{BUCKET}/{FOLDER}/{filename}",
                headers={
                    "apikey": service_key,
                    "Authorization": f"Bearer {service_key}",
                    "Content-Type": "image/webp",
                    "x-upsert": "true",
                },
                data=webp,
                timeout=30,
            )
            upload.raise_for_status()
            report["uploaded"] += 1
        except Exception as exc:
            report["failed"].append({"title": title, "stage": "upload", "error": str(exc)[:160]})
            print(f"  [{index}/{len(items)}] 上传失败 {title}: {exc}")
            continue

        public_url = f"{url}/storage/v1/object/public/{BUCKET}/{FOLDER}/{filename}"
        try:
            patch = requests.patch(
                f"{url}/rest/v1/inspirations?id=eq.{row['id']}",
                headers={**headers, "Prefer": "return=minimal"},
                data=json.dumps(
                    {"cover_image_url": public_url, "gallery_images": [public_url]},
                    ensure_ascii=False,
                ),
                timeout=20,
            )
            patch.raise_for_status()
            report["updated"] += 1
        except Exception as exc:
            report["failed"].append({"title": title, "stage": "update", "error": str(exc)[:160]})
            print(f"  [{index}/{len(items)}] 回写失败 {title}: {exc}")
            continue

        report["results"].append(
            {"title": title, "image_url": image_url, "public_url": public_url, "size": size}
        )
        print(f"  [{index}/{len(items)}] 完成 {title} {size[0]}x{size[1]}")
        time.sleep(0.8)

    report_path = ROOT / "crawler" / "data" / "external_images_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"\n汇总: 匹配 {report['matched']} / 页面成功 {report['page_ok']} / "
        f"找到图 {report['image_found']} / 下载成功 {report['image_ok']} / "
        f"上传 {report['uploaded']} / 回写 {report['updated']} / "
        f"跳过 {len(report['skipped'])} / 失败 {len(report['failed'])}"
    )
    print(f"报告: {report_path}")
    if not args.apply:
        print("dry-run 完成，未下载、未写库。确认后加 --apply。")


if __name__ == "__main__":
    main()
