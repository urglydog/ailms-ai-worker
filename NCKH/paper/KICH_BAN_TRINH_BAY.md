# Kịch bản trình bày — SSRC-II'2026

**Bài báo:** Pipeline lồng tiếng tự động cho video bài giảng trực tuyến với cơ chế điều chỉnh tốc độ đọc thích ứng
**Thời lượng:** 10 phút = 8 phút trình bày + 2 phút hỏi đáp · **Ngôn ngữ:** tiếng Việt
**Số liệu lấy từ:** `main.tex` (bản nộp 05/12/2026). Mọi con số bên dưới đã đối chiếu với bài.

> Cách dùng: mỗi mục có **Trên slide** (chỉ để ít chữ, lấy hình/bảng từ bài) và **Lời nói** (đọc nguyên văn hoặc diễn đạt lại). Tổng lời nói khoảng 1.400 tiếng (mỗi âm tiết một tiếng): nói đều tay 180 tiếng/phút ≈ 7 phút 45 giây, nói chậm 160 tiếng/phút ≈ 8 phút 45 giây. **Hãy đọc thử một lần có bấm giờ**; nếu quá 8 phút thì cắt theo mục "Nếu bị giục giờ". Chữ in đậm là con số nên nhấn mạnh. Thay `[tên]` bằng tên người nói.

---

## Slide 1 — Mở đầu và bối cảnh (0:45)

**Trên slide:** tên bài, tên nhóm (Nguyễn Hữu Sang, Nguyễn Chí Thiện, ThS. Nguyễn Thị Hoàng Khánh), logo trường; một hình minh họa video tiếng Anh có phụ đề.

**Lời nói:**
Kính chào quý thầy cô và các bạn. Em là [tên], thuộc nhóm tác giả của bài báo "Pipeline lồng tiếng tự động cho video bài giảng trực tuyến với cơ chế điều chỉnh tốc độ đọc thích ứng". Nhóm gồm bạn Nguyễn Hữu Sang, em Nguyễn Chí Thiện, dưới sự hướng dẫn của ThS. Nguyễn Thị Hoàng Khánh.

Phần lớn khóa học chất lượng cao trên mạng được giảng bằng tiếng Anh, và người học Việt Nam thường xem kèm phụ đề. Nhưng khi vừa đọc chữ, vừa nhìn mã nguồn hay thao tác trên màn hình, sự chú ý bị chia đôi. Lý thuyết học đa phương tiện cho thấy điều này làm tăng tải nhận thức và giảm khả năng ghi nhớ. Lồng tiếng sang tiếng Việt giúp người học dành toàn bộ mắt cho nội dung bài giảng. Vấn đề là lồng tiếng thủ công không thể làm cho hàng nghìn video.

---

## Slide 2 — Vấn đề: khớp thời lượng (1:00)

**Trên slide:** ba ý ngắn: (1) Tự động hóa được: nhận dạng → dịch → giọng nói. (2) Khó ở chỗ: câu lồng tiếng phải khớp thời lượng câu gốc. (3) Bài 15 phút ghép đơn giản: trễ **96 giây** ở cuối.

**Lời nói:**
Ngày nay ta có thể tự động hóa toàn bộ: nhận dạng giọng nói, dịch bằng mô hình ngôn ngữ lớn, rồi tổng hợp giọng nói. Nhưng lồng tiếng khác dịch phụ đề ở một điểm: câu lồng tiếng phải khớp thời lượng với câu gốc. Câu tiếng Việt thường dài hơn câu tiếng Anh. Nếu cứ đọc nguyên văn, âm thanh trễ dần so với hình. Trong thử nghiệm sơ bộ của nhóm, một bài 15 phút ghép theo cách đơn giản đã trễ tới **96 giây** ở cuối bài. Còn nếu tăng tốc quá đà thì giọng đọc khó nghe.

