import hashlib
import re
from typing import Any
from uuid import UUID

import httpx
from pydantic import BaseModel, Field

from app.config import Settings
from app.openrouter import ChatMessage, OpenRouterRequest, create_chat_completion, create_embeddings
from app.supabase import supabase_headers


class KnowledgeFileResponse(BaseModel):
    file_id: UUID
    file_name: str
    content_sha256: str
    chunk_count: int


class RagQueryRequest(BaseModel):
    question: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    min_similarity: float = Field(default=0.0, ge=-1.0, le=1.0)
    model: str | None = None
    temperature: float = Field(default=0.2, ge=0, le=2)


def decode_knowledge_file(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def split_text_by_period(text: str, chunk_sentences: int, overlap_sentences: int) -> list[str]:
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []

    sentences = [sentence.strip() for sentence in re.split(r"(?<=\.)\s+", normalized) if sentence.strip()]
    if not sentences:
        return [normalized]

    chunks: list[str] = []
    step = max(1, chunk_sentences - overlap_sentences)
    for start in range(0, len(sentences), step):
        chunk = " ".join(sentences[start : start + chunk_sentences]).strip()
        if chunk:
            chunks.append(chunk)
        if start + chunk_sentences >= len(sentences):
            break
    return chunks


async def insert_knowledge_file(
    settings: Settings,
    file_name: str,
    content_sha256: str,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{settings.supabase_url.rstrip('/')}/rest/v1/knowledge_files",
            headers=supabase_headers(settings, prefer="return=representation"),
            json={
                "file_name": file_name,
                "content_sha256": content_sha256,
                "metadata": metadata,
            },
        )
        response.raise_for_status()
        return response.json()[0]


async def insert_knowledge_chunks(
    settings: Settings,
    file_id: str,
    chunks: list[str],
    embeddings: list[list[float]],
) -> None:
    rows = [
        {
            "file_id": file_id,
            "chunk_index": index,
            "content": chunk,
            "embedding": embedding,
            "metadata": {"embedding_model": settings.openrouter_embedding_model},
        }
        for index, (chunk, embedding) in enumerate(zip(chunks, embeddings))
    ]

    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.post(
            f"{settings.supabase_url.rstrip('/')}/rest/v1/knowledge_chunks",
            headers=supabase_headers(settings),
            json=rows,
        )
        response.raise_for_status()


async def index_knowledge_file(
    settings: Settings,
    file_name: str,
    content: bytes,
    chunk_sentences: int,
    overlap_sentences: int,
) -> KnowledgeFileResponse:
    text = decode_knowledge_file(content)
    chunks = split_text_by_period(text, chunk_sentences, overlap_sentences)
    if not chunks:
        raise ValueError("Knowledge file is empty after parsing.")

    content_sha256 = hashlib.sha256(content).hexdigest()
    file_row = await insert_knowledge_file(
        settings=settings,
        file_name=file_name,
        content_sha256=content_sha256,
        metadata={
            "chunk_sentences": chunk_sentences,
            "overlap_sentences": overlap_sentences,
        },
    )
    embeddings = await create_embeddings(settings, chunks)
    if not embeddings:
        raise ValueError("Embedding API returned no results. Cannot index knowledge file without embeddings.")
    if len(embeddings) != len(chunks):
        raise ValueError("Embedding provider returned a different number of embeddings than chunks.")

    await insert_knowledge_chunks(settings, file_row["id"], chunks, embeddings)
    return KnowledgeFileResponse(
        file_id=file_row["id"],
        file_name=file_name,
        content_sha256=content_sha256,
        chunk_count=len(chunks),
    )


async def list_knowledge_files(settings: Settings) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.get(
            f"{settings.supabase_url.rstrip('/')}/rest/v1/knowledge_files"
            "?select=id,file_name,content_sha256,metadata,created_at",
            headers=supabase_headers(settings),
        )
        response.raise_for_status()
        return response.json()


async def match_chunks(
    settings: Settings,
    question: str,
    top_k: int,
    min_similarity: float,
) -> list[dict[str, Any]]:
    embeddings = await create_embeddings(settings, [question])
    if not embeddings:
        raise ValueError("Embedding API returned no results. Cannot match chunks without embedding.")
    
    embedding = embeddings[0]

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{settings.supabase_url.rstrip('/')}/rest/v1/rpc/match_knowledge_chunks",
            headers=supabase_headers(settings),
            json={
                "query_embedding": embedding,
                "match_count": top_k,
                "min_similarity": min_similarity,
            },
        )
        response.raise_for_status()
        return response.json()


def build_rag_messages(question: str, chunks: list[dict[str, Any]]) -> list[ChatMessage]:
    context = "\n\n".join(
        f"Source {index + 1} ({chunk['file_name']} chunk {chunk['chunk_index']}):\n{chunk['content']}"
        for index, chunk in enumerate(chunks)
    )
    return [
        ChatMessage(
            role="system",
            content=(
                "Answer using only the provided knowledge context. "
                "If the answer is not in the context, say you do not know."
            ),
        ),
        ChatMessage(role="user", content=f"Knowledge context:\n{context}\n\nQuestion: {question}"),
    ]


async def answer_rag_query(settings: Settings, request: RagQueryRequest) -> dict[str, Any]:
    chunks = await match_chunks(
        settings=settings,
        question=request.question,
        top_k=request.top_k,
        min_similarity=request.min_similarity,
    )
    completion = await create_chat_completion(
        settings=settings,
        request=OpenRouterRequest(
            model=request.model,
            messages=build_rag_messages(request.question, chunks),
            temperature=request.temperature,
        ),
    )
    answer = completion.get("choices", [{}])[0].get("message", {}).get("content")
    return {
        "answer": answer,
        "matches": chunks,
        "completion": completion,
    }
