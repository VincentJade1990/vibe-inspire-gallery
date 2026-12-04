#!/usr/bin/env python3
"""把外部采编的案例 JSON 映射并导入 Supabase。

默认是 dry-run：只做字段映射、去重和预览，不写数据库。
确认无误后加 --apply，默认以 draft 状态写入，审核后再发布。

用法：
  python3 crawler/import_external_cases.py \
      --file crawler/data/vibebubble_cases_50.json

  python3 crawler/import_external_cases.py \
      --file crawler/data/vibebubble_cases_50.json --apply
"""
import argparse
import io
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ENV_LOCAL = ROOT / "client" / ".env.local"
PREVIEW_FILE = ROOT / "crawler" / "data" / "external_cases_preview.json"
BUCKET = "inspiration-images"
FOLDER = "imported"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

CATEGORY_MAP = {
    "games": "小游戏",
    "visual": "创意设计",
    "creative": "内容创作",
    "developer": "效率工具",
    "business": "效率工具",
    "learning": "其他",
    "productivity": "效率工具",
    "life": "生活助手",
}

PLATFORM_MAP = {
    "BuiltByVibe": "builtbyvibe",
    "VibeCoding.is": "vibecoding",
    "Made with Lovable": "lovable",
}


def load_env():
    """读取 URL / Key，优先使用环境变量，其次 client/.env.local。"""
    env = {}
    if ENV_LOCAL.exists():
        for line in ENV_LOCAL.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip().strip('"').strip("'")

    url = os.environ.get("SUPABASE_URL") or env.get("VITE_SUPABASE_URL")
    service_key = (
        os.environ.get("SUPABASE_SERVICE_KEY")
        or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or env.get("SUPABASE_SERVICE_ROLE_KEY")
    )
    anon_key = os.environ.get("SUPABASE_ANON_KEY") or env.get("VITE_SUPABASE_ANON_KEY")
    return url, service_key, anon_key


def norm_url(url):
    if not url:
        return ""
    value = url.strip().lower()
    value = re.sub(r"^https?://", "", value)
    value = re.sub(r"^www\.", "", value)
    value = value.split("?")[0].split("#")[0]
    return value.rstrip("/")


def slugify(value):
    value = (value or "").strip().lower()
    value = re.sub(r"[^a-z0-9\u4e00-\u9fa5]+", "-", value)
    return value.strip("-")[:48] or "case"


def map_item(item, status):
    title = (item.get("title_zh") or item.get("name") or "").strip()
    name = (item.get("name") or title).strip()
    summary = (item.get("summary_zh") or "").strip()

    category = CATEGORY_MAP.get(item.get("category_id"), "其他")
    platform_raw = (item.get("source_platform") or "").strip()
    platform = PLATFORM_MAP.get(platform_raw, "other")

    author_info = item.get("author_info") or {}
    author = (author_info.get("public_name_or_handle") or item.get("author") or "").strip()
    author_url = (author_info.get("source_url") or item.get("source_url") or "").strip()

    tags = [t.strip() for t in (item.get("tags") or []) if isinstance(t, str) and t.strip()]
    tools = [t.strip() for t in (item.get("ai_tools_reported") or []) if isinstance(t, str) and t.strip()]

    item_id = (item.get("id") or "").replace("vb_", "") or "unknown"
    slug = f"{slugify(name)}-{slugify(item_id)}"

    return {
        "title": title,
        "short_title": name[:80] if name else None,
        "slug": slug,
        "summary": summary or None,
        "description": summary or None,
        "source_url": item.get("source_url") or None,
        "source_platform": platform,
        "author_name": author or None,
        "author_url": author_url or None,
        "cover_image_url": None,
        "gallery_images": None,
        "project_type": "other",
        "tags": list(dict.fromkeys(([category] if category != "其他" else []) + tags)) or None,
        "tools": tools or None,
        "status": status,
        "is_featured": False,
        "allow_random": False,
        "product_url": item.get("product_url") or item.get("repository_url") or None,
    }


