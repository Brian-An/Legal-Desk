"""Chat and search API endpoints.

The /chat route orchestrates the full RAG pipeline:
  resolve_scope -> retrieve (per scope: enhance_query -> hybrid_search
  -> relevance_boost -> build_context) -> build_prompt
  -> generate_response -> format_response
"""

import asyncio
import hashlib
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException

from backend.api.models import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    ResponseFlags,
    ScopeFields,
    ScopeInfo,
    SearchRequest,
    SearchResponse,
)
from backend.config import settings
from backend.generation.formatter import DISCLAIMER, NO_EVIDENCE_ANSWER, format_response
from backend.generation.llm import generate_response
from backend.generation.prompt import build_prompt, get_system_prompt
from backend.index.releases import open_active_index
from backend.retrieval.hybrid_search import indexed_jurisdictions
from backend.retrieval.pipeline import retrieve
from backend.retrieval.scope import STATE_NAMES, ScopeResolution, resolve_scope

router = APIRouter()
logger = logging.getLogger(__name__)


async def _run_sync(func, *args):
    """Run a synchronous function in the default thread-pool executor."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, func, *args)


def authorized_agency(authorization: Annotated[str | None, Header()] = None) -> str | None:
    """The agency a bearer token authenticates the caller as; None without a token.

    Tokens are configured as SHA-256 hashes in ``settings.ACCESS_TOKENS``.
    """
    if authorization is None:
        return None
    scheme, _, token = authorization.partition(" ")
    agency = (
        settings.ACCESS_TOKENS.get(hashlib.sha256(token.strip().encode()).hexdigest())
        if scheme.lower() == "bearer" and token.strip() else None
    )
    if agency is None:
        raise HTTPException(
            status_code=401, detail="invalid access token", headers={"WWW-Authenticate": "Bearer"},
        )
    return agency


Caller = Annotated[str | None, Depends(authorized_agency)]


def _resolve(query: str, fields: ScopeFields, caller: str | None) -> ScopeResolution:
    return resolve_scope(
        query,
        indexed_jurisdictions=indexed_jurisdictions(),
        jurisdiction=fields.jurisdiction,
        as_of=fields.as_of,
        agency=fields.agency or caller,
        authorized_agency=caller,
    )


def _scope_info(resolution: ScopeResolution) -> ScopeInfo:
    first = resolution.scopes[0] if resolution.scopes else None
    return ScopeInfo(
        jurisdictions=[scope.jurisdiction for scope in resolution.scopes],
        as_of=first.as_of if first else None,
        historical=first.historical if first else False,
        agency=first.agency if first else None,
        locality=first.locality if first else None,
        authorized_agency=first.authorized_agency if first else None,
        notes=list(resolution.notes),
        jurisdiction_options=list(resolution.jurisdiction_options),
    )


def _ask_for_jurisdiction(resolution: ScopeResolution) -> str:
    names = [f"{STATE_NAMES.get(code, code)} ({code})" for code in resolution.jurisdiction_options]
    return (
        "Which state's law should this answer use? The indexed sources cover "
        f"{', '.join(names)}, and the answer differs by state."
    )


def _no_evidence_answer(resolution: ScopeResolution) -> str:
    historical = [scope for scope in resolution.scopes if scope.historical]
    if not historical:
        return NO_EVIDENCE_ANSWER
    described = "; ".join(scope.describe() for scope in historical)
    return (
        f"The indexed sources cannot establish which version of the law applied for {described}. "
        "None of the matching sources records effective dates that cover that date, so the "
        "current text may not be the text that applied then."
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, caller: Caller):
    """Process a user query through the full RAG pipeline."""
    try:
        # 1. Resolve the jurisdiction, agency, access, and date before any retrieval
        resolution = await _run_sync(_resolve, request.query, request, caller)
        scope_info = _scope_info(resolution)
        if resolution.needs_jurisdiction:
            return ChatResponse(
                answer=_ask_for_jurisdiction(resolution),
                evidence_status="insufficient",
                confidence_score=0.0,
                flags=ResponseFlags(LOW_CONFIDENCE=True),
                disclaimer=DISCLAIMER,
                scope=scope_info,
            )

        # 2. Scoped retrieval with cross-reference following
        retrieval = await _run_sync(retrieve, request.query, resolution.scopes)
        passages = retrieval.passages

        if not passages:
            return ChatResponse(
                answer=_no_evidence_answer(resolution),
                evidence_status="insufficient",
                confidence_score=0.0,
                flags=ResponseFlags(LOW_CONFIDENCE=True),
                disclaimer=DISCLAIMER,
                scope=scope_info,
            )

        # 3. Build prompt
        prompt = build_prompt(request.query, passages, resolution.scopes)
        system_prompt = get_system_prompt()

        # 4. Generate LLM response
        raw_response = await _run_sync(generate_response, prompt, system_prompt)

        # 5. Check citations against the passages sent to the model
        formatted = format_response(
            raw_response, retrieval.ranked, retrieval.enhanced, request.query, passages,
        )
        return ChatResponse(**formatted, scope=scope_info)

    except Exception as e:
        logger.error(f"Error processing chat request: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/search", response_model=SearchResponse)
async def search(request: SearchRequest, caller: Caller):
    """Run retrieval only (no LLM generation). Useful for debugging."""
    try:
        resolution = await _run_sync(_resolve, request.query, request, caller)
        if resolution.needs_jurisdiction:
            return SearchResponse(results=[], enhanced_query={}, scope=_scope_info(resolution))

        retrieval = await _run_sync(retrieve, request.query, resolution.scopes, request.n_results)
        return SearchResponse(
            results=[
                {
                    "id": r["id"],
                    "document": r["document"][:500],
                    "metadata": r["metadata"],
                    "score": r.get("boosted_score", r.get("rrf_score", 0.0)),
                }
                for r in retrieval.ranked[:request.n_results]
            ],
            enhanced_query=retrieval.enhanced,
            scope=_scope_info(resolution),
        )
    except Exception as e:
        logger.error(f"Error processing search request: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health", response_model=HealthResponse)
async def health():
    """Health check endpoint."""
    try:
        return HealthResponse(status="ok", collection_count=open_active_index().collection.count())
    except Exception:
        return HealthResponse(status="degraded", collection_count=0)
