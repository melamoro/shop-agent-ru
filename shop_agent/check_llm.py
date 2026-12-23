"""Проверка модели перед eval: отвечает ли и умеет ли вызывать инструменты.

python -m shop_agent.check_llm
"""
import time

from langchain_core.messages import HumanMessage, SystemMessage

from . import config
from .agent import build_tool_schemas
from .llm import get_llm, model_name


def main():
    print(f"Провайдер: {config.LLM_PROVIDER}, модель: {model_name()}")
    llm = get_llm()

    t = time.time()
    r = llm.invoke("Ответь одним словом: столица Франции?")
    print(f"1) Ответ: {r.content!r}  ({time.time() - t:.1f} с, токены: {getattr(r, 'usage_metadata', None)})")

    t = time.time()
    r = llm.bind_tools(build_tool_schemas()).invoke([
        SystemMessage(content="Ты агент поддержки. Используй инструменты."),
        HumanMessage(content="Мой email anna.belova@example.com, покажи мои заказы"),
    ])
    print(f"2) Вызовы инструментов: {r.tool_calls}  ({time.time() - t:.1f} с)")
    if r.tool_calls and r.tool_calls[0]["name"] == "find_orders":
        print("OK: модель вызывает инструменты — можно запускать eval.")
    else:
        print("ПРОБЛЕМА: модель не вызвала find_orders. Если в ответе текст вида <tool_call>...</tool_call>, "
              "на сервере не включён парсер вызовов инструментов (vLLM: --enable-auto-tool-choice "
              "--tool-call-parser qwen3_coder или hermes; llama.cpp: --jinja). Ответ модели:\n" + str(r.content)[:500])


if __name__ == "__main__":
    main()
