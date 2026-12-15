import urllib.request
import urllib.parse
import json
import sys

BASE_URL = "http://127.0.0.1:8000"

def run_backend_regression():
    results = {}
    print("Testing Backend APIs...")

    # 1. POST /api/research/query
    try:
        req = urllib.request.Request(
            f"{BASE_URL}/api/research/query",
            data=json.dumps({
                "query": "What is Context Engineering?",
                "documents": ["Context Engineering.pdf"]
            }).encode('utf-8'),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            audit_id = data.get("audit_id")
            trace_id = data.get("trace", {}).get("trace_id")
            results["POST /api/research/query"] = {
                "status": resp.status,
                "passed": resp.status == 200 and bool(audit_id),
                "audit_id": audit_id,
                "trace_id": trace_id
            }
            print(f"✓ POST /api/research/query: {audit_id}")
    except Exception as e:
        results["POST /api/research/query"] = {"status": "error", "error": str(e), "passed": False}
        print(f"✗ POST /api/research/query failed: {e}")
        audit_id = None
        trace_id = None

    # 2. POST /api/research/retrieve
    try:
        req = urllib.request.Request(
            f"{BASE_URL}/api/research/retrieve",
            data=json.dumps({
                "query": "What is Context Engineering?",
                "document_names": ["Context Engineering.pdf"],
                "top_k": 3
            }).encode('utf-8'),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            results["POST /api/research/retrieve"] = {
                "status": resp.status,
                "passed": resp.status == 200 and "evidence" in data,
                "count": len(data.get("evidence", []))
            }
            print(f"✓ POST /api/research/retrieve: {len(data.get('evidence', []))} results")
    except Exception as e:
        results["POST /api/research/retrieve"] = {"status": "error", "error": str(e), "passed": False}
        print(f"✗ POST /api/research/retrieve failed: {e}")

    # 3. GET /api/research/trace/{id}
    if trace_id:
        try:
            with urllib.request.urlopen(f"{BASE_URL}/api/research/trace/{trace_id}") as resp:
                data = json.loads(resp.read().decode('utf-8'))
                results["GET /api/research/trace/{id}"] = {
                    "status": resp.status,
                    "passed": resp.status == 200 and data.get("trace_id") == trace_id
                }
                print(f"✓ GET /api/research/trace/{trace_id}: 200 OK")
        except Exception as e:
            results["GET /api/research/trace/{id}"] = {"status": "error", "error": str(e), "passed": False}
            print(f"✗ GET /api/research/trace/{trace_id} failed: {e}")
    else:
        results["GET /api/research/trace/{id}"] = {"passed": False, "error": "No trace_id"}

    # 4. POST /api/research/verify-citations
    try:
        req = urllib.request.Request(
            f"{BASE_URL}/api/research/verify-citations",
            data=json.dumps({
                "answer": "Context engineering refers to prompt design and structure.",
                "evidence_chunks": [{
                    "chunk_id": "test_chunk_1",
                    "source_text": "Context engineering refers to prompt design and structure within context windows.",
                    "document_id": "Context Engineering.pdf",
                    "document_name": "Context Engineering.pdf",
                    "page_number": 1
                }]
            }).encode('utf-8'),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            results["POST /api/research/verify-citations"] = {
                "status": resp.status,
                "passed": resp.status == 200 and "citations" in data,
                "citations_count": len(data.get("citations", []))
            }
            print(f"✓ POST /api/research/verify-citations: {len(data.get('citations', []))} citations")
    except Exception as e:
        results["POST /api/research/verify-citations"] = {"status": "error", "error": str(e), "passed": False}
        print(f"✗ POST /api/research/verify-citations failed: {e}")

    # 5. POST /api/research/detect-conflicts
    try:
        req = urllib.request.Request(
            f"{BASE_URL}/api/research/detect-conflicts",
            data=json.dumps({
                "query": "Is reverse diffusion stochastic?",
                "document_names": ["Diffusion Models.pdf"]
            }).encode('utf-8'),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            results["POST /api/research/detect-conflicts"] = {
                "status": resp.status,
                "passed": resp.status == 200 and "has_conflicts" in data,
                "has_conflicts": data.get("has_conflicts", False)
            }
            print(f"✓ POST /api/research/detect-conflicts: 200 OK")
    except Exception as e:
        results["POST /api/research/detect-conflicts"] = {"status": "error", "error": str(e), "passed": False}
        print(f"✗ POST /api/research/detect-conflicts failed: {e}")

    # 6. GET /api/research/audits
    try:
        with urllib.request.urlopen(f"{BASE_URL}/api/research/audits?limit=10") as resp:
            data = json.loads(resp.read().decode('utf-8'))
            results["GET /api/research/audits"] = {
                "status": resp.status,
                "passed": resp.status == 200 and "audits" in data,
                "count": len(data.get("audits", []))
            }
            print(f"✓ GET /api/research/audits: {len(data.get('audits', []))} audits found")
    except Exception as e:
        results["GET /api/research/audits"] = {"status": "error", "error": str(e), "passed": False}
        print(f"✗ GET /api/research/audits failed: {e}")

    # 7. GET /api/research/audit/{id}
    if audit_id:
        try:
            with urllib.request.urlopen(f"{BASE_URL}/api/research/audit/{audit_id}") as resp:
                data = json.loads(resp.read().decode('utf-8'))
                results["GET /api/research/audit/{id}"] = {
                    "status": resp.status,
                    "passed": resp.status == 200 and data.get("audit_id") == audit_id
                }
                print(f"✓ GET /api/research/audit/{audit_id}: 200 OK")
        except Exception as e:
            results["GET /api/research/audit/{id}"] = {"status": "error", "error": str(e), "passed": False}
            print(f"✗ GET /api/research/audit/{audit_id} failed: {e}")

        # 8. GET /api/research/audit/{id}/export (JSON and Markdown)
        try:
            with urllib.request.urlopen(f"{BASE_URL}/api/research/audit/{audit_id}/export?format=json") as resp:
                json_data = json.loads(resp.read().decode('utf-8'))
            with urllib.request.urlopen(f"{BASE_URL}/api/research/audit/{audit_id}/export?format=markdown") as resp:
                md_data = resp.read().decode('utf-8')
            results["GET /api/research/audit/{id}/export"] = {
                "passed": bool(json_data) and len(md_data) > 0,
                "markdown_length": len(md_data)
            }
            print(f"✓ GET /api/research/audit/{audit_id}/export: JSON & Markdown OK")
        except Exception as e:
            results["GET /api/research/audit/{id}/export"] = {"passed": False, "error": str(e)}
            print(f"✗ GET /api/research/audit/{audit_id}/export failed: {e}")

    # 9. DELETE /api/research/audits
    try:
        req = urllib.request.Request(f"{BASE_URL}/api/research/audits", method="DELETE")
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            results["DELETE /api/research/audits"] = {
                "status": resp.status,
                "passed": resp.status == 200 and data.get("success") is True,
                "deleted_count": data.get("deleted_count", 0)
            }
            print(f"✓ DELETE /api/research/audits: {data.get('deleted_count')} deleted")
    except Exception as e:
        results["DELETE /api/research/audits"] = {"status": "error", "error": str(e), "passed": False}
        print(f"✗ DELETE /api/research/audits failed: {e}")

    print("\n--- Regression Test Summary ---")
    all_passed = all(v.get("passed", False) for v in results.values())
    print(f"All 9 endpoints passed: {all_passed}")
    print(json.dumps(results, indent=2))
    return all_passed

if __name__ == "__main__":
    success = run_backend_regression()
    if not success:
        sys.exit(1)
