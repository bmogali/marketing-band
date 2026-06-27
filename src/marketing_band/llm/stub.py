"""Deterministic, offline stand-in for a real LLM.

It lets the entire multi-agent pipeline run end-to-end with no API key -- ideal
for demos, CI, and offline development. It reads two markers that the agents
embed at the top of every prompt::

    INTENT: <agent intent>
    REVISION: <n>
    SUBJECT: <campaign subject>

and returns believable, schema-correct JSON per intent. It deliberately makes
the legal and claims gates raise blocking issues on the first revision and pass
on later ones, so the rework loop is exercised even offline.
"""

from __future__ import annotations

import re
from typing import Any

from .base import LLMResponse

_MARKER = re.compile(r"^(INTENT|REVISION|SUBJECT|CHANNEL):\s*(.+)$", re.MULTILINE)


def _markers(user: str) -> dict[str, str]:
    return {m.group(1).lower(): m.group(2).strip() for m in _MARKER.finditer(user)}


class StubLLM:
    """Implements the LLMClient protocol without any network calls."""

    model_name = "stub-llm"

    async def complete(
        self, *, system: str, user: str, model: str | None = None, max_tokens: int = 4096
    ) -> LLMResponse:
        return LLMResponse(text="(stub) " + user[:200], model=self.model_name)

    async def complete_json(
        self, *, system: str, user: str, model: str | None = None, max_tokens: int = 4096
    ) -> dict[str, Any]:
        mk = _markers(user)
        intent = mk.get("intent", "")
        revision = int(mk.get("revision", "0") or "0")
        subject = mk.get("subject", "your product")
        channel = mk.get("channel", "email")
        handler = getattr(self, f"_intent_{intent}", None)
        if handler is None:
            return {"text": f"(stub) no handler for intent {intent!r}"}
        return handler(subject=subject, revision=revision, channel=channel)

    # ----- per-intent generators ----- #
    def _intent_strategy(self, *, subject: str, **_: Any) -> dict[str, Any]:
        return {
            "audience": f"Decision-makers evaluating {subject}",
            "positioning": f"{subject} is the dependable, modern choice for teams "
            "that value speed without sacrificing trust.",
            "key_messages": [
                f"{subject} saves your team hours every week",
                "Built for security and compliance from day one",
                "Set up in minutes, not months",
            ],
            "tone": "confident, warm, jargon-free",
            "value_props": [
                "Faster time-to-value",
                "Lower operational overhead",
                "Enterprise-grade governance",
            ],
            "success_metrics": ["CTR", "qualified signups", "demo requests"],
            "mandatory_inclusions": ["clear call to action", "value proposition"],
            "risks": ["avoid unverifiable superlatives", "respect channel norms"],
        }

    def _intent_generate_content(
        self, *, subject: str, revision: int, **_: Any
    ) -> dict[str, Any]:
        revised = revision > 0
        # On the first pass the copy makes an absolute, undisclosed claim that
        # legal + claims will (deterministically) flag. After rework it's fixed.
        if not revised:
            body = (
                f"{subject} guarantees you'll cut costs by 50% overnight. "
                "Switch today and never look back -- results are instant for everyone."
            )
            claims = [
                "guarantees you'll cut costs by 50%",
                "results are instant for everyone",
            ]
        else:
            body = (
                f"{subject} helps teams reduce costs and move faster. "
                "Many customers see meaningful savings within their first quarter. "
                "See how it can work for your team."
            )
            claims = ["helps teams reduce costs and move faster"]
        return {
            "headline": f"Do more with {subject}",
            "body": body,
            "call_to_action": "Start your free trial",
            "claims": claims,
            "rationale": (
                "Revised to remove absolute guarantees and add qualifiers."
                if revised
                else "Initial draft emphasising bold value."
            ),
        }

    def _intent_review_brand(self, *, revision: int, **_: Any) -> dict[str, Any]:
        return {
            "status": "approved",
            "score": 0.9,
            "summary": "On-brand tone and voice; minor polish suggested.",
            "issues": [
                {
                    "severity": "low",
                    "category": "voice",
                    "description": "Could lean slightly warmer in the opening line.",
                    "recommendation": "Open with a customer-centric hook.",
                }
            ],
        }

    def _intent_review_legal(self, *, revision: int, **_: Any) -> dict[str, Any]:
        if revision == 0:
            return {
                "status": "changes_requested",
                "score": 0.4,
                "summary": "Absolute performance guarantee creates legal exposure.",
                "issues": [
                    {
                        "severity": "high",
                        "category": "misleading_advertising",
                        "description": "'guarantees you'll cut costs by 50%' is an "
                        "unqualified performance guarantee.",
                        "location": "body",
                        "recommendation": "Remove the guarantee or add substantiation "
                        "and qualifiers.",
                    }
                ],
            }
        return {
            "status": "approved",
            "score": 0.95,
            "summary": "No material legal risk after revisions.",
            "issues": [],
        }

    def _intent_review_claims(self, *, revision: int, **_: Any) -> dict[str, Any]:
        if revision == 0:
            return {
                "status": "changes_requested",
                "score": 0.3,
                "summary": "Unsubstantiated quantitative claim and missing disclosure.",
                "issues": [
                    {
                        "severity": "high",
                        "category": "unsubstantiated_claim",
                        "description": "'results are instant for everyone' is not "
                        "substantiated and implies typical results.",
                        "location": "body",
                        "recommendation": "Qualify the claim and add a results "
                        "disclaimer.",
                        "required_disclosure": "Results may vary based on usage and "
                        "configuration.",
                    }
                ],
            }
        return {
            "status": "approved",
            "score": 0.9,
            "summary": "Claims are appropriately qualified; standard disclosure applies.",
            "issues": [
                {
                    "severity": "info",
                    "category": "disclosure",
                    "description": "Attach standard results disclaimer.",
                    "recommendation": "Include disclosure in all channel outputs.",
                    "required_disclosure": "Results may vary based on usage and "
                    "configuration.",
                }
            ],
        }

    def _intent_adapt_channel(
        self, *, subject: str, channel: str, **_: Any
    ) -> dict[str, Any]:
        return {
            "headline": f"Do more with {subject}",
            "body": f"{subject} helps your team move faster. See how it fits your "
            "workflow.",
            "call_to_action": "Start your free trial",
            "hashtags": ["#productivity", "#teams"]
            if channel in ("twitter", "instagram", "linkedin")
            else [],
        }
