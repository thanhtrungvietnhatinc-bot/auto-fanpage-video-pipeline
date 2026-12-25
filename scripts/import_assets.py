"""Nhận ảnh và giọng tạo sẵn ở ngoài (ví dụ connector ElevenLabs) thay cho bước 2 và 3.

  python scripts/import_assets.py --page page_1 --images thu_muc_anh --voice giong.mp3 --words words.json

--images: thư mục có 01.png, 02.png... theo thứ tự cảnh, dùng chung cho mọi tỷ lệ (bước 4 tự cắt).
--words:  danh sách [{"text","start","end"}] từng từ; phần tử có "type" khác "word" được bỏ qua.
"""
import shutil
from pathlib import Path

from common import context, die, parser, read_json, slug, write_json


def main():
    p = parser(__doc__)
    p.add_argument("--images", type=Path)
    p.add_argument("--voice", type=Path)
    p.add_argument("--words", type=Path)
    args = p.parse_args()
    if bool(args.voice) != bool(args.words) or not (args.images or args.voice):
        die("cần --images, hoặc cả --voice và --words")
    page, out = context(args)
    scenes = read_json(out / "brief.json")["scenes"]

    # Kiểm tra hết đầu vào trước khi ghi, để lỗi không để lại kết quả dở dang.
    found = []
    for i in range(1, len(scenes) + 1) if args.images else []:
        match = [f for f in args.images.glob(f"{i:02d}.*") if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}]
        if len(match) != 1:
            die(f"cần đúng một ảnh {i:02d}.* trong {args.images}, thấy {len(match)}")
        found.append(match[0])
    if args.voice:
        if not args.voice.exists():
            die(f"không thấy {args.voice}")
        lines = [s["narration"].split() for s in scenes]
        spoken = [w for w in read_json(args.words) if w.get("type", "word") == "word"]
        if [w["text"] for w in spoken] != [w for line in lines for w in line]:
            die("các từ trong --words không khớp lời đọc trong brief.json")
        words = [{"text": w["text"], "start": w["start"], "end": w["end"]} for w in spoken]
        marks, pos = [], 0
        for index, line in enumerate(lines):
            part = words[pos:pos + len(line)]
            for w in part:
                w["scene"] = index
            marks.append({"start": part[0]["start"], "end": part[-1]["end"]})
            pos += len(line)

    if found:
        folder = out / "images"
        folder.mkdir(exist_ok=True)
        manifest = {}
        for i, (src, scene) in enumerate(zip(found, scenes), 1):
            name = f"import_{i:02d}{src.suffix.lower()}"
            shutil.copyfile(src, folder / name)
            for ratio in page["formats"]:
                manifest[f"{slug(ratio)}_{i:02d}"] = {"file": name, "prompt": scene["image_prompt"], "imported": True}
        write_json(folder / "manifest.json", manifest)
        print(f"Đã nhận {len(found)} ảnh")
    if args.voice:
        shutil.copyfile(args.voice, out / "voiceover.mp3")
        source = {"text": " ".join(w["text"] for w in words), "voice_id": page["voice_id"], "imported": True}
        write_json(out / "timing.json", {"source": source, "scenes": marks, "words": words})
        print(f"Đã nhận giọng đọc ({words[-1]['end']:.1f} giây)")


if __name__ == "__main__":
    main()
