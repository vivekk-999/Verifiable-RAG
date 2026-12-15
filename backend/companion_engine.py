import json
import re
import os
from datetime import datetime, timezone
from typing import List, Dict, Optional, Any
from fastapi import APIRouter, HTTPException, Query, Body
from pydantic import BaseModel, Field

try:
    import json_repair
except ImportError:
    json_repair = None

try:
    from .database import get_db, db_instance
    from .rag_engine import rag_engine, GeminiLangChainLLM
except ImportError:
    from database import get_db, db_instance
    from rag_engine import rag_engine, GeminiLangChainLLM

from langchain_core.messages import SystemMessage, HumanMessage
from google import genai

companion_router = APIRouter(prefix="/api", tags=["Companion"])

# ─── LLM Helpers ─────────────────────────────────────────────────────────────

def get_llm(max_tokens: int = 2500):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    client = genai.Client(api_key=api_key)
    return GeminiLangChainLLM(
        client=client,
        model=model,
        temperature=0.3,
        max_output_tokens=max_tokens,
    )

async def invoke_json_llm(system_prompt: str, user_prompt: str, max_tokens: int = 3000) -> Any:
    llm = get_llm(max_tokens=max_tokens)
    if not llm:
        raise HTTPException(status_code=500, detail="Gemini API key is not configured in backend/.env")
    
    messages = [
        SystemMessage(content=f"{system_prompt}\n\nCRITICAL: Respond ONLY with valid RFC 8259 JSON. Do NOT include Javascript-style comments (no '//' or '/*'). Do NOT wrap in conversational text. Output pure JSON."),
        HumanMessage(content=user_prompt)
    ]
    
    content = ""
    try:
        response = await llm.ainvoke(messages)
        content = response.content.strip()
    except Exception as e:
        error_str = str(e).lower()
        if "429" in error_str or "rate limit" in error_str or "rate_limit" in error_str or "resource_exhausted" in error_str or "503" in error_str or "unavailable" in error_str:
            import asyncio as _asyncio
            await _asyncio.sleep(2.0)
            try:
                response = await llm.ainvoke(messages)
                content = response.content.strip()
            except Exception:
                raise HTTPException(status_code=500, detail=f"LLM generation failed after retry: {str(e)}")
        else:
            raise HTTPException(status_code=500, detail=f"LLM generation failed: {str(e)}")

    # Clean markdown fences if present
    cleaned = re.sub(r"^```json\s*", "", content, flags=re.IGNORECASE)
    cleaned = re.sub(r"^```\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    # Strip javascript style comments (// comment and /* comment */)
    cleaned = re.sub(r'//.*?\n', '\n', cleaned)
    cleaned = re.sub(r'/\*.*?\*/', '', cleaned, flags=re.DOTALL)
    # Strip trailing commas before closing braces/brackets
    cleaned = re.sub(r',\s*(\]|\})', r'\1', cleaned)
    cleaned = cleaned.strip()

    try:
        return json.loads(cleaned)
    except Exception as parse_err:
        if json_repair:
            try:
                repaired = json_repair.loads(cleaned)
                if isinstance(repaired, (dict, list)):
                    return repaired
            except Exception:
                pass
        # If strict parse fails, try extracting first {...} or [...]
        match = re.search(r"(\{.*\}|\[.*\])", cleaned, re.DOTALL)
        if match:
            try:
                extracted = match.group(1)
                extracted = re.sub(r'//.*?\n', '\n', extracted)
                extracted = re.sub(r'/\*.*?\*/', '', extracted, flags=re.DOTALL)
                extracted = re.sub(r',\s*(\]|\})', r'\1', extracted)
                if json_repair:
                    return json_repair.loads(extracted)
                return json.loads(extracted)
            except Exception:
                pass
        raise HTTPException(
            status_code=500,
            detail=f"Failed to parse structured response from AI model. Raw output preview: {cleaned[:200]}"
        )

async def invoke_text_llm(system_prompt: str, user_prompt: str, max_tokens: int = 2500) -> str:
    llm = get_llm(max_tokens=max_tokens)
    if not llm:
        raise HTTPException(status_code=500, detail="Gemini API key is not configured in backend/.env")
    
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt)
    ]
    try:
        response = await llm.ainvoke(messages)
        return response.content.strip()
    except Exception as e:
        error_str = str(e).lower()
        if "429" in error_str or "rate limit" in error_str or "rate_limit" in error_str or "resource_exhausted" in error_str:
            import asyncio as _asyncio
            await _asyncio.sleep(2.0)
            try:
                response = await llm.ainvoke(messages)
                return response.content.strip()
            except Exception:
                raise HTTPException(status_code=500, detail=f"LLM generation failed after retry: {str(e)}")
        raise HTTPException(status_code=500, detail=f"LLM generation failed: {str(e)}")

