"""Bước 1: Claude viết brief.json từ một chủ đề."""
import json
import re
import unicodedata
from typing import List, Literal

import anthropic
from pydantic import BaseModel, ValidationError

from common import ROOT, context, die, env, parser, read_json, write_json


class Scene(BaseModel):
    narration: str
    image_prompt: str


class Brief(BaseModel):
    title: str
    hook_type: Literal["sai_lam", "con_so", "cau_hoi", "nghich_ly", "tinh_huong"]
    scenes: List[Scene]
    caption: str
    hashtags: List[str]
    claims_to_verify: List[str]


SYSTEM = """Bạn viết kịch bản video ngắn tiếng Việt cho Fanpage. Tuân thủ tuyệt đối tài liệu brand voice dưới đây.

Yêu cầu từng trường:
- scenes: narration là lời đọc tiếng Việt; cảnh 1 là hook, cảnh cuối chứa lời kêu gọi hành động.
- image_prompt: tiếng Anh, tả một khung hình cụ thể. Không yêu cầu chữ, logo, thương hiệu hay người thật có tên. Chủ thể ở giữa, chừa phần dưới cho phụ đề. Không tả phong cách ảnh vì sẽ được nối thêm tự động.
- caption: bài đăng kèm video, không gồm hashtag.
- hashtags: 3 đến 5 thẻ, có dấu #.
- claims_to_verify: mọi số liệu hoặc khẳng định cần người duyệt kiểm chứng; để trống nếu không có.

"""


def norm(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).lower()


def banned_phrases(markdown):
    block = re.search(r"<!-- BANNED:START -->(.*?)<!-- BANNED:END -->", markdown, re.S)
    if not block:
        die("brand_voice.md thiếu cặp dấu BANNED:START / BANNED:END")
    return [norm(x) for x in re.findall(r"^-\s+(.+?)\s*$", block.group(1), re.M)]


def problems(brief, banned, scene_count):
    text = norm(" ".join([brief.title, brief.caption, *(s.narration for s in brief.scenes)]))
    found = [f"dùng từ cấm: {b}" for b in banned if re.search(rf"(?<!\w){re.escape(b)}(?!\w)", text)]
    if len(brief.scenes) != scene_count:
        found.append(f"có {len(brief.scenes)} cảnh, cần đúng {scene_count}")
    if any(not s.narration.strip() or not s.image_prompt.strip() for s in brief.scenes):
        found.append("có cảnh bị trống")
    return found


def ask(client, system, prompt):
    try:
        r = client.beta.messages.parse(
            model=env("CLAUDE_MODEL", "claude-opus-5-6"),
            max_tokens=16000,
            system=system,
            output_config={"effort": "medium"},
            output_format=Brief,
            # Nếu bộ lọc an toàn từ chối nhầm, API tự chuyển sang model dự phòng.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": prompt}],
        )
    except (ValidationError, json.JSONDecodeError) as e:
        die(f"Claude trả về JSON không hợp lệ, hãy chạy lại. {e}")
    except anthropic.AuthenticationError:
        die("ANTHROPIC_API_KEY không hợp lệ")
    except anthropic.RateLimitError:
        die("Claude API đang giới hạn tần suất hoặc hết hạn mức")
    except anthropic.APIStatusError as e:
        die(f"Claude API lỗi {e.status_code}: {e.message}")
    except anthropic.APIConnectionError as e:
        die(f"không kết nối được Claude API: {e}")
    if r.stop_reason != "end_turn" or r.parsed_output is None:
        die(f"Claude không trả về brief dùng được (stop_reason={r.stop_reason})")
    return r.parsed_output


def main():
    p = parser(__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--topic", help="chủ đề kèm dữ kiện thật cần dùng")
    mode.add_argument("--check", action="store_true", help="chỉ kiểm tra brief.json đã có, không gọi API")
    args = p.parse_args()
    page, out = context(args)
    path = out / "brief.json"
    voice = (ROOT / "config" / "brand_voice.md").read_text(encoding="utf-8")
    banned = banned_phrases(voice)
    if args.check:
        try:
            brief = Brief.model_validate(read_json(path))
        except ValidationError as e:
            die(f"brief.json sai cấu trúc: {e}")
        found = problems(brief, banned, page["scene_count"])
        if found:
            die("brief chưa đạt: " + "; ".join(found))
        print("brief.json đạt")
        return
    if path.exists() and not args.force:
        die(f"đã có {path}. Thêm --force để viết lại.")
    if not page["niche"].strip():
        die(f"chưa điền 'niche' cho {args.page} trong pages_config.json")

    # Giọng Việt đọc khoảng 3,5 tiếng mỗi giây.
    syllables = round(page["target_seconds"] * 3.5)
    prompt = (
        f"Page: {page['name']}\nLĩnh vực: {page['niche']}\nKhán giả: {page['audience']}\n"
        f"Giọng điệu: {page['tone']}\nLời kêu gọi hành động: {page['cta'] or 'tự đề xuất'}\n"
        f"Số cảnh: đúng {page['scene_count']}\nTổng lời đọc: khoảng {syllables} tiếng\n\n"
        f"Chủ đề và dữ kiện:\n{args.topic}"
    )
    client = anthropic.Anthropic(api_key=env("ANTHROPIC_API_KEY"))
    brief = ask(client, SYSTEM + voice, prompt)
    found = problems(brief, banned, page["scene_count"])
    if found:
        print("Brief chưa đạt, yêu cầu viết lại:", "; ".join(found))
        brief = ask(client, SYSTEM + voice, (
            f"{prompt}\n\nBản nháp trước:\n{brief.model_dump_json()}\n\n"
            f"Viết lại, sửa các lỗi: {'; '.join(found)}"))
        found = problems(brief, banned, page["scene_count"])
        if found:
            die("brief vẫn vi phạm sau khi viết lại: " + "; ".join(found))

    data = {"page": args.page, "topic": args.topic, "post_times": page["post_times"], **brief.model_dump()}
    write_json(path, data)
    print(f"Đã tạo {path}")
    for claim in brief.claims_to_verify:
        print(f"  CẦN KIỂM CHỨNG: {claim}")


if __name__ == "__main__":
    main()
