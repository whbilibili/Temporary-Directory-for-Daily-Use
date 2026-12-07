import logging
from hashlib import sha256
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

logger = logging.getLogger("uvicorn.error.abs_builder.model")


class ModelResponseLog(BaseCallbackHandler):
    def __init__(self, *, agent: str, reference: str, model: str) -> None:
        self.agent = agent
        self.reference = reference
        self.model = model

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        provider_id = (response.llm_output or {}).get("id")
        provider_ref = (
            sha256(provider_id.encode()).hexdigest()[:16]
            if isinstance(provider_id, str) and provider_id
            else "unavailable"
        )
        logger.info(
            "Model response agent=%s reference=%s model=%r call_id=%s provider_ref=%s",
            self.agent,
            self.reference,
            self.model,
            run_id,
            provider_ref,
        )
