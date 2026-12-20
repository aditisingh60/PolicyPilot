"""Document upload, extraction, chunking, retrieval, and deletion endpoints."""

import gc
import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import pymupdf

from app.core.config import BACKEND_ROOT, Settings
from app.core.privacy import workspace
from app.models.query import Citation
from app.services.conversation_memory import ConversationMemoryService
from app.core.exceptions import (
    DuplicateDocumentError,
    ResourceNotFoundError,
    ValidationDomainError,
)
from app.models.document import (
    ChunkingStrategy,
    DocumentChunk,
    DocumentDeleteResponse,
    DocumentListResponse,
    DocumentMetadata,
    DocumentUploadResponse,
    RetrievedChunk,
)
from app.models.query import RetrievalMode
from app.services.chunker import ChunkerService
from app.services.document_registry import DocumentRegistry
from app.services.embedder import EmbeddingService
from app.services.pdf_extractor import PDFExtractorService
from app.services.retriever import RetrieverService
from app.services.vector_store import VectorStoreService
from app.utils.file_utils import ensure_directory, list_pdf_files, validate_pdf_extension

router = APIRouter(prefix="/documents", tags=["Documents"])


class RetrieveRequest(BaseModel):
    """Request payload for semantic, filtered, or hybrid chunk retrieval testing."""

    session_id: Optional[str] = Field(default=None, max_length=128)
    query: str = Field(..., min_length=2, max_length=1500)
    top_k: int = Field(default=5, ge=1, le=20)
    document_ids: Optional[List[str]] = None
    chunking_strategy: Optional[ChunkingStrategy] = None
    retrieval_mode: RetrievalMode = RetrievalMode.HYBRID
    section_filter: Optional[str] = None
    page_numbers: Optional[List[int]] = None


class RetrieveResponse(BaseModel):
    """Response containing ranked policy chunks with full citation metadata."""

    query: str
    retrieval_mode: RetrievalMode
    total_results: int
    results: List[RetrievedChunk]


class DocumentStatusResponse(BaseModel):
    """Processing and indexing status for a registered or reference document."""

    document_id: str
    document_name: str
    status: str
    total_pages: Optional[int] = None
    chunk_count: int = 0
    vectors_in_store: int = 0
    chunking_strategy: Optional[ChunkingStrategy] = None
    uploaded_at: Optional[datetime] = None



