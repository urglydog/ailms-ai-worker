"""UC25 — Creator Agent sinh hoc lieu (Celery).

BR-MAT-03: luon bat dong bo, du kien 30-90 giay voi pham vi ca khoa hoc.
Backend tra 202 Accepted + generationId, KHONG cho trong HTTP request.

BR-MAT-06 — validate dau ra LLM truoc khi luu:
  · Quiz/Flashcards phai la JSON dung schema
  · Mindmap phai bien dich duoc bang Mermaid.js
  · Sai thi goi lai LLM toi da 2 lan voi chi dan sua loi dinh dang
  · Van sai -> GenStatus.FAILED + nut "Thu tao lai", va KHONG duoc lam gian doan
    pipeline long tieng chinh

BR-QUIZ-01/02: cau hoi chi gom noi dung + dung 4 phuong an + dap an dung.
Sinh them topic_tag và video_timestamp de phuc vu phan tich diem yeu.
"""

import asyncio
import logging
import json
from decimal import Decimal

from app import log_redaction
from app import redis_client
from app.config import settings
from app import usage as usage_mod
from app.celery_app import celery_app
from app.http import backend_client
from app.models import Segment
from app.providers import gemini, supabase_vector
from app.services import material_options, material_validation, translation

log = logging.getLogger(__name__)


async def _build_full_text(context) -> str:
    """BR-MAT-01 — với MỖI bài trong phạm vi: dùng thẳng bản dịch nếu ngôn ngữ đích đã có sẵn (do
    lồng tiếng hoặc lần sinh học liệu trước tạo ra); nếu chưa, tự dịch trực tiếp từ transcript gốc
    (KHÔNG phụ thuộc bài đã lồng tiếng hay chưa) rồi LƯU LẠI để lần lồng tiếng ngôn ngữ này sau đó
    bỏ qua được bước dịch Gemini (xem `InternalDubbingService.getContext`).
    """
    lesson_texts: list[str] = []
    for lesson in context.lessons:
        if lesson.target_transcript_available:
            lesson_texts.append(" ".join(s.text for s in lesson.target_segments))
            continue
        if not lesson.source_segments:
            continue

        segments = [
            Segment(seq=s.seq, start=float(s.start_sec), end=float(s.end_sec), text=s.text)
            for s in lesson.source_segments
        ]
        translated_texts = await translation.translate_batch(
            segments, lesson.source_language or "unknown", context.language,
        )
        lesson_texts.append(" ".join(translated_texts))

        translated_dtos = [
            backend_client.segment_to_json(seg.seq, Decimal(str(seg.start)), Decimal(str(seg.end)), text)
            for seg, text in zip(segments, translated_texts)
        ]
        try:
            await backend_client.save_material_translated_segments(
                lesson.lesson_id, context.language, translated_dtos)
        except Exception as exc:
            # Lưu-để-tái-sử-dụng-sau chỉ là tối ưu — thất bại ở đây KHÔNG được chặn cả job sinh
            # học liệu, `translated_texts` đã có sẵn trong bộ nhớ để dùng tiếp ngay bên dưới.
            log.warning("Khong luu duoc ban dich de tai su dung cho lesson %s: %s", lesson.lesson_id, exc)

    return " ".join(lesson_texts)