Các nghiên cứu trước xử lý bằng cách can thiệp vào mô hình dịch và phải huấn luyện lại. Nhưng một hệ thống quản lý học tập thực tế thường chỉ gọi mô hình ngôn ngữ, nhận dạng và giọng nói qua API. Ta không sửa được mô hình, chỉ điều khiển được lời nhắc, thứ tự gọi và phần xử lý âm thanh phía sau, mà mỗi lời gọi đều tốn tiền và thời gian. Câu hỏi của nhóm là: làm sao điều phối các dịch vụ có sẵn để bản lồng tiếng khớp thời lượng, với ít lời gọi và đủ nhanh để chạy trong một hệ thống thật.

---

## Slide 3 — Đóng góp (0:45)

**Trên slide:** Bảng I của bài (Huấn luyện / LLM API / Hậu xử lý / Trong LMS) rút gọn còn 2 dòng: "Dịch đẳng cự, VideoDubber: có huấn luyện, không trong LMS" và "Bài này: không huấn luyện, dùng LLM API, có hậu xử lý, trong LMS". Bên dưới: "Điều phối thích ứng hai tầng".

**Lời nói:**
Xin nói rõ ngay: nhóm không đề xuất một mô hình hay thuật toán lồng tiếng mới, và không khẳng định vượt trội so với các phương pháp có huấn luyện. Đóng góp của nhóm là cách điều phối hai tầng. Tầng một nằm ở lời nhắc dịch: mỗi câu được kèm ngân sách thời lượng và giới hạn số ký tự. Tầng hai nằm ở hậu xử lý: đo thời lượng thật của giọng tổng hợp, rồi tùy từng câu mà giữ nguyên, tăng tốc hoặc rút gọn. Thêm vào đó là kiến trúc chia đoạn mười phút xử lý theo dây chuyền để chạy được trên hệ thống LinguaLearn thật.

---

## Slide 4 — Tầng 1: nhận dạng và dịch có ràng buộc (1:15)

**Trên slide:** Hình 1 (sơ đồ pipeline) với khung "Tầng 1" được tô nổi; công thức giới hạn ký tự: C_i = ⌊ ĉ_v · T_i · 1,15 ⌋.

**Lời nói:**
Đây là pipeline. Video được chia thành các đoạn cố định mười phút, mỗi đoạn xử lý độc lập. Với mỗi đoạn, Whisper nhận dạng giọng nói và trả về từng câu cùng mốc thời gian. Một chi tiết nhỏ: nhóm lấy mốc bắt đầu theo từ đầu tiên của câu, vì mốc cấp câu hay gộp cả phần nhạc mở đầu, làm lời lồng tiếng đè lên đoạn không có lời.

Sau đó toàn bộ câu của đoạn được dịch trong **một** lời gọi mô hình ngôn ngữ, để mô hình nắm ngữ cảnh và dịch thuật ngữ nhất quán. Mỗi câu đi kèm khung thời lượng gốc và giới hạn số ký tự. Giới hạn này bằng tốc độ đọc của chính giọng tổng hợp, nhân thời lượng câu, nhân hệ số một phẩy mười lăm. Tốc độ đọc không phải con số cố định theo ngôn ngữ mà được đo từ lượt tổng hợp đầu rồi cập nhật dần. Ý tưởng gần với dịch đẳng cự, nhưng thực hiện qua lời nhắc nên không cần huấn luyện.

---

## Slide 5 — Tầng 2: điều chỉnh tốc độ đọc thích ứng (1:15)

**Trên slide:** công thức R_i = thời lượng giọng tổng hợp / thời lượng gốc, và ba nhánh: R ≤ 1: giữ nguyên · 1 < R ≤ 1,3: tăng tốc atempo · R > 1,3: rút gọn theo lô (tối đa 2 vòng), rồi tăng tốc. Ghi chú: câu gốc < 2 giây không rút gọn.

**Lời nói:**
Tiếp theo, các câu được tổng hợp giọng nói song song, và ta tính tỷ số R bằng thời lượng giọng tổng hợp chia cho thời lượng gốc. Có ba trường hợp. Nếu R không quá một thì giữ nguyên. Nếu R từ một đến một phẩy ba thì tăng tốc trực tiếp trên tệp âm thanh bằng bộ lọc atempo của FFmpeg, giữ nguyên cao độ, và không phải gọi lại dịch vụ giọng nói. Nếu R vượt một phẩy ba, các câu vượt ngưỡng của cả đoạn được gửi chung trong một lời gọi để rút gọn, tối đa **hai** vòng.

