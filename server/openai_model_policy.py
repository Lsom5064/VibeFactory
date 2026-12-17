"""Active model defaults and Responses API compatibility for GPT-6 models."""

from typing import Any, Optional


DEFAULT_CODEX_MODEL = "gpt-6.1-sol"
DEFAULT_INTENT_MODEL = "gpt-6.1-sol"
DEFAULT_APP_RUNTIME_MODEL = "gpt-6-luna"


def normalize_response_reasoning_effort(value: str) -> str:
    effort = value.strip().lower()
    return effort if effort in {"low", "medium", "high", "xhigh", "max"} else "low"


def responses_model_parameters(
    model: str,
    *,
    reasoning_effort: str = "low",
    temperature: Optional[float] = None,
) -> dict[str, Any]:
    # GPT-6 defaults to medium reasoning. Select the configured effort explicitly
    # for interactive requests; sampling parameters are unsupported with reasoning.
    # Leave previously configured older models' request behavior intact.
    if model.strip().lower().startswith("gpt-6"):
        return {"reasoning": {"effort": normalize_response_reasoning_effort(reasoning_effort)}}
    return {"temperature": temperature} if temperature is not None else {}
