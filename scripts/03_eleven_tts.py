"""Bước 3: ElevenLabs tạo voiceover.mp3 và timing.json (mốc thời gian từng từ)."""
import base64
import os
import unicodedata

import requests

from common import context, die, env, parser, read_json, write_json

BASE = os.environ.get("ELEVENLABS_BASE_URL", "https://api.elevenlabs.io").rstrip("/")


def main():
    args = parser(__doc__).parse_args()
    page, out = context(args)
    brief = read_json(out / "brief.json")
    if not page["voice_id"].strip():
        die(f"chưa điền 'voice_id' cho {args.page} trong pages_config.json")

    lines = [unicodedata.normalize("NFC", " ".join(s["narration"].split())) for s in brief["scenes"]]
    text = " ".join(lines)
    source = {"text": text, "voice_id": page["voice_id"], "voice_settings": page["voice_settings"],
              "model": env("ELEVENLABS_MODEL", "eleven_flash_v2_5")}
    mp3, timing_path = out / "voiceover.mp3", out / "timing.json"
    old = read_json(timing_path)["source"] if mp3.exists() and timing_path.exists() else None
    # Giọng nhận qua import_assets.py chỉ cần khớp lời đọc và voice_id.
    imported = {"text": text, "voice_id": page["voice_id"], "imported": True}
    if not args.force and old in (source, imported):
        print("Bỏ qua: voiceover.mp3 đã khớp với brief hiện tại")
        return

    print(f"Gửi {len(text)} ký tự tới ElevenLabs")
    try:
        r = requests.post(
            f"{BASE}/v1/text-to-speech/{page['voice_id']}/with-timestamps",
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": env("ELEVENLABS_API_KEY")},
            json={"text": text, "model_id": source["model"], "language_code": "vi",
                  "voice_settings": page["voice_settings"]},
            timeout=180,
        )
    except requests.RequestException as e:
        die(f"không kết nối được ElevenLabs: {e}")
    if not r.ok:
        die(f"ElevenLabs lỗi {r.status_code}: {r.text[:500]}")
    data = r.json()
    a = data.get("alignment")
    if not a or "".join(a["characters"]) != text:
        die("ElevenLabs không trả về mốc thời gian khớp với lời đọc, không dựng được phụ đề")
    starts, ends = a["character_start_times_seconds"], a["character_end_times_seconds"]

    words, scenes, pos = [], [], 0
    for index, line in enumerate(lines):
        scenes.append({"start": starts[pos], "end": ends[pos + len(line) - 1]})
        for word in line.split(" "):
            words.append({"text": word, "scene": index, "start": starts[pos], "end": ends[pos + len(word) - 1]})
            pos += len(word) + 1
    mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    write_json(timing_path, {"source": source, "scenes": scenes, "words": words})
    print(f"Đã tạo {mp3} ({ends[-1]:.1f} giây)")


if __name__ == "__main__":
    main()
