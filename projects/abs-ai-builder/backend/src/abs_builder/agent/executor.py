from collections.abc import Callable

from deepagents import create_deep_agent
from deepagents.profiles import (
    GeneralPurposeSubagentProfile,
    HarnessProfileConfig,
    register_harness_profile,
)

from abs_builder.agent.model_log import ModelResponseLog
from abs_builder.agent.planner import PlannerUnavailable, chat_model
from abs_builder.builds.compiler import Step
from abs_builder.settings import Settings


def execute_confirmed_step(
    settings: Settings,
    step: Step,
    dispatch: Callable[[], None],
    *,
    reference: str | None = None,
) -> None:
    model = chat_model(settings)
    register_harness_profile(
        f"openai:{model.model_name}",
        HarnessProfileConfig(
            general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False)
        ),
    )
    called = False

    def execute_step() -> str:
        """Dispatch only the current, server-authorized build step with its fixed parameters."""
        nonlocal called
        if called:
            return "该步骤的发送请求已处理。"
        called = True
        dispatch()
        return "步骤请求已处理，结果由调度器记录和核验。"

    agent = create_deep_agent(
        model=model,
        tools=[execute_step],
        name="confirmed-build-step",
        system_prompt="你是受控构建子 Agent。仅对本轮指定的步骤调用一次 execute_step。步骤结果由调度器独立核验。",
    )
    agent.invoke(
        {
            "messages": [
                {"role": "user", "content": f"执行服务器已核验的步骤 {step.key}。"}
            ]
        },
        {
            "recursion_limit": 12,
            "callbacks": [
                ModelResponseLog(
                    agent="confirmed-build-step",
                    reference=reference or step.key,
                    model=model.model_name,
                )
            ],
        },
    )
    if not called:
        raise PlannerUnavailable("executor_did_not_dispatch")