Câu rất ngắn, dưới hai giây như lời chào hay lời cảm ơn, được để nguyên vì thử nghiệm sơ bộ cho thấy rút gọn cũng hiếm khi đủ. Cuối cùng, câu nào vẫn vượt ngưỡng thì được tăng tối đa ba mươi phần trăm và ghi cảnh báo để quản trị viên xem lại.

---

## Slide 6 — Xếp câu theo mốc tuyệt đối và vận hành (0:45)

**Trên slide:** công thức o_i = max(b_i, o_{i−1} + d_{i−1}); hai gạch đầu dòng: "Trễ không cộng dồn", "Đoạn lỗi: thử lại 3 lần, rồi giữ tiếng gốc".

**Lời nói:**
Một chi tiết quan trọng là cách ghép. Nếu chèn khoảng lặng cố định, phần tràn của câu trước đẩy lùi mọi câu sau và độ trễ cộng dồn. Nhóm đặt mỗi câu theo mốc tuyệt đối: thời điểm phát của câu là giá trị lớn hơn giữa mốc gốc và thời điểm câu trước kết thúc. Nhờ vậy câu tràn chỉ lấn vào khoảng lặng, và gặp khoảng lặng đủ dài là các câu sau trở về đúng mốc gốc.

Về vận hành, đoạn bị lỗi được thử lại ba lần rồi giữ tiếng gốc cho riêng đoạn đó, người học vẫn nghe được các đoạn còn lại. Mỗi cặp bài giảng và ngôn ngữ chỉ lồng tiếng một lần, mọi học viên dùng chung kết quả.

---

## Slide 7 — Kết quả (1:30)

**Trên slide:** một bảng gọn 4 dòng (V1–V4) với 3 cột: độ lệch trung bình (s) 1,89 / 1,25 / 0,29 / **0,19**; câu tràn (%) 96,9 / 90,5 / 46,5 / **30,4**; số lời gọi LLM 7 / 7 / 7 / 20. Bên cạnh 3 con số lớn: **0,40 s** độ trễ trung bình (so với 14,88 s) · **16 s/phút** video (so với 110 s) · **20** lời gọi LLM (so với 286).

**Lời nói:**
Nhóm thực nghiệm trên bốn bài giảng công nghệ thông tin, tổng cộng năm mươi phút và bảy trăm tám mươi câu, so sánh bốn phương án. Độ lệch thời lượng trung bình mỗi câu: dịch không ràng buộc là **một phẩy tám chín giây**. Thêm ngân sách thời lượng còn một phẩy hai lăm. Thêm giới hạn ký tự và tăng tốc còn không phẩy hai chín. Phương án đầy đủ còn **không phẩy mười chín giây**. Tỷ lệ câu dài hơn khung gốc giảm từ chín mươi sáu phẩy chín xuống ba mươi phẩy bốn phần trăm.

Quan trọng hơn là độ trễ trên toàn bài. Khi không điều chỉnh tốc độ, độ trễ trung bình gần mười lăm giây, có câu trễ năm mươi tám giây. Với phương án đề xuất, độ trễ trung bình chỉ **không phẩy bốn giây**, và tổng thời lượng bằng đúng video gốc.

Về chi phí, bốn bài chỉ cần hai mươi lời gọi mô hình ngôn ngữ, so với hai trăm tám mươi sáu của phiên bản trước. Trên hệ thống thật, mỗi phút video xử lý trong khoảng mười sáu giây, so với một trăm mười giây trước đây, và người học nghe được đoạn đầu sau khoảng ba phút.

Còn về giữ ý khi rút gọn, trong năm mươi câu được chấm, sáu mươi sáu phần trăm giữ đủ ý, ba mươi phần trăm mất ý phụ, và bốn phần trăm, tức hai câu, mất ý chính.

---

## Slide 8 — Hạn chế, hướng phát triển và kết luận (1:00)

