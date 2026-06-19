async function fetchJson(url, options) {
    const response = await fetch(url, options);
    const contentType = response.headers.get("content-type") || "";
    const text = await response.text();
    if (contentType.includes("application/json")) {
        const data = JSON.parse(text || "{}");
        if (!response.ok) {
            throw new Error(data.error || data.message || "Server error");
        }
        return data;
    }
    if (!response.ok) {
        throw new Error(text || `HTTP ${response.status}`);
    }
    throw new Error("Invalid JSON response from server.");
}

function showStatus(elementId, message, type = "info") {
    const element = document.getElementById(elementId);
    element.textContent = message;
    element.className = `status-message ${type}`;
}

async function uploadDocument() {
    const fileInput = document.getElementById("fileInput");
    const file = fileInput.files[0];

    if (!file) {
        showStatus("uploadStatus", "Please choose a file.", "error");
        return;
    }

    showStatus("uploadStatus", "Uploading...", "info");

    const formData = new FormData();
    formData.append("file", file);

    try {
        const data = await fetchJson("/upload", {
            method: "POST",
            body: formData,
        });
        showStatus("uploadStatus", `✓ ${data.document.name} uploaded (${data.document.chunks} chunks)`, "success");
        fileInput.value = "";
        loadDocuments();
    } catch (error) {
        showStatus("uploadStatus", `✗ ${error.message}`, "error");
    }
}

async function loadDocuments() {
    const docContainer = document.getElementById("documents");
    
    try {
        const data = await fetchJson("/documents");
        if (!data.documents || data.documents.length === 0) {
            docContainer.innerHTML = '<p class="empty-state">No documents uploaded yet</p>';
            return;
        }
        
        docContainer.innerHTML = data.documents
            .map(doc => `
                <div class="document-item">
                    <strong>${doc.name}</strong>
                    <small>${doc.page_count} pages • ${new Date(doc.uploaded_at).toLocaleDateString()}</small>
                    <button onclick="deleteDocument('${doc.id}')">Delete</button>
                </div>
            `)
            .join("");
    } catch (error) {
        docContainer.innerHTML = '<p class="empty-state">Error loading documents</p>';
    }
}

async function deleteDocument(docId) {
    if (!confirm("Delete this document?")) return;
    
    try {
        const data = await fetchJson("/delete-document", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ doc_id: docId }),
        });
        if (data.success) {
            loadDocuments();
        }
    } catch (error) {
        console.error("Delete error:", error);
    }
}

async function sendWorkflow() {
    const query = document.getElementById("queryInput").value.trim();
    const workflowType = document.getElementById("workflowType").value;
    const responseContainer = document.getElementById("response");
    const sourcesContainer = document.getElementById("sources");
    const chat = document.getElementById("chatMessages");

    sourcesContainer.innerHTML = '';
    showStatus("workflowStatus", "Analyzing...", "info");

    if (!query) {
        showStatus("workflowStatus", "Please enter a question.", "error");
        return;
    }

    try {
        // append user message to chat
        if (chat) {
            const userHtml = `<div class="message user"><p>${escapeHtml(query)}</p></div>`;
            if (chat.querySelector('.empty-state')) chat.innerHTML = '';
            chat.insertAdjacentHTML('beforeend', userHtml);
            chat.scrollTop = chat.scrollHeight;
        }

        const data = await fetchJson("/workflow", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ query, workflow_type: workflowType }),
        });

        if (data.success) {
            showStatus("workflowStatus", "✓ Analysis complete", "success");

            const hasAnswer = data.reply && !data.fallback;
            const answerHtml = hasAnswer ? buildAnswerRows(data.reply) : buildFallbackAnswer(data.raw_chunks, query);

            // append assistant message to chat
            if (chat) {
                const assistantHtml = `<div class="message assistant">${answerHtml}</div>`;
                chat.insertAdjacentHTML('beforeend', assistantHtml);
                chat.scrollTop = chat.scrollHeight;
            } else {
                responseContainer.innerHTML = `<div class="response-wrapper">${answerHtml}</div>`;
            }

            // fill sources panel as separate snippets
            if (data.raw_chunks) {
                const sourcesHtml = data.raw_chunks.map(chunk => {
                    const snippet = escapeHtml(chunk.text.trim().substring(0, 220));
                    return `
                        <div class="source-item ${detectCodeBlock(chunk.text) ? 'code-item' : ''}">
                            <strong>📄 ${chunk.doc_name} (Page ${chunk.page_number})</strong>
                            <p>${snippet}...</p>
                        </div>
                    `;
                }).join("");
                sourcesContainer.innerHTML = sourcesHtml;
            } else if (data.sources && data.sources.length) {
                const sourcesHtml = data.sources.map(source => `
                    <div class="source-item">
                        <strong>📄 ${source.doc_name}</strong>
                        <p>Page ${source.page_number} • Chunk ${source.chunk_index}</p>
                    </div>
                `).join("");
                sourcesContainer.innerHTML = sourcesHtml;
            } else {
                sourcesContainer.innerHTML = '<p class="empty-state">No relevant documents found</p>';
            }
        } else {
            showStatus("workflowStatus", data.error || "Analysis failed.", "error");
        }
    } catch (error) {
        showStatus("workflowStatus", `✗ ${error.message}`, "error");
    }
}