@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List uploaded, indexed, and reference policy PDFs",
)
def list_documents(settings: Settings = Depends(workspace)) -> DocumentListResponse:
    """List persisted uploaded documents plus reference PDFs in the data directory."""
    registry = DocumentRegistry(settings)
    registered = registry.list_all()
    by_id: Dict[str, DocumentMetadata] = {doc.document_id: doc for doc in registered}

    data_dirs = [Path(settings.data_directory)]
    bundled_data_dir = BACKEND_ROOT / "data"
    if bundled_data_dir.resolve() != Path(settings.data_directory).resolve():
        data_dirs.append(bundled_data_dir)

    for data_dir in data_dirs:
        for pdf_path in list_pdf_files(data_dir):
            doc_id = pdf_path.stem
            if doc_id in by_id:
                continue
            stat = pdf_path.stat()
            ref_pages: Optional[int] = None
            try:
                with pymupdf.open(str(pdf_path)) as doc:
                    ref_pages = len(doc)
            except Exception:
                ref_pages = None
            by_id[doc_id] = DocumentMetadata(
                document_id=doc_id,
                document_name=pdf_path.name,
                filename=pdf_path.name,
                title=pdf_path.stem.replace("_", " ").replace("-", " "),
                total_pages=ref_pages,
                page_count=ref_pages,
                file_size_bytes=stat.st_size,
                status="reference",
                chunk_count=0,
                uploaded_at=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
            )

    docs = list(by_id.values())
    return DocumentListResponse(documents=docs, total=len(docs))


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload, extract, chunk, embed, and index a policy PDF",
)
async def upload_document(
    file: UploadFile = File(...),
    strategy: ChunkingStrategy = Form(default=ChunkingStrategy.SECTION_AWARE),
    settings: Settings = Depends(workspace),
) -> DocumentUploadResponse:
    """Validate and ingest a policy PDF into persistent ChromaDB vector storage."""
    original_name = Path(file.filename or "").name
    if not original_name or not validate_pdf_extension(original_name):
        raise ValidationDomainError(
            "Only .pdf files are accepted for policy ingestion.",
            details={"filename": file.filename or ""},
        )

    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    raw_bytes = await file.read(max_bytes + 1)
    if len(raw_bytes) == 0:
        raise ValidationDomainError(
            f"Uploaded PDF '{original_name}' is empty (0 bytes).",
            details={"filename": original_name, "file_size_bytes": 0},
        )
    if len(raw_bytes) > max_bytes:
        raise ValidationDomainError(
            f"PDF '{original_name}' exceeds maximum size of {settings.max_upload_size_mb} MB.",
            details={"filename": original_name, "file_size_bytes": len(raw_bytes)},
        )

    content_hash = hashlib.sha256(raw_bytes).hexdigest()
    registry = DocumentRegistry(settings)
    for existing in registry.list_all():
        if (
            existing.content_hash == content_hash
            and existing.chunking_strategy == strategy
            and existing.status == "indexed"
        ):
            raise DuplicateDocumentError(
                filename=original_name,
                existing_document_id=existing.document_id,
            )

    document_id = f"pdf-{uuid.uuid4().hex}"
    upload_dir = ensure_directory(Path(settings.upload_directory))
    saved_path = upload_dir / f"{document_id}.pdf"
    saved_path.write_bytes(raw_bytes)
    saved_path.chmod(0o600)

    extractor = PDFExtractorService(settings)
    try:
        extraction = extractor.extract_document(
            pdf_path=saved_path,
            document_id=document_id,
            document_name=original_name,
        )
    except Exception:
        # Remove unusable/malformed/scanned temporary PDF so disk stays clean
        saved_path.unlink(missing_ok=True)
        raise

    chunker = ChunkerService(settings)
    chunks = chunker.chunk_pages(extraction.pages, strategy=strategy)
    doc_title = extraction.title
    total_pages = extraction.total_pages
    empty_pages = list(extraction.empty_pages)
    del extraction
    gc.collect()
    if not chunks:
        saved_path.unlink(missing_ok=True)
        raise ValidationDomainError(
            f"No indexable text chunks could be extracted from '{original_name}'.",
            details={"filename": original_name, "total_pages": total_pages},
        )

    embedder = EmbeddingService(settings)
    embeddings = embedder.embed_texts([chunk.text for chunk in chunks])

    vector_store = VectorStoreService(settings)
    indexed_count = vector_store.upsert_chunks(chunks=chunks, embeddings=embeddings)

    uploaded_at = datetime.now(timezone.utc)
    metadata = DocumentMetadata(
        document_id=document_id,
        document_name=original_name,
        filename=original_name,
        title=doc_title or Path(original_name).stem,
        total_pages=total_pages,
        page_count=total_pages,
        file_size_bytes=len(raw_bytes),
        status="indexed",
        chunk_count=indexed_count,
        chunking_strategy=strategy,
        content_hash=content_hash,
        uploaded_at=uploaded_at,
    )
    registry.upsert(metadata)

    return DocumentUploadResponse(
        document=metadata,
        chunk_count=indexed_count,
        empty_pages=empty_pages,
        message=(
            f"Successfully extracted {total_pages} page(s) and indexed "
            f"{indexed_count} chunks using '{strategy.value}'."
        ),
    )