async def _run_and_cleanup(generation_id: int) -> dict:
    try:
        # Fetch context
        context = await backend_client.get_material_context(generation_id)
        if not context.lessons:
            await backend_client.finish_material_generation(generation_id, outcome="FAILED", error_message="Khong co transcript de sinh hoc lieu")
            return {"status": "FAILED", "reason": "No transcripts"}

        full_text = await _build_full_text(context)
        if not full_text.strip():
            await backend_client.finish_material_generation(generation_id, outcome="FAILED", error_message="Khong co transcript de sinh hoc lieu")
            return {"status": "FAILED", "reason": "No transcripts"}

        ratio = material_options.scope_ratio(len(context.lessons), context.course_lesson_count)

        if context.material_type == "MINDMAP":
            result = await _generate_mindmap(full_text, context.language, context.quantity_level)
            if result:
                mermaid_code, usage = result
                await backend_client.finish_material_generation(generation_id, outcome="COMPLETED", mermaid_code=mermaid_code, usage_metadata=usage)
                return {"status": "COMPLETED"}
            else:
                await backend_client.finish_material_generation(generation_id, outcome="FAILED", error_message="Khong the sinh Mermaid hop le sau 2 lan thu")
                return {"status": "FAILED", "reason": "Mermaid invalid"}
        elif context.material_type == "FLASHCARD":
            result = await _generate_flashcards(full_text, context.language, context.quantity_level, ratio)
            if result:
                flashcards, usage = result
                await backend_client.finish_material_generation(generation_id, outcome="COMPLETED", flashcards=flashcards, usage_metadata=usage)
                return {"status": "COMPLETED"}
            else:
                await backend_client.finish_material_generation(generation_id, outcome="FAILED", error_message="Khong the sinh Flashcard hop le sau 2 lan thu")
                return {"status": "FAILED", "reason": "Flashcards invalid"}
        elif context.material_type == "QUIZ":
            result = await _generate_quizzes(full_text, context.language, context.quantity_level, context.difficulty_level, ratio)
            if result:
                quizzes, usage = result
                await backend_client.finish_material_generation(generation_id, outcome="COMPLETED", quizzes=quizzes, usage_metadata=usage)
                return {"status": "COMPLETED"}
            else:
                await backend_client.finish_material_generation(generation_id, outcome="FAILED", error_message="Khong the sinh Quiz hop le sau 2 lan thu")
                return {"status": "FAILED", "reason": "Quizzes invalid"}
        else:
            await backend_client.finish_material_generation(generation_id, outcome="FAILED", error_message=f"Chua ho tro {context.material_type}")
            return {"status": "FAILED"}
    except Exception as e:
        log.exception("Loi sinh hoc lieu")
        await backend_client.finish_material_generation(generation_id, outcome="FAILED", error_message=log_redaction.safe_error(e))
        return {"status": "FAILED", "error": log_redaction.safe_error(e)}
    finally:
        await asyncio.gather(
            backend_client.aclose(),
            gemini.aclose(),
            supabase_vector.aclose(),
            redis_client.aclose(),
            return_exceptions=True,
        )

def _report_wasted_attempt(feature: str, response: gemini.LlmResult) -> None:
    """BE chỉ ghi chi phí của lần sinh THÀNH CÔNG; lần bị loại vì sai định dạng vẫn tốn tiền nên phải tự báo, kẻo thống kê thấp hơn hóa đơn."""
    with usage_mod.usage_tag(feature):
        usage_mod.report_gemini(
            model=response.model, prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens, thinking_tokens=response.thinking_tokens,
        )