function buildFallbackAnswer(chunks, query) {
    if (!chunks || chunks.length === 0) {
        return '<div class="response-row"><strong>No answer available</strong><p>No retrievable content available to form an answer.</p></div>';
    }

    const cleaned = chunks.map(chunk => chunk.text.replace(/\s+/g, ' ').trim());
    const rows = cleaned.map((text, index) => {
        const sentences = text.split(/(?<=[.?!])\s+(?=[A-Z])/);
        const snippet = escapeHtml(sentences.slice(0, 2).join(' ')).trim();
        return `<div class="response-row"><strong>Source ${index + 1}</strong><p>${snippet || escapeHtml(text.substring(0, 220))}...</p></div>`;
    });

    return `
        <div class="response-row"><strong>LLM unavailable</strong><p>Extracted clear source points for your question below.</p></div>
        ${rows.join('')}
    `;
}

function buildAnswerRows(text) {
    const paragraphs = escapeHtml(text).split(/\n{2,}/).filter(Boolean);
    return paragraphs.map((paragraph, index) => `
        <div class="response-row">
            ${index === 0 ? '<strong>Answer</strong>' : ''}
            <p>${paragraph}</p>
        </div>
    `).join('');
}


function escapeHtml(text) {
    const map = {
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#039;'
    };
    return text.replace(/[&<>"']/g, m => map[m]);
}

function detectCodeBlock(text) {
    // Check if text contains common code patterns
    const codePatterns = [
        /\bimport\s+/,
        /\bfrom\s+\w+\s+import\s+/,
        /\bdef\s+\w+\s*\(/,
        /\bclass\s+\w+/,
        /\bfunction\s+\w+\s*\(/,
        /\bconst\s+\w+\s*=/,
        /\blet\s+\w+\s*=/,
        /\bvar\s+\w+\s*=/,
        /\b(if|else|for|while|try|catch|return)\b/,
        /```/,
        /^\s*[a-zA-Z_]\w*\s*\(/m,
        /[{}()[\]]/,
        /driver\.get\(|driver\.find|selenium|selenium\.webdriver/
    ];
    
    return codePatterns.some(pattern => pattern.test(text));
}

function formatCodeBlock(text) {
    // Truncate to reasonable length while preserving code structure
    let lines = text.split('\n');
    if (lines.length > 15) {
        lines = lines.slice(0, 15);
        lines.push("... (code truncated)");
    }
    
    return lines.join('\n').substring(0, 500);
}

window.addEventListener("load", loadDocuments);