def sanitize_svg(data):
    """去掉 SVG 里的脚本和事件处理器，避免存储层出现可执行内容。"""
    text = data.decode("utf-8", "ignore")
    text = re.sub(r"<script[\s\S]*?</script>", "", text, flags=re.I)
    text = re.sub(r"\son\w+\s*=\s*(['\"]).*?\1", "", text, flags=re.I)
    text = re.sub(r"javascript:", "", text, flags=re.I)
    return text.encode("utf-8")


def upload_cover(image_url, referer, item_id, sb_url, sb_key):
    """下载封面并转存到 Supabase Storage。返回 (public_url, error)。"""
    if not image_url:
        return None, "没有图片地址"
    candidates = [referer, "https://builtbyvibe.dev/", None]
    response = None
    for ref in candidates:
        headers = {"User-Agent": UA, "Accept": "image/*,*/*;q=0.8"}
        if ref:
            headers["Referer"] = ref
        try:
            current = requests.get(image_url, headers=headers, timeout=25)
            if current.ok and current.headers.get("content-type", "").lower().startswith("image/"):
                response = current
                break
        except Exception:
            continue
    if response is None:
        return None, "图片下载失败"

    content_type = response.headers.get("content-type", "").split(";")[0].lower()
    safe_id = re.sub(r"[^a-zA-Z0-9_-]+", "-", item_id or "case")
    try:
        if "svg" in content_type or image_url.lower().split("?")[0].endswith(".svg"):
            body = sanitize_svg(response.content)
            filename = f"vb200_{safe_id}.svg"
            upload_type = "image/svg+xml"
        else:
            image = Image.open(io.BytesIO(response.content))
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
            body = buffer.getvalue()
            filename = f"vb200_{safe_id}.webp"
            upload_type = "image/webp"
        upload = requests.post(
            f"{sb_url}/storage/v1/object/{BUCKET}/{FOLDER}/{filename}",
            headers={
                "apikey": sb_key,
                "Authorization": f"Bearer {sb_key}",
                "Content-Type": upload_type,
                "x-upsert": "true",
            },
            data=body,
            timeout=30,
        )
        upload.raise_for_status()
        return f"{sb_url}/storage/v1/object/public/{BUCKET}/{FOLDER}/{filename}", None
    except Exception as exc:
        return None, str(exc)[:160]


