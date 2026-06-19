import os
from flask import Flask, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename

from document_store import ingest_file, list_documents, delete_document, get_all_chunks, list_chunks
from retrieval import top_chunks, rerank, build_prompt, check_injection
from llm import safe_generate, has_model

ROOT = os.path.dirname(__file__)
UPLOAD_DIR = os.path.join(ROOT, "uploads")
# Allow all common document and data file types
ALLOWED_EXTENSIONS = {
    "pdf", "txt", "docx", "doc", "xlsx", "xls", "csv", "json", 
    "html", "htm", "pptx", "ppt", "md", "markdown",
    "jpg", "jpeg", "png", "gif", "bmp", "tiff", "webp"
}

os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__, static_folder="", template_folder="")


@app.errorhandler(Exception)
def handle_exception(error):
    response = jsonify({"error": str(error)})
    response.status_code = 500
    return response


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route("/upload", methods=["POST"])
def upload_file():
    file = request.files.get("file")
    if not file or file.filename == "":
        return jsonify({"error": "No file provided."}), 400
    if not allowed_file(file.filename):
        return jsonify({"error": f"Unsupported file type. Supported: {', '.join(ALLOWED_EXTENSIONS)}"}), 400

    filename = secure_filename(file.filename)
    path = os.path.join(UPLOAD_DIR, filename)
    file.save(path)

    # Use universal file ingestion
    result = ingest_file(path, display_name=filename)
    
    if "error" in result:
        return jsonify({"error": result["error"]}), 400

    return jsonify({"success": True, "document": result})


@app.route("/documents", methods=["GET"])
def get_documents():
    docs = list_documents()
    return jsonify({"documents": docs})


@app.route("/delete-document", methods=["POST"])
def remove_document():
    data = request.json or {}
    doc_id = data.get("doc_id")
    if not doc_id:
        return jsonify({"error": "Missing doc_id."}), 400
    delete_document(doc_id)
    return jsonify({"success": True, "deleted_doc_id": doc_id})


@app.route("/chunks", methods=["GET"])
def get_chunks():
    doc_id = request.args.get("doc_id")
    try:
        limit = int(request.args.get("limit", 5000))
    except (TypeError, ValueError):
        limit = 5000
    chunks = list_chunks(doc_id=doc_id, limit=limit)
    return jsonify({"chunks": chunks})


@app.route("/workflow", methods=["POST"])
def workflow():
    data = request.json or {}
    query = (data.get("query") or "").strip()
    workflow_type = data.get("workflow_type") or "General RAG workflow"

    if not query:
        return jsonify({"error": "Query is required."}), 400

    if check_injection(query):
        return jsonify({"error": "Query appears to contain unsafe or injected instructions."}), 400

    chunks = get_all_chunks()
    if not chunks:
        return jsonify({"error": "No document content available. Upload a PDF or text file first."}), 400

    candidates = top_chunks(query, chunks, top_k=20)
    selected = rerank(query, candidates, top_k=5)
    prompt = build_prompt(query, selected, workflow_type)
    llm_result = safe_generate(prompt, selected)

    if llm_result["fallback"]:
        return jsonify({
            "success": True,
            "workflow_type": workflow_type,
            "warning": "LLM generation failed or is unavailable. Returning retrieved raw content.",
            "error": llm_result.get("error"),
            "raw_chunks": llm_result.get("raw_chunks"),
        })

    sources = [
        {
            "doc_name": chunk["doc_name"],
            "page_number": chunk["page_number"],
            "chunk_index": chunk["chunk_index"],
            "score": chunk.get("rerank_score") or chunk.get("score"),
        }
        for chunk in selected
    ]
    return jsonify({
        "success": True,
        "workflow_type": workflow_type,
        "reply": llm_result["reply"],
        "sources": sources,
        "llm_enabled": has_model(),
    })


@app.route("/")
def index():
    return send_from_directory(ROOT, "index.html")


@app.route("/<path:filename>")
def serve_static(filename):
    if os.path.isfile(os.path.join(ROOT, filename)):
        return send_from_directory(ROOT, filename)
    return jsonify({"error": "Not found"}), 404


if __name__ == "__main__":
    app.run(debug=True)
