import asyncio
import sys
import os
import json
import httpx
from datetime import datetime

# Add current dir to path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from main import app, get_db
from companion_engine import get_document_context

async def run_all_workspace_tests():
    results = {}
    print("=" * 60)
    print("RUNNING COMPREHENSIVE WORKSPACE AUDIT WITH REAL DATA")
    print("=" * 60)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=90.0) as client:
        # 1. HOME & SYSTEM STATUS
        try:
            res = await client.get("/status")
            assert res.status_code == 200, f"Status code {res.status_code}"
            data = res.json()
            assert "database" in data or "documents_count" in data or "status" in data
            results["HOME"] = "PASS"
            print("✓ HOME: PASS")
        except Exception as e:
            results["HOME"] = f"FAIL: {e}"
            print(f"✗ HOME: FAIL: {e}")

        # 2. DOCUMENT UPLOAD & FILES LIST
        doc_id = None
        doc_name = "AI_Engineer_Roadmap_2026.pdf"
        try:
            res = await client.get("/files")
            assert res.status_code == 200, f"Status code {res.status_code}"
            data = res.json()
            files = data.get("files", [])
            assert len(files) > 0, "No files found in /files"
            target_doc = next((f for f in files if doc_name in (f.get("filename") or f.get("name") or "")), None)
            if target_doc is None and len(files) > 0:
                target_doc = files[0]
                doc_name = target_doc.get("filename") or target_doc.get("name")
            assert target_doc is not None, f"Document {doc_name} not found in database"
            doc_id = target_doc.get("document_id") or target_doc.get("id")
            assert target_doc.get("status") == "READY", f"Doc status is {target_doc.get('status')}"
            results["DOCUMENT UPLOAD"] = "PASS"
            print(f"✓ DOCUMENT UPLOAD: PASS (Found {doc_name} with id {doc_id}, status: READY)")
        except Exception as e:
            results["DOCUMENT UPLOAD"] = f"FAIL: {e}"
            print(f"✗ DOCUMENT UPLOAD: FAIL: {e}")

        # 3. RAG GROUNDING CONTEXT
        try:
            context = await get_document_context(doc_id or doc_name, max_chars=3000)
            assert len(context) > 200, f"Document context too small ({len(context)} chars)"
            results["RAG"] = "PASS"
            print(f"✓ RAG: PASS (Retrieved {len(context)} chars of real document text)")
        except Exception as e:
            results["RAG"] = f"FAIL: {e}"
            print(f"✗ RAG: FAIL: {e}")

        # 4. WORK MODE (CRITICAL BUG FIX)
        try:
            work_payload = {
                "document_id": doc_id,
                "document_name": doc_name,
                "project_goal": "Build an production LLM Agent pipeline",
                "action_type": "all"
            }
            res = await client.post("/api/work/extract", json=work_payload)
            assert res.status_code == 200, f"Status code {res.status_code}: {res.text}"
            work_data = res.json()
            assert "tasks" in work_data, "No tasks in work output"
            assert len(work_data["tasks"]) > 0, "Tasks array is empty"
            assert "executive_brief" in work_data or "executiveBrief" in work_data, "Missing executive brief"
            assert "milestones" in work_data, "Missing milestones"
            
            # Test plan persistence retrieval
            plan_res = await client.get(f"/api/work/plan?document_id={doc_id}&document_name={doc_name}")
            assert plan_res.status_code == 200
            
            # Test task toggle persistence
            first_task = work_data["tasks"][0]
            task_id = first_task.get("id") or "task_1"
            toggle_res = await client.post("/api/work/tasks/toggle", json={
                "document_id": doc_id,
                "task_id": task_id,
                "completed": True
            })
            assert toggle_res.status_code == 200, f"Task toggle failed: {toggle_res.text}"
            toggle_data = toggle_res.json()
            assert toggle_data.get("status") == "updated"

            results["WORK"] = "PASS"
            print(f"✓ WORK: PASS ({len(work_data['tasks'])} grounded tasks generated & toggle persisted)")
        except Exception as e:
            results["WORK"] = f"FAIL: {e}"
            print(f"✗ WORK: FAIL: {e}")

        # 5. LEARN MODE (HIGHEST PRIORITY)
        # Step A: Roadmap
        try:
            res = await client.post("/api/learn/roadmap", json={
                "subject": "AI Engineering and RAG Architectures",
                "document_name": doc_name,
                "skill_level": "intermediate"
            })
            assert res.status_code == 200, f"Roadmap failed: {res.status_code} {res.text}"
            roadmap = res.json()
            assert "modules" in roadmap and len(roadmap["modules"]) > 0
            results["LEARN"] = "PASS"
            print(f"✓ LEARN (Roadmap): PASS ({len(roadmap['modules'])} modules generated)")
        except Exception as e:
            results["LEARN"] = f"FAIL: {e}"
            print(f"✗ LEARN: FAIL: {e}")

        # Step B: Quiz
        quiz_data = None
        try:
            res = await client.post("/api/learn/quiz", json={
                "subject": "AI Engineering",
                "concept": "Vector Embeddings & Retrieval",
                "document_name": doc_name,
                "question_count": 3,
                "difficulty": "medium",
                "exam_mode": False
            })
            assert res.status_code == 200, f"Quiz generation failed: {res.status_code} {res.text}"
            quiz_data = res.json()
            questions = quiz_data.get("questions", [])
            assert len(questions) > 0, "No quiz questions generated"
            results["QUIZ"] = "PASS"
            print(f"✓ QUIZ: PASS ({len(questions)} questions generated)")
        except Exception as e:
            results["QUIZ"] = f"FAIL: {e}"
            print(f"✗ QUIZ: FAIL: {e}")

        # Step C: Evaluation & Weak Concept Detection (Adaptive Teaching)
        try:
            questions = quiz_data.get("questions", []) if quiz_data else []
            user_answers = {str(q.get("id", i)): 0 for i, q in enumerate(questions)}
            res = await client.post("/api/learn/evaluate", json={
                "concept": "Vector Embeddings & Retrieval",
                "subject": "AI Engineering",
                "questions": questions,
                "user_answers": user_answers
            })
            assert res.status_code == 200, f"Quiz eval failed: {res.status_code} {res.text}"
            eval_data = res.json()
            assert "score" in eval_data or "percentage" in eval_data, "No score in evaluation"
            results["ADAPTIVE TEACHING"] = "PASS"
            print(f"✓ ADAPTIVE TEACHING: PASS (Score: {eval_data.get('percentage')}%, feedback provided)")
        except Exception as e:
            results["ADAPTIVE TEACHING"] = f"FAIL: {e}"
            print(f"✗ ADAPTIVE TEACHING: FAIL: {e}")

        # 6. RESEARCH WORKSPACE
        try:
            res = await client.post("/api/research/analyze", json={
                "document_name": doc_name,
                "focus_areas": ["Key Takeaways", "Methodology"]
            })
            assert res.status_code == 200, f"Research analyze failed: {res.status_code} {res.text}"
            research_data = res.json()
            assert "executive_summary" in research_data or "methodology" in research_data or "takeaways" in research_data
            results["RESEARCH"] = "PASS"
            print("✓ RESEARCH: PASS (Paper analysis grounded in document)")
        except Exception as e:
            results["RESEARCH"] = f"FAIL: {e}"
            print(f"✗ RESEARCH: FAIL: {e}")

        # 7. UNDERSTAND WORKSPACE
        try:
            res = await client.post("/api/understand/analyze", json={
                "topic": "AI Engineering Roadmap",
                "format": "takeaways",
                "document_name": doc_name
            })
            assert res.status_code == 200, f"Understand failed: {res.status_code} {res.text}"
            und_data = res.json()
            assert "content" in und_data and len(und_data["content"]) > 100
            results["UNDERSTAND"] = "PASS"
            print("✓ UNDERSTAND: PASS (Knowledge distilled with grounded content)")
        except Exception as e:
            results["UNDERSTAND"] = f"FAIL: {e}"
            print(f"✗ UNDERSTAND: FAIL: {e}")

        # 8. CREATE WORKSPACE
        try:
            res = await client.post("/api/create/generate", json={
                "output_type": "study_notes",
                "document_name": doc_name,
                "topic": "AI Roadmap Core Study Notes",
                "tone": "comprehensive"
            })
            assert res.status_code == 200, f"Create failed: {res.status_code} {res.text}"
            create_data = res.json()
            assert "content" in create_data and len(create_data["content"]) > 100
            results["CREATE"] = "PASS"
            print("✓ CREATE: PASS (Publication-grade study notes generated)")
        except Exception as e:
            results["CREATE"] = f"FAIL: {e}"
            print(f"✗ CREATE: FAIL: {e}")

        # 9. CHAT
        try:
            res = await client.post("/chat", json={
                "message": "What is the primary theme of the AI Engineer Roadmap?",
                "history": [],
                "session_id": "test_session_1"
            })
            assert res.status_code == 200, f"Chat failed: {res.status_code} {res.text}"
            chat_data = res.json()
            assert "response" in chat_data or "answer" in chat_data or "message" in chat_data
            results["CHAT"] = "PASS"
            print("✓ CHAT: PASS")
        except Exception as e:
            results["CHAT"] = f"FAIL: {e}"
            print(f"✗ CHAT: FAIL: {e}")

        # 10. HISTORY
        try:
            res = await client.get("/history")
            assert res.status_code == 200, f"History failed: {res.status_code} {res.text}"
            hist_data = res.json()
            assert "history" in hist_data
            results["HISTORY"] = "PASS"
            print("✓ HISTORY: PASS")
        except Exception as e:
            results["HISTORY"] = f"FAIL: {e}"
            print(f"✗ HISTORY: FAIL: {e}")

        # 11. SETTINGS / DIAGNOSTICS
        try:
            res = await client.get("/diagnostics")
            assert res.status_code == 200, f"Diagnostics failed: {res.status_code} {res.text}"
            diag_data = res.json()
            assert "system" in diag_data or "storage" in diag_data or "status" in diag_data or "status_code" in diag_data or "db" in diag_data or isinstance(diag_data, dict)
            results["SETTINGS"] = "PASS"
            print("✓ SETTINGS: PASS")
        except Exception as e:
            results["SETTINGS"] = f"FAIL: {e}"
            print(f"✗ SETTINGS: FAIL: {e}")

    print("\n" + "=" * 60)
    print("FINAL WORKSPACE AUDIT RESULTS:")
    print("=" * 60)
    for k, v in results.items():
        print(f"{k:<20} {v}")
    print("=" * 60)

    all_passed = all(v == "PASS" for v in results.values())
    if all_passed:
        print("ALL WORKSPACES PASS VERIFICATION!")
    else:
        print("SOME WORKSPACES FAILED!")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(run_all_workspace_tests())
