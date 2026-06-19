import os
import re
import sqlite3
import uuid
import json
from datetime import datetime
from PyPDF2 import PdfReader
from docx import Document as DocxDocument
import openpyxl
import pandas as pd
from bs4 import BeautifulSoup
from pptx import Presentation
from PIL import Image
try:
    import pytesseract
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False

ROOT = os.path.dirname(__file__)
DATA_DIR = os.path.join(ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "documents.db")

os.makedirs(DATA_DIR, exist_ok=True)

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200
MAX_CHUNK_FETCH = 5000


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            name TEXT,
            filename TEXT,
            source TEXT,
            page_count INTEGER,
            uploaded_at TEXT
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS chunks (
            id TEXT PRIMARY KEY,
            doc_id TEXT,
            doc_name TEXT,
            page_number INTEGER,
            chunk_index INTEGER,
            text TEXT,
            created_at TEXT,
            FOREIGN KEY(doc_id) REFERENCES documents(id)
        )
        """
    )
    conn.commit()
    return conn


conn = init_db()


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def chunk_text(text: str, max_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP):
    text = normalize_text(text)
    if len(text) <= max_size:
        return [text]

    chunks = []
    start = 0
    while start < len(text):
        end = min(start + max_size, len(text))
        chunk = text[start:end]
        chunks.append(chunk)
        if end == len(text):
            break
        start = end - overlap
    return chunks


def insert_chunk(doc_id, doc_name, page_number, chunk_index, text):
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO chunks (id, doc_id, doc_name, page_number, chunk_index, text, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (uuid.uuid4().hex, doc_id, doc_name, page_number, chunk_index, text, datetime.utcnow().isoformat()),
    )
    conn.commit()


def add_document(name: str, source: str, page_count: int, filename: str):
    cursor = conn.cursor()
    doc_id = uuid.uuid4().hex
    cursor.execute(
        "INSERT INTO documents (id, name, filename, source, page_count, uploaded_at) VALUES (?, ?, ?, ?, ?, ?)",
        (doc_id, name, filename, source, page_count, datetime.utcnow().isoformat()),
    )
    conn.commit()
    return doc_id


def ingest_pdf(file_path: str, display_name: str = None):
    source = os.path.basename(file_path)
    reader = PdfReader(file_path)
    page_count = len(reader.pages)
    doc_id = add_document(display_name or source, source, page_count, source)
    total_chunks = 0
    for page_number, page in enumerate(reader.pages, start=1):
        page_text = page.extract_text() or ""
        if not page_text.strip():
            continue
        chunks = chunk_text(page_text)
        for chunk_index, chunk in enumerate(chunks, start=1):
            insert_chunk(doc_id, display_name or source, page_number, chunk_index, chunk)
            total_chunks += 1
    return {
        "doc_id": doc_id,
        "name": display_name or source,
        "page_count": page_count,
        "chunks": total_chunks,
    }


def ingest_text(content: str, display_name: str):
    doc_id = add_document(display_name, display_name, 1, display_name)
    chunks = chunk_text(content)
    for chunk_index, chunk in enumerate(chunks, start=1):
        insert_chunk(doc_id, display_name, 1, chunk_index, chunk)
    return {
        "doc_id": doc_id,
        "name": display_name,
        "page_count": 1,
        "chunks": len(chunks),
    }


def ingest_docx(file_path: str, display_name: str = None):
    """Ingest Word (.docx) files"""
    source = os.path.basename(file_path)
    doc = DocxDocument(file_path)
    content = "\n".join([para.text for para in doc.paragraphs])
    return ingest_text(content, display_name or source)


def ingest_xlsx(file_path: str, display_name: str = None):
    """Ingest Excel (.xlsx) files"""
    source = os.path.basename(file_path)
    df = pd.read_excel(file_path, sheet_name=None)
    content = ""
    for sheet_name, sheet_df in df.items():
        content += f"\n=== Sheet: {sheet_name} ===\n"
        content += sheet_df.to_string()
    return ingest_text(content, display_name or source)


def ingest_csv(file_path: str, display_name: str = None):
    """Ingest CSV files"""
    source = os.path.basename(file_path)
    df = pd.read_csv(file_path)
    content = df.to_string()
    return ingest_text(content, display_name or source)


def ingest_json(file_path: str, display_name: str = None):
    """Ingest JSON files"""
    source = os.path.basename(file_path)
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    content = json.dumps(data, indent=2)
    return ingest_text(content, display_name or source)


def ingest_html(file_path: str, display_name: str = None):
    """Ingest HTML files"""
    source = os.path.basename(file_path)
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        html_content = f.read()
    soup = BeautifulSoup(html_content, 'html.parser')
    # Remove script and style elements
    for script in soup(["script", "style"]):
        script.decompose()
    content = soup.get_text()
    return ingest_text(content, display_name or source)


def ingest_pptx(file_path: str, display_name: str = None):
    """Ingest PowerPoint (.pptx) files"""
    source = os.path.basename(file_path)
    prs = Presentation(file_path)
    content = ""
    for slide_num, slide in enumerate(prs.slides, start=1):
        content += f"\n=== Slide {slide_num} ===\n"
        for shape in slide.shapes:
            if hasattr(shape, "text"):
                content += shape.text + "\n"
    return ingest_text(content, display_name or source)


def ingest_image(file_path: str, display_name: str = None):
    """Ingest image files with OCR"""
    source = os.path.basename(file_path)
    try:
        img = Image.open(file_path)
        if TESSERACT_AVAILABLE:
            content = pytesseract.image_to_string(img)
        else:
            content = f"[Image file: {source}] OCR not available. Install pytesseract and tesseract-ocr for text extraction."
        return ingest_text(content, display_name or source)
    except Exception as e:
        return ingest_text(f"Error processing image: {str(e)}", display_name or source)


def ingest_markdown(file_path: str, display_name: str = None):
    """Ingest Markdown files"""
    source = os.path.basename(file_path)
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    return ingest_text(content, display_name or source)


def ingest_file(file_path: str, display_name: str = None):
    """Route to appropriate ingestion function based on file extension"""
    ext = os.path.splitext(file_path)[1].lower()
    
    if ext == '.pdf':
        return ingest_pdf(file_path, display_name)
    elif ext == '.docx':
        return ingest_docx(file_path, display_name)
    elif ext == '.xlsx' or ext == '.xls':
        return ingest_xlsx(file_path, display_name)
    elif ext == '.csv':
        return ingest_csv(file_path, display_name)
    elif ext == '.json':
        return ingest_json(file_path, display_name)
    elif ext == '.html' or ext == '.htm':
        return ingest_html(file_path, display_name)
    elif ext == '.pptx' or ext == '.ppt':
        return ingest_pptx(file_path, display_name)
    elif ext in ['.md', '.markdown']:
        return ingest_markdown(file_path, display_name)
    elif ext in ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff']:
        return ingest_image(file_path, display_name)
    elif ext == '.txt':
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        return ingest_text(content, display_name or os.path.basename(file_path))
    else:
        # Try to read as plain text
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            return ingest_text(content, display_name or os.path.basename(file_path))
        except Exception as e:
            return {
                "doc_id": None,
                "name": display_name or os.path.basename(file_path),
                "error": f"Unsupported file format: {ext}. Error: {str(e)}"
            }


def delete_document(doc_id: str):
    cursor = conn.cursor()
    cursor.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
    cursor.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    conn.commit()


def delete_page(doc_id: str, page_number: int):
    cursor = conn.cursor()
    cursor.execute("DELETE FROM chunks WHERE doc_id = ? AND page_number = ?", (doc_id, page_number))
    conn.commit()


def list_documents():
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, filename, source, page_count, uploaded_at FROM documents ORDER BY uploaded_at DESC")
    return [dict(row) for row in cursor.fetchall()]


def list_chunks(doc_id: str = None, limit: int = MAX_CHUNK_FETCH):
    if limit is None or limit <= 0:
        limit = MAX_CHUNK_FETCH
    limit = min(limit, MAX_CHUNK_FETCH)
    cursor = conn.cursor()
    if doc_id:
        cursor.execute("SELECT id, doc_id, doc_name, page_number, chunk_index, text FROM chunks WHERE doc_id = ? ORDER BY page_number, chunk_index LIMIT ?", (doc_id, limit))
    else:
        cursor.execute("SELECT id, doc_id, doc_name, page_number, chunk_index, text FROM chunks ORDER BY page_number, chunk_index LIMIT ?", (limit,))
    return [dict(row) for row in cursor.fetchall()]


def get_all_chunks():
    cursor = conn.cursor()
    cursor.execute("SELECT id, doc_id, doc_name, page_number, chunk_index, text FROM chunks")
    return [dict(row) for row in cursor.fetchall()]
