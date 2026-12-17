"""Cấu hình AI Worker — đọc toàn bộ từ biến môi trường.

BR-DUB-02 cấm hardcode tên model LLM, nên `gemini_model` bắt buộc đến từ env.
Xem `project/ai-worker/.env.example` để biết danh sách biến (Giai đoạn 5 tách
riêng khỏi `project/be/.env.example` — mỗi service tự có file env của mình).
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ── Hạ tầng ──────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"

    # AI Worker KHÔNG kết nối MySQL trực tiếp (xem ai-agent/context/architecture.md).
    # Mọi thay đổi dữ liệu phải gọi callback về backend qua URL này.
    internal_be_url: str = "http://localhost:8080"
    internal_api_token: str = "dev-internal-token"

    # ── STT ──────────────────────────────────────────────────
    # Mặc định Groq (§5.1.1: không phụ thuộc GPU).
    # whisperx_local chỉ dùng khi đo đối chứng cho Chương 6.
    asr_backend: Literal["groq", "whisperx_local"] = "groq"
    groq_api_key: str = ""
    groq_asr_model: str = "whisper-large-v3-turbo"

    # ── LLM ──────────────────────────────────────────────────
    gemini_api_key: str = ""
    gemini_api_keys: str = ""
    # BR-DUB-02: tên model đọc từ env, KHÔNG hardcode trong code
    gemini_model: str = "gemini-2.5-flash"
    # Danh sách model fallback, phân cách bởi dấu phẩy. Khi model đầu bị 429/block,
    # hệ thống tự chuyển sang model tiếp theo mà không cần restart.
    # Ví dụ: gemini-2.5-flash,gemini-2.0-flash,gemini-1.5-flash
    gemini_models: str = ""
    # Free Tier Gemini giới hạn ~15 RPM — tự giới hạn thấp hơn 1 chút để tránh 429
    # (doc/SETUP_GIAIDOAN5.md mục 3).
    gemini_rate_limit_rpm: int = 12

    # ── TTS ──────────────────────────────────────────────────
    # Azure Speech Service — thay cho edge-tts free trước đây (không có SLA, dễ bị
    # Microsoft chặn/thay đổi đột ngột vì không phải API chính thức).
    azure_speech_key: str = ""
    azure_speech_region: str = ""

    # ── RAG cho Socratic Tutor (BR-TUTOR-03) ─────────────────
    supabase_vector_url: str = ""
    supabase_vector_key: str = ""
    # BR-DUB-02 áp dụng tương tự cho model embedding: tên model đọc từ env.
    gemini_embedding_model: str = ""
    embedding_dimensions: int = 768
    # BR-TUTOR-04: ngưỡng cosine similarity tối thiểu — giá trị cụ thể bị mất khi
    # convert DOCX→Markdown (TODO(doc) trong business-rules.md), tạm dùng 0.7.
    rag_min_similarity: float = 0.7
    # Ngưỡng riêng cho bài đang mở: câu hỏi tiếng Việt so với lời giảng tiếng Anh thường chỉ khớp 0.63-0.69 dù đúng đoạn (đo 13/12/2026).
    # Đoạn khớp thấp không gây trả lời sai nguồn vì model tự xét ngữ cảnh có thật sự chứa câu trả lời không.
    rag_current_lesson_min_similarity: float = 0.6

    # ── UC49 nâng cấp — Hybrid semantic search cho Course Discovery ─────────
    # Test thực tế (25/09/2026, sau khi gỡ ivfflat index gây lỗi ở quy mô catalog nhỏ —
    # xem docblock `course_embeddings_embedding_idx`): khóa THẬT liên quan ra ~0.70-0.72,
    # khóa KHÔNG liên quan vẫn có similarity nền ~0.55-0.63 (do model embedding cho văn
    # bản tiếng Việt ngắn), nên 0.5 quá lỏng, gần như không lọc được gì. 0.65 tách rõ 2 nhóm.
    discovery_min_similarity: float = 0.65
    # 15/12/2026: khi AI nêu cụm tiếng Anh (`keywordEn`), vector tính từ cụm đó và chọn khóa theo điểm TƯƠNG ĐỐI (xem discovery_ranking).
    discovery_vector_floor: float = 0.58   # sàn cho khóa chỉ có điểm vector
    discovery_title_floor: float = 0.52    # sàn thấp hơn cho khóa có từ khóa trùng tên
    discovery_margin: float = 0.06         # chỉ giữ khóa có điểm không thấp hơn khóa cao nhất quá mức này
    discovery_relative_top_k: int = 40     # số khóa lấy về từ kho vector để so điểm tương đối
    discovery_similarity_top_k: int = 6
    # Kích thước pool ứng viên lấy từ BE (đã lọc category/level/priceType) để
    # rerank bằng similarity — đủ dùng ở quy mô catalog hiện tại.
    discovery_candidate_pool_size: int = 400  # 13/12/2026: 200 làm 59/259 khóa cũ nhất không bao giờ được xét; BE không giới hạn size

    # ── Cloud storage ────────────────────────────────────────
    b2_bucket_name: str = ""
    b2_key_id: str = ""
    b2_application_key: str = ""
    b2_endpoint: str = ""
    # Upload/tải B2: chờ ngắn + thử lại nhiều lần (mặc định boto3 60 s/lần treo, xem app/storage.py)
    b2_connect_timeout_sec: float = 10.0
    b2_read_timeout_sec: float = 30.0
    b2_max_attempts: int = 5

    # ── Tham số pipeline ─────────────────────────────────────
    chunk_minutes: int = 10          # BR-CHUNK-02: phân đoạn cố định 10 phút
    max_retry: int = 3               # BR-CHUNK-04: retry tối đa 3 lần
    rag_top_k: int = 5               # BR-TUTOR-04: tối đa 5 đoạn transcript
    rag_keyword_top_k: int = 2        # trong số rag_top_k đoạn, tối đa bấy nhiêu đoạn tìm bằng từ khóa (0 = tắt)
    rag_neighbors_before: int = 2     # kèm mỗi đoạn tìm được: số câu liền trước và liền sau (0 = tắt)
    rag_neighbors_after: int = 4
    rag_other_lessons_top_k: int = 3  # đoạn lấy thêm từ các bài khác khi bài đang mở đã có ngữ cảnh
    llm_format_retry: int = 2        # BR-MAT-06: gọi lại LLM tối đa 2 lần khi sai định dạng

    # Trần vòng lặp LLM Re-summarization (BR-DUB-03) — văn bản BR gốc không có điều kiện
    # dừng, nếu làm đúng y nguyên có nguy cơ lặp vô hạn khi câu đã quá ngắn mà R vẫn > 1.3.
    # Hết số lần này mà R vẫn > 1.3 thì chấp nhận rate +30% (mức tối đa) và ghi log cảnh báo
    # cho Admin xem qua UC45/UC46 (doc/SETUP_GIAIDOAN5.md mục 4).
    max_resummarize_attempts: int = 2
    # 11/11/2026 (NCKH): câu có khung gốc NGẮN hơn ngưỡng này KHÔNG gọi LLM rút gọn — chỉ tăng tốc
    # tối đa +30%, phần dư mượn khoảng lặng phía sau (đã có xếp câu theo mốc tuyệt đối). Đo thực
    # nghiệm: 51,8% lời gọi rút gọn rơi vào câu ngắn mà rút gọn 2 lần vẫn chạm trần → tốn credit vô ích.
    # Đặt 0 để tắt (luôn rút gọn như cũ).
    min_resummarize_frame_sec: float = 2.0
    # Hiệu năng dubbing (S1): số câu tổng hợp giọng CÙNG LÚC trong 1 chunk. Azure Speech S0 cho 30 request/giây (mỗi request ~1 s) nên 16 luồng ≈ 16 request/giây là an toàn
    # (nâng từ 8 lên 16 ngày 21/11/2026); gặp lỗi 429 thì đặt TTS_CONCURRENCY=8 trong .env; đặt 1 để quay về chạy tuần tự như cũ.
    tts_concurrency: int = 16
    # Cách ghép câu thành file audio của chunk (BR-CHUNK-05): "ffmpeg" = 1 lệnh FFmpeg cho cả chunk
    # (nhanh, xem docs/improve/performance/SoSanh_GhepChunk.md), "pydub" = cách cũ (dự phòng).
    timeline_engine: str = "ffmpeg"
    # Số tiến trình FFmpeg `atempo` chạy cùng lúc (CPU-bound, máy chủ 2 vCPU).
    tempo_concurrency: int = 2
    # Mức "suy nghĩ" của Gemini cho dịch/rút gọn lời thoại (S7). Rỗng = mặc định của model (như cũ).
    # Model Gemini 3.x nhận "minimal" | "low" | "medium" | "high"; token suy nghĩ ẩn VẪN tính tiền.
    dubbing_thinking_level: str = ""
    # M2 (thử nghiệm) — giữ nhạc nền: "modal" = tách bằng Demucs trên Modal (cần token Modal);
    # rỗng = tắt (như cũ). Xem `app/services/background_music.py`.
    bgm_separation: str = ""
    bgm_modal_app: str = "lms-demucs"
    bgm_wait_timeout_sec: int = 600
    # Giữ NGUYÊN âm lượng nhạc gốc; giọng lồng tiếng được chỉnh to bằng giọng gốc thay vì hạ nhạc.
    bgm_music_volume: float = 1.0
    # Tự hạ nhạc khi có lời — chỉ bật nếu nghe thấy giọng gốc còn sót trong phần nhạc tách ra.
    bgm_ducking: bool = False
    # 22/11/2026 — chất lượng file: gửi đi tách nhạc / chunk sau khi trộn nhạc (giọng nói + nhạc nền
    # ở 96 kbps gần như không nghe ra khác 128 kbps, file nhẹ hơn 25% -> upload nhanh hơn).
    bgm_upload_bitrate: str = "128k"
    bgm_mix_bitrate: str = "96k"
    # Đánh thức GPU Modal ngay đầu job (song song với tải audio gốc).
    bgm_warm_up: bool = True
    # Tách nhạc song song (22/11/2026): chia bài thành phần ~3 phút, mỗi phần 1 máy GPU, dư 5 s mỗi
    # đầu, nối lại bằng trộn chéo 0,5 s. Đặt BGM_PIECE_SEC rất lớn (vd 100000) để quay về tách cả bài.
    bgm_piece_sec: float = 180.0
    bgm_piece_overlap_sec: float = 5.0
    bgm_crossfade_sec: float = 0.5
    bgm_max_parallel: int = 6
    bgm_stitch_bitrate: str = "192k"
    # Mức "suy nghĩ" cho các tính năng đơn giản khác (21/11/2026). Đo thật: mặc định model suy nghĩ ~1-1,7 lần lượng chữ trả về và token này vẫn tính tiền như token ra. Rỗng = mặc định
    # của model (hành vi cũ) — đặt biến môi trường tương ứng thành rỗng để tắt từng nhóm. Gia sư hỏi đáp, Discovery, trợ lý giảng viên, giám sát thi, kế hoạch học KHÔNG đổi.
    material_thinking_level: str = "low"          # mindmap / flashcard / quiz: cấu trúc hóa từ transcript có sẵn
    quiz_explain_thinking_level: str = "low"      # giải thích đáp án quiz: ngắn, đã có đủ ngữ cảnh trong prompt
    aux_thinking_level: str = "minimal"           # đặt tiêu đề hội thoại, kiểm duyệt đánh giá: phân loại/tóm tắt rất ngắn
    # Mở rộng 21/11/2026 cho các tính năng còn lại TRỪ Gia sư AI hỏi đáp (giữ mức mặc định để suy luận tốt). Đo thật: "minimal" luôn ra 0 token suy nghĩ còn "low" thất thường (0–600 token mỗi lệnh),
    # nên việc chọn công cụ/viết lại số liệu có sẵn dùng "minimal"; việc cần cân nhắc hơn (lập kế hoạch, nhìn khung hình) dùng "low". Đặt rỗng để quay về mặc định của model.
    discovery_thinking_level: str = "minimal"     # tìm khóa học bằng AI: chọn công cụ + viết câu trả lời ngắn
    instructor_ai_thinking_level: str = "minimal" # trợ lý giảng viên: chọn công cụ + tóm tắt số liệu đã có
    study_plan_thinking_level: str = "low"        # lập kế hoạch học: JSON theo schema cố định (cần xếp lịch)
    proctoring_risk_thinking_level: str = "minimal"   # giám sát thi: đánh giá rủi ro từ số lần vi phạm
    proctoring_frame_thinking_level: str = "low"      # giám sát thi: phân tích khung hình (ảnh) — thận trọng hơn
    # Gia sư AI hỏi đáp (09/12/2026). Đo thật 77 lượt: không đặt mức nào thì model suy nghĩ trung bình 1.066 token (tối đa 2.440) mỗi lời gọi, tính tiền như token đầu ra, trong khi câu trả lời
    # chỉ ~400 token. Hạ xuống "low" + đặt trần đầu ra (gồm cả token suy nghĩ) để chặn câu trả lời chạy dài. Đặt rỗng / 0 để quay về hành vi cũ.
    tutor_thinking_level: str = "low"
    tutor_max_output_tokens: int = 4096
    # Bộ nhớ phiên Gia sư (12/12/2026): tin cũ trong lịch sử bị cắt còn N ký tự (2 tin gần nhất giữ dài hơn); bản ghi nhớ Markdown tối đa M ký tự.
    tutor_history_max_chars: int = 700
    tutor_history_last_chars: int = 2000
    tutor_memory_max_chars: int = 1500

    # Thư mục file trung gian. Phải dọn sau mỗi job, tối đa 24 giờ (BR-STORAGE-01).
    temp_dir: str = "/tmp/lms-processing"
    intermediate_file_ttl_hours: int = 24

    # ── YouTube (UC18/UC19, app/media.py::download_youtube_audio) ────
    # BUG THẬT (05/09/2026): yt-dlp bị YouTube chặn ("Sign in to confirm you're not a bot") khi
    # tải audio nguồn từ IP datacenter/VPS thật của server production — xác nhận thật, không phải
    # lỗi cấu hình. Đã thử cookie (bỏ, cần refresh định kỳ) và proxy MIỄN PHÍ dạng datacenter của
    # Webshare (xác nhận thật KHÔNG giải quyết được — vẫn bị chặn y hệt trên 4/4 proxy đã thử).
    # Chỉ proxy RESIDENTIAL thật (trả phí, IP trông như 1 kết nối Internet nhà dân) mới có tác
    # dụng. File không tồn tại/rỗng -> không dùng proxy, tải thẳng như trước (không bắt buộc).
    # Định dạng file: xem `secrets/README.md`.
    youtube_proxy_list_path: str = "secrets/youtube_proxies.txt"

    # ── Live Classroom (F11) ─────────────────────────────────
    # F11.6 — chọn "ai đứng sau xử lý nhận diện/dịch giọng nói live" cho CẢ Translation Agent lẫn
    # Transcription Agent (app/live/providers/). Mặc định "azure" giữ hành vi y hệt trước khi có
    # provider Gemini (F11.7) — đổi qua "gemini" chỉ cần sửa biến môi trường này rồi restart
    # ai-api, không cần build lại code.
    live_translation_provider: Literal["azure", "gemini"] = "azure"
    # F11.7 — BR-DUB-02 áp dụng tương tự: tên model Gemini Live đọc từ env, KHÔNG hardcode. Đã xác
    # nhận CẢ 2 model dưới đây tồn tại thật và nhận (`bidiGenerateContent`) qua
    # `client.models.list()`/`client.models.get()` thật (01/09/2026).
    # - `gemini_live_transcribe_model`: model Live THUẦN transcription (không dịch, không tổng hợp
    #   giọng) — dùng cho "Phụ đề gốc" ĐỘC LẬP (GeminiTranscriptionProvider), rẻ/nhanh hơn 1 model
    #   đàm thoại chung vì không cần trả lời bằng audio.
    # - `gemini_live_translate_model`: model Live CÓ `translation_config` — dùng cho
    #   GeminiTranslationProvider (audio dịch + phụ đề gốc/dịch đồng bộ tuyệt đối trong 1 phiên).
    gemini_live_transcribe_model: str = "gemini-3.5-transcribe-live"
    gemini_live_translate_model: str = "gemini-3.5-live-translate-preview"


@lru_cache
def get_settings() -> Settings:
    """Cache để không đọc lại env mỗi lần gọi."""
    return Settings()


settings = get_settings()