async def get_document_context(
    document_identifier: Optional[str],
    max_chars: int = 8000,
    check_readiness: bool = False,
    return_metadata: bool = False
) -> Any:
    """
    Returns context_text (or (context_text, doc_metadata) if return_metadata=True)
    for the given document identifier (ID or filename).
    Validates readiness if check_readiness is True.
    """
    if not document_identifier:
        return ("", {}) if return_metadata else ""
    try:
        db = await get_db()
        # Resolve document metadata
        doc = await db["documents"].find_one({
            "$or": [
                {"document_id": document_identifier},
                {"id": document_identifier},
                {"filename": document_identifier},
                {"name": document_identifier},
                {"source": document_identifier}
            ]
        })
        
        resolved_id = (doc.get("document_id") or str(doc.get("_id"))) if doc else document_identifier
        resolved_name = (doc.get("filename") or doc.get("name")) if doc else document_identifier
        
        if doc and check_readiness:
            raw_status = (doc.get("status") or "READY").upper()
            if raw_status in ("PROCESSING", "UPLOADING", "INDEXING", "CHUNKING", "EXTRACTING TEXT", "GENERATING SUMMARY", "GENERATING EMBEDDINGS"):
                raise HTTPException(
                    status_code=400,
                    detail=f"Document '{resolved_name}' is still {raw_status.lower()}. Please wait for indexing to complete."
                )
            if raw_status == "FAILED":
                err_msg = doc.get("error") or "Document indexing failed."
                raise HTTPException(
                    status_code=400,
                    detail=f"Document processing failed: {err_msg}. Please re-upload the document."
                )
                
        # Try fetching summary first
        summary_doc = await db["summaries"].find_one({
            "$or": [
                {"document_id": resolved_id},
                {"source": resolved_name},
                {"filename": resolved_name},
                {"document_id": document_identifier},
                {"source": document_identifier}
            ]
        })
        summary_text = summary_doc.get("summary", "") if summary_doc else ""

        # Fetch representative chunks
        cursor = db["chunks"].find({
            "$or": [
                {"document_id": resolved_id},
                {"metadata.document_id": resolved_id},
                {"source": resolved_name},
                {"filename": resolved_name},
                {"metadata.source": resolved_name},
                {"metadata.filename": resolved_name},
                {"document_id": document_identifier},
                {"source": document_identifier}
            ]
        }).sort("page_number", 1).limit(15)
        chunks = await cursor.to_list(length=15)
        
        chunk_texts = []
        for c in chunks:
            p_num = c.get("page_number", "?")
            text = c.get("content") or c.get("page_content") or c.get("text") or ""
            if text:
                chunk_texts.append(f"[Page {p_num}]: {text[:800]}")
        
        combined = ""
        if summary_text:
            combined += f"DOCUMENT SUMMARY:\n{summary_text}\n\n"
        if chunk_texts:
            combined += "DOCUMENT EXCERPTS:\n" + "\n---\n".join(chunk_texts)
        
        if return_metadata:
            doc_info = {
                "document_id": resolved_id,
                "filename": resolved_name,
                "status": doc.get("status", "READY") if doc else "READY",
                "total_pages": (doc.get("total_pages") or doc.get("page_count", 0)) if doc else 0,
                "chunk_count": len(chunks)
            }
            return combined[:max_chars], doc_info
        return combined[:max_chars]
    except HTTPException:
        raise
    except Exception as e:
        print(f"[COMPANION] Error fetching document context for '{document_identifier}': {e}")
        return ("", {}) if return_metadata else ""

# ─── 1. USER PROFILE & ONBOARDING ────────────────────────────────────────────

class UserProfile(BaseModel):
    name: str = "Learner"
    field_of_study: str = ""
    level: str = "Undergraduate"  # High School, Undergraduate, Graduate, Professional, Researcher
    primary_goals: List[str] = Field(default_factory=list)
    preferred_style: str = "balanced"  # simple, technical, analogy, visual, balanced
    onboarded: bool = True
    updated_at: Optional[str] = None

@companion_router.get("/companion/profile", response_model=UserProfile)
async def get_profile():
    try:
        db = await get_db()
        doc = await db["user_profile"].find_one({"_id": "default_user"})
        if not doc:
            return UserProfile(
                name="Learner",
                field_of_study="",
                level="Undergraduate",
                primary_goals=["Master tough concepts", "Work with documents"],
                preferred_style="balanced",
                onboarded=False
            )
        return UserProfile(
            name=doc.get("name", "Learner"),
            field_of_study=doc.get("field_of_study", ""),
            level=doc.get("level", "Undergraduate"),
            primary_goals=doc.get("primary_goals", []),
            preferred_style=doc.get("preferred_style", "balanced"),
            onboarded=doc.get("onboarded", True),
            updated_at=doc.get("updated_at")
        )
    except Exception as e:
        print(f"[PROFILE GET] Fallback due to: {e}")
        return UserProfile(onboarded=False)

@companion_router.post("/companion/profile", response_model=UserProfile)
async def save_profile(profile: UserProfile):
    try:
        db = await get_db()
        data = profile.dict()
        data["_id"] = "default_user"
        data["updated_at"] = datetime.utcnow().isoformat()
        await db["user_profile"].replace_one({"_id": "default_user"}, data, upsert=True)
        return profile
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save profile: {str(e)}")

# ─── 2. 🎓 LEARN MODE: ROADMAP & ADAPTIVE TEACHING ────────────────────────────

class RoadmapRequest(BaseModel):
    subject: str
    document_name: Optional[str] = None
    level: Optional[str] = "Undergraduate"
    goals: Optional[str] = None

@companion_router.post("/learn/roadmap")
async def generate_learning_roadmap(req: RoadmapRequest):
    doc_context = await get_document_context(req.document_name, max_chars=5000)
    
    system_prompt = (
        "You are an expert curriculum designer and master teacher for the AI Knowledge Companion. "
        "Create an intelligent, logically sequenced, concept-by-concept learning roadmap."
    )
    
    user_prompt = f"""
Subject / Topic: {req.subject}
Target Audience / Level: {req.level}
Learning Goals: {req.goals or 'Master core fundamentals and practical applications'}
{f'Reference Material / Document Context:\n{doc_context}' if doc_context else ''}

Create a structured syllabus organized into 3 to 6 logical modules.
Each module should contain 2 to 4 distinct concepts.
Each concept must represent a single, focused idea that can be taught and tested.

Return JSON in this EXACT structure:
{{
  "subject": "{req.subject}",
  "overview": "2-3 sentence overview of this learning journey and what the student will achieve.",
  "totalEstimatedHours": 10,
  "modules": [
    {{
      "id": "mod-1",
      "title": "Module Title",
      "description": "Short module summary",
      "concepts": [
        {{
          "id": "concept-1-1",
          "title": "Concept Name",
          "description": "1 sentence description of what will be learned",
          "difficulty": "Beginner", // Beginner, Intermediate, Advanced
          "estimatedMinutes": 15,
          "status": "not_started"
        }}
      ]
    }}
  ]
}}
"""
    roadmap = await invoke_json_llm(system_prompt, user_prompt)
    try:
        db = await get_db()
        await db["user_learning_state"].update_one(
            {"_id": "default_user"},
            {"$set": {
                "active_course": roadmap,
                "subject": req.subject,
                "document_name": req.document_name,
                "level": req.level,
                "updated_at": datetime.now().isoformat()
            }},
            upsert=True
        )
    except Exception as e:
        print(f"[ROADMAP] Warning: failed to persist active course: {e}")
    return roadmap