@router.get(
    "/{document_id}/file",
    summary="Stream the original PDF binary for in-browser PDF.js citation viewing",
)
def get_document_file(
    document_id: str,
    settings: Settings = Depends(workspace),
) -> FileResponse:
    """Serve the PDF file from uploads or reference data directory."""
    upload_path = Path(settings.upload_directory) / f"{document_id}.pdf"
    ref_path = Path(settings.data_directory) / f"{document_id}.pdf"
    bundled_ref = BACKEND_ROOT / "data" / f"{document_id}.pdf"

    target = upload_path if upload_path.exists() else (ref_path if ref_path.exists() else bundled_ref)
    if not target.exists() or not target.is_file():
        raise ResourceNotFoundError("DocumentFile", document_id)

    registry = DocumentRegistry(settings)
    meta = registry.get(document_id)
    download_name = meta.document_name if meta else target.name
    return FileResponse(
        path=str(target),
        media_type="application/pdf",
        filename=download_name,
        content_disposition_type="inline",
    )


@router.post(
    "/{document_id}/index",
    response_model=DocumentUploadResponse,
    summary="Index an existing reference PDF into ChromaDB",
)
def index_existing_document(
    document_id: str,
    strategy: ChunkingStrategy = Query(default=ChunkingStrategy.SECTION_AWARE),
    settings: Settings = Depends(workspace),
) -> DocumentUploadResponse:
    """Extract, chunk, embed, and index an existing PDF (e.g., NIST.AI.100-1) into ChromaDB."""
    upload_path = Path(settings.upload_directory) / f"{document_id}.pdf"
    ref_path = Path(settings.data_directory) / f"{document_id}.pdf"
    bundled_ref = BACKEND_ROOT / "data" / f"{document_id}.pdf"
    target = upload_path if upload_path.exists() else (ref_path if ref_path.exists() else bundled_ref)
    if not target.exists() or not target.is_file():
        raise ResourceNotFoundError("DocumentFile", document_id)

    extractor = PDFExtractorService(settings)
    extraction = extractor.extract_document(
        pdf_path=target,
        document_id=document_id,
        document_name=target.name,
    )
    chunker = ChunkerService(settings)
    chunks = chunker.chunk_pages(extraction.pages, strategy=strategy)
    doc_title = extraction.title
    total_pages = extraction.total_pages
    empty_pages = list(extraction.empty_pages)
    del extraction
    gc.collect()
    if not chunks:
        raise ValidationDomainError(
            f"No indexable text chunks could be extracted from '{target.name}'."
        )

    embedder = EmbeddingService(settings)
    embeddings = embedder.embed_texts([c.text for c in chunks])
    vector_store = VectorStoreService(settings)
    vector_store.delete_document(document_id)
    indexed_count = vector_store.upsert_chunks(chunks=chunks, embeddings=embeddings)

    metadata = DocumentMetadata(
        document_id=document_id,
        document_name=target.name,
        filename=target.name,
        title=doc_title or target.stem,
        total_pages=total_pages,
        page_count=total_pages,
        file_size_bytes=target.stat().st_size,
        status="indexed",
        chunk_count=indexed_count,
        chunking_strategy=strategy,
        uploaded_at=datetime.now(timezone.utc),
    )
    DocumentRegistry(settings).upsert(metadata)
    return DocumentUploadResponse(
        document=metadata,
        chunk_count=indexed_count,
        empty_pages=empty_pages,
        message=f"Indexed '{target.name}' ({indexed_count} chunks via '{strategy.value}').",
    )


@router.get(
    "/{document_id}/status",
    response_model=DocumentStatusResponse,
    summary="Check ingestion and indexing status for a document",
)
def get_document_status(
    document_id: str,
    settings: Settings = Depends(workspace),
) -> DocumentStatusResponse:
    """Return persisted metadata and live ChromaDB vector count for document_id."""
    registry = DocumentRegistry(settings)
    vector_store = VectorStoreService(settings)
    meta = registry.get(document_id)
    stored_chunks = vector_store.get_document_chunks(document_id)

    if meta is None:
        # Check if it's an unindexed reference PDF in data/ or bundled data/
        ref_path = Path(settings.data_directory) / f"{document_id}.pdf"
        bundled_ref = BACKEND_ROOT / "data" / f"{document_id}.pdf"
        target_ref = ref_path if ref_path.exists() else bundled_ref
        if target_ref.exists() and target_ref.is_file():
            stat = target_ref.stat()
            return DocumentStatusResponse(
                document_id=document_id,
                document_name=target_ref.name,
                status="reference",
                total_pages=None,
                chunk_count=0,
                vectors_in_store=len(stored_chunks),
                chunking_strategy=None,
                uploaded_at=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
            )
        raise ResourceNotFoundError("Document", document_id)

    return DocumentStatusResponse(
        document_id=meta.document_id,
        document_name=meta.document_name,
        status=meta.status,
        total_pages=meta.total_pages,
        chunk_count=meta.chunk_count,
        vectors_in_store=len(stored_chunks),
        chunking_strategy=meta.chunking_strategy,
        uploaded_at=meta.uploaded_at,
    )