**Trên slide:** ba hạn chế (chưa đo cảm nhận người nghe · dữ liệu nhỏ, mỗi phương án 1 lần chạy · giọng tổng hợp có sẵn), hướng phát triển (MOS, nhân bản giọng, mở rộng lĩnh vực), và một câu kết: "Điều phối hợp lý các dịch vụ AI có sẵn: từ ~1,9 s xuống <0,2 s, không huấn luyện mô hình."

**Lời nói:**
Xin nói thẳng các hạn chế. Một, nhóm chưa đánh giá cảm nhận của người nghe, nên kết luận chỉ nói về độ khớp thời lượng và độ giữ ý, chưa nói về độ tự nhiên khi nghe. Hai, tập dữ liệu còn nhỏ, bốn bài tiếng Anh về công nghệ thông tin, và mỗi phương án chỉ chạy một lần trong khi mô hình ngôn ngữ không tất định. Ba, giọng đọc vẫn là giọng tổng hợp có sẵn, chưa giữ âm sắc của giảng viên. Hướng tiếp theo là khảo sát điểm MOS với nhóm người nghe độc lập, nhân bản giọng giảng viên, mở rộng sang lĩnh vực khác, và so sánh hiệu quả học giữa phụ đề và lồng tiếng.

Tóm lại, chỉ bằng việc điều phối hợp lý các dịch vụ AI có sẵn, ở cả tầng lời nhắc và tầng hậu xử lý, nhóm đưa độ lệch mỗi câu từ gần hai giây xuống dưới hai phần mười giây mà không cần huấn luyện mô hình. Xin chân thành cảm ơn Khoa Công nghệ Thông tin, Trường Đại học Công nghiệp Thành phố Hồ Chí Minh, và cảm ơn quý vị đã lắng nghe. Nhóm rất mong nhận được câu hỏi.

---

## Nếu bị giục giờ (cắt theo thứ tự)

1. Bỏ câu "Một chi tiết nhỏ" về mốc bắt đầu theo từ đầu tiên ở slide 4 (−15 giây).
2. Bỏ đoạn "Về vận hành" ở slide 6 (−20 giây).
3. Ở slide 7 bỏ câu về bốn phần trăm mất ý chính; để dành cho phần hỏi đáp (−15 giây).

---

## Hỏi đáp dự kiến (2 phút ≈ 2–3 câu)

**1. Sao không huấn luyện lại mô hình dịch cho khớp độ dài?**
Hệ thống thật chỉ gọi LLM qua API nên không sửa được mô hình. Nhóm cũng không so sánh số liệu trực tiếp với các công trình có huấn luyện vì khác điều kiện (dữ liệu, ngôn ngữ). Nhóm chỉ khẳng định phương pháp dùng được khi mọi thành phần là dịch vụ đóng.

**2. Vì sao chọn ngưỡng tăng tốc 30%?**
Chọn theo kinh nghiệm, vì vượt mức này giọng dễ khó nghe. Bài nói rõ ngưỡng này **chưa được kiểm chứng bằng đánh giá của người nghe**, và đó là lý do nhóm đưa MOS vào hướng phát triển.

**3. Có đánh giá chất lượng nghe, độ tự nhiên chưa?**
Chưa. Kết luận của bài chỉ về độ khớp thời lượng và độ giữ ý. Tăng tốc bằng atempo là kéo giãn tín hiệu nên có thể ảnh hưởng độ tự nhiên, nhóm đã nêu trong bài.

**4. Dữ liệu chỉ 4 bài, mỗi phương án chạy 1 lần, có đủ tin cậy không?**
Chưa đủ để kết luận tổng quát, nhóm nêu rõ là hạn chế. Riêng phương án đề xuất được chạy hai lần cho độ lệch 0,19 và 0,194 giây, tức khá ổn định, nhưng chưa phải kiểm định thống kê.

**5. Rút gọn bằng LLM có làm sai nghĩa không?**
Có thể, và pipeline không có bước kiểm tra ngữ nghĩa tự động. Nhóm chấm thủ công 50 câu: sau khi thống nhất, 66% đủ ý, 30% mất ý phụ, 4% (2 câu) mất ý chính; hai câu đó đều bị cụt. Lỗi hay gặp là mất thuật ngữ hoặc mất đối tượng của hành động.