@companion_router.get("/learn/active_course")
async def get_active_course():
    try:
        db = await get_db()
        doc = await db["user_learning_state"].find_one({"_id": "default_user"})
        if not doc:
            return {"active_course": None, "mastery_map": {}}
        return {
            "active_course": doc.get("active_course"),
            "mastery_map": doc.get("mastery_map", {}),
            "active_concept_id": doc.get("active_concept_id"),
            "subject": doc.get("subject"),
            "document_name": doc.get("document_name"),
            "level": doc.get("level"),
            "updated_at": doc.get("updated_at")
        }
    except Exception as e:
        return {"active_course": None, "mastery_map": {}}

class ActiveCourseUpdate(BaseModel):
    active_course: Optional[Dict[str, Any]] = None
    subject: Optional[str] = None
    level: Optional[str] = None
    current_concept: Optional[str] = None
    progress_percent: Optional[int] = None
    active_concept_id: Optional[str] = None
    mastery_map: Optional[Dict[str, Any]] = None

@companion_router.post("/learn/active_course")
async def update_active_course(req: ActiveCourseUpdate):
    try:
        db = await get_db()
        update_data = {"updated_at": datetime.now().isoformat()}
        if req.active_course is not None:
            update_data["active_course"] = req.active_course
        elif req.subject is not None:
            update_data["active_course"] = {
                "subject": req.subject,
                "level": req.level,
                "current_concept": req.current_concept,
                "progress_percent": req.progress_percent or 0
            }
            update_data["subject"] = req.subject
        if req.active_concept_id is not None:
            update_data["active_concept_id"] = req.active_concept_id
        if req.mastery_map is not None:
            update_data["mastery_map"] = req.mastery_map
            
        await db["user_learning_state"].update_one(
            {"_id": "default_user"},
            {"$set": update_data},
            upsert=True
        )
        return {"success": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class LearnAskRequest(BaseModel):
    concept: str
    subject: Optional[str] = None
    question: str
    lesson_context: Optional[str] = None
    document_name: Optional[str] = None

@companion_router.post("/learn/ask")
async def ask_ai_teacher(req: LearnAskRequest):
    system_prompt = (
        "You are the dedicated Adaptive AI Teacher for AI Knowledge Companion. "
        "You are pair-learning with a student on a specific concept. "
        "Answer their question with immense pedagogical clarity, concrete analogies, "
        "and direct actionable insights. Keep answers structured, friendly, and concise."
    )
    user_prompt = f"""
Subject: {req.subject or 'Knowledge Companion Course'}
Concept: {req.concept}
{f'Reference Lesson Excerpt:\n{req.lesson_context[:2500]}' if req.lesson_context else ''}

Student's Question:
{req.question}

Provide an intuitive, clear, pedagogical answer:
"""
    answer = await invoke_text_llm(system_prompt, user_prompt)
    return {"answer": answer, "concept": req.concept}

class ExplainRequest(BaseModel):
    concept: str
    subject: Optional[str] = None
    style: str = "balanced"  # simple, technical, analogy, example, visual
    document_name: Optional[str] = None
    user_level: Optional[str] = "Undergraduate"

@companion_router.post("/learn/explain")
async def explain_concept(req: ExplainRequest):
    doc_context = await get_document_context(req.document_name, max_chars=4000)
    
    style_guidelines = {
        "simple": "Explain this in an intuitive, jargon-free ELI5 style without dumbing down the core truth. Use clear everyday language and active voice.",
        "technical": "Provide a rigorous, mathematically and architecturally accurate explanation. Include formal definitions, equations (LaTeX), and precise terminology.",
        "analogy": "Center the explanation around a vivid, relatable real-world physical or mechanical analogy. Connect every element of the analogy directly back to the concept.",
        "example": "Teach through a step-by-step concrete walk-through or practical code/computational example. Show input, process, and expected output.",
        "visual": "Create a rich visual representation using a clear Mermaid diagram (e.g. graph TD or sequenceDiagram) followed by a visual mental walkthrough of how components interact.",
        "balanced": "Provide a clear, balanced explanation starting with an intuitive summary, followed by core principles, a real-world example, and practical significance."
    }
    
    guideline = style_guidelines.get(req.style, style_guidelines["balanced"])
    
    system_prompt = (
        "You are the Adaptive AI Teacher in AI Knowledge Companion. "
        "Your mission is deep conceptual understanding, clarity, and engagement. "
        "Never leave the user confused."
    )
    
    user_prompt = f"""
Concept to Teach: {req.concept}
Subject Context: {req.subject or 'General Knowledge'}
Target Level: {req.user_level}
Explanation Mode: {req.style.upper()}

Guidelines for this mode:
{guideline}

{f'Relevant Document Context:\n{doc_context}' if doc_context else ''}

Structure your response with:
1. Clear conceptual title and 1-sentence intuitive takeaway.
2. The core explanation according to the requested mode ({req.style}).
3. Key pitfall or common misconception to avoid.
4. "Quick Understanding Check" (1 thought-provoking question to verify if the student truly grasped the concept).

Use clean GitHub-flavored Markdown. If generating diagrams for visual mode, use standard ```mermaid ``` code blocks.
"""
    content = await invoke_text_llm(system_prompt, user_prompt)
    return {
        "concept": req.concept,
        "style": req.style,
        "explanation": content
    }

class QuizRequest(BaseModel):
    concept: str
    subject: Optional[str] = None
    document_name: Optional[str] = None
    question_count: int = 5
    difficulty: str = "intermediate"  # beginner, intermediate, advanced, exam
    exam_mode: bool = False

@companion_router.post("/learn/quiz")
async def generate_quiz(req: QuizRequest):
    if not req.concept or not req.concept.strip():
        raise HTTPException(status_code=400, detail="Concept must be provided to generate a quiz.")
    doc_context = await get_document_context(req.document_name, max_chars=4000)
    
    system_prompt = (
        "You are an expert assessment creator for AI Knowledge Companion. "
        "Design high-quality, rigorous assessment questions that test true understanding, "
        "not mere surface memorization."
    )
    
    user_prompt = f"""
Concept: {req.concept}
Subject: {req.subject or 'General Knowledge'}
Difficulty Level: {req.difficulty}
Number of Questions: {min(max(req.question_count, 3), 10)}
{f'Reference Material:\n{doc_context}' if doc_context else ''}

Generate a balanced quiz with a mix of question types:
- Multiple Choice (MCQ with 4 options: A, B, C, D)
- True/False
- Code output / Scenario analysis (if applicable)

Return JSON with this EXACT structure:
{{
  "concept": "{req.concept}",
  "difficulty": "{req.difficulty}",
  "questions": [
    {{
      "id": "q1",
      "type": "mcq", // "mcq", "true_false", or "code"
      "question": "Clear, precise question text",
      "codeSnippet": null, // or string with code if type is code
      "options": [
        "Option A text",
        "Option B text",
        "Option C text",
        "Option D text"
      ],
      "correctAnswer": "Option A text", // Must exactly match one of the options
      "explanation": "Clear explanation of why this answer is correct and why other choices are incorrect.",
      "subtopic": "Specific sub-concept being tested (used for diagnostic tracking)"
    }}
  ]
}}
"""
    quiz = await invoke_json_llm(system_prompt, user_prompt)
    return quiz

class EvaluateQuizRequest(BaseModel):
    concept: str
    subject: Optional[str] = None
    questions: List[Dict[str, Any]]
    user_answers: Dict[str, Any]  # question_id -> selected option text or index

@companion_router.post("/learn/evaluate")
async def evaluate_quiz(req: EvaluateQuizRequest):
    if not req.concept or not req.concept.strip():
        raise HTTPException(status_code=400, detail="Concept must be provided for evaluation")
    total = len(req.questions)
    if total == 0:
        raise HTTPException(status_code=400, detail="No questions provided for evaluation")
    
    correct_count = 0
    results = []
    weak_subtopics = set()
    
    for q in req.questions:
        q_id = q.get("id")
        raw_ans = req.user_answers.get(q_id, "")
        
        # If raw_ans is an integer or string index, resolve it against q.options if available
        options = q.get("options") or []
        if isinstance(raw_ans, int) and 0 <= raw_ans < len(options):
            user_ans = str(options[raw_ans]).strip()
        elif isinstance(raw_ans, str) and raw_ans.isdigit() and 0 <= int(raw_ans) < len(options):
            user_ans = str(options[int(raw_ans)]).strip()
        else:
            user_ans = str(raw_ans).strip()
            
        correct_ans = str(q.get("correctAnswer", "")).strip()
        
        is_correct = (user_ans.lower() == correct_ans.lower())
        if is_correct:
            correct_count += 1
        else:
            sub = q.get("subtopic") or q.get("question", "")[:30]
            weak_subtopics.add(sub)
            
        results.append({
            "id": q_id,
            "question": q.get("question"),
            "userAnswer": user_ans,
            "correctAnswer": correct_ans,
            "isCorrect": is_correct,
            "explanation": q.get("explanation", ""),
            "subtopic": q.get("subtopic")
        })
        
    score_percentage = round((correct_count / total) * 100)
    mastered = score_percentage >= 80
    needs_review = score_percentage < 70
    
    # Generate adaptive recommendation & alternate explanation strategy if needed
    adaptive_plan = None
    if needs_review and weak_subtopics:
        weak_list = list(weak_subtopics)[:3]
        system_prompt = "You are the Adaptive AI Teacher in AI Knowledge Companion. The student struggled with specific subtopics. Formulate an adaptive intervention."
        user_prompt = f"""
Concept: {req.concept}
Student Score: {score_percentage}% ({correct_count}/{total})
Identified Weak Subtopics: {', '.join(weak_list)}

Generate an adaptive intervention plan:
1. Diagnosis of the root misconception.
2. An alternative learning strategy (e.g. shift from formula to intuitive analogy or visual breakdown).
3. A mini re-explanation of the hardest missed subtopic.
4. One quick verification check question to confirm mastery.

Return JSON in this format:
{{
  "diagnosis": "Brief diagnosis of what went wrong",
  "recommendedStrategy": "analogy", // or "visual", "example", "step_by_step"
  "reExplanation": "Targeted 2-3 paragraph re-explanation using the new strategy",
  "reTestQuestion": {{
    "question": "New quick check question",
    "options": ["A", "B", "C", "D"],
    "correctAnswer": "A",
    "explanation": "Why A is correct"
  }}
}}
"""
        try:
            adaptive_plan = await invoke_json_llm(system_prompt, user_prompt)
        except Exception as e:
            print(f"[EVALUATE] Adaptive plan fallback: {e}")
            adaptive_plan = {
                "diagnosis": f"Struggled with {', '.join(weak_list)}",
                "recommendedStrategy": "step_by_step",
                "reExplanation": f"Let's review {weak_list[0]} from first principles.",
                "reTestQuestion": None
            }

    mastery_status = "Mastered" if mastered else ("Needs Review" if needs_review else "Learning")
    try:
        db = await get_db()
        concept_key = req.concept.replace(".", "_").replace("$", "_")
        await db["user_learning_state"].update_one(
            {"_id": "default_user"},
            {
                "$set": {
                    f"mastery_map.{concept_key}.status": mastery_status.lower().replace(" ", "_"),
                    f"mastery_map.{concept_key}.score": score_percentage,
                    f"mastery_map.{concept_key}.last_tested": datetime.now().isoformat(),
                    f"mastery_map.{concept_key}.weak_subtopics": list(weak_subtopics)
                },
                "$inc": {
                    f"mastery_map.{concept_key}.attempts": 1
                }
            },
            upsert=True
        )
    except Exception as e:
        print(f"[EVALUATE] Warning: failed to persist learning state: {e}")

    return {
        "concept": req.concept,
        "score": score_percentage,
        "percentage": score_percentage,
        "scorePercentage": score_percentage,
        "score_percentage": score_percentage,
        "correctCount": correct_count,
        "correct_count": correct_count,
        "totalCount": total,
        "total_count": total,
        "masteryStatus": mastery_status,
        "mastery_status": mastery_status,
        "weakSubtopics": list(weak_subtopics),
        "weak_subtopics": list(weak_subtopics),
        "results": results,
        "adaptivePlan": adaptive_plan,
        "adaptive_plan": adaptive_plan
    }

class FlashcardsRequest(BaseModel):
    concept: str
    document_name: Optional[str] = None
    count: int = 6

@companion_router.post("/learn/flashcards")
async def generate_flashcards(req: FlashcardsRequest):
    doc_context = await get_document_context(req.document_name, max_chars=4000)
    
    system_prompt = "You are a learning science expert. Create high-yield, active-recall flashcards for AI Knowledge Companion."
    user_prompt = f"""
Concept/Topic: {req.concept}
Card Count: {min(max(req.count, 4), 12)}
{f'Reference Context:\n{doc_context}' if doc_context else ''}

Create active-recall flashcards that challenge understanding of mechanisms, distinctions, and formulas.

Return JSON in this EXACT structure:
{{
  "concept": "{req.concept}",
  "cards": [
    {{
      "id": "card-1",
      "front": "Clear, focused question or prompt",
      "back": "Concise, precise answer highlighting the core mechanism or fact",
      "category": "Sub-topic tag",
      "hint": "Short optional hint"
    }}
  ]
}}
"""
    return await invoke_json_llm(system_prompt, user_prompt)

# ─── 3. 🔬 RESEARCH MODE: PAPERS & LITERATURE MATRIX ─────────────────────────

class ResearchAnalyzeRequest(BaseModel):
    document_name: Optional[str] = None
    document_id: Optional[str] = None
    focus_areas: Optional[List[str]] = None

@companion_router.post("/research/analyze")
async def analyze_research_paper(req: ResearchAnalyzeRequest):
    doc_ident = req.document_id or req.document_name
    doc_context, resolved_info = await get_document_context(doc_ident, max_chars=8000, return_metadata=True)
    if not doc_context:
        raise HTTPException(status_code=404, detail=f"No document content found for '{doc_ident}'. Please ensure it is uploaded and processed.")
    doc_name = resolved_info.get("filename") or req.document_name or "Research Document"
    
    system_prompt = (
        "You are an elite academic researcher and scientific reviewer. "
        "Extract critical research dimensions with precision and intellectual rigor. "
        "Never invent details not present in the document. "
        "When identifying research gaps or opportunities, use calibrated academic language such as "
        "'Potential research direction' or 'Reported open limitation'."
    )
    
    user_prompt = f"""
Document: {doc_name}
Extracted Content:
{doc_context}

Analyze this research document and extract:
1. Title & Abstract Summary
2. Core Research Problem & Objectives
3. Proposed Methodology & Architecture
4. Datasets, Benchmarks & Experimental Environment
5. Key Findings & Quantitative Results
6. Limitations, Constraints & Stated Assumptions
7. Potential Research Directions & Open Questions (calibrated, objective phrasing)

Return JSON in this EXACT structure:
{{
  "documentName": "{req.document_name}",
  "paperTitle": "Official or inferred paper title",
  "executiveSummary": "2-3 sentence overview of the paper's contribution",
  "problemStatement": "Precise research problem and motivation",
  "methodology": "Detailed description of the proposed framework, algorithm, or methodology",
  "datasetsAndBenchmarks": [
    "Dataset/benchmark name and key statistics"
  ],
  "keyResults": [
    "Key quantitative or qualitative finding"
  ],
  "limitations": [
    "Specific acknowledged limitation or constraint"
  ],
  "potentialResearchDirections": [
    "Carefully phrased potential research opportunity"
  ],
  "keyCitations": [
    "Prominent related work mentioned"
  ]
}}
"""
    res = await invoke_json_llm(system_prompt, user_prompt)
    if isinstance(res, dict):
        if "executiveSummary" in res and "executive_summary" not in res:
            res["executive_summary"] = res["executiveSummary"]
    return res

class ResearchMatrixRequest(BaseModel):
    document_names: List[str]

@companion_router.post("/research/matrix")
async def generate_literature_matrix(req: ResearchMatrixRequest):
    if len(req.document_names) < 1:
        raise HTTPException(status_code=400, detail="At least 1 document required for research comparison")
    
    papers_context = []
    for doc in req.document_names[:5]:
        ctx = await get_document_context(doc, max_chars=4000)
        papers_context.append(f"=== PAPER: {doc} ===\n{ctx}")
    
    combined_docs = "\n\n".join(papers_context)
    
    system_prompt = (
        "You are a principal research scientist creating a comparative Literature Matrix. "
        "Compare the methodologies, datasets, results, and limitations across the provided papers."
    )
    
    user_prompt = f"""
Compare the following research papers:
{combined_docs}

Generate a comprehensive Comparative Literature Matrix.

Return JSON in this EXACT structure:
{{
  "matrix": [
    {{
      "documentName": "filename.pdf",
      "paperTitle": "Concise title",
      "problemAddressed": "Core problem tackled",
      "methodProposed": "Primary technique or architecture",
      "datasetsUsed": "Evaluation datasets",
      "keyFindings": "Principal outcome or metric",
      "primaryLimitation": "Key limitation or tradeoff"
    }}
  ],
  "crossPaperSynthesis": "Paragraph synthesizing overall trends, common methodologies, and key points of divergence across the papers.",
  "researchOpportunities": [
    "Actionable potential research direction at the intersection of these papers"
  ]
}}
"""
    return await invoke_json_llm(system_prompt, user_prompt)

# ─── 4. 💼 WORK MODE: DOCUMENT TO ACTION PLAN ─────────────────────────────────

class WorkExtractRequest(BaseModel):
    document_id: Optional[str] = None
    document_name: Optional[str] = None
    document_text: Optional[str] = None
    project_goal: Optional[str] = None
    action_type: str = "all"  # all, tasks, decisions, dependencies, action_plan

class TaskToggleRequest(BaseModel):
    document_id: Optional[str] = None
    document_name: Optional[str] = None
    task_id: str
    completed: bool

@companion_router.post("/work/extract")
@companion_router.post("/work/action_plan")
async def extract_work_intelligence(req: WorkExtractRequest):
    print(f"[WORK REQUEST] doc_id={req.document_id}, doc_name={req.document_name}, goal={bool(req.project_goal)}, text_len={len(req.document_text or '')}")
    doc_ident = req.document_id or req.document_name
    doc_context = req.document_text or ""
    resolved_info = {}
    
    if not doc_context and doc_ident:
        doc_context, resolved_info = await get_document_context(doc_ident, max_chars=8000, check_readiness=True, return_metadata=True)
    if not doc_context and req.project_goal:
        doc_context = f"Project Objective & Goal: {req.project_goal}"
    if not doc_context:
        raise HTTPException(
            status_code=400,
            detail="No actionable content found. Please select a ready document from your library or enter a project brief."
        )

    doc_display_name = resolved_info.get("filename") or req.document_name or "Project Document"
    doc_id = resolved_info.get("document_id") or req.document_id or "direct_brief"

    system_prompt = (
        "You are a Principal Technical Program Manager and Operations Strategist. "
        "Transform project specifications, technical documentation, roadmaps, and requirements into "
        "crisp, actionable operational intelligence. Ground all tasks, decisions, dependencies, and milestones directly in the provided text."
    )

    user_prompt = f"""
Document: {doc_display_name}
Content:
{doc_context}

Extract operational intelligence based directly on this document:
1. Executive Brief & Scope: Concise summary of what this document is about and what needs to be executed.
2. Actionable Tasks: 5-8 prioritized, concrete tasks with specific deliverables, priority (High, Medium, Low), estimated complexity (Low, Medium, High), and owner/role.
3. Requirements: Core functional requirements and constraints identified in the text.
4. Key Decisions: Architectural choices, process decisions, or foundational commitments.
5. Dependencies: Critical technical or team dependencies.
6. Risks: High/Medium/Low severity operational or technical risks with concrete mitigations.
7. Milestones: Phased sequence of execution (Phase 1, Phase 2, etc.) with tangible deliverables.
8. Ambiguities: Unclear requirements or open questions needing clarification.

Return ONLY a valid JSON object with EXACTLY these keys:
{{
  "documentName": "{doc_display_name}",
  "documentId": "{doc_id}",
  "executiveBrief": "Concise summary of the document purpose and execution scope",
  "tasks": [
    {{
      "id": "task-1",
      "title": "Actionable task title",
      "description": "Specific deliverable details",
      "priority": "High",
      "complexity": "Medium",
      "owner": "Lead Engineer",
      "role": "Lead Engineer",
      "status": "pending"
    }}
  ],
  "requirements": [
    {{
      "type": "Functional Requirement",
      "item": "Requirement description"
    }}
  ],
  "decisions": [
    {{
      "type": "Decision",
      "item": "Decision description"
    }}
  ],
  "dependencies": [
    {{
      "item": "Dependency description"
    }}
  ],
  "risks": [
    {{
      "item": "Risk description",
      "severity": "High",
      "mitigation": "Recommended mitigation"
    }}
  ],
  "milestones": [
    {{
      "phase": "Phase 1: Foundation",
      "deliverables": [
        "Key milestone deliverable 1",
        "Key milestone deliverable 2"
      ]
    }}
  ],
  "flaggedAmbiguities": [
    "Unclear requirement or missing detail needing stakeholder clarification"
  ]
}}
Note: Keep task descriptions and milestone summaries crisp and focused (limit tasks to 5-7 key items and milestones to 3-4 phases).
"""
    result = await invoke_json_llm(system_prompt, user_prompt, max_tokens=3000)
    if not isinstance(result, dict):
        raise HTTPException(status_code=500, detail="Model returned invalid structured output structure.")

    # Ensure aliases for both camelCase and snake_case compatibility
    result["documentName"] = result.get("documentName") or doc_display_name
    result["document_name"] = result["documentName"]
    result["documentId"] = result.get("documentId") or doc_id
    result["document_id"] = result["documentId"]
    result["executiveBrief"] = result.get("executiveBrief") or result.get("executive_brief", "")
    result["executive_brief"] = result["executiveBrief"]
    
    # Standardize tasks
    tasks = result.get("tasks", [])
    for idx, t in enumerate(tasks):
        if not t.get("id"):
            t["id"] = f"task-{idx + 1}"
        if not t.get("role") and t.get("owner"):
            t["role"] = t["owner"]
        if not t.get("owner") and t.get("role"):
            t["owner"] = t["role"]
        t.setdefault("status", "pending")
        t.setdefault("completed", False)
    result["tasks"] = tasks

    # Standardize requirements and decisions
    reqs = result.get("requirements", [])
    decs = result.get("decisions", [])
    decisions_and_reqs = []
    for r in reqs:
        decisions_and_reqs.append({"type": r.get("type", "Functional Requirement"), "item": r.get("item", str(r))})
    for d in decs:
        decisions_and_reqs.append({"type": d.get("type", "Decision"), "item": d.get("item", str(d))})
    if not decisions_and_reqs and result.get("decisionsAndRequirements"):
        decisions_and_reqs = result["decisionsAndRequirements"]
    result["decisionsAndRequirements"] = decisions_and_reqs
    result["requirements"] = reqs or [x for x in decisions_and_reqs if "requirement" in x.get("type", "").lower()]
    result["decisions"] = decs or [x for x in decisions_and_reqs if "decision" in x.get("type", "").lower()]

    # Standardize risks & dependencies
    risks = result.get("risks", [])
    deps = result.get("dependencies", [])
    dep_and_risks = []
    for r in risks:
        dep_and_risks.append({"item": r.get("item", str(r)), "severity": r.get("severity", "Medium"), "mitigation": r.get("mitigation", "")})
    for d in deps:
        dep_and_risks.append({"item": d.get("item", str(d)), "severity": "Low", "mitigation": "Resolve prerequisite dependency"})
    if not dep_and_risks and result.get("dependenciesAndRisks"):
        dep_and_risks = result["dependenciesAndRisks"]
    result["dependenciesAndRisks"] = dep_and_risks
    result["risks"] = risks or [x for x in dep_and_risks if x.get("mitigation")]
    result["dependencies"] = deps or [x for x in dep_and_risks if not x.get("mitigation")]

    # Standardize milestones / actionPlan
    milestones = result.get("milestones") or result.get("actionPlan", [])
    for m in milestones:
        if isinstance(m.get("deliverables"), str):
            m["deliverables"] = [m["deliverables"]]
    result["milestones"] = milestones
    result["actionPlan"] = milestones
    result["flaggedAmbiguities"] = result.get("flaggedAmbiguities") or result.get("flagged_ambiguities", [])
    result["flagged_ambiguities"] = result["flaggedAmbiguities"]

    # Persist action plan in database for instant reload and task tracking
    try:
        db = await get_db()
        await db["work_plans"].update_one(
            {"$or": [{"document_id": doc_id}, {"document_name": doc_display_name}]},
            {"$set": {
                "document_id": doc_id,
                "document_name": doc_display_name,
                "plan": result,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }},
            upsert=True
        )
    except Exception as persist_err:
        print(f"[WORK] Notice: could not persist work plan: {persist_err}")

    return result

@companion_router.get("/work/plan")
async def get_saved_work_plan(document_id: Optional[str] = None, document_name: Optional[str] = None):
    doc_ident = document_id or document_name
    if not doc_ident:
        return {"plan": None}
    try:
        db = await get_db()
        record = await db["work_plans"].find_one({
            "$or": [
                {"document_id": doc_ident},
                {"document_name": doc_ident}
            ]
        })
        if record and "plan" in record:
            return {"plan": record["plan"]}
        return {"plan": None}
    except Exception as e:
        print(f"[WORK] Error fetching saved work plan: {e}")
        return {"plan": None}

@companion_router.post("/work/tasks/toggle")
async def toggle_work_task(req: TaskToggleRequest):
    doc_ident = req.document_id or req.document_name
    db = await get_db()
    # Update work_tasks collection
    if doc_ident:
        await db["work_tasks"].update_one(
            {"document_id": doc_ident, "task_id": req.task_id},
            {"$set": {
                "document_id": doc_ident,
                "task_id": req.task_id,
                "completed": req.completed,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }},
            upsert=True
        )
        # Update work_plans if present
        plan_record = await db["work_plans"].find_one({
            "$or": [{"document_id": doc_ident}, {"document_name": doc_ident}]
        })
        if plan_record and "plan" in plan_record:
            plan = plan_record["plan"]
            tasks = plan.get("tasks", [])
            for t in tasks:
                if t.get("id") == req.task_id:
                    t["completed"] = req.completed
                    t["status"] = "completed" if req.completed else "pending"
            await db["work_plans"].update_one(
                {"_id": plan_record["_id"]},
                {"$set": {"plan": plan, "updated_at": datetime.now(timezone.utc).isoformat()}}
            )
    return {"success": True, "status": "updated", "task_id": req.task_id, "completed": req.completed}

# ─── 5. 🔎 UNDERSTAND MODE: DEEP CONCEPT EXPLORATION ─────────────────────────

class UnderstandRequest(BaseModel):
    document_name: Optional[str] = None
    topic: str
    format: str = "takeaways"  # simple, deep, visual, takeaways, glossary, compare
    compare_concept: Optional[str] = None

@companion_router.post("/understand/analyze")
async def understand_knowledge(req: UnderstandRequest):
    doc_context = await get_document_context(req.document_name, max_chars=6000)
    
    format_prompts = {
        "simple": "Explain this topic in plain, accessible, jargon-free language (ELI5). Use a vivid real-world metaphor.",
        "deep": "Provide a comprehensive, authoritative deep dive. Explain the architectural mechanics, edge cases, and foundational principles.",
        "visual": "Create a clear Mermaid flowchart diagram (using ```mermaid ``` syntax) illustrating the system architecture or conceptual relationship, accompanied by a narrative explanation.",
        "takeaways": "Extract the top 5 to 7 high-impact key takeaways, conclusions, and core takeaways formatted with bold headings and concise bullet points.",
        "glossary": "Compile a structured glossary of all critical terms, abbreviations, and definitions found in the context.",
        "compare": f"Perform a side-by-side comparative analysis between '{req.topic}' and '{req.compare_concept or 'its primary alternative'}', highlighting similarities, differences, trade-offs, and when to use each."
    }
    
    selected_guideline = format_prompts.get(req.format, format_prompts["takeaways"])
    
    system_prompt = (
        "You are the Lead Sensemaking Guide in AI Knowledge Companion. "
        "Your mission is to make complex knowledge completely transparent and understandable."
    )
    
    user_prompt = f"""
Topic: {req.topic}
Format: {req.format.upper()}
{f'Compared Against: {req.compare_concept}' if req.compare_concept else ''}
{f'Reference Context from {req.document_name}:\n{doc_context}' if doc_context else ''}

Instructions:
{selected_guideline}

Ground your explanation in the document if context is provided. Maintain intellectual clarity and high typographic presentation.
"""
    content = await invoke_text_llm(system_prompt, user_prompt)
    return {
        "topic": req.topic,
        "format": req.format,
        "content": content
    }

# ─── 6. ✍️ CREATE MODE: KNOWLEDGE TO ARTIFACT ─────────────────────────────────

class CreateRequest(BaseModel):
    output_type: str  # study_notes, revision_cheatsheet, structured_report, presentation_outline, prd_spec, checklist
    document_name: Optional[str] = None
    topic: Optional[str] = None
    tone: str = "comprehensive"  # comprehensive, concise, academic, executive

@companion_router.post("/create/generate")
async def create_artifact(req: CreateRequest):
    doc_context = await get_document_context(req.document_name, max_chars=8000)
    
    artifact_descriptions = {
        "study_notes": "A complete, beautifully structured Study Guide with chapter outlines, core theorems/mechanisms, practical examples, memory aids, and key summary tables.",
        "revision_cheatsheet": "A dense, high-yield Revision Cheatsheet with fast formulas, bulleted definitions, common pitfalls, and quick reference rules.",
        "structured_report": "A formal Executive/Technical Report complete with Executive Summary, Problem Analysis, Evaluation, Findings, and Strategic Recommendations.",
        "presentation_outline": "A professional Slide-by-Slide Presentation Deck Outline. For each slide include: Slide Title, Key Talking Points, Visual/Diagram Suggestion, and Speaker Notes.",
        "prd_spec": "A comprehensive Product Requirements Document (PRD) with Problem Statement, User Personas, Functional Requirements, Non-Functional Requirements, User Flows, and Metrics of Success.",
        "checklist": "An exhaustive, chronological Implementation & Quality Assurance Checklist with prioritized items, acceptance criteria, and verification steps."
    }
    
    target_desc = artifact_descriptions.get(req.output_type, artifact_descriptions["study_notes"])
    
    system_prompt = (
        "You are an expert technical writer and instructional author for AI Knowledge Companion. "
        "Create polished, publication-ready documents that users can immediately use, share, or export."
    )
    
    user_prompt = f"""
Target Artifact: {req.output_type.replace('_', ' ').title()}
Description of Output Format:
{target_desc}

Subject / Topic: {req.topic or req.document_name or 'General Knowledge'}
Selected Tone: {req.tone.upper()}
{f'Grounding Material from {req.document_name}:\n{doc_context}' if doc_context else ''}

Create the complete artifact in beautiful GitHub-flavored Markdown.
Include appropriate headers (#, ##, ###), tables where appropriate, callout quotes (> [!TIP] or > [!NOTE]), and checklists (- [ ]).
Do not output meta-chat or filler introductory text. Begin immediately with the title and content.
"""
    artifact_content = await invoke_text_llm(system_prompt, user_prompt)
    return {
        "outputType": req.output_type,
        "title": (req.topic or req.document_name or req.output_type).replace('_', ' ').title(),
        "content": artifact_content,
        "generatedAt": datetime.utcnow().isoformat()
    }

# ─── 7. 🔎 UNIFIED COMPANION SEARCH ──────────────────────────────────────────

@companion_router.get("/companion/search")
async def unified_search(q: str = Query(..., min_length=1)):
    query = q.strip().lower()
    results = {
        "documents": [],
        "conversations": [],
        "concepts": []
    }
    try:
        db = await get_db()
        # 1. Search documents
        doc_cursor = db["documents"].find({
            "$or": [
                {"filename": {"$regex": query, "$options": "i"}},
                {"summary": {"$regex": query, "$options": "i"}},
                {"title": {"$regex": query, "$options": "i"}}
            ]
        }).limit(8)
        raw_docs = await doc_cursor.to_list(length=8)
        for d in raw_docs:
            results["documents"].append({
                "id": str(d.get("_id") or d.get("document_id")),
                "name": d.get("filename") or d.get("name", "Document"),
                "snippet": (d.get("summary") or d.get("title") or "")[:140],
                "type": "document"
            })
            
        # 2. Search conversations
        chat_cursor = db["conversations"].find({
            "$or": [
                {"title": {"$regex": query, "$options": "i"}},
                {"preview": {"$regex": query, "$options": "i"}}
            ]
        }).limit(8)
        raw_chats = await chat_cursor.to_list(length=8)
        for c in raw_chats:
            results["conversations"].append({
                "id": c.get("conversation_id") or str(c.get("_id")),
                "title": c.get("title", "Conversation"),
                "snippet": (c.get("preview") or "")[:120],
                "type": "chat"
            })
            
        # 3. Search chunks for specific concept matches
        chunk_cursor = db["chunks"].find({
            "page_content": {"$regex": query, "$options": "i"}
        }).limit(5)
        raw_chunks = await chunk_cursor.to_list(length=5)
        for ch in raw_chunks:
            source = ch.get("source", "Document")
            p_num = ch.get("page_number", 1)
            content = ch.get("page_content", "")
            # Find snippet around query
            idx = content.lower().find(query)
            start = max(0, idx - 40)
            end = min(len(content), idx + 100)
            snippet = content[start:end]
            results["concepts"].append({
                "id": f"{source}-p{p_num}",
                "source": source,
                "page": p_num,
                "snippet": f"...{snippet}...",
                "type": "concept"
            })
    except Exception as e:
        print(f"[SEARCH ERROR] {e}")
        
    return results

class IntentRouteRequest(BaseModel):
    prompt: str

@companion_router.post("/companion/intent_route")
async def route_user_intent(req: IntentRouteRequest):
    p = req.prompt.strip().lower()
    
    # 1. Learn Mode: syllabus, course, teach, roadmap, study
    if any(kw in p for kw in ["teach me", "learn", "syllabus", "roadmap", "study", "exam prep"]):
        subject = re.sub(r"^(teach me|i want to learn|learn about|build roadmap for|study|course on)\s+", "", req.prompt, flags=re.IGNORECASE).strip()
        subject = re.sub(r"[?!.]+$", "", subject).strip().title()
        return {
            "mode": "learn",
            "route": "/learn",
            "parameters": {"subject": subject or "Machine Learning"},
            "reason": "Learning, syllabus, or concept roadmap intent"
        }
        
    # 2. Understand Mode: explain simply, eli5, visualize, deep dive, definitions
    if any(kw in p for kw in ["explain simply", "eli5", "deep dive", "understand", "visualize", "diagram", "glossary", "demystify"]):
        topic = re.sub(r"^(explain|explain simply|eli5|deep dive on|visualize|what is|demystify)\s+", "", req.prompt, flags=re.IGNORECASE).strip()
        topic = re.sub(r"[?!.]+$", "", topic).strip().title()
        format_type = "simple" if ("simply" in p or "eli5" in p) else ("visual" if ("diagram" in p or "visualize" in p) else "deep")
        return {
            "mode": "understand",
            "route": "/understand",
            "parameters": {"topic": topic or "Core Concept", "format": format_type},
            "reason": "Sensemaking and visual explanation intent"
        }
        
    # 3. Research Mode: papers, literature, methodology, datasets, benchmarks
    if any(kw in p for kw in ["paper", "research", "literature", "compare papers", "methodology", "academic"]):
        return {
            "mode": "research",
            "route": "/research",
            "parameters": {"query": req.prompt},
            "reason": "Research synthesis and literature matrix intent"
        }
        
    # 4. Create Mode: notes, cheatsheet, report, prd, presentation, checklist
    if any(kw in p for kw in ["notes", "cheatsheet", "report", "create", "prd", "checklist", "presentation", "slides"]):
        out_type = "revision_cheatsheet" if "cheatsheet" in p else ("structured_report" if "report" in p else ("presentation_outline" if ("slide" in p or "presentation" in p) else "study_notes"))
        topic = re.sub(r"^(create|draft|generate|make)\s+(study notes|revision notes|notes|cheatsheet|report|prd|presentation)?\s*(on|about|for)?\s*", "", req.prompt, flags=re.IGNORECASE).strip()
        topic = re.sub(r"[?!.]+$", "", topic).strip().title()
        return {
            "mode": "create",
            "route": "/create",
            "parameters": {"output_type": out_type, "topic": topic or "Key Knowledge"},
            "reason": "Knowledge-to-artifact authoring intent"
        }
        
    # 5. Work Mode: tasks, action plan, requirements, decisions, milestones
    if any(kw in p for kw in ["task", "action plan", "milestone", "work", "decision", "requirement", "project"]):
        return {
            "mode": "work",
            "route": "/work",
            "parameters": {"focus": req.prompt},
            "reason": "Work & operational execution intent"
        }
        
    # Default to Universal Chat
    return {
        "mode": "chat",
        "route": "/chat",
        "parameters": {"message": req.prompt},
        "reason": "General question or document chat"
    }
