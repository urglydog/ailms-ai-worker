Kính gửi Ban tổ chức và quý Người đánh giá,

Nhóm tác giả xin cảm ơn hai người đánh giá đã nhận xét chi tiết. Bản cập nhật đã chỉnh sửa như sau.

**Về số liệu.** Trong thời gian chờ phản biện, nhóm đã tối ưu lại pipeline và đo lại toàn bộ thực nghiệm trên máy chủ. Các thay đổi gồm:
- Tăng tốc bằng FFmpeg atempo thay cho SSML.
- Dịch mỗi đoạn trong một lời gọi, có giới hạn số ký tự.
- Rút gọn theo lô.
- Xử lý theo dây chuyền.

Toàn bộ số liệu trong bài đã được thay bằng kết quả đo lại (780 câu, cùng bốn bài giảng):
- Độ lệch thời lượng mỗi câu giảm từ 1,89 xuống 0,19 giây.
- Độ trễ tuyệt đối trung bình sau khi ghép là 0,40 giây.
- Thời gian xử lý khoảng 16 giây cho mỗi phút video, đo trên máy chủ với bốn tác vụ thật. Bản trước là khoảng 110 giây.

**Người đánh giá A**
1. Research gap và định vị đóng góp:
   - Mục Giới thiệu có thêm một đoạn nêu rõ khoảng trống nghiên cứu.
   - Mục Nghiên cứu liên quan có thêm tiểu mục "Khoảng trống nghiên cứu" và Bảng I so sánh các hướng kiểm soát thời lượng.
   - Đóng góp được định vị lại là phương pháp điều phối thích ứng hai tầng các dịch vụ AI, không phải một thuật toán lồng tiếng mới. Bài không khẳng định vượt trội so với các phương pháp có huấn luyện.
   - Phần Tóm tắt được sửa theo cùng hướng.
2. Hình 1 được vẽ lại để làm nổi bật:
   - Tầng 1: lời nhắc dịch.
   - Tầng 2: hậu xử lý thích ứng.
   - Vòng lặp rút gọn theo lô và luồng cập nhật tốc độ đọc.
   - Các khối là đóng góp của nhóm được tô xám.
3. Algorithm 1 được bổ sung các nội dung:
   - Xử lý khung thời lượng gốc bằng 0.
   - Xử lý TTS thất bại (thử lại, sau đó chạy lại đoạn và giữ tiếng gốc) và TTS trả âm thanh rỗng.
   - Xử lý khi lời gọi rút gọn lỗi.
   - Tính lại thời lượng sau khi tăng tốc.
   - Cờ cảnh báo cho câu vẫn vượt ngưỡng.
   - Đầu ra gồm âm thanh, thời lượng thực tế, hệ số tăng tốc cuối, số vòng rút gọn, độ lệch còn lại và cờ cảnh báo.

   Về ràng buộc ngữ nghĩa: bài nêu rõ ràng buộc này nằm trong lời nhắc rút gọn. Pipeline chưa có bước kiểm tra ngữ nghĩa tự động; độ bảo toàn ý được đánh giá thủ công (mục V-C).

**Người đánh giá B**
- Các hạn chế được bổ sung vào mục Thảo luận:
  - Chưa đo chất lượng bản dịch (COMET hoặc chấm của người).
  - LLM không tất định. Phương án đề xuất đã được chạy hai lần, cho độ lệch 0,19 và 0,194 giây.
  - Quy tắc chấm độ bảo toàn ý cần được thống nhất trước khi chấm.
- Hạn chế chưa có đánh giá MOS được giữ và nêu trong hướng phát triển.
- Thời gian xử lý nay được đo trên máy chủ với tác vụ thật, như đã nêu ở trên.

Trân trọng,
Nhóm tác giả