@usage_mod.tagged("MATERIAL", already_logged=True)
async def _generate_mindmap(text: str, language: str, quantity: str | None = None) -> str | None:
    depth_line = material_options.mindmap_depth_line(quantity) or "Do sau toi da 4-5 cap."
    prompt = f"""
    Ban la mot chuyen gia giao duc. Hay tao mot so do tu duy (Mindmap) bang Mermaid.js cho noi dung bai hoc sau day.
    Yeu cau:
    0. CHI dung thong tin co trong "Noi dung" ben duoi; KHONG tu bo sung kien thuc ben ngoai, KHONG doan neu noi dung khong neu.
    1. Chi tra ve ma nguon Mermaid, khong giai thich gi them.
    2. Su dung cu phap flowchart cua Mermaid (bat dau bang 'flowchart TD').
    3. {depth_line}
    4. Noi dung phai ngan gon, suc tich.
    5. QUAN TRONG: TOAN BO NOI DUNG TRONG MINDMAP PHAI DUOC DICH SANG NGON NGU CO MA CODE: '{language}' (Vi du: 'zh-CN' la Tieng Trung, 'en-US' la Tieng Anh, 'vi-VN' la Tieng Viet).
    6. QUAN TRONG: KHONG DUOC phep su dung markdown syntax trong text cua node:
       - KHONG dung dau gach dau dong (- hay *)
       - KHONG bat dau text bang "so." (vi du "1. abc") vi Mermaid se hieu nham la ordered list
       - Neu can danh so, dung "(so)" thay vi "so." (vi du: "(1) Dieu kien" thay vi "1. Dieu kien")
       - KHONG dung the HTML
    7. QUAN TRONG: LUON LUON bao quanh text cua node bang dau ngoac kep de tranh loi cu phap. Vi du: NodeID["(1) Noi dung"] thay vi NodeID[(1) Noi dung]
    
    Noi dung:
    {text[:500000]}
    """
    
    for attempt in range(2):
        response = await gemini.generate(prompt, thinking_level=settings.material_thinking_level or None)
        # Extract markdown block if any
        code = response.text.strip()
        if code.startswith("```mermaid"):
            code = code[10:]
            if code.endswith("```"):
                code = code[:-3]
        elif code.startswith("```"):
            code = code[3:]
            if code.endswith("```"):
                code = code[:-3]
        code = code.strip()
        
        # Simple validation
        if code.startswith("flowchart") or code.startswith("graph"):
            usage = {"promptTokens": response.prompt_tokens, "completionTokens": response.completion_tokens, "totalTokens": response.total_tokens, "thinkingTokens": response.thinking_tokens, "model": response.model}
            return code, usage
            
        _report_wasted_attempt("MINDMAP", response)
        log.warning(f"Mermaid code khong hop le lan {attempt + 1}, dang thu lai. Code: {code}")
        prompt += "\nLuu y: Ban da tra ve sai cu phap trong lan truoc. Hay chac chan dung dung cu phap flowchart TD cua Mermaid va khong dung markdown list trong text!"
        
    return None

@usage_mod.tagged("MATERIAL", already_logged=True)
async def _generate_flashcards(
    text: str, language: str, quantity: str | None = None, ratio: float = 1.0,
) -> tuple[list[dict], dict] | None:
    extra = material_options.numbered(5, material_options.flashcard_clauses(quantity, ratio))
    prompt = f"""
    Ban la mot chuyen gia giao duc. Hay tao mot bo Flashcards (The ghi nho) cho noi dung bai hoc sau day.
    Yeu cau:
    0. CHI dung thong tin co trong "Noi dung" ben duoi; KHONG tu bo sung kien thuc ben ngoai, KHONG doan neu noi dung khong neu.
    1. Chi tra ve JSON Array, khong giai thich gi them.
    2. Moi the co "front_text" (cau hoi/thuat ngu) va "back_text" (giai thich/dinh nghia).
    3. Dinh dang JSON chinh xac: [{{"front_text": "...", "back_text": "..."}}, ...]
    4. QUAN TRONG: TOAN BO NOI DUNG FLASHCARDS PHAI DUOC DICH SANG NGON NGU CO MA CODE: '{language}' (Vi du: 'zh-CN' la Tieng Trung, 'en-US' la Tieng Anh, 'vi-VN' la Tieng Viet).{extra}
    
    Noi dung:
    {text[:500000]}
    """
    
    for attempt in range(2):
        response = await gemini.generate(prompt, thinking_level=settings.material_thinking_level or None)
        content = response.text.strip()
        if content.startswith("```json"):
            content = content[7:]
            if content.endswith("```"):
                content = content[:-3]
        elif content.startswith("```"):
            content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
        content = content.strip()
        
        try:
            cards, dropped = material_validation.clean_flashcards(json.loads(content))
            if cards:
                if dropped:
                    log.warning("Flashcard: loai %s/%s the sai dinh dang", dropped, dropped + len(cards))
                usage = {"promptTokens": response.prompt_tokens, "completionTokens": response.completion_tokens, "totalTokens": response.total_tokens, "thinkingTokens": response.thinking_tokens, "model": response.model}
                return cards, usage
        except json.JSONDecodeError:
            pass
            
        _report_wasted_attempt("FLASHCARD", response)
        log.warning(f"Flashcard JSON khong hop le lan {attempt + 1}, dang thu lai. Output: {content}")
        prompt += "\nLuu y: Ban da tra ve sai dinh dang JSON trong lan truoc. Hay chac chan tra ve JSON array hop le!"
        
    return None

