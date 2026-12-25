# auto-fanpage-video-pipeline

Chủ đề → brief (Claude) → ảnh (Gemini) → giọng đọc (ElevenLabs) → MP4 có phụ đề và nhạc (FFmpeg).

## Cài đặt

Cần Python 3.10+ và FFmpeg.

    pip install -r requirements.txt

1. Điền 3 khóa vào `config/.env` (mẫu: `.env.example`).
2. Trong `config/pages_config.json`, điền `name`, `niche`, `audience`, `cta`, `voice_id` cho từng Page. `accent` là màu nhấn (dạng `#RRGGBB`) cho từ đang đọc, tiêu đề và số bước.
3. Chép nhạc có giấy phép vào `assets/bgm/<page>/`. Không có nhạc thì video chỉ có giọng đọc.

## Chạy

    python run_pipeline.py --page page_1 --topic "Chủ đề kèm số liệu thật"
    python run_pipeline.py --page page_1 --resume

Lệnh đầu dừng sau `brief.json` để người duyệt. Lệnh sau làm tiếp. Thêm `--no-review` để chạy thẳng.
Chạy lại không tính phí cho ảnh và giọng đã có, trừ khi nội dung đổi hoặc dùng `--force`.

Kết quả ở `output/<page>/<ngày>/`: `video_9x16.mp4`, `video_4x5.mp4`, `brief.json` (có caption, hashtag).
Mỗi Page một video mỗi ngày; `--force` ghi đè video cùng ngày.

`post_times` mới chỉ được chép vào `brief.json`. Quy trình chưa tự đăng lên Facebook.

## Chạy trong phiên Claude Code trên cloud

- Script 02 và 03 gọi thẳng API nên cần khóa Gemini và ElevenLabs. Đợt chạy đầu chưa dùng được
  hai khóa này; ảnh và giọng được tạo qua connector ElevenLabs trong phiên Claude.
- Không có khóa: tạo ảnh và giọng qua connector, đưa vào bằng `scripts/import_assets.py` (xem đầu file),
  rồi chạy `run_pipeline.py --resume`. Bước 2 và 3 tự bỏ qua phần đã nhận, không gọi API.
- Không dùng khóa Claude: Claude trong phiên tự viết `brief.json`, rồi kiểm tra bằng
  `python scripts/01_claude_brief.py --page page_1 --check`. Sau đó chạy `run_pipeline.py --resume`.
