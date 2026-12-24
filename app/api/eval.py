from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.config import settings

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


class StartConversationRequest(BaseModel):
    awb: str = Field(min_length=1)
    tms_api_key: str = Field(min_length=1)


class CustomerMessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/conversations")
async def start_conversation(payload: StartConversationRequest):
    if not settings.eval_enabled:
        raise HTTPException(status_code=404, detail="Evaluation endpoints are disabled")
    # The TMS adapter must be wired to the verified sandbox contract first.
    raise HTTPException(status_code=503, detail="TMS adapter is not configured yet")


@router.post("/conversations/{conversation_id}/messages")
async def send_customer_message(
    conversation_id: str,
    payload: CustomerMessageRequest,
):
    if not settings.eval_enabled:
        raise HTTPException(status_code=404, detail="Evaluation endpoints are disabled")
    # Persist, run STOP/abuse checks, invoke the agent, then complete any
    # approved TMS write before returning the agent's reply messages.
    raise HTTPException(status_code=503, detail="Conversation service is not configured yet")
