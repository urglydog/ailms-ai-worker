"""UC30 — Socratic AI Tutor (HTTP dong bo).

Bon quy tac tuyet doi khong duoc lam sai:
  · BR-TUTOR-01 — KHONG dua dap an truc tiep hay ma nguon hoan chinh.
    Chi 1-2 cau hoi goi mo de hoc vien tu suy luan. Day la luan diem cot loi
    cua de tai, vi pham la pha vo muc tieu nghien cuu.
  · BR-TUTOR-02 — moi phan hoi ve kien thuc bai giang BAT BUOC kem it nhat
    mot moc thoi gian nhap duoc.
  · BR-TUTOR-03 (mo rong) — uu tien bai dang mo, roi toi bai khac trong khoa, cuoi cung
    moi Google Search; tat ca trong 1 lan goi (xem app/services/tutor_service.py::answer).
  · BR-TUTOR-04 — toi da 30 tin nhan/hoc vien/ngay, RAG lay toi da 5 doan.
"""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app import log_redaction
from app import usage as usage_mod
from app.services import tutor_service, tutor_suggestions
from app.providers.base import ProviderInvalidResponse

router = APIRouter(prefix="/api/v1/tutor", tags=["tutor"])

#: UC30 mở rộng — trần số tệp/lượt hỏi, lớp phòng vệ cuối (be/ đã chặn trước ở tầng nhận
#: upload) — không tin tưởng mù quáng dữ liệu từ service khác dù là nội bộ.
_MAX_ATTACHMENTS_PER_TURN = 3


class HistoryTurn(BaseModel):
    sender: str  # "USER" hoac "AI" — khop ChatMessage.sender ben be/
    content: str


class AttachmentIn(BaseModel):
    mime_type: str
    #: Noi dung tep DA ma hoa base64 — be/ tu upload len B2 rieng, day chi la ban sao gui
    #: cho Gemini phan tich, KHONG phai nguon luu tru.
    data_base64: str = Field(min_length=1)


class TutorAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    session_id: int | None = None
    #: UC30 mở rộng — vài lượt gần nhất của phiên chat (cũ -> mới, KHÔNG gồm câu hỏi hiện
    #: tại), để Gemini nhớ được ngữ cảnh câu hỏi nối tiếp kiểu "câu hỏi trên là gì?".
    history: list[HistoryTurn] = Field(default_factory=list)
    #: Bản ghi nhớ Markdown của phiên (be/ lưu, sinh bởi `/memory`) — thay cho các lượt cũ không còn gửi nguyên văn.
    memory: str | None = Field(default=None, max_length=8000)
    #: UC30 mở rộng — tệp học viên đính kèm cùng câu hỏi (ảnh/tài liệu/mã nguồn).
    attachments: list[AttachmentIn] = Field(default_factory=list)
    language: str | None = None
    #: Đường CŨ (giữ nguyên tương thích ngược) — `com.lms.material.service.QuizService`
    #: (giải thích câu hỏi trắc nghiệm) gọi thẳng endpoint này với `lesson_id=-1`, KHÔNG qua
    #: `TutorService.ask` của Socratic Tutor nên KHÔNG có `course_id`/`current_lesson_id`.
    lesson_id: int | None = None
    #: UC30 mở rộng (06/09/2026) — Socratic Tutor phạm vi khóa học. Cả 2 field này CÙNG có
    #: giá trị thì mới chạy nhánh phân loại bài học mới, xem `tutor_service.answer`.
    course_id: int | None = None
    current_lesson_id: int | None = None
    #: Chủ của lượt hỏi (BE lấy từ phiên đăng nhập, không phải từ client) — chỉ để gắn nhãn chi phí AI theo người dùng; không đưa vào prompt.
    user_id: int | None = None


class TutorAskResponse(BaseModel):
    answer: str
    #: Mang giay, vi du [255, 612]. BAT BUOC co it nhat 1 phan tu khi cau tra loi
    #: lien quan kien thuc bai giang (BR-TUTOR-02).
    cited_timestamps: list[int]
    token_used: int
    #: Bài học THẬT SỰ được dùng làm ngữ cảnh — None ở đường cũ (giải thích quiz, không gắn
    #: bài học nào). FE dùng giá trị này để biết `cited_timestamps` thuộc video bài học nào.
    context_lesson_id: int | None = None


@router.post("/ask", response_model=TutorAskResponse, status_code=status.HTTP_200_OK)
async def ask(request: TutorAskRequest) -> TutorAskResponse:
    """Handler mong: chi parse input, goi service, tra response.

    `session_id` nhan tu request nhung khong dung o day — AI Worker khong ghi MySQL,
    BE moi la noi so huu ChatSession/ChatMessage (goi dong bo endpoint nay roi tu luu
    lai ca cau hoi lan cau tra loi).
    """
    if len(request.attachments) > _MAX_ATTACHMENTS_PER_TURN:
        raise HTTPException(status_code=400, detail=f"Toi da {_MAX_ATTACHMENTS_PER_TURN} tep moi luot hoi")

    common_kwargs = dict(
        question=request.question,
        history=[t.model_dump() for t in request.history],
        attachments=[tutor_service.Attachment(mime_type=a.mime_type, data_base64=a.data_base64) for a in request.attachments],
        language=request.language,
    )

    if request.course_id is not None and request.current_lesson_id is not None:
        with usage_mod.usage_tag(
            "TUTOR_CHAT", user_id=request.user_id, course_id=request.course_id, lesson_id=request.current_lesson_id,
        ):
            result = await tutor_service.answer(
                request.course_id, request.current_lesson_id, memory=request.memory, **common_kwargs,
            )
    elif request.lesson_id == -1:
        # BUG THẬT (12/10/2026) — `lesson_id=-1` là sentinel "không gắn bài học nào" (QuizService
        # giải thích câu hỏi trắc nghiệm), nhưng trước đây vẫn bị route qua `answer_single_lesson()`
        # (yêu cầu lesson_id THẬT để lấy ngữ cảnh bài giảng) → luôn lỗi 100% số lần gọi. Giờ tách
        # hẳn nhánh riêng, không cần ngữ cảnh bài giảng (xem docblock `answer_quiz_explanation`).
        result = await tutor_service.answer_quiz_explanation(
            question=request.question, language=request.language,
        )
    elif request.lesson_id is not None:
        result = await tutor_service.answer_single_lesson(request.lesson_id, **common_kwargs)
    else:
        raise HTTPException(status_code=400, detail="Thieu course_id + current_lesson_id, hoac lesson_id")

    return TutorAskResponse(
        answer=result.answer,
        cited_timestamps=result.cited_timestamps,
        token_used=result.token_used,
        context_lesson_id=result.context_lesson_id,
    )


class TutorTitleRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field(min_length=1, max_length=4000)


class TutorTitleResponse(BaseModel):
    title: str


@router.post("/title", response_model=TutorTitleResponse, status_code=status.HTTP_200_OK)
async def title(request: TutorTitleRequest) -> TutorTitleResponse:
    """UC30 mở rộng — be/ gọi ĐÚNG 1 LẦN ngay sau lượt hỏi đầu tiên của 1 phiên chat mới, để
    tự đặt tên cuộc trò chuyện (giống ChatGPT/Gemini) thay vì luôn rút gọn câu hỏi đầu."""
    generated = await tutor_service.generate_title(request.question, request.answer)
    return TutorTitleResponse(title=generated)


class TutorMemoryRequest(BaseModel):
    memory: str | None = Field(default=None, max_length=8000)
    messages: list[HistoryTurn] = Field(min_length=1, max_length=40)
    course_id: int | None = None
    user_id: int | None = None


class TutorMemoryResponse(BaseModel):
    memory: str


@router.post("/memory", response_model=TutorMemoryResponse, status_code=status.HTTP_200_OK)
async def memory(request: TutorMemoryRequest) -> TutorMemoryResponse:
    """be/ gọi nền sau khi đã trả lời học viên: gộp các tin cũ vào bản ghi nhớ ngắn của phiên chat."""
    try:
        with usage_mod.usage_tag("TUTOR_MEMORY", user_id=request.user_id, course_id=request.course_id):
            updated = await tutor_service.update_memory(request.memory, [m.model_dump() for m in request.messages])
    except ProviderInvalidResponse as exc:
        raise HTTPException(status_code=502, detail=log_redaction.safe_error(exc)) from exc
    return TutorMemoryResponse(memory=updated)


# ── Gia sư AI mở rộng (26/11/2026) — câu hỏi gợi ý theo bài + Insight cho giảng viên ──


class TutorSuggestionsRequest(BaseModel):
    lesson_title: str = Field(min_length=1, max_length=255)
    chapter_title: str = Field(default="", max_length=255)
    description: str = Field(default="", max_length=5000)
    transcript_excerpt: str = Field(default="", max_length=8000)
    count: int = Field(default=6, ge=1, le=6)


class TutorSuggestionsResponse(BaseModel):
    questions: list[str]


@router.post("/suggestions", response_model=TutorSuggestionsResponse, status_code=status.HTTP_200_OK)
async def suggestions(request: TutorSuggestionsRequest) -> TutorSuggestionsResponse:
    """be/ gọi từ job nền (không phải từ request của học viên) rồi cache theo bài."""
    try:
        questions = await tutor_suggestions.generate_questions(
            request.lesson_title, request.chapter_title, request.description,
            request.transcript_excerpt, request.count,
        )
    except ProviderInvalidResponse as exc:
        raise HTTPException(status_code=502, detail=log_redaction.safe_error(exc)) from exc
    return TutorSuggestionsResponse(questions=questions)


class InsightTopic(BaseModel):
    label: str
    learner_count: int


class InsightLesson(BaseModel):
    lesson_title: str
    question_count: int
    unusual: bool = False
    poor_count: int = 0
    topics: list[InsightTopic] = Field(default_factory=list)


class InsightPoorTopic(BaseModel):
    lesson_title: str
    label: str
    reason: str
    learner_count: int


class TutorInsightSummaryRequest(BaseModel):
    course_title: str = Field(min_length=1, max_length=255)
    window_days: int = 90
    total_questions: int = 0
    learner_count: int = 0
    lessons: list[InsightLesson] = Field(default_factory=list, max_length=500)
    poor_topics: list[InsightPoorTopic] = Field(default_factory=list, max_length=50)


class TutorInsightSummaryResponse(BaseModel):
    summary: str
    actions: list[str]


@router.post("/insight-summary", response_model=TutorInsightSummaryResponse, status_code=status.HTTP_200_OK)
async def insight_summary(request: TutorInsightSummaryRequest) -> TutorInsightSummaryResponse:
    """Chỉ nhận số liệu đã gộp — be/ không gửi câu hỏi nguyên văn hay danh tính học viên."""
    try:
        summary, actions = await tutor_suggestions.generate_insight_summary(request.model_dump())
    except ProviderInvalidResponse as exc:
        raise HTTPException(status_code=502, detail=log_redaction.safe_error(exc)) from exc
    return TutorInsightSummaryResponse(summary=summary, actions=actions)
