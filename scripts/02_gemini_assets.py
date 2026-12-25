"""Bước 2: Gemini sinh ảnh cho từng cảnh, theo từng tỷ lệ của Page."""
from google import genai
from google.genai import errors, types

from common import context, die, env, parser, read_json, slug, write_json


def generate(client, model, prompt, ratio):
    try:
        r = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                image_config=types.ImageConfig(aspect_ratio=ratio),
            ),
        )
    except errors.APIError as e:
        die(f"Gemini API lỗi {e.code}: {e.message}")
    candidate = (r.candidates or [None])[0]
    for part in (candidate.content.parts if candidate and candidate.content else None) or []:
        if part.inline_data and part.inline_data.data:
            return part.inline_data.data, part.inline_data.mime_type
    reason = candidate.finish_reason if candidate else r.prompt_feedback
    die(f"Gemini không trả về ảnh ({reason}). Sửa image_prompt trong brief.json rồi chạy lại.")


def main():
    args = parser(__doc__).parse_args()
    page, out = context(args)
    brief = read_json(out / "brief.json")
    model = env("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")
    client = None

    # Manifest ghi prompt của từng ảnh: chạy lại chỉ sinh ảnh còn thiếu hoặc đã đổi prompt.
    folder = out / "images"
    folder.mkdir(exist_ok=True)
    manifest_path = folder / "manifest.json"
    manifest = read_json(manifest_path) if manifest_path.exists() else {}
    for ratio in page["formats"]:
        for i, scene in enumerate(brief["scenes"], 1):
            key = f"{slug(ratio)}_{i:02d}"
            prompt = (f"{scene['image_prompt']}. Style: {page['style_suffix']}. "
                      "No text, no letters, no logos, no brand marks on clothes or devices, no readable screens, no watermark.")
            old = manifest.get(key)
            # Ảnh nhận qua import_assets.py: giữ nguyên chừng nào image_prompt chưa đổi.
            if (old and old.get("imported") and not args.force and old["prompt"] == scene["image_prompt"]
                    and (folder / old["file"]).exists()):
                print(f"Bỏ qua {key} (ảnh nhận từ ngoài)")
                continue
            if (old and not args.force and old["prompt"] == prompt and old.get("model") == model
                    and (folder / old["file"]).exists()):
                print(f"Bỏ qua {key} (đã có)")
                continue
            client = client or genai.Client(api_key=env("GEMINI_API_KEY"))
            data, mime = generate(client, model, prompt, ratio)
            name = f"{key}.{'jpg' if mime == 'image/jpeg' else mime.split('/')[-1]}"
            (folder / name).write_bytes(data)
            manifest[key] = {"file": name, "prompt": prompt, "model": model}
            write_json(manifest_path, manifest)
            print(f"Đã tạo {folder / name}")


if __name__ == "__main__":
    main()
