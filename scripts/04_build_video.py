"""Bước 4: FFmpeg ghép ảnh + giọng đọc + phụ đề + nhạc nền thành MP4."""
import os
import random
import re
import shutil
import subprocess

from common import ROOT, SIZES, context, die, parser, read_json, slug

FPS = 30
TAIL = 0.6  # giây giữ hình sau khi hết lời
FADE = 10  # số khung hình chuyển cảnh, phải chẵn
LONG_SCENE = 4.5  # giây; cảnh dài hơn được cắt làm hai cú máy
MIN_SHOT = 1.6  # giây
NUMERALS = {"một": 1, "hai": 2, "ba": 3, "bốn": 4, "năm": 5}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        die(f"{cmd[0]} thất bại:\n{r.stderr[-2000:]}")
    return r.stdout


def stamp(seconds):
    cs = max(0, round(seconds * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def colour(hex_rgb):
    """#RRGGBB thành màu ASS (BGR)."""
    r, g, b = re.fullmatch(r"#(..)(..)(..)", hex_rgb).groups()
    return f"{b}{g}{r}".upper()


def clean(text):
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def split_phrases(words):
    """Ngắt theo cảnh và dấu câu."""
    phrases = []
    for w in words:
        if not phrases or w["scene"] != phrases[-1][-1]["scene"] or phrases[-1][-1]["text"][-1] in ".,!?;:":
            phrases.append([])
        phrases[-1].append(w)
    return phrases


def steps(phrases, scenes):
    """Tìm các mốc đếm đứng riêng ("Một,", "Dòng hai,") và trả về (số, bắt đầu, kết thúc)."""
    found = []
    for phrase in phrases:
        last = phrase[-1]["text"].lower()
        if len(phrase) <= 2 and last.endswith(",") and last[:-1] in NUMERALS:
            found.append((NUMERALS[last[:-1]], phrase[0]["start"], phrase[0]["scene"]))
    if [n for n, _, _ in found] != list(range(1, len(found) + 1)) or len(found) < 2:
        return []
    rows = []
    for i, (number, start, scene) in enumerate(found):
        end = scenes[scene]["end"]
        if i + 1 < len(found):
            end = min(end, found[i + 1][1])
        rows.append((number, start, end))
    return rows


def balance(title, limit=18):
    """Chia tiêu đề thành các dòng dài gần bằng nhau."""
    words = title.split()
    lines = max(1, -(-len(title) // limit))
    target, out, line = len(title) / lines, [], ""
    for w in words:
        if line and len(out) < lines - 1 and len(line) + len(w) / 2 > target:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return out + [line]


def subtitles(timing, title, accent, size):
    """Phụ đề từng cụm tối đa 5 từ, từ đang đọc đổi màu; kèm tiêu đề mở đầu và số thứ tự bước."""
    phrases = split_phrases(timing["words"])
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
    tone = colour(accent)
    head = (
        f"[Script Info]\nScriptType: v4.00+\nPlayResX: {width}\nPlayResY: {height}\nWrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # MarginV chừa chỗ cho nút và caption của Reels.
        "Style: Sub,Be Vietnam Pro,80,&H00FFFFFF,&H00FFFFFF,&H50000000,&H70000000,"
        f"-1,0,0,0,100,100,0,0,1,5,3,2,90,90,{round(height * 0.22)},1\n"
        "Style: Title,Be Vietnam Pro,84,&H00FFFFFF,&H00FFFFFF,&H50000000,&H70000000,"
        "-1,0,0,0,100,100,0,0,1,4,3,7,0,0,0,1\n"
        f"Style: Shape,Be Vietnam Pro,84,&H00{tone},&H00{tone},&H00{tone},&H00000000,"
        "-1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1\n"
        f"Style: Number,Be Vietnam Pro,210,&H00{tone},&H00{tone},&H50000000,&H70000000,"
        "-1,0,0,0,100,100,0,0,1,5,3,7,0,0,0,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    rows = []

    def add(layer, start, end, style, text):
        rows.append(f"Dialogue: {layer},{stamp(start)},{stamp(end)},{style},,0,0,0,,{text}")

    # Tiêu đề trong cảnh đầu, vạch màu bên trái; đặt dưới vùng nút phía trên của Reels.
    left, top, line_height = 90, round(height * (0.15 if height > 1500 else 0.07)), 104
    lines = balance(clean(title))
    leave = timing["scenes"][0]["end"]
    bar = line_height * len(lines)
    add(1, 0, leave, "Shape", f"{{\\pos({left},{top})\\fad(0,250)\\p1}}m 0 0 l 12 0 12 {bar} 0 {bar}")
    for i, line in enumerate(lines):
        add(1, 0, leave, "Title", f"{{\\pos({left + 40},{top + i * line_height})\\fad(0,250)}}{line}")

    # Số thứ tự bước ở góc trên bên trái, không đóng khung để khỏi giống logo.
    for number, start, end in steps(phrases, timing["scenes"]):
        add(1, start, end, "Number", f"{{\\pos({left},{top - 40})\\fad(150,150)}}{number}")

    for i, g in enumerate(groups):
        # Giữ phụ đề tới cụm kế tiếp nếu khoảng lặng ngắn, tránh nhấp nháy.
        end = g[-1]["end"]
        if i + 1 < len(groups) and groups[i + 1][0]["start"] - end < 0.5:
            end = groups[i + 1][0]["start"]
        for k, w in enumerate(g):
            until = g[k + 1]["start"] if k + 1 < len(g) else end
            text = " ".join(f"{{\\1c&H{tone}&}}{clean(x['text'])}{{\\1c&HFFFFFF&}}" if j == k else clean(x["text"])
                            for j, x in enumerate(g))
            add(0, w["start"], until, "Sub", text)
    return head + "\n".join(rows) + "\n"


def plan_shots(timing, duration):
    """Mỗi cảnh là một cú máy; cảnh dài được cắt sang khung hẹp hơn tại chỗ ngắt câu gần giữa.

    Trả về danh sách (cảnh, khung đầu, khung cuối, có phải khung hẹp).
    """
    starts = [0.0] + [s["start"] for s in timing["scenes"][1:]] + [duration]
    phrases = split_phrases(timing["words"])
    shots = []
    for i in range(len(starts) - 1):
        begin, end = starts[i], starts[i + 1]
        cut = None
        if end - begin > LONG_SCENE:
            marks = [p[0]["start"] for p in phrases if p[0]["scene"] == i
                     and p[0]["start"] - begin >= MIN_SHOT and end - p[0]["start"] >= MIN_SHOT]
            if marks:
                cut = min(marks, key=lambda t: abs(t - (begin + end) / 2))
        edges = [begin, cut, end] if cut else [begin, end]
        for k in range(len(edges) - 1):
            shots.append((i, round(edges[k] * FPS), round(edges[k + 1] * FPS), k == 1))
    return shots


def pick_bgm(page_key, day):
    folder = ROOT / "assets" / "bgm" / page_key
    tracks = sorted(p for p in folder.glob("*") if p.suffix.lower() in AUDIO_EXT) if folder.exists() else []
    if not tracks:
        print(f"CẢNH BÁO: {folder} chưa có nhạc, video chỉ có giọng đọc")
        return None
    return random.Random(day).choice(tracks)


def build(ratio, images, timing, title, accent, duration, bgm, out):
    width, height = SIZES[ratio]
    ass = out / f"subtitles_{slug(ratio)}.ass"
    ass.write_text(subtitles(timing, title, accent, (width, height)), encoding="utf-8")
    # Dùng đường dẫn tương đối để không phải escape ổ đĩa Windows trong filter.
    fonts = os.path.relpath(ROOT / "assets" / "fonts", out).replace(os.sep, "/")

    cmd, graph = ["ffmpeg", "-y", "-v", "error"], []
    shots = plan_shots(timing, duration)
    half = FADE // 2
    for n, (scene, begin, end, tight) in enumerate(shots):
        cmd += ["-i", os.path.relpath(images[scene], out)]
        # Kéo dài hai đầu nửa đoạn chuyển cảnh, để tâm chuyển cảnh rơi đúng vào lúc đổi câu.
        frames = end - begin + (half if n else 0) + (half if n + 1 < len(shots) else 0)
        ease = f"(1-cos(PI*on/{frames}))/2"
        base, travel = (1.20, 0.06) if tight else (1.0, 0.08)
        zoom = f"{base}+{travel}*{ease}" if n % 2 == 0 else f"{base + travel}-{travel}*{ease}"
        # Bản 4:5 cắt lệch lên trên vì ảnh chừa trống phần dưới, tránh mất đầu nhân vật.
        # Phóng 2x trước zoompan để chuyển động không bị giật. Khung hẹp lấy cao hơn giữa ảnh để giữ khuôn mặt.
        rise = "0.42" if tight else "0.5"
        graph.append(
            f"[{n}:v]scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={width * 2}:{height * 2}:(iw-ow)/2:(ih-oh)*0.28,setsar=1,"
            f"zoompan=z='{zoom}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)*{rise}':d={frames}:s={width}x{height}:fps={FPS},"
            f"unsharp=5:5:0.5,format=yuv420p,settb=1/{FPS}[v{n}]")
    n = len(shots)
    label = "v0"
    for k in range(1, n):
        graph.append(f"[{label}][v{k}]xfade=transition=fade:duration={FADE / FPS:.4f}:"
                     f"offset={(shots[k][1] - half) / FPS:.4f}[x{k}]")
        label = f"x{k}"
    # Cân màu nhẹ và phủ tối dần ở trên, dưới để chữ dễ đọc trên nền sáng.
    graph.append(f"color=black:s={width}x{height}:r={FPS}:d={1 / FPS:.4f},format=yuva420p,"
                 "geq=lum=16:cb=128:cr=128:a='255*(0.62*pow(clip((Y/H-0.55)/0.45,0,1),1.2)"
                 "+0.38*pow(clip((0.36-Y/H)/0.36,0,1),1.2))'[shade]")
    graph.append(f"[{label}]eq=contrast=1.04:saturation=1.05[graded]")
    graph.append(f"[graded][shade]overlay=eof_action=repeat:format=auto,ass={ass.name}:fontsdir={fonts},"
                 "format=yuv420p[v]")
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
        build(ratio, images, timing, brief["title"], page.get("accent", "#FFC845"), length + TAIL, bgm, out)


if __name__ == "__main__":
    main()
