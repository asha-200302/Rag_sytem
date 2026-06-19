# EduGuideAI RAG Workflow

This project is a Retrieval-Augmented Generation workflow application.

## Features
- Document upload for PDF and plain text
- Page-level chunking and metadata storage
- Dynamic retrieval and reranking pipeline
- Workflow query endpoint with source-backed responses
- LLM fallback to raw retrieved content when the model is unavailable or fails

## Setup
1. Install dependencies:
   ```bash
   py -3.14 -m pip install -r requirements.txt
   ```
2. Set your Google API key in your environment or a `.env` file:
   ```bash
   set GOOGLE_API_KEY=your_api_key_here
   ```
   Or create a `.env` file with:
   ```env
   GOOGLE_API_KEY=your_api_key_here
   ```
3. Run the app:
   ```bash
   py -3.14 app.py
   ```

## Endpoints
- `POST /upload` - upload a PDF or text file
- `GET /documents` - list uploaded documents
- `POST /workflow` - run a RAG workflow query
