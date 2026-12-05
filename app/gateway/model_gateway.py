"""Model gateway: the one place that talks to the hosted GPT-6 API.

Every call to the language model in this project goes through here, never
directly through the OpenAI client elsewhere in the codebase. That keeps the
model swappable (alias -> pinned snapshot), gives one place for timeouts,
retries, and cost/token logging, and matches the pattern already used by the
Daystar project's gateway.
"""
import logging
import time
from dataclasses import dataclass

from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import ModelGatewayConfig

logger = logging.getLogger("model_gateway")


@dataclass
class GatewayResponse:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_seconds: float


class ModelGateway:
    def __init__(self, config: ModelGatewayConfig):
        self._config = config
        self._client = OpenAI(api_key=config.api_key, timeout=config.timeout_seconds)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def _call(self, system_prompt: str, user_prompt: str) -> GatewayResponse:
        t0 = time.perf_counter()
        resp = self._client.chat.completions.create(
            model=self._config.model_alias,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        elapsed = time.perf_counter() - t0
        choice = resp.choices[0].message.content or ""
        usage = resp.usage
        out = GatewayResponse(
            text=choice,
            model=resp.model,
            input_tokens=getattr(usage, "prompt_tokens", 0),
            output_tokens=getattr(usage, "completion_tokens", 0),
            latency_seconds=round(elapsed, 3),
        )
        logger.info(
            "model_call model=%s in_tokens=%d out_tokens=%d latency=%.3fs",
            out.model, out.input_tokens, out.output_tokens, out.latency_seconds,
        )
        return out

    def complete(self, system_prompt: str, user_prompt: str) -> GatewayResponse:
        """Public entry point. Raises on repeated failure after retries."""
        return self._call(system_prompt, user_prompt)
