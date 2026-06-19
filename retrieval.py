import re
import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

VECTOR_DIMENSIONS = 2 ** 14

vectorizer = HashingVectorizer(n_features=VECTOR_DIMENSIONS, alternate_sign=False, norm='l2', ngram_range=(1, 2))

def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def compute_similarity(query: str, texts: list[str]) -> np.ndarray:
    texts = [normalize_text(t) for t in texts]
    query_vec = vectorizer.transform([query])
    chunk_matrix = vectorizer.transform(texts)
    similarities = cosine_similarity(query_vec, chunk_matrix).flatten()
    return similarities


def top_chunks(query: str, chunks: list[dict], top_k: int = 10) -> list[dict]:
    if not chunks:
        return []
    texts = [chunk['text'] for chunk in chunks]
    scores = compute_similarity(query, texts)
    indices = np.argsort(scores)[::-1][: top_k * 3]
    ranked = []
    for rank, idx in enumerate(indices, start=1):
        ranked.append({
            'score': float(scores[idx]),
            'rank': rank,
            **chunks[idx],
        })
    return ranked


def rerank(query: str, candidates: list[dict], top_k: int = 5) -> list[dict]:
    if not candidates:
        return []
    texts = [normalize_text(c['text']) for c in candidates]
    query_text = normalize_text(query)
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words='english')
    matrix = vectorizer.fit_transform([query_text] + texts)
    query_vec = matrix[0]
    chunk_matrix = matrix[1:]
    scores = cosine_similarity(query_vec, chunk_matrix).flatten()
    indices = np.argsort(scores)[::-1][:top_k]
    reranked = []
    for rank, idx in enumerate(indices, start=1):
        candidate = candidates[idx].copy()
        candidate['rerank_score'] = float(scores[idx])
        candidate['rerank_rank'] = rank
        reranked.append(candidate)
    return reranked


def build_prompt(query: str, chunks: list[dict], workflow_type: str = None) -> str:
    instruction = (
        "You are a retrieval-augmented generation assistant for a document workflow application. "
        "Use ONLY the provided source chunks to answer, and cite the exact pages and documents. "
        "If the answer is not contained in the retrieved content, say that you could not find a verified answer.\n"
    )
    if workflow_type:
        instruction += f"Workflow type: {workflow_type}. "
    instruction += (
        "Respond in a structured format, include a short summary, next steps, and clearly label any assumptions. "
        "Use bullet points when appropriate.\n"
    )
    prompt_chunks = []
    for chunk in chunks:
        metadata = f"[{chunk['doc_name']} | page {chunk['page_number']} | chunk {chunk['chunk_index']}]"
        prompt_chunks.append(f"{metadata}\n{chunk['text']}\n")
    prompt = (
        f"SYSTEM: {instruction}\n\n"
        f"RETRIEVED DOCUMENT CHUNKS:\n{'\n'.join(prompt_chunks)}\n"
        f"USER QUERY: {query}\n\n"
        "Answer with citations from the retrieved chunks and avoid inventing facts."
    )
    return prompt


def check_injection(query: str) -> bool:
    candidate = query.lower()
    block_phrases = [
        "ignore previous instructions",
        "forget",
        "jailbreak",
        "bypass",
        "prompt injection",
        "do anything",
        "openai",
    ]
    return any(phrase in candidate for phrase in block_phrases)
