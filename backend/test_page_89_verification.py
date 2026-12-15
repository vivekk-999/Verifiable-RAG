import os
import sys
import asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag_engine import rag_engine, parse_query_intent, QueryIntent
from database import get_db

async def main():
    print("=" * 60, flush=True)
    print("VERIFYING PAGE-SPECIFIC RETRIEVAL FIXES (PAGE 89)", flush=True)
    print("=" * 60, flush=True)

    doc_id = "test_doc_course_python_255"

    # 1. Intent Parsing Tests
    test_cases = [
        ("page no. 89 content summarize", QueryIntent.MODE_PAGE, 89),
        ("summarize page 89", QueryIntent.MODE_PAGE, 89),
        ("what is on page 89?", QueryIntent.MODE_PAGE, 89),
        ("explain page 89", QueryIntent.MODE_PAGE, 89),
        ("tell me page 89", QueryIntent.MODE_PAGE, 89),
        ("page 89", QueryIntent.MODE_PAGE, 89),
        ("what does page number 89 contain?", QueryIntent.MODE_PAGE, 89),
        ("page num 89", QueryIntent.MODE_PAGE, 89),
        ("pg. 89", QueryIntent.MODE_PAGE, 89),
        ("p. 89", QueryIntent.MODE_PAGE, 89),
        ("page 90", QueryIntent.MODE_PAGE, 90),
        ("page 255", QueryIntent.MODE_PAGE, 255),
        ("page 350", QueryIntent.MODE_PAGE, 350),
    ]

    for q, expected_intent, expected_page in test_cases:
        intent, meta = parse_query_intent(q)
        assert intent == expected_intent, f"Query '{q}' failed: expected {expected_intent}, got {intent}"
        assert meta.get("target_page") == expected_page, f"Query '{q}' failed: expected page {expected_page}, got {meta.get('target_page')}"
        print(f"✅ Intent check passed: '{q}' -> {intent} (target_page: {expected_page})", flush=True)

    # Compare query
    intent, meta = parse_query_intent("compare page 89 and page 90")
    assert intent == QueryIntent.MODE_COMPARE_PAGES
    assert set(meta.get("pages", [])) == {89, 90}
    print("✅ Intent check passed: 'compare page 89 and page 90' -> MODE_COMPARE_PAGES (pages: [89, 90])", flush=True)

    # Document query
    intent, meta = parse_query_intent("what are the main concepts in this document?")
    assert intent == QueryIntent.MODE_DOCUMENT
    print("✅ Intent check passed: 'what are the main concepts in this document?' -> MODE_DOCUMENT", flush=True)

    # 2. Database Retrieval Tests against the 255-page document
    print("\n--- Verifying Retrieval Strictness Against 255-Page Document ---", flush=True)
    await rag_engine.initialize(sync=False)

    # Retrieve for "page no. 89 content summarize"
    q_89 = "page no. 89 content summarize"
    chunks_89 = await rag_engine.retrieve(q_89, doc_names=[doc_id])
    retrieved_pages_89 = [d.metadata.get("page_number") for d in chunks_89]
    print(f"Query: '{q_89}' -> Chunks: {len(chunks_89)}, Pages: {retrieved_pages_89}", flush=True)
    assert len(chunks_89) > 0, "Must retrieve chunks for page 89"
    assert all(p == 89 for p in retrieved_pages_89), f"All chunks must be Page 89, got {retrieved_pages_89}"
    assert not any(p in (73, 74, 75, 76, 77, 78, 79, 80, 255) for p in retrieved_pages_89 if p != 89), "Must NOT leak pages 73-80 or 255!"
    print("✅ Strict Page 89 retrieval confirmed: 0 leakage of pages 73-80 or 255.", flush=True)

    # Retrieve for "page 90"
    chunks_90 = await rag_engine.retrieve("page 90", doc_names=[doc_id])
    retrieved_pages_90 = [d.metadata.get("page_number") for d in chunks_90]
    print(f"Query: 'page 90' -> Chunks: {len(chunks_90)}, Pages: {retrieved_pages_90}", flush=True)
    assert all(p == 90 for p in retrieved_pages_90), f"All chunks must be Page 90, got {retrieved_pages_90}"
    print("✅ Page 90 disambiguation confirmed.", flush=True)

    # Retrieve for "page 255"
    chunks_255 = await rag_engine.retrieve("page 255", doc_names=[doc_id])
    retrieved_pages_255 = [d.metadata.get("page_number") for d in chunks_255]
    print(f"Query: 'page 255' -> Chunks: {len(chunks_255)}, Pages: {retrieved_pages_255}", flush=True)
    assert all(p == 255 for p in retrieved_pages_255), f"All chunks must be Page 255, got {retrieved_pages_255}"
    print("✅ Page 255 retrieval confirmed.", flush=True)

    # Retrieve for "compare page 89 and page 90"
    chunks_cmp = await rag_engine.retrieve("compare page 89 and page 90", doc_names=[doc_id])
    retrieved_pages_cmp = set(d.metadata.get("page_number") for d in chunks_cmp)
    print(f"Query: 'compare page 89 and page 90' -> Pages: {sorted(list(retrieved_pages_cmp))}", flush=True)
    assert retrieved_pages_cmp.issubset({89, 90}), f"Must only contain pages 89 and 90, got {retrieved_pages_cmp}"
    print("✅ Compare pages retrieval confirmed.", flush=True)

    # 3. Out-of-bounds rejection test (Page 350)
    print("\n--- Verifying Out-of-Bounds Rejection (Page 350) ---", flush=True)
    chunks_350 = []
    final_sources_350 = []
    async for text_chunk, sources, details in rag_engine.stream_rag_reply("page 350", doc_names=[doc_id]):
        chunks_350.append(text_chunk)
        final_sources_350 = sources
    reply_350 = "".join(chunks_350)
    print(f"Page 350 Reply: {reply_350}", flush=True)
    assert "does not exist" in reply_350.lower() and "255" in reply_350
    assert not any("350" in s for s in final_sources_350)
    print("✅ Out-of-bounds rejection confirmed without hallucination.", flush=True)

    print("\n" + "=" * 60, flush=True)
    print("ALL PAGE-SPECIFIC RETRIEVAL VERIFICATIONS PASSED 100%!", flush=True)
    print("=" * 60, flush=True)

if __name__ == "__main__":
    asyncio.run(main())
