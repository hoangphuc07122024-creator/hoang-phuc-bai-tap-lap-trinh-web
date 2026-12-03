# Phân tích phong cách edit – video mẫu (event recap, 9:16)

Nguồn: thư mục Drive "video mẫu" → `export_1796274893900.mov` (xuất từ CapCut, 576×1024, 30fps, 44.8s).

## Nhạc
- Tempo **~129 BPM** → 1 beat ≈ **0.465s**, beat đầu ở ~0.07s.
- Năng lượng theo thời gian:
  | Thời điểm | Nhạc | Hình |
  |---|---|---|
  | 0 – 6s | intro nhẹ, có nhịp rõ | cắt **mỗi 1 beat** (~0.5s), đen trắng |
  | 6 – 13s | lắng xuống (gần như tắt ở 10–12s) | cắt mỗi 2 beat, cận sản phẩm, đen trắng |
  | **13s – drop** | nhạc vào mạnh | cắt mỗi 2 beat (~0.93s), toàn cảnh sự kiện, màu bắt đầu nhạt dần vào |
  | 32 – 33.5s | ngắt nhịp (break) | giữ 1 cảnh |
  | **34s – drop 2** | to nhất | màu đầy đủ, cận nhân vật chính, punch-in |
  | 38 – 42s | đuôi | cảnh xoay ngược/overhead, rồi kết đen |
- Nhạc là sound TikTok có sẵn; khi dùng nên chọn trong thư viện nhạc của CapCut/TikTok bài có tempo 125–130 BPM có đoạn lắng + drop.

## Kỹ thuật edit
1. **Cắt đúng beat** – mọi điểm chuyển cảnh rơi vào beat (1 beat ở intro, 2 beat ở phần chính).
2. **Màu theo câu chuyện**: đen trắng tương phản cao (0–14s) → desaturate (15–31s) → màu đầy đủ ở cao trào (32–37s).
3. **Chuyển cảnh cứng (hard cut)** là chính; thêm motion blur / whip ở vài cảnh sản phẩm (~22s).
4. **Punch-in zoom** xen kẽ giữa 2 cảnh liên tiếp cùng góc.
5. **Split-screen 3 tầng** (~25s) để dồn nhiều khoảnh khắc vào 1 beat.
6. **Thứ tự cảnh**: nhân vật đến (walk-in) → chi tiết sản phẩm → khách/không khí → trên sân khấu → cận nhân vật chính → cảnh xoay/kết.
7. Tỉ lệ 9:16, không chữ, không hiệu ứng rườm rà.

## Tự dựng bằng script
Cần `ffmpeg` + Python 3. Bỏ clip của bạn vào một thư mục (đặt tên theo thứ tự muốn xuất hiện):
```bash
python3 beat_edit.py --music nhac.mp3 --clips clips/ --out ket_qua.mp4 --bpm 129
```
Script tự cắt đúng beat, chỉnh màu theo từng đoạn như bảng trên, xuất 1080×1920. Nếu nhạc có tempo khác, đổi `--bpm`; nếu beat đầu bị lệch, chỉnh `--offset`.
