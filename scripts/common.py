"""Hàm dùng chung cho 4 bước."""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / "config" / ".env")

SIZES = {"9:16": (1080, 1920), "4:5": (1080, 1350)}


def die(msg):
    sys.exit(f"LỖI: {msg}")


def env(name, default=None):
    value = (os.environ.get(name) or "").strip() or default
    if not value:
        die(f"thiếu {name}. Điền vào config/.env rồi chạy lại.")
    return value


def read_json(path):
    if not path.exists():
        die(f"không thấy {path}. Chạy bước trước đó trước.")
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def slug(ratio):
    return ratio.replace(":", "x")


def parser(description):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--page", required=True, help="khóa trong pages_config.json, ví dụ page_1")
    p.add_argument("--date", help="YYYY-MM-DD, mặc định là hôm nay theo múi giờ trong config")
    p.add_argument("--force", action="store_true", help="tạo lại dù đã có kết quả (tốn thêm phí API)")
    return p


def context(args):
    """Trả về (cấu hình Page, thư mục output/[Page]/[Ngày])."""
    config = read_json(ROOT / "config" / "pages_config.json")
    if args.page not in config["pages"]:
        die(f"không có Page '{args.page}'. Hiện có: {', '.join(config['pages'])}")
    day = args.date or datetime.now(ZoneInfo(config["timezone"])).strftime("%Y-%m-%d")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        die("--date phải có dạng YYYY-MM-DD")
    page = config["pages"][args.page]
    unknown = set(page["formats"]) - set(SIZES)
    if unknown or not page["formats"]:
        die(f"formats không hợp lệ: {unknown or 'trống'}. Hỗ trợ: {', '.join(SIZES)}")
    out = ROOT / "output" / args.page / day
    out.mkdir(parents=True, exist_ok=True)
    return page, out