@usage_mod.tagged("MATERIAL", already_logged=True)
async def _generate_quizzes(
    text: str, language: str, quantity: str | None = None, difficulty: str | None = None, ratio: float = 1.0,
) -> tuple[list[dict], dict] | None:
    extra = material_options.numbered(6, material_options.quiz_clauses(quantity, difficulty, ratio))
    prompt = f"""
    Ban la mot chuyen gia giao duc. Hay tao mot bo cau hoi trac nghiem (Quiz) cho noi dung bai hoc sau day.
    Yeu cau:
    0. CHI dung thong tin co trong "Noi dung" ben duoi; KHONG tu bo sung kien thuc ben ngoai, KHONG doan neu noi dung khong neu. Dap an dung phai co co so trong noi dung.
    1. Chi tra ve JSON Array, khong giai thich gi them.
    2. Moi cau hoi co "content" (noi dung cau hoi), "options" (mang DUNG 4 phuong an), "correct_answer" (chuoi nguyen van 1 trong 4 phuong an), "topic_tag" (1 chu de ngan gon nhat bang chu thuong, vi du: 'vong lap for'), va "video_timestamp" (giay, uoc luong thoi diem trong video ma cau hoi nay de cap den).
    3. KHONG sinh giai thich (explanation).
    4. Dinh dang JSON chinh xac: [{{"content": "...", "options": ["A", "B", "C", "D"], "correct_answer": "...", "topic_tag": "...", "video_timestamp": 120}}, ...]
    5. QUAN TRONG: TOAN BO NOI DUNG QUIZ PHAI DUOC DICH SANG NGON NGU CO MA CODE: '{language}' (Vi du: 'zh-CN' la Tieng Trung, 'en-US' la Tieng Anh, 'vi-VN' la Tieng Viet).{extra}
    
    Noi dung:
    {text[:500000]}
    """
    
    for attempt in range(2):
        response = await gemini.generate(prompt, thinking_level=settings.material_thinking_level or None)
        content = response.text.strip()
        if content.startswith("```json"):
            content = content[7:]
            if content.endswith("```"):
                content = content[:-3]
        elif content.startswith("```"):
            content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
        content = content.strip()
        
        try:
            questions, dropped = material_validation.clean_quizzes(json.loads(content))
            if questions:
                if dropped:
                    log.warning("Quiz: loai %s/%s cau (thieu/trung lua chon, dap an khong khop lua chon nao)", dropped, dropped + len(questions))
                usage = {"promptTokens": response.prompt_tokens, "completionTokens": response.completion_tokens, "totalTokens": response.total_tokens, "thinkingTokens": response.thinking_tokens, "model": response.model}
                return questions, usage
        except json.JSONDecodeError:
            pass
            
        _report_wasted_attempt("QUIZ", response)
        log.warning(f"Quiz JSON khong hop le lan {attempt + 1}, dang thu lai. Output: {content}")
        prompt += "\nLuu y: Ban da tra ve sai dinh dang JSON trong lan truoc. Hay chac chan tra ve JSON array hop le va dung 4 options!"
        
    return None

@celery_app.task(bind=True, name="app.tasks.material.generate_material")
def generate_material(self, generation_id: int) -> dict:
    """Sinh mot bo hoc lieu theo tham so da luu trong MaterialGeneration."""
    log.info("Bat dau sinh hoc lieu generation_id=%s", generation_id)
    return asyncio.run(_run_and_cleanup(generation_id))

