"""Selection for locally configured agents and narrowly scoped provider routes."""

from dataclasses import dataclass
import json
from typing import Callable

from pmoa.orchestrator import api_json
from pmoa.scripts.gemini_executor import MODEL_URL


@dataclass(frozen=True)
class Route:
    agent: str
    operation: str
    execute: Callable[[], dict]
    available: bool
    marginal_cost: int
    load: int = 0


def select_route(routes, operation, modes):
    eligible = [
        route for route in routes
        if route.operation == operation and route.available
        and route.marginal_cost == 0 and modes.get(route.agent) != "OFF"
    ]
    return min(eligible, default=None, key=lambda route: (
        modes.get(route.agent) != "ON", route.marginal_cost, route.load, route.agent,
    ))


def gemini_review(env, request=api_json):
    key = env.get("PMOA_GEMINI_FREE_TIER_KEY")
    if not key or env.get("PMOA_GEMINI_BILLING_DISABLED") != "true":
        raise ValueError("gemini_free_tier_not_configured")
    response = request(
        MODEL_URL,
        headers={"x-goog-api-key": key},
        body={
            "contents": [{"parts": [{"text": (
                "Choose exactly one repository to evaluate first for browser acceptance "
                "testing of a web application: microsoft/playwright, BerriAI/litellm, "
                "langchain-ai/langgraph, All-Hands-AI/OpenHands."
            )}]}],
            "generationConfig": {
                "maxOutputTokens": 512,
                "responseMimeType": "application/json",
                "responseSchema": {
                    "type": "OBJECT", "required": ["choice"],
                    "properties": {"choice": {"type": "STRING", "enum": [
                        "microsoft/playwright", "BerriAI/litellm",
                        "langchain-ai/langgraph", "All-Hands-AI/OpenHands",
                    ]}},
                },
            },
        },
    )
    try:
        candidate, = response["candidates"]
        if candidate.get("finishReason") != "STOP":
            raise ValueError("gemini_incomplete")
        part, = candidate["content"]["parts"]
        choice = json.loads(part["text"])["choice"]
    except (TypeError, KeyError, ValueError) as exc:
        raise ValueError("gemini_invalid_response") from exc
    if choice != "microsoft/playwright":
        raise ValueError("gemini_independent_check_failed")
    return {"executed_by": "gemini", "channel": "google-ai-studio-free-tier", "choice": choice}


def review_routes(env):
    available = bool(env.get("PMOA_GEMINI_FREE_TIER_KEY")
                     and env.get("PMOA_GEMINI_BILLING_DISABLED") == "true")
    return (Route("gemini", "review", lambda: gemini_review(env), available, 0),)
