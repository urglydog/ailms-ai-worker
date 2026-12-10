# Kế hoạch đo tự động độ đồng bộ hình và tiếng (Dual Player)

Đây là kế hoạch, chưa thực hiện. Mục tiêu là có số đo bằng code cho câu hỏi: "phát trên trình duyệt thì tiếng lồng có khớp hình không".

Hiện bài báo mới đo phía server: âm thanh ghép ra có khớp mốc câu gốc không. Phía trình duyệt chưa có số đo nào.

## 1. Đối tượng đo

Đối tượng là `fe/hooks/useDualPlayerSync.ts`, gồm hai hàm:

- `useDualPlayerSync`: cặp thẻ `<video>` (tắt tiếng, làm đồng hồ chuẩn) và `<audio>` (bản lồng tiếng MP3).
- `useYouTubeDualPlayerSync`: cặp video YouTube IFrame và `<audio>`, đọc thời gian bằng `getCurrentTime()` và tua bằng `seekTo()`.

Cả hai dùng chung cơ chế:

- Mỗi 250 ms (`SYNC_INTERVAL_MS`) kiểm tra một lần.
- Nếu lệch `|video.currentTime − offset − audio.currentTime|` vượt 0,2 s (`DRIFT_TOLERANCE_SEC`) thì gán lại `audio.currentTime`.
- Chuyển tiếp các sự kiện `play`, `pause`, `seeked`, `ratechange`.

## 2. Ba cấp kiểm thử, từ rẻ đến đắt

### Cấp 1: unit test bằng Vitest (repo fe đã có Vitest)

- Tạo file `fe/hooks/useDualPlayerSync.test.tsx`.
- Giả lập `HTMLMediaElement` (`currentTime`, `playbackRate`, `play()`, `pause()`, `dispatchEvent`) và dùng `vi.useFakeTimers()`.
- Giả lập YouTube player bằng một object có `getCurrentTime` và `seekTo`.
- Các ca kiểm tra:

| Ca | Kỳ vọng |
|---|---|
| Lệch 0,15 s | Không sửa (dưới ngưỡng) |
| Lệch 0,5 s | Trong vòng ≤ 250 ms, `audio.currentTime` được gán đúng `video.currentTime − offset` |
| `play`, `pause` trên video | Audio làm theo |
| `seeked` tới phút 5 | Audio nhảy tới đúng phút 5 trừ offset |
| `ratechange` lên 1,5× | `audio.playbackRate = 1,5` |
| Unmount | Gỡ hết listener và `clearInterval` (không rò bộ nhớ) |
| `offset` ≠ 0 | Mốc đích trừ đúng offset, không âm |

Kết quả cấp này chứng minh logic đúng. Nó chưa đo được độ lệch thật trên trình duyệt.

### Cấp 2: đo độ lệch thật trong trình duyệt (Playwright + Chromium)

- Thêm `@playwright/test` (dev dependency của fe) và tạo script `fe/e2e/dual-player-sync.spec.ts`.
- Dữ liệu: một trang thử dùng chính component Dual Player, một video MP4 thật khoảng 10 phút và file MP3 lồng tiếng thật của bài đó, lấy từ B2.
- Cách đo: chèn script lấy mẫu mỗi 100 ms giá trị `drift = video.currentTime − offset − audio.currentTime`, rồi ghi ra JSON.
- Các kịch bản:

| Kịch bản | Mô tả |
|---|---|
| S1 | Phát liên tục 10 phút |
| S2 | Tua ngẫu nhiên 20 lần (seed cố định) |
| S3 | Đổi tốc độ 0,75×, 1,25×, 1,5×, 2× |
| S4 | Tạm dừng rồi phát lại 10 lần |
| S5 | Mạng chậm, dùng throttle của DevTools (Fast 3G) để gây chờ tải |
| S6 | Chuyển tab nền 30 s rồi quay lại (trình duyệt hạ tần suất timer) |

- Chỉ số ghi lại:
  - Độ lệch trung bình, P95, max.
  - % thời gian lệch > 0,2 s.
  - Thời gian hồi phục sau mỗi lần tua hoặc đổi tốc độ (từ lúc lệch cho tới khi lệch ≤ 0,2 s).
  - Số lần phải gán lại `audio.currentTime`.
- Đầu ra: một bảng theo kịch bản, tương tự Bảng IV của bài báo.
- Chạy được không cần người, đưa vào CI nếu muốn.

Hạn chế cần ghi rõ: `currentTime` là đồng hồ của phần tử media, chưa phải thời điểm âm thanh thực sự phát ra loa (còn độ trễ đầu ra `AudioContext.outputLatency`, thường dưới 50 ms) hay khung hình thực sự hiện lên.

### Cấp 3 (tùy chọn): đo đầu-cuối bằng tín hiệu đánh dấu

Cấp này dùng để đo đúng "nghe thấy so với nhìn thấy".

- Tạo bằng FFmpeg một video thử có **khung trắng nhấp nháy** tại các mốc biết trước, ví dụ mỗi 10 s.
- Tạo file MP3 có **tiếng bíp 1 kHz** tại đúng các mốc đó.
- Trong trang thử:
  - `requestVideoFrameCallback` cho thời điểm khung trắng được trình bày (`expectedDisplayTime`).
  - Nối `<audio>` vào Web Audio `AnalyserNode` để phát hiện thời điểm tiếng bíp bắt đầu.
  - Lấy hiệu hai thời điểm này cho mỗi mốc.
- Chạy cùng các kịch bản S1–S4 và báo cáo độ lệch theo mili-giây.
- So với ngưỡng cảm nhận lệch tiếng–hình thường được trích dẫn. Trích nguồn cụ thể khi viết; không tự đặt con số.

## 3. Phạm vi và thứ tự làm

1. Cấp 1: khoảng nửa ngày, không cần dữ liệu thật. Làm trước.
2. Cấp 2: khoảng 1–2 ngày. Cần một bài đã lồng tiếng trên server và trang thử chạy local (`npm run dev`).
3. Cấp 3: chỉ làm nếu cần số liệu "người nghe thấy" cho bài báo hoặc buổi bảo vệ.

Riêng luồng YouTube: cấp 2 và 3 cần mạng và phụ thuộc chính sách nhúng của YouTube. Nên đo luồng MP4 trước, YouTube sau.

## 4. Lưu ý khi đưa vào báo cáo

- Chỉ ghi số đã đo. Ngưỡng 0,2 s là cấu hình trong code, không phải kết quả đo.
- Ghi rõ trình duyệt, phiên bản, máy và mạng khi đo.
- Bản Word KLTN đang ghi 0,25 s. Code là 0,2 s; cần thống nhất trước khi đo.
