import puppeteer from 'puppeteer-core';

async function runVerification() {
    const results = {
        stepA_initial_audits_count: 0,
        stepB_opened_history: false,
        stepC_records_visible: 0,
        stepD_clear_history_clicked: false,
        stepE_confirm_dialog_appeared: false,
        stepE_dialog_title: '',
        stepE_dialog_message: '',
        stepF_confirm_cleared_clicked: false,
        stepG_api_deletion_success: false,
        stepG_api_deleted_count: 0,
        stepH_history_reloaded: false,
        stepI_zero_audits_in_ui: false,
        stepI_empty_state_visible: false,
        stepI_zero_audits_in_db: false,
        stepJ_documents_intact: false,
        stepJ_documents_count: 0,
        stepJ_documents_list: [],
        stepK_research_page_loaded: false,
        stepL_new_query_executed: false,
        stepL_new_audit_id: null,
        stepM_new_audit_in_history: false,
        stepN_reopen_clicked: false,
        stepN_workspace_restored: false,
        stepO_reopen_no_llm_query: false,
        console_errors_history: [],
        console_errors_research: [],
        network_errors: []
    };

    console.log('--- Step A: Preparing initial records ---');
    let initRes = await fetch('http://127.0.0.1:8000/api/research/audits?limit=100');
    let initData = await initRes.json();
    let currentAudits = initData.audits || [];

    if (currentAudits.length === 0) {
        console.log('No audits in DB currently. Generating a seed audit record for testing Clear History...');
        const seedResp = await fetch('http://127.0.0.1:8000/api/research/query', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                query: 'What is a prompt in context engineering?',
                documents: ['Context Engineering.pdf']
            })
        });
        const seedJson = await seedResp.json();
        console.log('Seed audit created:', seedJson.audit_id);
        
        initRes = await fetch('http://127.0.0.1:8000/api/research/audits?limit=100');
        initData = await initRes.json();
        currentAudits = initData.audits || [];
    }

    results.stepA_initial_audits_count = currentAudits.length;
    console.log(`Step A: Total initial audits ready for test: ${results.stepA_initial_audits_count}`);

    const browser = await puppeteer.launch({
        executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        headless: true,
        args: ['--no-sandbox', '--disable-setuid-sandbox', '--window-size=1280,800']
    });

    const page = await browser.newPage();
    await page.setViewport({ width: 1280, height: 800 });

    let llmQueryCallsDuringReopen = 0;
    let isTrackingReopenCalls = false;

    page.on('console', msg => {
        const text = msg.text();
        const type = msg.type();
        if (type === 'error') {
            console.error('BROWSER LOG [ERROR]:', text);
            if (page.url().includes('/history')) {
                results.console_errors_history.push(text);
            } else {
                results.console_errors_research.push(text);
            }
        }
    });

    page.on('pageerror', err => {
        console.error('BROWSER PAGEERROR:', err.message);
        results.console_errors_history.push(err.message);
    });

    page.on('request', req => {
        const url = req.url();
        if (isTrackingReopenCalls && url.includes('/api/research/query') && req.method() === 'POST') {
            console.log('DETECTED /api/research/query CALL DURING REOPEN!');
            llmQueryCallsDuringReopen++;
        }
    });

    page.on('response', resp => {
        if (!resp.ok() && !resp.url().includes('favicon') && resp.status() !== 304) {
            results.network_errors.push(`${resp.status()} ${resp.request().method()} ${resp.url()}`);
        }
    });

    try {
        console.log('--- Step B: Open /history ---');
        await page.goto('http://127.0.0.1:5173/history', { waitUntil: 'networkidle0' });
        results.stepB_opened_history = true;

        console.log('--- Step C: Confirm records are visible in UI ---');
        await page.waitForSelector('.history-library-table tbody tr', { timeout: 8000 });
        const rows = await page.$$('.history-library-table tbody tr');
        results.stepC_records_visible = rows.length;
        console.log(`Step C: Table rows visible in /history UI: ${rows.length}`);

        console.log('--- Step D: Click Clear History button ---');
        const clearBtn = await page.waitForSelector('.btn-history-clear', { timeout: 5000 });
        await clearBtn.click();
        results.stepD_clear_history_clicked = true;

        console.log('--- Step E: Confirm dialog appears ---');
        await page.waitForSelector('.confirm-dialog-card', { timeout: 5000 });
        results.stepE_confirm_dialog_appeared = true;
        results.stepE_dialog_title = await page.$eval('#confirm-dialog-title', el => el.textContent.trim());
        results.stepE_dialog_message = await page.$eval('.confirm-dialog-message', el => el.textContent.trim());
        console.log(`Dialog Title: "${results.stepE_dialog_title}"`);
        console.log(`Dialog Message: "${results.stepE_dialog_message}"`);

        const deletePromise = page.waitForResponse(resp => resp.url().includes('/api/research/audits') && resp.request().method() === 'DELETE');

        console.log('--- Step F: Click Clear History in dialog ---');
        const confirmBtn = await page.waitForSelector('.confirm-dialog-footer .btn-danger');
        await confirmBtn.click();
        results.stepF_confirm_cleared_clicked = true;

        console.log('--- Step G: Verify deletion API response ---');
        const delResp = await deletePromise;
        const delJson = await delResp.json();
        console.log('Delete response:', delJson);
        results.stepG_api_deletion_success = delJson.success === true;
        results.stepG_api_deleted_count = delJson.deleted_count;

        // Wait for UI empty state to render
        await page.waitForSelector('.global-empty-state', { timeout: 8000 });
        results.stepI_empty_state_visible = true;
        console.log('UI updated to EmptyState!');

        console.log('--- Step H: Reload /history ---');
        await page.reload({ waitUntil: 'networkidle0' });
        results.stepH_history_reloaded = true;

        console.log('--- Step I: Verify zero audit records remain ---');
        await page.waitForSelector('.global-empty-state', { timeout: 5000 });
        const postClearRows = await page.$$('.history-library-table tbody tr');
        results.stepI_zero_audits_in_ui = (postClearRows.length === 0);
        console.log(`Post-reload table rows: ${postClearRows.length}`);

        const postClearRes = await fetch('http://127.0.0.1:8000/api/research/audits?limit=100');
        const postClearData = await postClearRes.json();
        const postDbCount = postClearData.audits?.length || 0;
        results.stepI_zero_audits_in_db = (postDbCount === 0);
        console.log(`Audits in DB after clear: ${postDbCount}`);

        console.log('--- Step J: Verify Documents still contain all PDFs ---');
        const docsRes = await fetch('http://127.0.0.1:8000/files');
        const docsData = await docsRes.json();
        results.stepJ_documents_count = docsData.files?.length || 0;
        results.stepJ_documents_list = docsData.files.map(f => `${f.filename} (${f.status})`);
        results.stepJ_documents_intact = results.stepJ_documents_count > 0 && docsData.files.every(f => f.status === 'READY');
        console.log(`Preserved documents:`, results.stepJ_documents_list);

        console.log('--- Step K: Open Research page ---');
        await page.goto('http://127.0.0.1:5173/research', { waitUntil: 'networkidle0' });
        results.stepK_research_page_loaded = true;

        console.log('--- Step L: Execute a new Research query ---');
        const textarea = await page.waitForSelector('textarea.research-textarea', { timeout: 8000 });
        await textarea.click();
        await page.keyboard.type('Explain the core concept of diffusion models according to Diffusion Models.pdf.');

        // Select Diffusion Models chip if not selected
        const diffChip = await page.$('.doc-chip-btn:not(.selected)');
        if (diffChip) {
            const chipName = await page.evaluate(el => el.textContent, diffChip);
            if (chipName.includes('Diffusion')) {
                await diffChip.click();
            }
        }

        const runBtn = await page.waitForSelector('.run-query-btn:not(:disabled)', { timeout: 5000 });
        const queryPromise = page.waitForResponse(
            resp => resp.url().includes('/api/research/query') && resp.request().method() === 'POST',
            { timeout: 45000 }
        );
        await runBtn.click();
        console.log('Clicked Run Research button, waiting for completion...');

        const queryResp = await queryPromise;
        const queryJson = await queryResp.json();
        console.log('Research query finished! Status:', queryResp.status(), 'Audit ID:', queryJson.audit_id);
        results.stepL_new_query_executed = !!queryJson.audit_id;
        results.stepL_new_audit_id = queryJson.audit_id;

        // Wait for answer content to appear in workspace
        await page.waitForSelector('.grounded-answer-panel, .answer-prose-content', { timeout: 15000 });

        console.log('--- Step M: Verify the new audit appears in History ---');
        await page.goto('http://127.0.0.1:5173/history', { waitUntil: 'networkidle0' });
        await page.waitForSelector('.history-library-table tbody tr', { timeout: 8000 });
        const newHistoryRows = await page.$$('.history-library-table tbody tr');
        console.log(`History rows now: ${newHistoryRows.length}`);
        const foundNewAudit = await page.evaluate((targetId) => {
            return document.body.innerText.includes(targetId);
        }, results.stepL_new_audit_id);
        results.stepM_new_audit_in_history = foundNewAudit;
        console.log(`New audit ${results.stepL_new_audit_id} found in History UI: ${foundNewAudit}`);

        console.log('--- Step N & O: Reopen audit and verify NO new LLM query ---');
        isTrackingReopenCalls = true;
        llmQueryCallsDuringReopen = 0;

        const reopenBtn = await page.waitForSelector('.btn-history-reopen', { timeout: 5000 });
        await reopenBtn.click();

        // Wait for navigation back to Research workspace
        await page.waitForSelector('.grounded-answer-panel, .answer-prose-content', { timeout: 12000 });
        const reopenedText = await page.$eval('.answer-prose-content', el => el.textContent.trim());
        results.stepN_workspace_restored = reopenedText.length > 20;
        results.stepN_reopen_clicked = true;
        results.stepO_reopen_no_llm_query = (llmQueryCallsDuringReopen === 0);
        console.log(`Reopened Answer Length: ${reopenedText.length}, LLM queries triggered: ${llmQueryCallsDuringReopen}`);

    } catch (err) {
        console.error('VERIFICATION FAILED WITH ERROR:', err);
    } finally {
        await browser.close();
    }

    console.log('\n================ FINAL VERIFICATION SUMMARY ================');
    console.log(JSON.stringify(results, null, 2));
}

runVerification();
