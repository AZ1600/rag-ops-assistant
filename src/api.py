import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from src.langgraph_agent import LangGraphAgentService
from src.logging_setup import configure_logging, request_id


MAX_QUESTION_LENGTH = 1000

logger = logging.getLogger("rag_ops.api")


class AskRequest(BaseModel):
    question: str = Field(max_length=MAX_QUESTION_LENGTH)


class EvidenceItem(BaseModel):
    chunk_number: int
    source: str
    rerank_score: float
    hybrid_score: float


class AskResponse(BaseModel):
    answer: str
    sources: list[str]
    evidence: list[EvidenceItem]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Start the LangGraph/MCP service once when FastAPI starts.
    Reuse it for every request.
    """

    configure_logging()

    agent_service = LangGraphAgentService()

    await agent_service.start()

    app.state.agent_service = agent_service

    try:
        yield

    finally:
        await agent_service.close()


app = FastAPI(
    title="RAG Ops Assistant",
    description=(
        "LangGraph + Amazon Bedrock + MCP + RAG "
        "operations assistant."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "rag-ops-assistant",
    }


@app.post(
    "/ask",
    response_model=AskResponse,
)
async def ask(
    request: AskRequest,
    response: Response,
):
    request_id.set(str(uuid4()))
    response.headers["X-Request-ID"] = request_id.get()
    started = time.perf_counter()

    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty.",
        )

    try:
        result = await app.state.agent_service.ask(
            question
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        logger.exception("question failed")

        raise HTTPException(
            status_code=500,
            detail="The agent failed to process the question.",
            headers={"X-Request-ID": request_id.get()},
        ) from exc

    logger.info(
        "question answered",
        extra={
            "fields": {
                "duration_ms": round((time.perf_counter() - started) * 1000),
                "sources": result["sources"],
            }
        },
    )

    return AskResponse(
        answer=result["answer"],
        sources=result["sources"],
        evidence=[
            EvidenceItem(
                **item
            )
            for item in result["evidence"]
        ],
    )
