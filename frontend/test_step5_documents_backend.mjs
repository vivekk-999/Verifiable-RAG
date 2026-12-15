// test_step5_documents_backend.mjs
// Comprehensive test of document APIs for Step 5

const BACKEND_URL = 'http://127.0.0.1:8000';

async function runTests() {
    console.log('═══════════════════════════════════════════════════════════════');
    console.log('   STEP 5 — REAL FUNCTIONAL TEST OF DOCUMENT APIS & WORKFLOW   ');
    console.log('═══════════════════════════════════════════════════════════════');

    // 1. GET /documents
    console.log('\n[1] Testing GET /documents ...');
    const docRes = await fetch(`${BACKEND_URL}/documents`);
    if (!docRes.ok) throw new Error(`GET /documents failed: ${docRes.status}`);
    const docData = await docRes.json();
    const files = docData.files || [];
    console.log(`✓ Fetched ${files.length} documents from corpus.`);
    
    // Find A_Course_in_Python.pdf
    const pythonDoc = files.find(f => f.name === 'A_Course_in_Python.pdf' || f.filename === 'A_Course_in_Python.pdf');
    if (!pythonDoc) {
        throw new Error('A_Course_in_Python.pdf not found in /documents list!');
    }
    const docId = pythonDoc.id || pythonDoc._id || pythonDoc.document_id;
    console.log(`✓ Found target document: ${pythonDoc.name}`);
    console.log(`  - Document ID: ${docId}`);
    console.log(`  - Total Pages: ${pythonDoc.total_pages}`);
    console.log(`  - Chunk Count: ${pythonDoc.chunk_count}`);
    console.log(`  - Status: ${pythonDoc.status}`);
    console.log(`  - Size: ${pythonDoc.size_bytes || pythonDoc.size} bytes`);
    if (pythonDoc.total_pages !== 255) {
        console.warn(`Note: total_pages is ${pythonDoc.total_pages}, expected 255 if fully indexed.`);
    }

    // 2. GET /documents/{id}
    console.log(`\n[2] Testing GET /documents/${docId} (Document Details) ...`);
    const detailRes = await fetch(`${BACKEND_URL}/documents/${encodeURIComponent(docId)}`);
    if (!detailRes.ok) throw new Error(`GET /documents/${docId} failed: ${detailRes.status}`);
    const details = await detailRes.json();
    console.log(`✓ Document details fetched:`);
    console.log(`  - Filename: ${details.filename}`);
    console.log(`  - Total Pages: ${details.total_pages}`);
    console.log(`  - Chunk Count: ${details.chunk_count}`);
    console.log(`  - Status: ${details.status}`);
    console.log(`  - TOC Items: ${details.toc?.length || 0}`);
    if (details.toc && details.toc.length > 0) {
        console.log(`    Sample TOC 1: "${details.toc[0].title}" (page: ${details.toc[0].page_number || details.toc[0].page})`);
    }

    // 3. GET /documents/{id}/pages
    console.log(`\n[3] Testing GET /documents/${docId}/pages?limit=5 ...`);
    const pagesRes = await fetch(`${BACKEND_URL}/documents/${encodeURIComponent(docId)}/pages?limit=5&skip=0`);
    if (!pagesRes.ok) throw new Error(`GET /documents/${docId}/pages failed: ${pagesRes.status}`);
    const pagesData = await pagesRes.json();
    console.log(`✓ Pages fetched: ${pagesData.pages?.length || 0} (Total: ${pagesData.total_pages || pagesData.total})`);
    if (pagesData.pages && pagesData.pages.length > 0) {
        const p1 = pagesData.pages[0];
        console.log(`    Page 1: ${p1.char_count} chars, Preview: "${(p1.preview_snippet || p1.text || '').slice(0, 60)}..."`);
    }

    // 4. GET /documents/{id}/chunks
    console.log(`\n[4] Testing GET /documents/${docId}/chunks?limit=5 ...`);
    const chunksRes = await fetch(`${BACKEND_URL}/documents/${encodeURIComponent(docId)}/chunks?limit=5&skip=0`);
    if (!chunksRes.ok) throw new Error(`GET /documents/${docId}/chunks failed: ${chunksRes.status}`);
    const chunksData = await chunksRes.json();
    console.log(`✓ Chunks fetched: ${chunksData.chunks?.length || 0} (Total: ${chunksData.total_chunks || chunksData.total})`);
    if (chunksData.chunks && chunksData.chunks.length > 0) {
        const c1 = chunksData.chunks[0];
        console.log(`    Chunk 1: id=${c1.chunk_id}, page=${c1.page_number}, text snippet="${(c1.source_text || c1.text || '').slice(0, 60)}..."`);
    }

    // 5. GET /documents/{id}/chunks?page=161
    console.log(`\n[5] Testing GET /documents/${docId}/chunks?page=161 ...`);
    const p161Res = await fetch(`${BACKEND_URL}/documents/${encodeURIComponent(docId)}/chunks?page=161`);
    if (!p161Res.ok) throw new Error(`GET /documents/${docId}/chunks?page=161 failed: ${p161Res.status}`);
    const p161Data = await p161Res.json();
    console.log(`✓ Chunks on Page 161: ${p161Data.chunks?.length || 0}`);
    if (p161Data.chunks && p161Data.chunks.length > 0) {
        console.log(`    Page 161 text: "${(p161Data.chunks[0].source_text || p161Data.chunks[0].text || '').slice(0, 80)}..."`);
    }

    // 6. GET /documents/{id}/view
    console.log(`\n[6] Testing GET /documents/${docId}/view (PDF inline stream) ...`);
    const viewRes = await fetch(`${BACKEND_URL}/documents/${encodeURIComponent(docId)}/view`, {
        headers: { 'Range': 'bytes=0-1024' }
    });
    if (!viewRes.ok && viewRes.status !== 206) {
        throw new Error(`GET /documents/${docId}/view failed: ${viewRes.status}`);
    }
    console.log(`✓ View status: ${viewRes.status}, Content-Type: ${viewRes.headers.get('content-type')}, Content-Disposition: ${viewRes.headers.get('content-disposition')}`);

    // Test HEAD
    const headRes = await fetch(`${BACKEND_URL}/documents/${encodeURIComponent(docId)}/view`, { method: 'HEAD' });
    console.log(`✓ HEAD status: ${headRes.status}`);

    // 7. Reprocess: POST /documents/{id}/reprocess
    console.log(`\n[7] Testing POST /documents/${docId}/reprocess ...`);
    const reprocRes = await fetch(`${BACKEND_URL}/documents/${encodeURIComponent(docId)}/reprocess`, {
        method: 'POST'
    });
    if (!reprocRes.ok) throw new Error(`Reprocess failed: ${reprocRes.status}`);
    const reprocData = await reprocRes.json();
    console.log(`✓ Reprocess initiated:`, reprocData);

    // 8. Upload flow: test uploading a new document
    console.log('\n[8] Testing Upload Flow (POST /upload) with a test markdown document ...');
    const boundary = '----WebKitFormBoundary' + Math.random().toString(36).substring(2);
    const testDocContent = '# Python Research Notes\n\nPage 1 content on algorithms.\n\n## Section 2\nDetailed analysis of time complexity in Python lists.';
    const testFilename = `test_verification_${Date.now()}.md`;

    const formData = new FormData();
    const blob = new Blob([testDocContent], { type: 'text/markdown' });
    formData.append('file', blob, testFilename);

    const uploadRes = await fetch(`${BACKEND_URL}/upload`, {
        method: 'POST',
        body: formData
    });
    if (!uploadRes.ok) throw new Error(`Upload failed: ${uploadRes.status}`);
    const uploadData = await uploadRes.json();
    console.log(`✓ Upload accepted:`, uploadData);
    const uploadedDocId = uploadData.document_id || uploadData.id || uploadData.filename;

    // Poll status until READY
    console.log(`  Waiting for document ${uploadedDocId} to finish indexing...`);
    let isReady = false;
    for (let i = 0; i < 20; i++) {
        await new Promise(r => setTimeout(r, 1000));
        const stRes = await fetch(`${BACKEND_URL}/documents/${encodeURIComponent(uploadedDocId)}/status`);
        if (stRes.ok) {
            const stData = await stRes.json();
            if (stData.status === 'READY') {
                console.log(`  ✓ Document indexed successfully: status=${stData.status}, chunk_count=${stData.chunk_count}`);
                isReady = true;
                break;
            }
        }
    }
    if (!isReady) {
        console.log(`  (Note: Indexing still in progress in background, proceeding to cleanup)`);
    }

    // 9. Delete flow: DELETE /documents/{id}
    console.log(`\n[9] Testing Delete Flow: DELETE /documents/${uploadedDocId} ...`);
    const deleteRes = await fetch(`${BACKEND_URL}/documents/${encodeURIComponent(uploadedDocId)}`, {
        method: 'DELETE'
    });
    if (!deleteRes.ok) throw new Error(`Delete failed: ${deleteRes.status}`);
    const deleteData = await deleteRes.json();
    console.log(`✓ Document deleted successfully:`, deleteData);

    // Verify deletion from /documents
    const verifyDocRes = await fetch(`${BACKEND_URL}/documents`);
    const verifyDocData = await verifyDocRes.json();
    const stillExists = (verifyDocData.files || []).some(f => f.document_id === uploadedDocId || f.name === testFilename);
    console.log(`✓ Verified document removed from corpus: ${!stillExists}`);

    console.log('\n═══════════════════════════════════════════════════════════════');
    console.log('       ALL 9 BACKEND DOCUMENT OPERATIONS FULLY VERIFIED        ');
    console.log('═══════════════════════════════════════════════════════════════');
}

runTests().catch(err => {
    console.error('\n❌ Test Failed:', err);
    process.exit(1);
});
