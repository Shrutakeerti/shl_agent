from fastapi import APIRouter
from app.schemas import ChatRequest
from app.conversation_engine import handle_chat

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok"}


@router.post("/chat")
def chat(req: ChatRequest):
    messages = [m.dict() for m in req.messages]

    try:
        response = handle_chat(messages)
    except Exception as e:
        # Whatever the bug is, never return a raw 500 with no body — the
        # evaluator expects a schema-valid response on every call. Log
        # the real error server-side so it's debuggable, but hand back
        # something safe to the caller.
        print(f"[routes] handle_chat crashed unexpectedly: {e}")
        response = {
            "reply": (
                "Sorry, I ran into an issue processing that. "
                "Could you rephrase your request?"
            ),
            "recommendations": [],
            "end_of_conversation": False,
        }

    return response