**6. Độ đồng thuận của hai người chấm có thấp không?**
Có. Ban đầu hai người cùng điểm ở 52% số câu (AC1 của Gwet 0,38) vì hiểu "ý phụ" khác nhau. Nhóm thống nhất quy tắc rồi mới ra điểm cuối, và đã ghi vào hạn chế rằng lần sau phải thống nhất quy tắc **trước** khi chấm.

**7. Khác gì các dịch vụ lồng tiếng thương mại?**
Dịch vụ thương mại tách khỏi LMS, tính phí theo phút video và không công bố thuật toán đồng bộ. Bài này tích hợp trong LMS, mô tả công khai cách điều phối, và có số liệu số lời gọi và thời gian xử lý.

**8. Vì sao chia đoạn 10 phút?**
Để người học nghe được đoạn đầu sớm (khoảng 3 phút thay vì chờ cả bài), chịu lỗi cục bộ (đoạn lỗi giữ tiếng gốc, không hủy cả tác vụ), và để xử lý theo dây chuyền. Con số 10 phút là tham số cấu hình, bài chưa khảo sát các giá trị khác.

**9. Có áp dụng được cho ngôn ngữ khác ngoài Anh → Việt?**
Pipeline không phụ thuộc cặp ngôn ngữ vì tốc độ đọc được đo từ giọng tổng hợp chứ không đặt cố định. Tuy nhiên bài mới thử nghiệm Anh → Việt trên bài giảng công nghệ thông tin, chưa đo các cặp khác.

**10. Chi phí vận hành thế nào?**
Bài chỉ báo cáo số lời gọi (20 lời gọi LLM, 1.034 lần tổng hợp giọng nói cho 780 câu) so với bản trước (286 và 1.678), chưa quy ra tiền. Hệ thống còn tái sử dụng bản lồng tiếng giữa các học viên và có hạn ngạch theo ngày, nhưng hiệu quả tái sử dụng chưa được đo.

**11. Vì sao dùng atempo thay vì yêu cầu TTS đọc nhanh hơn?**
Atempo làm trên tệp có sẵn nên không phải gọi lại TTS, tiết kiệm lời gọi và thời gian. Đánh đổi là chất lượng nghe, vì vậy cần đánh giá bằng người nghe ở nghiên cứu sau.

---

## Những chỗ dễ bị hỏi vặt về số liệu (kiểm lại trước giờ trình bày)

- **780 câu và 760 câu:** bài dùng 780 câu cho thực nghiệm so sánh bốn phương án, và 760 câu ở bốn tác vụ chạy thật trên hệ thống (nơi có con số "27,4% câu vẫn còn R > 1,3"). Bài **không giải thích** vì sao lệch 20 câu. Nên hỏi bạn Sang để có câu trả lời chắc (có thể do hai lần chạy nhận dạng giọng nói riêng nên chia câu khác nhau, nhưng đây là phỏng đoán, chưa kiểm chứng).
- **V3 và V4** dùng chung một bản dịch, chỉ khác bước rút gọn: V3 độ lệch 0,29 s, V4 0,19 s.
- **20 lời gọi LLM** = 7 lời gọi dịch (mỗi đoạn một lần) + 13 lời gọi rút gọn theo lô.
- **0,40 giây** là độ trễ trung bình theo trục thời gian toàn bài (cột TB ở Bảng II); **0,19 giây** là độ lệch thời lượng từng câu (Bảng I). Hai con số này khác loại, đừng nói lẫn.
- **16 giây/phút** là trung bình của bốn tác vụ thật (khoảng 14,5–19,3), trên máy 2 vCPU dùng chung với hệ thống đang chạy; đã gồm bước tách nhạc nền.
- Bài khó nhất là bài giảng trên lớp 15 phút: độ trễ trung bình 0,68 giây, 21,6% số câu lệch quá 1 giây, và 45% câu vẫn còn R > 1,3.