@router.get(
    "/{document_id}/chunks",
    response_model=List[DocumentChunk],
    summary="Retrieve stored chunks, original texts, and citation metadata for a document",
)
def get_document_chunks(
    document_id: str,
    settings: Settings = Depends(workspace),
) -> List[DocumentChunk]:
    """Return all indexed chunks and metadata belonging to document_id."""
    vector_store = VectorStoreService(settings)
    chunks = vector_store.get_document_chunks(
        document_id=document_id,
    )
    if not chunks:
        registry = DocumentRegistry(settings)
        if registry.get(document_id) is None:
            raise ResourceNotFoundError("Document", document_id)
    return chunks


@router.post(
    "/retrieve",
    response_model=RetrieveResponse,
    summary="Retrieve top-k policy chunks via semantic, filtered, or hybrid search",
)
def retrieve_policy_chunks(
    request: RetrieveRequest,
    settings: Settings = Depends(workspace),
) -> RetrieveResponse:
    """Embed a query and retrieve matching chunks with citation metadata."""
    retriever = RetrieverService(settings=settings)
    results = retriever.retrieve(
        query=request.query,
        top_k=request.top_k,
        document_ids=request.document_ids,
        chunking_strategy=request.chunking_strategy,
        mode=request.retrieval_mode,
        section_filter=request.section_filter,
        page_numbers=request.page_numbers,
    )
    if request.session_id:
        sources = [Citation(
            document_id=r.chunk.document_id, document_name=r.chunk.document_name,
            page_number=r.chunk.page_number, section=r.chunk.section_heading,
            paragraph_number=r.chunk.paragraph_number, chunk_id=r.chunk.chunk_id,
            source_text=r.chunk.original_text, relevance_score=r.similarity_score,
        ) for r in results]
        ConversationMemoryService(settings).append_exchange(
            session_id=request.session_id, document_ids=request.document_ids,
            user_question=request.query, citations=sources, search_only=True,
            assistant_answer="Source search only. Open a passage to inspect the original PDF."
            if sources else "No matching passages were found.",
        )
    return RetrieveResponse(
        query=request.query,
        retrieval_mode=request.retrieval_mode,
        total_results=len(results),
        results=results,
    )


@router.delete(
    "/{document_id}",
    response_model=DocumentDeleteResponse,
    summary="Delete a document and all of its ChromaDB vectors",
)
def delete_document(
    document_id: str,
    settings: Settings = Depends(workspace),
) -> DocumentDeleteResponse:
    """Remove a document's vectors from ChromaDB, delete uploaded PDF, and unregister metadata."""
    registry = DocumentRegistry(settings)
    vector_store = VectorStoreService(settings)

    deleted_vectors = vector_store.delete_document(
        document_id=document_id,
    )
    removed_record = registry.delete(document_id)

    upload_file = Path(settings.upload_directory) / f"{document_id}.pdf"
    deleted_file = False
    if upload_file.exists() and upload_file.is_file():
        upload_file.unlink()
        deleted_file = True

    if deleted_vectors == 0 and removed_record is None and not deleted_file:
        raise ResourceNotFoundError("Document", document_id)

    return DocumentDeleteResponse(
        document_id=document_id,
        deleted_vectors=deleted_vectors,
        deleted_file=deleted_file,
        message=(
            f"Deleted document '{document_id}' "
            f"({deleted_vectors} vector(s) removed)."
        ),
    )
