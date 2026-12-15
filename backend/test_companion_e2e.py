import json
import requests
import sys
import time

BASE_URL = "http://127.0.0.1:8000"
TIMEOUT = 90

def test_api():
    print("==================================================")
    print("    AI KNOWLEDGE COMPANION E2E SUITE TEST        ")
    print("==================================================")

    # 1. Health / Status
    print("\n[1] Testing /status endpoint...")
    r = requests.get(f"{BASE_URL}/status")
    assert r.status_code == 200, f"Status failed: {r.text}"
    status_data = r.json()
    print("✓ Status Healthy! Database mode:", status_data.get("database", {}).get("mode"))

    # 2. Profile GET / POST
    print("\n[2] Testing Profile Save & Retrieval...")
    profile_payload = {
        "name": "Vivek",
        "field_of_study": "AI & Distributed Systems",
        "level": "Undergraduate / B.Tech",
        "primary_goals": ["Master tough concepts", "Literature Research"],
        "preferred_style": "balanced",
        "onboarded": True
    }
    r = requests.post(f"{BASE_URL}/api/companion/profile", json=profile_payload)
    assert r.status_code == 200, f"Profile save failed: {r.text}"
    r_get = requests.get(f"{BASE_URL}/api/companion/profile")
    saved_profile = r_get.json()
    assert saved_profile.get("name") == "Vivek"
    print(f"✓ Profile persisted! User: {saved_profile.get('name')}, Focus: {saved_profile.get('field_of_study')}")

    # 3. Documents & Chats List
    print("\n[3] Testing Documents & Chats retrieval...")
    r_files = requests.get(f"{BASE_URL}/files")
    assert r_files.status_code == 200
    files = r_files.json().get("files", [])
    print(f"✓ Documents endpoint OK! Found {len(files)} files.")

    r_chats = requests.get(f"{BASE_URL}/chats?include_archived=true")
    assert r_chats.status_code == 200
    print(f"✓ Chats endpoint OK! Found {len(r_chats.json().get('conversations', []))} conversations.")

    # 4. Universal Intent Routing
    print("\n[4] Testing Universal Intent Routing...")
    prompts_to_test = [
        ("Teach me machine learning from scratch", "learn"),
        ("Create revision notes from my lecture", "create"),
        ("Analyze paper methodologies and benchmarks", "research"),
        ("What are the key dependencies and tasks?", "work")
    ]
    for prompt, expected_mode in prompts_to_test:
        r_intent = requests.post(f"{BASE_URL}/api/companion/intent_route", json={"prompt": prompt})
        assert r_intent.status_code == 200
        res = r_intent.json()
        assert res.get("mode") == expected_mode, f"Expected {expected_mode}, got {res.get('mode')}"
        print(f"✓ Intent '{prompt[:35]}...' -> Routed to [{res.get('mode')}] ({res.get('route')})")

    # 5. Mode: Learn - Active Course Persistence
    print("\n[5] Testing Learn: Active Course State...")
    course_state = {
        "subject": "Deep Learning Fundamentals",
        "level": "Undergraduate",
        "current_concept": "Introduction to Neural Networks",
        "progress_percent": 25,
        "mastery_map": {"Introduction to Neural Networks": "learning"}
    }
    r_course = requests.post(f"{BASE_URL}/api/learn/active_course", json=course_state)
    assert r_course.status_code == 200
    r_active = requests.get(f"{BASE_URL}/api/learn/active_course")
    assert r_active.status_code == 200
    active_data = r_active.json()
    assert active_data.get("active_course", {}).get("subject") == "Deep Learning Fundamentals"
    print("✓ Active course state successfully saved and retrieved from DB!")

    # 6. Mode: Learn - Syllabus Roadmap Generator
    print("\n[6] Testing Learn: Syllabus Roadmap Generator...")
    time.sleep(1.0)
    r = requests.post(f"{BASE_URL}/api/learn/roadmap", json={
        "subject": "Machine Learning Foundations",
        "level": "Undergraduate"
    }, timeout=TIMEOUT)
    assert r.status_code == 200, f"Roadmap failed: {r.text}"
    roadmap = r.json()
    assert "modules" in roadmap and len(roadmap["modules"]) > 0
    print(f"✓ Generated Roadmap with {len(roadmap['modules'])} modules for {roadmap.get('subject')}")
    first_concept = roadmap["modules"][0]["concepts"][0]["title"]
    print(f"   First Concept: '{first_concept}'")

    # 7. Mode: Learn - Multi-Style Explanation
    print(f"\n[7] Testing Learn: Pedagogical Explanation for '{first_concept}'...")
    time.sleep(1.0)
    r = requests.post(f"{BASE_URL}/api/learn/explain", json={
        "concept": first_concept,
        "style": "intuition",
        "user_level": "Undergraduate"
    }, timeout=TIMEOUT)
    assert r.status_code == 200, f"Explanation failed: {r.text}"
    explain_data = r.json()
    assert "explanation" in explain_data and len(explain_data["explanation"]) > 50
    print(f"✓ Generated Intuition explanation ({len(explain_data['explanation'])} chars)")

    # 8. Mode: Learn - Live AI Teacher Q&A
    print(f"\n[8] Testing Learn: Live AI Teacher Q&A for '{first_concept}'...")
    time.sleep(1.0)
    r_ask = requests.post(f"{BASE_URL}/api/learn/ask", json={
        "concept": first_concept,
        "question": "Can you give me a real world analogy for this?",
        "lesson_context": explain_data["explanation"][:300]
    }, timeout=TIMEOUT)
    assert r_ask.status_code == 200
    ask_res = r_ask.json()
    assert "answer" in ask_res and len(ask_res["answer"]) > 20
    print(f"✓ AI Teacher answered live question ({len(ask_res['answer'])} chars)")

    # 9. Mode: Learn - Quiz Generation & Evaluation
    print(f"\n[9] Testing Learn: Assessment Quiz & Adaptive Diagnostic...")
    time.sleep(1.0)
    r = requests.post(f"{BASE_URL}/api/learn/quiz", json={
        "concept": first_concept,
        "question_count": 3,
        "difficulty": "intermediate"
    }, timeout=TIMEOUT)
    assert r.status_code == 200, f"Quiz generation failed: {r.text}"
    quiz = r.json()
    assert "questions" in quiz and len(quiz["questions"]) >= 2
    print(f"✓ Generated Quiz with {len(quiz['questions'])} questions.")

    # Submit answers to test evaluation & automatic mastery update
    q1 = quiz["questions"][0]
    fake_answers = {q1["id"]: q1.get("correctAnswer", "")}
    time.sleep(1.0)
    r = requests.post(f"{BASE_URL}/api/learn/evaluate", json={
        "concept": first_concept,
        "questions": quiz["questions"][:2],
        "user_answers": fake_answers
    }, timeout=TIMEOUT)
    assert r.status_code == 200, f"Quiz eval failed: {r.text}"
    eval_res = r.json()
    print(f"✓ Evaluated Quiz: Score = {eval_res.get('scorePercentage')}%, Status = {eval_res.get('masteryStatus')}")

    # 10. Mode: Learn - Flashcards
    print(f"\n[10] Testing Learn: Active Recall Flashcards...")
    time.sleep(1.0)
    r = requests.post(f"{BASE_URL}/api/learn/flashcards", json={
        "concept": first_concept,
        "count": 3
    }, timeout=TIMEOUT)
    assert r.status_code == 200, f"Flashcards failed: {r.text}"
    fc_data = r.json()
    assert "cards" in fc_data and len(fc_data["cards"]) > 0
    print(f"✓ Generated {len(fc_data['cards'])} flashcards.")

    # 11. Mode: Understand
    print("\n[11] Testing Understand Mode: ELI5 Breakdown...")
    time.sleep(1.0)
    r = requests.post(f"{BASE_URL}/api/understand/analyze", json={
        "topic": "Gradient Descent",
        "format": "simple"
    }, timeout=TIMEOUT)
    assert r.status_code == 200, f"Understand failed: {r.text}"
    understand_res = r.json()
    print(f"✓ Generated Understand content ({len(understand_res.get('content', ''))} chars)")

    # 12. Mode: Create - Revision Cheatsheet
    print("\n[12] Testing Create Mode: Revision Cheatsheet...")
    time.sleep(1.0)
    r = requests.post(f"{BASE_URL}/api/create/generate", json={
        "output_type": "revision_cheatsheet",
        "topic": "Loss Functions & Optimization",
        "tone": "concise"
    }, timeout=TIMEOUT)
    assert r.status_code == 200, f"Create failed: {r.text}"
    artifact = r.json()
    print(f"✓ Created Artifact '{artifact.get('title')}' with {len(artifact.get('content', ''))} chars.")

    # 13. Mode: Work - Action Plan
    print("\n[13] Testing Work Mode: Action Plan & Milestones...")
    time.sleep(1.0)
    r = requests.post(f"{BASE_URL}/api/work/action_plan", json={
        "document_text": "Project specifications for AI Knowledge Assistant deployment. Need auth, vector DB, and monitoring within 3 weeks.",
        "project_goal": "Deploy production AI Assistant"
    }, timeout=TIMEOUT)
    assert r.status_code == 200
    work_res = r.json()
    print(f"✓ Work plan generated with {len(work_res.get('tasks', []))} tasks and {len(work_res.get('milestones', []))} milestones.")

    # 14. History & Search
    print("\n[14] Testing History & Unified Search...")
    r_hist = requests.get(f"{BASE_URL}/history")
    assert r_hist.status_code == 200
    print(f"✓ History endpoint verified! Found {len(r_hist.json().get('history', []))} records.")

    r_search = requests.get(f"{BASE_URL}/api/companion/search?q=neural", timeout=TIMEOUT)
    assert r_search.status_code == 200
    print(f"✓ Search verified! Result categories: {list(r_search.json().keys())}")

    # 15. Invalid Inputs Handling
    print("\n[15] Testing Robust Error Handling for Invalid Inputs...")
    r_bad_quiz = requests.post(f"{BASE_URL}/api/learn/quiz", json={"concept": ""})
    assert r_bad_quiz.status_code == 400 or "detail" in r_bad_quiz.json(), "Should handle empty concept"
    print("✓ Empty quiz concept correctly rejected with error detail.")

    r_bad_eval = requests.post(f"{BASE_URL}/api/learn/evaluate", json={"concept": "", "questions": []})
    assert r_bad_eval.status_code == 400 or "detail" in r_bad_eval.json()
    print("✓ Malformed quiz evaluate payload handled gracefully.")

    print("\n==================================================")
    print("  ALL 15 END-TO-END PIPELINE TESTS PASSED 100%!   ")
    print("==================================================")

if __name__ == "__main__":
    test_api()
