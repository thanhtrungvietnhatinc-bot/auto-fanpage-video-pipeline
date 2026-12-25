"""Chạy trọn 4 bước cho một Page.

  python run_pipeline.py --page page_1 --topic "..."            # dừng sau brief để duyệt
  python run_pipeline.py --page page_1 --resume                 # làm tiếp từ brief đã duyệt
  python run_pipeline.py --page page_1 --topic "..." --no-review
"""
import argparse
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent / "scripts"

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--page", required=True)
p.add_argument("--date")
p.add_argument("--force", action="store_true")
p.add_argument("--no-review", action="store_true", help="không dừng để duyệt brief")
mode = p.add_mutually_exclusive_group(required=True)
mode.add_argument("--topic")
mode.add_argument("--resume", action="store_true")
a = p.parse_args()

common = ["--page", a.page] + (["--date", a.date] if a.date else []) + (["--force"] if a.force else [])


def step(name, *extra):
    print(f"\n== {name}", flush=True)
    code = subprocess.run([sys.executable, str(SCRIPTS / name), *common, *extra]).returncode
    if code:
        sys.exit(code)


if a.topic:
    step("01_claude_brief.py", "--topic", a.topic)
    if not a.no_review:
        print("\nDuyệt và sửa brief.json, rồi chạy lại với --resume để tạo ảnh, giọng và video.")
        sys.exit(0)
for name in ("02_gemini_assets.py", "03_eleven_tts.py", "04_build_video.py"):
    step(name)
