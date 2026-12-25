"""Bước 4: FFmpeg ghép ảnh + giọng đọc + phụ đề + nhạc nền thành MP4."""
import os
import random
import shutil
import subprocess

from common import ROOT, SIZES, context, die, parser, read_json, slug

FPS = 30
TAIL = 0.6  # giây giữ hình sau khi hết lời
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        die(f"{cmd[0]} thất bại:\n{r.stderr[-2000:]}")
    return r.stdout


def stamp(seconds):
    cs = max(0, round(seconds * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def subtitles(words, size):
    """Ngắt theo cảnh và dấu câu, rồi chia đều thành cụm tối đa 5 từ để không rơi chữ lẻ."""
    phrases = []
    for w in words:
        if not phrases or w["scene"] != phrases[-1][-1]["scene"] or phrases[-1][-1]["text"][-1] in ".,!?;:":
            phrases.append([])
        phrases[-1].append(w)
    groups = []
    for phrase in phrases:
        count = -(-len(phrase) // 5)
        size_, extra = divmod(len(phrase), count)
        pos = 0
        for i in range(count):
            step = size_ + (i < extra)
            groups.append(phrase[pos:pos + step])
            pos += step
    width, height = size
    head = (
        f"[Script Info]\nScriptType: v4.00+\nPlayResX: {width}\nPlayResY: {height}\nWrapStyle: 0\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # MarginV chừa chỗ cho nút và caption của Reels.
        "Style: Sub,Be Vietnam Pro,72,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,6,2,2,110,110,{round(height * 0.24)},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    rows = []
    for i, g in enumerate(groups):
        # Giữ phụ đề tới cụm kế tiếp nếu khoảng lặng ngắn, tránh nhấp nháy.
        end = g[-1]["end"]
        if i + 1 < len(groups) and groups[i + 1][0]["start"] - end < 0.5:
            end = groups[i + 1][0]["start"]
        text = " ".join(w["text"] for w in g).replace("\\", "/").replace("{", "(").replace("}", ")")
        rows.append(f"Dialogue: 0,{stamp(g[0]['start'])},{stamp(end)},Sub,,0,0,0,,{text}")
    return head + "\n".join(rows) + "\n"


def pick_bgm(page_key, day):
    folder = ROOT / "assets" / "bgm" / page_key
    tracks = sorted(p for p in folder.glob("*") if p.suffix.lower() in AUDIO_EXT) if folder.exists() else []
    if not tracks:
        print(f"CẢNH BÁO: {folder} chưa có nhạc, video chỉ có giọng đọc")
        return None
    return random.Random(day).choice(tracks)


def build(ratio, images, timing, duration, bgm, out):
    width, height = SIZES[ratio]
    # Mỗi cảnh kéo dài tới lúc cảnh sau bắt đầu nói; cảnh cuối giữ tới hết video.
    cuts = [0] + [round(s["start"] * FPS) for s in timing["scenes"][1:]] + [round(duration * FPS)]
    ass = out / f"subtitles_{slug(ratio)}.ass"
    ass.write_text(subtitles(timing["words"], (width, height)), encoding="utf-8")
    # Dùng đường dẫn tương đối để không phải escape ổ đĩa Windows trong filter.
    fonts = os.path.relpath(ROOT / "assets" / "fonts", out).replace(os.sep, "/")

    cmd, graph = ["ffmpeg", "-y", "-v", "error"], []
    for i, image in enumerate(images):
        frames = max(1, cuts[i + 1] - cuts[i])
        cmd += ["-i", os.path.relpath(image, out)]
        progress = f"on/{frames}"
        zoom = f"1+0.10*{progress}" if i % 2 == 0 else f"1.10-0.10*{progress}"
        # Phóng 2x trước zoompan để chuyển động không bị giật.
        graph.append(
            f"[{i}:v]scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
            f"crop={width * 2}:{height * 2},setsar=1,"
            f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={FPS},"
            f"format=yuv420p[v{i}]")
    n = len(images)
    graph.append("".join(f"[v{i}]" for i in range(n))
                 + f"concat=n={n}:v=1:a=0,ass={ass.name}:fontsdir={fonts}[v]")
    cmd += ["-i", "voiceover.mp3"]
    voice = f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{duration:.3f}"
    if bgm:
        cmd += ["-stream_loop", "-1", "-i", os.path.relpath(bgm, out)]
        graph.append(f"{voice},asplit[vo][key]")
        graph.append(f"[{n + 1}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{duration:.3f},"
                     f"loudnorm=I=-26:TP=-3,aresample=48000,"
                     f"afade=t=in:d=0.5,afade=t=out:st={max(0, duration - 1.5):.3f}:d=1.5[bg]")
        graph.append("[bg][key]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[duck]")
        graph.append("[vo][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
    else:
        graph.append(f"{voice},loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
    final = f"video_{slug(ratio)}.mp4"
    # Dựng ra file tạm rồi mới đổi tên, để lỗi giữa chừng không để lại MP4 hỏng.
    partial = f"video_{slug(ratio)}.partial.mp4"
    cmd += ["-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-t", f"{duration:.3f}", "-movflags", "+faststart", partial]
    run(cmd, out)
    os.replace(out / partial, out / final)
    print(f"Đã tạo {out / final} ({duration:.1f} giây)")


def main():
    args = parser(__doc__).parse_args()
    page, out = context(args)
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        die("chưa cài FFmpeg (cần cả ffmpeg và ffprobe)")
    brief, timing = read_json(out / "brief.json"), read_json(out / "timing.json")
    spoken = " ".join(" ".join(s["narration"].split()) for s in brief["scenes"])
    if spoken.split() != timing["source"]["text"].split():
        die("lời đọc trong brief.json đã đổi sau khi tạo giọng. Chạy lại 03_eleven_tts.py")
    manifest = read_json(out / "images" / "manifest.json")
    length = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                        "voiceover.mp3"], out))
    bgm = pick_bgm(args.page, out.name)
    for ratio in page["formats"]:
        images = []
        for i in range(1, len(brief["scenes"]) + 1):
            entry = manifest.get(f"{slug(ratio)}_{i:02d}")
            if not entry or not (out / "images" / entry["file"]).exists():
                die(f"thiếu ảnh cảnh {i} tỷ lệ {ratio}. Chạy lại 02_gemini_assets.py")
            images.append(out / "images" / entry["file"])
        build(ratio, images, timing, length + TAIL, bgm, out)


if __name__ == "__main__":
    main()
