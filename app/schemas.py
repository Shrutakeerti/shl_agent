"""
schemas.py — Pydantic models for request/response validation.

The ChatResponse schema is non-negotiable per the assignment spec.
Added validators to catch schema violations before they reach the evaluator.
"""

from pydantic import BaseModel, field_validator
from typing import List


class Message(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: List[Message]

    @field_validator("messages")
    @classmethod
    def messages_not_empty(cls, v):
        if not v:
            raise ValueError("messages list must not be empty")
        return v


class Recommendation(BaseModel):
    name: str
    url: str
    test_type: str

    @field_validator("test_type")
    @classmethod
    def valid_test_type(cls, v):
        allowed = {"A", "B", "C", "K", "P", "S"}
        if v not in allowed:
            raise ValueError(f"test_type must be one of {allowed}, got '{v}'")
        return v


class ChatResponse(BaseModel):
    reply: str
    recommendations: List[Recommendation]
    end_of_conversation: bool

    @field_validator("recommendations")
    @classmethod
    def recommendations_cap(cls, v):
        if len(v) > 10:
            raise ValueError("recommendations must contain at most 10 items")
        return v