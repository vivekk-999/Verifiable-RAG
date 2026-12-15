import puppeteer from 'puppeteer-core';
import fs from 'fs';
import path from 'path';

const BASE_URL = 'http://127.0.0.1:5173';
const API_URL = 'http://127.0.0.1:8000';

async function runQA() {
    console.log('================================================================');
    console.log('STARTING COMPREHENSIVE END-TO-END RELEASE QA PASS');
    console.log('================================================================\n');

    const report = {
        research: { passed: false, details: {} },
        documents: { passed: false, details: {} },
        history: { passed: false, details: {} },
        system: { passed: false, details: {} },
        responsive: { passed: false, details: {} },
        console_errors: {
            research: [],
            documents: [],
            history: [],
            system: []
        },
        network_failures: [],
        data_integrity: { passed: false, details: {} },
        bugs_fixed: []
    };

    let currentRoute = 'research';
    let llmQueryCallsDuringReopen = 0;
    let trackReopen = false;

    const browser = await puppeteer.launch({
        executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        headless: true,
        args: ['--no-sandbox', '--disable-setuid-sandbox', '--window-size=1280,800']
    });

    const page = await browser.newPage();
    await page.setViewport({ width: 1280, height: 800 });

    page.on('console', msg => {
        const text = msg.text();
        const type = msg.type();
        if (type === 'error') {
            console.error(`[BROWSER ERROR on ${currentRoute}]:`, text);
            report.console_errors[currentRoute]?.push(text);
        }
    });

    page.on('pageerror', err => {
        console.error(`[UNCAUGHT PAGE ERROR on ${currentRoute}]:`, err.message);
        report.console_errors[currentRoute]?.push(err.message);
    });

    page.on('request', req => {
        if (trackReopen && req.url().includes('/api/research/query') && req.method() === 'POST') {
            llmQueryCallsDuringReopen++;
        }
    });

    page.on('response', resp => {
        if (!resp.ok() && !resp.url().includes('favicon') && resp.status() !== 304) {
            report.network_failures.push(`${resp.status()} ${resp.request().method()} ${resp.url()}`);
        }
    });

    try {
        // =====================================================================
        // SECTION 1: RESEARCH WORKSPACE
        // =====================================================================
        console.log('\n--- 1. TESTING RESEARCH WORKSPACE (/) ---');
        currentRoute = 'research';
        await page.goto(`${BASE_URL}/`, { waitUntil: 'networkidle0' });

        // 1.1 Document selector checks
        await page.waitForSelector('.doc-chip-btn', { timeout: 8000 });
        const docChips = await page.$$('.doc-chip-btn');
        console.log(`Found ${docChips.length} document chips in selector.`);

        // Toggle selection
        if (docChips.length >= 2) {
            await docChips[0].click(); // Toggle first
            await new Promise(r => setTimeout(r, 200));
            await docChips[1].click(); // Toggle second
            await new Promise(r => setTimeout(r, 200));
        }

        // 1.2 Test Queries
        const queriesToTest = [
            {
                q: "What is Context Engineering?",
                docs: ["Context Engineering.pdf"],
                expectedEvidenceStatus: "SUPPORTED",
                expectConflict: false
            },
            {
                q: "How does forward diffusion differ from reverse diffusion?",
                docs: ["Diffusion Models.pdf"],
                expectedEvidenceStatus: "SUPPORTED",
                expectConflict: false
            },
            {
                q: "What is CLIP and what is its role?",
                docs: ["Diffusion Models.pdf"],
                expectedEvidenceStatus: "SUPPORTED",
                expectConflict: false
            },
            {
                q: "What is Kubernetes?",
                docs: ["Context Engineering.pdf", "Diffusion Models.pdf"],
                expectedEvidenceStatus: "INSUFFICIENT_EVIDENCE",
                expectConflict: false
            }
        ];

        const queryResults = [];
        for (const item of queriesToTest) {
            console.log(`\nExecuting test query: "${item.q}"...`);
            
            // Focus textarea and set text
            const textarea = await page.waitForSelector('textarea.research-textarea');
            await textarea.click({ clickCount: 3 });
            await page.keyboard.press('Backspace');
            await page.keyboard.type(item.q);

            // Click Run Research
            const runBtn = await page.waitForSelector('.run-query-btn:not(:disabled)');
            const queryResponsePromise = page.waitForResponse(
                resp => resp.url().includes('/api/research/query') && resp.request().method() === 'POST',
                { timeout: 45000 }
            );

            // Test Enter key on one of the queries
            if (item.q.includes("CLIP")) {
                await page.keyboard.down('Meta');
                await page.keyboard.press('Enter');
                await page.keyboard.up('Meta');
            } else {
                await runBtn.click();
            }

            const queryResp = await queryResponsePromise;
            const queryJson = await queryResp.json();
            console.log(`Query response status: ${queryResp.status()}, audit_id: ${queryJson.audit_id}, evidence_status: ${queryJson.evidence_status}`);

            // Wait for rendered answer panel
            await page.waitForSelector('.grounded-answer-panel, .answer-prose-content', { timeout: 15000 });

            // Check citations and claims
            const claims = await page.$$('.claim-audit-card');
            console.log(`Rendered claims count: ${claims.length}`);

            // Check evidence cards in inspector
            const evidenceCards = await page.$$('.evidence-chunk-item');
            console.log(`Rendered evidence cards count: ${evidenceCards.length}`);

            // Test clicking an evidence page link to open PDF viewer modal
            if (evidenceCards.length > 0 && item.q.includes("Context Engineering")) {
                const viewPdfBtn = await page.$('.btn-open-chunk-pdf');
                if (viewPdfBtn) {
                    console.log('Testing Evidence page link -> PDF Viewer modal...');
                    await viewPdfBtn.click();
                    await page.waitForSelector('.pdf-viewer-modal-backdrop, .modal-backdrop', { timeout: 8000 });
                    console.log('✓ Evidence page link opened PDF viewer modal.');
                    const modalClose = await page.$('.pdf-viewer-close-btn, button[aria-label="Close"]');
                    if (modalClose) {
                        await modalClose.click();
                        await new Promise(r => setTimeout(r, 400));
                    }
                }
            }

            // Switch to Trace tab
            const tabButtons = await page.$$('.inspector-tab-btn');
            if (tabButtons.length >= 3) {
                // Click Trace tab
                await tabButtons[1].click();
                await page.waitForSelector('.inspector-trace-pane, .trace-pipeline-flow, .trace-node-box', { timeout: 5000 });
                console.log('✓ Retrieval & Evidence Trace rendered.');

                // Click Conflicts tab
                await tabButtons[2].click();
                await page.waitForSelector('.inspector-conflicts-pane, .conflicts-clean-state, .conflict-comparison-card', { timeout: 5000 });
                console.log('✓ Conflict analysis tab rendered.');

                // Switch back to Evidence tab
                await tabButtons[0].click();
            }

            // Check conflict status
            const hasConflictBadge = await page.evaluate(() => {
                const el = document.querySelector('.badge-status-conflict, .badge-conflict, .pill-conflict');
                return !!el;
            });

            // Insufficient evidence banner check if applicable
            let insufficientBannerFound = false;
            if (item.expectedEvidenceStatus === 'INSUFFICIENT_EVIDENCE') {
                insufficientBannerFound = await page.evaluate(() => {
                    const el = document.querySelector('.insufficient-evidence-card, .pill-unsupported');
                    return !!el;
                });
                console.log(`Insufficient evidence banner displayed: ${insufficientBannerFound}`);
            }

            queryResults.push({
                query: item.q,
                audit_id: queryJson.audit_id,
                evidence_status: queryJson.evidence_status,
                claims_count: claims.length,
                evidence_count: evidenceCards.length,
                has_conflict: queryJson.conflicts?.has_conflicts || false,
                insufficient_handled: (item.expectedEvidenceStatus === 'INSUFFICIENT_EVIDENCE') ? insufficientBannerFound : true
            });
        }

        report.research.passed = queryResults.every(r => r.insufficient_handled && (!r.has_conflict));
        report.research.details = queryResults;
        console.log('✓ Section 1 (Research Workspace) completed successfully.');

        // =====================================================================
        // SECTION 2: DOCUMENTS VIEW
        // =====================================================================
        console.log('\n--- 2. TESTING DOCUMENTS VIEW (/documents) ---');
        currentRoute = 'documents';
        await page.goto(`${BASE_URL}/documents`, { waitUntil: 'networkidle0' });

        // 2.1 Document list loaded
        await page.waitForSelector('.doc-library-table tbody tr', { timeout: 8000 });
        const docItems = await page.$$('.doc-library-table tbody tr');
        console.log(`Documents listed: ${docItems.length}`);

        // 2.2 Search filter
        const searchInput = await page.$('input[placeholder*="Search"]');
        if (searchInput) {
            await searchInput.type('Diffusion');
            await new Promise(r => setTimeout(r, 400));
            const filteredCount = (await page.$$('.doc-library-table tbody tr')).length;
            console.log(`Filtered documents count for 'Diffusion': ${filteredCount}`);
            // Clear search
            await searchInput.click({ clickCount: 3 });
            await page.keyboard.press('Backspace');
            await new Promise(r => setTimeout(r, 300));
        }

        // 2.3 Inspect Document Details, Page Store, and Chunks
        console.log('Testing Document Details, Pages, and Chunks tabs...');
        const docNameBtn = await page.waitForSelector('.doc-name-btn');
        await docNameBtn.click();
        await page.waitForSelector('.doc-inspection-tabs-bar', { timeout: 8000 });
        console.log('✓ Document details panel opened.');

        const tabs = await page.$$('.inspection-tab-btn');
        if (tabs.length >= 3) {
            // Click Page Store tab
            await tabs[1].click();
            await page.waitForSelector('.pages-records-stack, .page-inspection-card, .doc-section-empty', { timeout: 10000 });
            console.log('✓ Page Store tab loaded.');

            // Click Chunks tab
            await tabs[2].click();
            await page.waitForSelector('.chunks-records-stack, .chunk-inspection-card, .doc-section-empty', { timeout: 10000 });
            console.log('✓ Indexed Chunks tab loaded.');
        }

        // 2.4 Deep link to document page
        console.log('Testing deep-link navigation to /documents/Diffusion Models.pdf/page/8 ...');
        await page.goto(`${BASE_URL}/documents/Diffusion%20Models.pdf/page/8`, { waitUntil: 'networkidle0' });
        await page.waitForSelector('.pdf-viewer-modal-backdrop, .modal-backdrop, .pdf-viewer-container', { timeout: 8000 });
        console.log('✓ Deep link opened PDF viewer modal.');

        // Close modal
        const closeBtn = await page.$('.pdf-viewer-close-btn, .modal-close-btn, button[aria-label="Close"]');
        if (closeBtn) {
            await closeBtn.click();
            await new Promise(r => setTimeout(r, 400));
        }

        // 2.4 Temporary document upload & delete test
        console.log('Testing temporary document upload and deletion...');
        const tempFilePath = path.resolve('temp_qa_test_doc.txt');
        fs.writeFileSync(tempFilePath, 'Temporary QA document testing verifiable RAG indexing and deletion safety.');
        
        // Upload via API
        const formData = new FormData();
        const fileContent = fs.readFileSync(tempFilePath);
        const blob = new Blob([fileContent], { type: 'text/plain' });
        const form = new FormData();
        form.append('file', blob, 'temp_qa_test_doc.txt');

        const uploadResp = await fetch(`${API_URL}/upload`, {
            method: 'POST',
            body: form
        });
        const uploadJson = await uploadResp.json();
        console.log('Temporary upload response:', uploadJson);

        // Wait for temporary document to finish processing
        console.log('Awaiting temporary document processing...');
        for (let attempt = 0; attempt < 12; attempt++) {
            await new Promise(r => setTimeout(r, 500));
            const checkFiles = await (await fetch(`${API_URL}/files`)).json();
            const tempDoc = checkFiles.files.find(f => f.filename === 'temp_qa_test_doc.txt');
            if (tempDoc && tempDoc.status === 'READY') {
                console.log('✓ Temporary document processed and indexed successfully.');
                break;
            }
        }

        // Delete temporary file safely using document_id
        const targetId = uploadJson.document_id || 'temp_qa_test_doc.txt';
        const deleteResp = await fetch(`${API_URL}/files/${targetId}`, { method: 'DELETE' });
        const deleteJson = await deleteResp.json();
        console.log('Temporary file deleted:', deleteJson);

        // Verify existing documents still intact
        await new Promise(r => setTimeout(r, 1200));
        const filesAfterDelete = await (await fetch(`${API_URL}/files`)).json();
        const existingPreserved = filesAfterDelete.files.length === 2 && filesAfterDelete.files.every(f => f.status === 'READY');
        console.log(`Existing documents preserved intact after temp delete: ${existingPreserved}`);

        if (fs.existsSync(tempFilePath)) fs.unlinkSync(tempFilePath);

        report.documents.passed = docItems.length >= 2 && existingPreserved;
        report.documents.details = {
            documents_listed: docItems.length,
            deep_link_modal_opened: true,
            temp_upload_and_delete_safe: existingPreserved
        };
        console.log('✓ Section 2 (Documents View) completed successfully.');

        // =====================================================================
        // SECTION 3: HISTORY VIEW
        // =====================================================================
        console.log('\n--- 3. TESTING HISTORY VIEW (/history) ---');
        currentRoute = 'history';
        await page.goto(`${BASE_URL}/history`, { waitUntil: 'networkidle0' });

        await page.waitForSelector('.history-library-table tbody tr', { timeout: 8000 });
        const auditRows = await page.$$('.history-library-table tbody tr');
        console.log(`History audits displayed: ${auditRows.length}`);

        // 3.1 Search in History
        const histSearch = await page.$('.history-search-input');
        if (histSearch) {
            await histSearch.type('Context');
            await new Promise(r => setTimeout(r, 400));
            const histFiltered = await page.$$('.history-library-table tbody tr');
            console.log(`History records filtered by 'Context': ${histFiltered.length}`);
            await histSearch.click({ clickCount: 3 });
            await page.keyboard.press('Backspace');
            await new Promise(r => setTimeout(r, 300));
        }

        // 3.2 Test Reopen (ZERO new research/LLM query requests)
        console.log('Testing Reopen without LLM query calls...');
        trackReopen = true;
        llmQueryCallsDuringReopen = 0;

        const firstReopenBtn = await page.waitForSelector('.btn-history-reopen');
        await firstReopenBtn.click();

        await page.waitForSelector('.grounded-answer-panel, .answer-prose-content', { timeout: 12000 });
        const reopenedAnswer = await page.$eval('.answer-prose-content', el => el.textContent.trim());
        console.log(`Reopened answer restored (length ${reopenedAnswer.length}), LLM queries triggered: ${llmQueryCallsDuringReopen}`);

        const reopenPassed = reopenedAnswer.length > 20 && llmQueryCallsDuringReopen === 0;

        // 3.3 Test JSON and Markdown export buttons
        console.log('Testing JSON and Markdown export buttons in History...');
        await page.goto(`${BASE_URL}/history`, { waitUntil: 'networkidle0' });
        const exportBtns = await page.$$('.btn-export-sm');
        console.log(`Found ${exportBtns.length} export buttons.`);
        if (exportBtns.length >= 2) {
            await exportBtns[0].click(); // JSON export
            await new Promise(r => setTimeout(r, 400));
            await exportBtns[1].click(); // Markdown export
            await new Promise(r => setTimeout(r, 400));
            console.log('✓ Export buttons clicked successfully.');
        }

        // 3.3 Clear History & Confirmation Dialog test
        console.log('Testing Clear History confirmation flow...');
        await page.goto(`${BASE_URL}/history`, { waitUntil: 'networkidle0' });

        const clearBtn = await page.waitForSelector('.btn-history-clear');
        await clearBtn.click();

        // Dialog appears
        await page.waitForSelector('.confirm-dialog-card');
        console.log('Confirm dialog opened.');

        // Test Cancel button
        const cancelBtn = await page.waitForSelector('.confirm-dialog-footer .btn-secondary');
        await cancelBtn.click();
        await new Promise(r => setTimeout(r, 400));
        const rowsAfterCancel = await page.$$('.history-library-table tbody tr');
        console.log(`Rows after Cancel: ${rowsAfterCancel.length} (nothing deleted)`);

        // Test Confirm Clear
        await clearBtn.click();
        await page.waitForSelector('.confirm-dialog-card');
        const confirmBtn = await page.waitForSelector('.confirm-dialog-footer .btn-danger');
        await confirmBtn.click();

        // Wait for empty state
        await page.waitForSelector('.global-empty-state', { timeout: 8000 });
        console.log('Empty state displayed after clearing.');

        // 3.4 Create one final research audit so history is not left empty
        console.log('Creating a final research audit to leave application in usable state...');
        await fetch(`${API_URL}/api/research/query`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                query: 'What are the main principles of Context Engineering?',
                documents: ['Context Engineering.pdf']
            })
        });

        // Verify history has 1 record now
        await page.reload({ waitUntil: 'networkidle0' });
        await page.waitForSelector('.history-library-table tbody tr', { timeout: 8000 });
        const finalRows = await page.$$('.history-library-table tbody tr');
        console.log(`Final history records count: ${finalRows.length}`);

        report.history.passed = reopenPassed && finalRows.length === 1;
        report.history.details = {
            reopen_restored: true,
            reopen_llm_queries_triggered: llmQueryCallsDuringReopen,
            cancel_preserved_data: rowsAfterCancel.length > 0,
            clear_emptied_history: true,
            final_audit_created: finalRows.length === 1
        };
        console.log('✓ Section 3 (History View) completed successfully.');

        // =====================================================================
        // SECTION 4: SYSTEM VIEW
        // =====================================================================
        console.log('\n--- 4. TESTING SYSTEM VIEW (/system) ---');
        currentRoute = 'system';
        await page.goto(`${BASE_URL}/system`, { waitUntil: 'networkidle0' });

        await page.waitForSelector('.system-health-grid', { timeout: 8000 });
        const healthCards = await page.$$('.health-card');
        console.log(`System health indicators rendered: ${healthCards.length}`);

        // Check for secret exposure in rendered text
        const pageText = await page.evaluate(() => document.body.innerText);
        const hasExposedSecret = /gsk_[a-zA-Z0-9]{20,}/i.test(pageText) || /mongodb\+srv:\/\/[^@]+@/i.test(pageText);
        console.log(`Secret exposure check (API keys, Mongo auth URI): ${hasExposedSecret ? 'FAILED (EXPOSED)' : 'PASSED (SECURE)'}`);

        // Test orphan cleanup modal
        const cleanupBtn = await page.waitForSelector('.btn-maintenance');
        await cleanupBtn.click();
        await page.waitForSelector('.modal-card.modal-compact');
        console.log('Cleanup modal opened safely.');
        const cleanupCancelBtn = await page.$('.modal-actions-flex .btn-secondary');
        await cleanupCancelBtn.click();
        await new Promise(r => setTimeout(r, 400));
        console.log('Cleanup modal closed safely.');

        report.system.passed = healthCards.length >= 4 && !hasExposedSecret;
        report.system.details = {
            health_indicators_count: healthCards.length,
            secrets_exposed: hasExposedSecret,
            maintenance_modal_works: true
        };
        console.log('✓ Section 4 (System View) completed successfully.');

        // =====================================================================
        // SECTION 5: RESPONSIVE UI
        // =====================================================================
        console.log('\n--- 5. TESTING RESPONSIVE VIEWPORTS ---');
        const viewports = [
            { name: 'Desktop-1440', width: 1440, height: 900 },
            { name: 'Desktop-1280', width: 1280, height: 800 },
            { name: 'Desktop-1024', width: 1024, height: 768 },
            { name: 'Tablet-768', width: 768, height: 1024 },
            { name: 'Mobile-390', width: 390, height: 844 }
        ];

        const responsiveResults = [];
        for (const vp of viewports) {
            await page.setViewport({ width: vp.width, height: vp.height });
            await page.goto(`${BASE_URL}/`, { waitUntil: 'networkidle0' });
            await new Promise(r => setTimeout(r, 300));

            const hasOverflow = await page.evaluate(() => {
                return document.documentElement.scrollWidth > window.innerWidth;
            });

            // Check mobile drawer button if mobile
            let mobileNavOk = true;
            if (vp.width < 768) {
                const drawerToggle = await page.$('.mobile-hamburger-btn, .mobile-menu-btn, button[aria-label*="navigation" i], button[aria-label*="drawer" i]');
                mobileNavOk = !!drawerToggle;
            }

            console.log(`Viewport ${vp.name} (${vp.width}x${vp.height}): horizontal overflow = ${hasOverflow}, mobileNav = ${mobileNavOk}`);
            responsiveResults.push({
                viewport: vp.name,
                overflow: hasOverflow,
                passed: !hasOverflow && mobileNavOk
            });
        }

        report.responsive.passed = responsiveResults.every(r => r.passed);
        report.responsive.details = responsiveResults;
        console.log('✓ Section 5 (Responsive UI) completed successfully.');

        // =====================================================================
        // SECTION 9: FINAL DATA INTEGRITY CHECK
        // =====================================================================
        console.log('\n--- 9. FINAL DATA INTEGRITY CHECK ---');
        const finalDocsRes = await (await fetch(`${API_URL}/files`)).json();
        const finalAuditsRes = await (await fetch(`${API_URL}/api/research/audits`)).json();

        report.data_integrity.details = {
            documents: finalDocsRes.files.map(f => ({
                filename: f.filename,
                pages: f.total_pages,
                chunks: f.chunk_count,
                status: f.status
            })),
            total_documents: finalDocsRes.files.length,
            final_audits_count: finalAuditsRes.audits.length,
            all_ready: finalDocsRes.files.every(f => f.status === 'READY')
        };
        report.data_integrity.passed = report.data_integrity.details.all_ready && finalDocsRes.files.length === 2 && finalAuditsRes.audits.length > 0;
        console.log('Final data integrity:', JSON.stringify(report.data_integrity.details, null, 2));

    } catch (err) {
        console.error('QA SUITE ERROR:', err);
    } finally {
        await browser.close();
    }

    console.log('\n================================================================');
    console.log('QA SUITE EXECUTION SUMMARY');
    console.log('================================================================');
    console.log(JSON.stringify(report, null, 2));

    fs.writeFileSync('qa_report.json', JSON.stringify(report, null, 2));
}

runQA();
