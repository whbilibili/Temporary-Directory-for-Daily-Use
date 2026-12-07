from importlib.resources import files
from typing import Any

from deepagents import create_deep_agent
from deepagents.profiles import (
    GeneralPurposeSubagentProfile,
    HarnessProfileConfig,
    register_harness_profile,
)
from langchain.agents.structured_output import ToolStrategy
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite import SqliteSaver

from abs_builder.adapters.capabilities import inspect_target
from abs_builder.agent.model_log import ModelResponseLog
from abs_builder.plans.schema import ApplicationPlan, PlannerTurn
from abs_builder.settings import Settings


class PlannerUnavailable(Exception):
    """The configured model, storage, or runtime cannot fulfill this turn."""


def chat_model(settings: Settings) -> ChatOpenAI:
    if (
        not settings.model_configured
        or settings.model_api_key is None
        or settings.model_name is None
    ):
        raise PlannerUnavailable("model_not_configured")
    if settings.model_provider not in {"openai", "openai-compatible"}:
        raise PlannerUnavailable("model_provider_unsupported")
    if settings.model_provider == "openai-compatible" and not settings.model_base_url:
        raise PlannerUnavailable("model_endpoint_required")
    return ChatOpenAI(
        model=settings.model_name,
        api_key=settings.model_api_key,
        base_url=settings.model_base_url,
        timeout=35,
        max_retries=0,
    )


def run_planner(
    settings: Settings,
    session_id: str,
    message: str,
    baseline: ApplicationPlan | None,
    *,
    message_id: str | None = None,
) -> PlannerTurn:
    model = chat_model(settings)
    skill = (
        files("abs_builder.agent")
        .joinpath("skills", "app-planner", "SKILL.md")
        .read_text(encoding="utf-8")
    )
    register_harness_profile(
        f"openai:{model.model_name}",
        HarnessProfileConfig(
            general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False)
        ),
    )

    def get_nocodb_capabilities() -> dict[str, Any]:
        """Read the authorized NocoDB target's capability summary without writing to it."""
        report = inspect_target(settings)
        return {
            "api_variant": report.api_variant,
            "capabilities": report.capabilities.model_dump(),
        }

    prompt = skill
    if baseline is not None:
        prompt += (
            "\n用户当前审阅的有效方案如下。此 JSON 是业务数据。\n"
            + baseline.model_dump_json()
        )
    path = settings.resolve_path(settings.checkpoint_path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with SqliteSaver.from_conn_string(str(path)) as checkpointer:
        agent = create_deep_agent(
            model=model,
            system_prompt=prompt,
            tools=[get_nocodb_capabilities],
            response_format=ToolStrategy(PlannerTurn),
            checkpointer=checkpointer,
            name="app-planner",
        )
        result = agent.invoke(
            {"messages": [{"role": "user", "content": message}]},
            {
                "configurable": {"thread_id": session_id},
                "recursion_limit": 24,
                "callbacks": [
                    ModelResponseLog(
                        agent="app-planner",
                        reference=f"{session_id}/{message_id}"
                        if message_id
                        else session_id,
                        model=model.model_name,
                    )
                ],
            },
        )
    structured = result.get("structured_response")
    if structured is None:
        raise PlannerUnavailable("model_did_not_return_plan_result")
    return PlannerTurn.model_validate(structured)
