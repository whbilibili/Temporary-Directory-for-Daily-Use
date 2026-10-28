"""Minimal chat-completions-compatible client. Secrets stay in environment only."""
import json
import os
import time
import urllib.error
import urllib.request


class ProviderError(RuntimeError):
    pass


def chat(config, messages, tools=None):
    key_name = config.get("api_key_env", "EVAL_CANDIDATE_API_KEY")
    key = os.environ.get(key_name, "")
    if config.get("require_api_key", True) and not key:
        raise ProviderError(f"缺少环境变量：{key_name}")
    base = config.get("base_url", "").rstrip("/")
    if not base.startswith(("https://", "http://")) or ".example" in base:
        raise ProviderError("请配置可用的http/https API地址，不能使用示例地址")
    url = base if base.endswith("/chat/completions") else base + "/chat/completions"
    payload = {"model": config["model"], "messages": messages, "stream": False}
    for field in ("temperature", "max_tokens"):
        if field in config and config[field] is not None:
            payload[field] = config[field]
    extra = config.get("extra_body", {})
    if any(k in extra for k in ("messages", "model", "tools", "stream")):
        raise ProviderError("extra_body不能覆盖messages/model/tools/stream")
    payload.update(extra)
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    request = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode(), headers=headers, method="POST")
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=float(config.get("timeout_s", 90))) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        # Do not log body, headers, credentials or a provider-echoed request.
        raise ProviderError(f"模型API返回HTTP {exc.code}，检查地址、权限、模型名和参数") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise ProviderError(f"模型调用失败：{type(exc).__name__}") from None
    choices = result.get("choices", [])
    if not choices or not isinstance(choices[0].get("message"), dict):
        raise ProviderError("响应缺少choices[0].message；仅支持chat-completions兼容协议")
    return {"message": choices[0]["message"], "usage": result.get("usage"), "latency_ms": (time.perf_counter()-start)*1000,
            "finish_reason": choices[0].get("finish_reason"),
            "model": result.get("model", config["model"]), "request_id": result.get("id"), "ttft_ms": None,
            "ttft_note": "非流式调用不测首Token，不能用完整响应耗时冒充M15"}


def estimated_cost(usages, config):
    prices = config.get("prices_per_million")
    if not usages or not prices or any(u is None for u in usages):
        return None
    required = ("input", "output")
    if not all(k in prices for k in required):
        return None
    total = 0.0
    for usage in usages:
        if not all(k in usage for k in ("prompt_tokens", "completion_tokens")):
            return None
        cached = usage.get("prompt_tokens_details", {}).get("cached_tokens", 0)
        if cached and "cached_input" not in prices:
            return None
        total += ((usage["prompt_tokens"]-cached)*prices["input"] + cached*prices.get("cached_input", 0) + usage["completion_tokens"]*prices["output"])/1_000_000
    return {"amount": total, "currency": prices.get("currency", "USD"), "kind": "usage_times_configured_price", "reasoning_not_double_counted": True}
