from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

SHORT_URL_RE = re.compile(r"https?://v\.douyin\.com/[A-Za-z0-9_-]+/?")
VIDEO_ID_PATTERNS = (
    re.compile(r"/video/(\d+)"),
    re.compile(r"/share/video/(\d+)"),
    re.compile(r"[?&](?:item_id|group_id|aweme_id|video_id|modal_id)=(\d+)"),
)
TITLE_PATTERNS = (
    re.compile(r"【([^】]+)】"),
    re.compile(r"\[([^\]]+)\]"),
)

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


def extract_short_url(text: str) -> str:
    match = SHORT_URL_RE.search(text)
    if not match:
        raise ValueError("No Douyin short URL found in input text.")
    return match.group(0)


def try_extract_video_id(url_text: str) -> Optional[str]:
    for pattern in VIDEO_ID_PATTERNS:
        match = pattern.search(url_text)
        if match:
            return match.group(1)
    return None


def extract_title_from_share_text(share_text: str) -> Optional[str]:
    for pattern in TITLE_PATTERNS:
        match = pattern.search(share_text)
        if match:
            title = match.group(1).strip()
            if title:
                return title
    return None


def sanitize_filename(name: str, max_len: int = 60) -> str:
    safe = re.sub(r'[\\/:*?"<>|\r\n\t]', " ", name)
    safe = re.sub(r"\s+", " ", safe).strip(" .")
    if len(safe) > max_len:
        safe = safe[:max_len].rstrip(" .")
    return safe or "douyin_video"


def pick_best_video_url(urls: list[str]) -> Optional[str]:
    if not urls:
        return None

    def parse_int_from_query(url: str, keys: tuple[str, ...]) -> int:
        query = parse_qs(urlparse(url).query)
        for key in keys:
            values = query.get(key)
            if not values:
                continue
            raw = values[0]
            m = re.search(r"\d+", raw)
            if m:
                return int(m.group(0))
        return 0

    def score(url: str) -> int:
        lower = url.lower()
        s = 0
        if "video/tos" in lower:
            s += 1000
        if "/aweme/v1/play/" in lower:
            s += 800
        if ".mp4" in lower:
            s += 200
        if "playwm" in lower:
            s -= 300
        s += parse_int_from_query(url, ("ratio",))
        s += parse_int_from_query(url, ("br", "bitrate", "bt")) // 10
        s += parse_int_from_query(url, ("quality", "quality_type")) * 5
        if "douyinstatic.com" in lower:
            s -= 500
        if "obj/douyin-pc-web" in lower:
            s -= 1000
        if "effectcdn" in lower or "/ies.fe.effect/" in lower:
            s -= 1200
        return s

    return max(urls, key=score)


def expand_short_url(short_url: str, timeout: int) -> str:
    headers = {"User-Agent": UA}
    candidate = "https://www.douyin.com"
    for _ in range(3):
        response = requests.get(short_url, headers=headers, allow_redirects=False, timeout=timeout)
        if response.status_code not in (301, 302, 303, 307, 308):
            continue

        location = response.headers.get("location")
        if not location:
            continue

        candidate = urljoin(short_url, location)
        if try_extract_video_id(candidate):
            return candidate

    follow = requests.get(short_url, headers=headers, allow_redirects=True, timeout=timeout)
    chain = [r.url for r in follow.history] + [follow.url]
    for url in chain:
        if try_extract_video_id(url):
            return url
    return candidate


def capture_video_cdn_url(real_url: str, timeout_seconds: int, user_data_dir: Path) -> str:
    candidates: list[str] = []

    def maybe_capture(url: str) -> None:
        lower = url.lower()
        if "playwm" in lower or "video/tos" in lower or "/aweme/v1/play/" in lower or ".mp4" in lower:
            if "douyinstatic.com" in lower and "obj/douyin-pc-web" in lower:
                return
            candidates.append(url)

    user_data_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(user_data_dir),
            headless=True,
            user_agent=UA,
        )
        page = context.new_page()
        page.on("response", lambda resp: maybe_capture(resp.url))
        page.on("request", lambda req: maybe_capture(req.url))

        try:
            page.goto(real_url, wait_until="domcontentloaded", timeout=timeout_seconds * 1000)
        except PlaywrightTimeoutError:
            pass

        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            page.wait_for_timeout(250)
            picked = pick_best_video_url(candidates)
            if picked:
                context.close()
                return picked

        context.close()

    picked = pick_best_video_url(candidates)
    if not picked:
        raise RuntimeError("Failed to capture video CDN URL from network events.")
    return picked


def unique_target(path: Path, suffix_text: str) -> Path:
    if not path.exists():
        return path
    stem, suf = path.stem, path.suffix
    i = 2
    while True:
        candidate = path.with_name(f"{stem}_{suffix_text}_{i}{suf}")
        if not candidate.exists():
            return candidate
        i += 1


def download_file(file_url: str, output_dir: Path, video_id: str, timeout: int, title: Optional[str]) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    base_name = sanitize_filename(title) if title else video_id
    out_path = unique_target(output_dir / f"{base_name}.mp4", video_id)
    headers = {"User-Agent": UA, "Referer": "https://www.douyin.com/"}

    with requests.get(file_url, headers=headers, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        with out_path.open("wb") as f:
            for chunk in response.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)

    return out_path


def process_share_text(
    share_text: str,
    output_dir: Path,
    user_data_dir: Path,
    timeout: int = 20,
    capture_timeout: int = 25,
) -> tuple[Path, str, str]:
    short_url = extract_short_url(share_text)
    real_url = expand_short_url(short_url, timeout=timeout)
    video_cdn_url = capture_video_cdn_url(real_url, timeout_seconds=capture_timeout, user_data_dir=user_data_dir)
    video_id = try_extract_video_id(real_url) or try_extract_video_id(video_cdn_url)
    if not video_id:
        raise ValueError(f"Cannot extract video ID from URL: {real_url}")
    title = extract_title_from_share_text(share_text)
    saved_path = download_file(
        file_url=video_cdn_url,
        output_dir=output_dir,
        video_id=video_id,
        timeout=timeout,
        title=title,
    )
    return saved_path, video_id, (title or video_id)
