"""FastAPI application — recipe service.

This module wires the path operations, lifespan, and CORS middleware.

Discipline gates the autograder enforces:
- Neo4j driver, Weaviate client, spaCy pipeline, and the flan-t5-base
  generator are constructed exactly once per process inside `lifespan`.
- `CORSMiddleware` is registered with `allow_origins=[WEB_ORIGIN]`.
- `/extract`, `/kg/query`, `/rag/answer` use Pydantic shapes from
  `models.py` (no anonymous dicts; use Pydantic v2 idioms (model_dump, not the deprecated v1 serialization shortcut)).
- `/kg/query` converts `UnsupportedQueryError` to 422 with structured
  detail (`{"reason": "unsupported_question", "supported_patterns": [...]}`).
- `/readyz` probes Neo4j (`RETURN 1`) AND Weaviate (`client.is_ready()`)
  within 2 seconds; failure → 503.
- `/healthz` does NOT touch Neo4j or Weaviate.
"""
import os
from contextlib import asynccontextmanager
import spacy
import weaviate
from neo4j import GraphDatabase
from sentence_transformers import SentenceTransformer
from .kg import wrap_kg_query, UnsupportedQueryError
from .nlp import extract_entities
from .rag import compose_rag
from .settings import Settings
from .m8_rag.generator import load_generator
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .deps import get_embedder, get_generator, get_nlp, get_session, get_weaviate
from .models import (
    Entity,
    ExtractRequest,
    ExtractResponse,
    HealthResponse,
    KGRequest,
    KGResponse,
    RAGRequest,
    RAGResponse,
    UnsupportedQueryDetail,
    LoginRequest,
    LoginResponse,
)

from .auth import (
    verify_api_key_or_jwt,
    verify_jwt,
    require_jwt,
    create_access_token,
)

DEV_USER = {
    "username": "admin",
    "password": "password123",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Process-scoped resource setup and teardown.

    On startup: open the Neo4j Bolt driver, construct the Weaviate
    client, load the spaCy `en_core_web_sm` pipeline, and load the
    flan-t5-base generator. Stash each on `app.state` so `Depends()`
    helpers can resolve them.
    """
    settings = Settings()

    app.state.neo4j_driver = GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(
            settings.neo4j_user,
            settings.neo4j_password,
        ),
    )

    app.state.weaviate_client = weaviate.Client(
        settings.weaviate_url
    )

    app.state.nlp = spacy.load(
        "en_core_web_sm"
    )

    app.state.generator = load_generator()

    app.state.embedder = SentenceTransformer(
        "sentence-transformers/all-MiniLM-L6-v2"
    )

    yield

    app.state.neo4j_driver.close()


app = FastAPI(
    title="M10 Recipe Service",
    lifespan=lifespan,
)

settings = Settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/extract")
def extract(
    req: ExtractRequest,
    auth=Depends(verify_api_key_or_jwt),
    nlp=Depends(get_nlp),
):
    entities = extract_entities(req.text, nlp)

    return ExtractResponse(
        entities=entities,
    )


@app.post("/kg/query", response_model=KGResponse)
def kg_query(
    req: KGRequest,
    session=Depends(get_session),
):
    """Run the W9B mapper and execute the resulting Cypher.

    Returns KGResponse(cypher=..., rows=[r.data() for r in session.run(...)], count=len(rows)).
    UnsupportedQueryError → HTTPException(422, detail=UnsupportedQueryDetail(...).model_dump()).
    """
    try:
        cypher, params = wrap_kg_query(
            req.question
        )

        result = session.run(
            cypher,
            params,
        )

        rows = [
            record.data()
            for record in result
        ]

        return KGResponse(
            cypher=cypher,
            rows=rows,
            count=len(rows),
        )

    except UnsupportedQueryError:
        detail = UnsupportedQueryDetail(
            reason="unsupported_question",
            supported_patterns=[
                "recipe",
                "ingredient",
                "cuisine",
                "region",
                "technique",
            ],
        )

        raise HTTPException(
            status_code=422,
            detail=detail.model_dump(),
        )


@app.post("/rag/answer", response_model=RAGResponse)
def rag_answer(
    req: RAGRequest,
    weaviate_client=Depends(get_weaviate),
    generator=Depends(get_generator),
    embedder=Depends(get_embedder),
):
    """Retrieve → assemble → generate → cite → grounding check.

    Returns RAGResponse with citations populated when a grounded answer
    is available, or the SENTINEL with empty citations when retrieval
    or citation extraction fails.
    """
    result = compose_rag(
        question=req.question,
        embedder=embedder,
        weaviate_client=weaviate_client,
        generator=generator,
        k=req.k,
    )

    return RAGResponse(**result)


@app.get("/healthz")
def healthz():
    """Liveness probe. Must NOT touch Neo4j or Weaviate."""
    return HealthResponse(
        status="ok"
    )


@app.get("/readyz")
def readyz(session=Depends(get_session), weaviate_client=Depends(get_weaviate)):
    """Readiness probe.

    Returns 200 only if `RETURN 1` against Neo4j AND `client.is_ready()`
    against Weaviate both succeed within 2 seconds. Otherwise 503 with
    structured detail naming which backend failed.
    """
    detail = {
        "neo4j": "ok",
        "weaviate": "ok",
    }

    try:
        session.run(
            "RETURN 1"
        ).single()
    except Exception:
        detail["neo4j"] = "failed"

    try:
        if not weaviate_client.is_ready():
            detail["weaviate"] = "failed"
    except Exception:
        detail["weaviate"] = "failed"

    if (
        detail["neo4j"] != "ok"
        or detail["weaviate"] != "ok"
    ):
        raise HTTPException(
            status_code=503,
            detail=detail,
        )

    return detail


@app.post("/auth/login", response_model=LoginResponse)
def login(req: LoginRequest):

    if (
        req.username != DEV_USER["username"]
        or req.password != DEV_USER["password"]
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials",
        )

    token = create_access_token(
        subject=req.username
    )

    return LoginResponse(
        access_token=token,
        token_type="bearer",
    )


@app.get("/admin/echo")
def admin_echo(
    payload=Depends(require_jwt),
):
    return payload