def fetch_existing(url, key):
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    response = requests.get(
        f"{url}/rest/v1/inspirations",
        params={"select": "id,title,source_url,product_url", "limit": "2000"},
        headers=headers,
        timeout=20,
    )
    response.raise_for_status()
    return response.json()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True, help="外部案例 JSON 路径")
    parser.add_argument("--apply", action="store_true", help="真正写入 Supabase")
    parser.add_argument("--status", default="draft", choices=["draft", "published"])
    parser.add_argument("--limit", type=int, default=0, help="只处理前 N 条，便于试跑")
    parser.add_argument("--images", action="store_true", help="下载并转存封面到 Supabase Storage")
    args = parser.parse_args()

    source_path = Path(args.file)
    if not source_path.is_absolute():
        source_path = ROOT / source_path
    dataset = json.loads(source_path.read_text(encoding="utf-8"))
    items = dataset.get("items") if isinstance(dataset, dict) else dataset
    if not isinstance(items, list) or not items:
        sys.exit("数据集里没有 items")

    url, service_key, anon_key = load_env()
    if not url:
        sys.exit("缺少 SUPABASE_URL")
    read_key = service_key or anon_key
    if not read_key:
        sys.exit("缺少 SUPABASE_KEY（anon 或 service role）")

    existing = fetch_existing(url, read_key)
    existing_urls, existing_titles = set(), set()
    for row in existing:
        existing_urls.add(norm_url(row.get("source_url")))
        existing_urls.add(norm_url(row.get("product_url")))
        if row.get("title"):
            existing_titles.add(row["title"].strip().lower())
    existing_urls.discard("")

    mapped, skipped = [], []
    image_sources = {}
    seen_urls, seen_titles = set(), set()
    for raw in items[: args.limit or None]:
        name = (raw.get("name") or "").strip()
        keys = {norm_url(raw.get("product_url")), norm_url(raw.get("source_url"))}
        keys.discard("")
        title_key = (raw.get("title_zh") or name).strip().lower()

        if not (raw.get("title_zh") or name):
            skipped.append((name or "?", "缺少标题"))
            continue
        if keys & existing_urls or title_key in existing_titles:
            skipped.append((name or title_key, "已存在于线上"))
            continue
        if keys & seen_urls or title_key in seen_titles:
            skipped.append((name or title_key, "文件内重复"))
            continue

        seen_urls.update(keys)
        seen_titles.add(title_key)
        payload = map_item(raw, args.status)
        mapped.append(payload)
        image_sources[payload["slug"]] = (
            raw.get("image_final_url") or raw.get("image_url"),
            raw.get("image_source_url") or raw.get("source_url"),
            raw.get("id") or payload["slug"],
        )

    preview = {
        "source_file": str(source_path),
        "total_in_file": len(items),
        "mapped": len(mapped),
        "skipped": len(skipped),
        "status": args.status,
        "image_available": sum(1 for value in image_sources.values() if value[0]),
        "skipped_items": skipped,
        "items": mapped,
    }
    PREVIEW_FILE.parent.mkdir(parents=True, exist_ok=True)
    PREVIEW_FILE.write_text(json.dumps(preview, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"数据集: {len(items)} 条，可导入: {len(mapped)} 条，跳过: {len(skipped)} 条")
    if args.images:
        print(f"带图片地址: {sum(1 for value in image_sources.values() if value[0])} 条")
    if skipped:
        for name, reason in skipped[:10]:
            print(f"  跳过 {name}: {reason}")
    print(f"预览文件: {PREVIEW_FILE}")

    if not args.apply:
        print("dry-run 完成，未写入数据库。确认后加 --apply。")
        return

    if not service_key:
        sys.exit("写入需要 SUPABASE_SERVICE_KEY / SUPABASE_SERVICE_ROLE_KEY")

    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    covers = {}
    if args.images:
        targets = [(slug, value) for slug, value in image_sources.items() if value[0]]
        print(f"开始处理封面: {len(targets)} 张...")
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = {
                pool.submit(upload_cover, value[0], value[1], value[2], url, service_key): slug
                for slug, value in targets
            }
            done = 0
            for future in as_completed(futures):
                slug = futures[future]
                cover_url, error = future.result()
                if cover_url:
                    covers[slug] = cover_url
                else:
                    print(f"  [封面跳过] {slug}: {error}")
                done += 1
                if done % 20 == 0:
                    print(f"  封面进度 {done}/{len(targets)}")
        for payload in mapped:
            cover_url = covers.get(payload["slug"])
            if cover_url:
                payload["cover_image_url"] = cover_url
                payload["gallery_images"] = [cover_url]
        print(f"封面完成: {len(covers)}/{len(targets)}")

    inserted, failed = 0, []
    for index, payload in enumerate(mapped, 1):
        response = requests.post(
            f"{url}/rest/v1/inspirations",
            headers=headers,
            data=json.dumps(payload, ensure_ascii=False),
            timeout=20,
        )
        if response.status_code in (200, 201):
            inserted += 1
            print(f"  [{index}/{len(mapped)}] 写入 {payload['title']}")
        else:
            failed.append({"title": payload["title"], "status": response.status_code, "error": response.text[:200]})
            print(f"  [{index}/{len(mapped)}] 失败 {payload['title']}: {response.status_code} {response.text[:120]}")

    print(f"写入完成：成功 {inserted} 条，失败 {len(failed)} 条，状态 {args.status}")
    if failed:
        fail_file = PREVIEW_FILE.with_name("external_cases_import_failed.json")
        fail_file.write_text(json.dumps(failed, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"失败明细: {fail_file}")
        sys.exit(1)


if __name__ == "__main__":
    main()
