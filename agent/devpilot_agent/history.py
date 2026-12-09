"""Optional private, workspace-scoped persistent browser history."""
from __future__ import annotations

import hashlib
import os
import re
import uuid
from contextlib import contextmanager
from datetime import datetime

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field
from .discussion import ChatRequest, ChatTurn, PreviewRequest, discuss
from .llm import LLMError

router = APIRouter(prefix="/history", tags=["history"])


def enabled() -> bool:
    return os.getenv("DEVPILOT_ENABLE_HISTORY", "false").lower() == "true" and bool(os.getenv("DEVPILOT_HISTORY_DSN"))


def owner_key(token: str) -> str:
    if not enabled():
        raise HTTPException(503, "Persistent history is disabled.")
    if not re.fullmatch(r"[a-f0-9]{64}", token or ""):
        raise HTTPException(401, "A private workspace token is required.")
    return hashlib.sha256(token.encode()).hexdigest()


@contextmanager
def db():
    import psycopg
    from psycopg.rows import dict_row
    try:
        with psycopg.connect(os.environ["DEVPILOT_HISTORY_DSN"], row_factory=dict_row, connect_timeout=5) as conn:
            # Serialize initial schema creation across processes.
            conn.execute("SELECT pg_advisory_xact_lock(8402161)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS devpilot_conversation (
                    id UUID PRIMARY KEY,
                    owner_hash TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    source_code TEXT NOT NULL,
                    review JSONB NOT NULL,
                    messages JSONB NOT NULL DEFAULT '[]'::jsonb,
                    revision INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
            """)
            conn.execute("ALTER TABLE devpilot_conversation ADD COLUMN IF NOT EXISTS approvals JSONB NOT NULL DEFAULT '[]'::jsonb")
            conn.execute("CREATE INDEX IF NOT EXISTS dp_conversation_owner ON devpilot_conversation(owner_hash, updated_at DESC)")
            conn.commit()
            yield conn
    except psycopg.Error as exc:
        raise HTTPException(503, "Conversation database is unavailable.") from exc


class SaveRequest(PreviewRequest):
    history: list[ChatTurn] = Field(default_factory=list, max_length=100)


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


def _load(conn, owner, conversation_id):
    row = conn.execute("SELECT * FROM devpilot_conversation WHERE owner_hash=%s AND id=%s",
                       (owner, conversation_id)).fetchone()
    if row is None:
        raise HTTPException(404, "Conversation not found.")
    return row


@router.post("", status_code=201)
def save(req: SaveRequest, x_devpilot_workspace: str = Header(default="")):
    from psycopg.types.json import Jsonb
    owner = owner_key(x_devpilot_workspace)
    cid = uuid.uuid4()
    with db() as conn:
        conn.execute("""INSERT INTO devpilot_conversation (id,owner_hash,filename,source_code,review,messages)
                        VALUES (%s,%s,%s,%s,%s,%s)""",
                     (cid, owner, req.filename, req.code, Jsonb(req.review.model_dump(mode="json")),
                      Jsonb([m.model_dump() for m in req.history])))
    return {"id": cid}


@router.get("")
def list_history(q: str = Query(default="", max_length=255), x_devpilot_workspace: str = Header(default="")):
    owner = owner_key(x_devpilot_workspace)
    with db() as conn:
        return conn.execute("""SELECT id, filename, created_at, updated_at, review->>'summary' AS summary
            FROM devpilot_conversation WHERE owner_hash=%s AND
            (position(lower(%s) in lower(filename)) > 0 OR position(lower(%s) in lower(review->>'summary')) > 0)
            ORDER BY updated_at DESC LIMIT 100""", (owner,q,q)).fetchall()


@router.get("/{conversation_id}")
def get_history(conversation_id: uuid.UUID, x_devpilot_workspace: str = Header(default="")):
    owner = owner_key(x_devpilot_workspace)
    with db() as conn:
        row = _load(conn, owner, conversation_id)
    return {"id": row["id"], "filename": row["filename"], "code": row["source_code"],
            "review": row["review"], "history": row["messages"], "approvals": row["approvals"]}


@router.delete("/{conversation_id}")
def delete_history(conversation_id: uuid.UUID, x_devpilot_workspace: str = Header(default="")):
    owner = owner_key(x_devpilot_workspace)
    with db() as conn:
        if conn.execute("DELETE FROM devpilot_conversation WHERE id=%s AND owner_hash=%s",
                        (conversation_id,owner)).rowcount != 1:
            raise HTTPException(404, "Conversation not found.")
    return {"deleted": True}


@router.post("/{conversation_id}/chat")
def saved_chat(conversation_id: uuid.UUID, req: Question, x_devpilot_workspace: str = Header(default="")):
    from .app import _agent
    from psycopg.types.json import Jsonb
    owner = owner_key(x_devpilot_workspace)
    with db() as conn:
        row = _load(conn, owner, conversation_id)
    if len(row["messages"]) >= 500:
        raise HTTPException(409, "Conversation reached 500 stored turns; save a new conversation.")
    request = ChatRequest(filename=row["filename"], code=row["source_code"], review=row["review"],
                          question=req.question, history=row["messages"][-8:])
    try:
        answer = discuss(_agent().llm, request)
    except (LLMError, RuntimeError) as exc:
        raise HTTPException(502, "Model could not answer this question.") from exc
    turns = [{"role": "user", "text": req.question}, {"role": "assistant", "text": answer[:4000]}]
    with db() as conn:
        updated = conn.execute("""UPDATE devpilot_conversation SET messages=messages || %s,
            revision=revision+1, updated_at=now() WHERE id=%s AND owner_hash=%s AND revision=%s""",
            (Jsonb(turns), conversation_id, owner, row["revision"])).rowcount
        if updated != 1:
            raise HTTPException(409, "Conversation changed. Reopen it and try again.")
    return {"answer": answer[:4000]}

class Approval(BaseModel):
    decision: str = Field(pattern=r"^(approved|declined)$")
    original_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    fixed_code: str = Field(min_length=1, max_length=60000)


@router.post("/{conversation_id}/approval")
def record_approval(conversation_id: uuid.UUID, req: Approval, x_devpilot_workspace: str = Header(default="")):
    """Browser-reported decision; not GitHub authorization or proof of execution."""
    from psycopg.types.json import Jsonb
    from datetime import timezone
    owner = owner_key(x_devpilot_workspace)
    with db() as conn:
        row = _load(conn, owner, conversation_id)
        digest = hashlib.sha256(row["source_code"].encode()).hexdigest()
        if digest != req.original_sha256:
            raise HTTPException(409, "Reviewed source changed.")
        if len(row["approvals"]) >= 100:
            raise HTTPException(409, "Approval history is full.")
        event = {"decision": req.decision, "fixed_code": req.fixed_code,
                 "reported_at": datetime.now(timezone.utc).isoformat()}
        changed = conn.execute("""UPDATE devpilot_conversation SET approvals=approvals || %s,
                revision=revision+1, updated_at=now() WHERE id=%s AND owner_hash=%s AND revision=%s""",
                (Jsonb([event]), conversation_id, owner, row["revision"])).rowcount
        if changed != 1:
            raise HTTPException(409, "Conversation changed; reopen it.")
    return {"recorded": True}
