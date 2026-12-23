"""Модель и эмбеддинги. Создаются один раз на процесс.

LLM_PROVIDER=gigachat — GigaChat по API (нужен GIGACHAT_CREDENTIALS)
LLM_PROVIDER=ollama   — локальная модель через Ollama (OLLAMA_MODEL, по умолчанию qwen3.8:27b)
"""
from functools import lru_cache

from . import config


def model_name() -> str:
    return {"ollama": config.OLLAMA_MODEL, "openai": config.OPENAI_MODEL}.get(config.LLM_PROVIDER, config.GIGACHAT_MODEL)


def _openai_base_url(url: str) -> str:
    url = url.strip().rstrip("/")
    for tail in ("/chat/completions", "/completions"):
        if url.endswith(tail):
            url = url[: -len(tail)]
    return url


@lru_cache(maxsize=1)
def get_llm():
    if config.LLM_PROVIDER == "openai":
        if not (config.OPENAI_BASE_URL and config.OPENAI_API_KEY):
            raise RuntimeError("Задайте OPENAI_BASE_URL и OPENAI_API_KEY в .env")
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            base_url=_openai_base_url(config.OPENAI_BASE_URL),
            api_key=config.OPENAI_API_KEY,
            model=config.OPENAI_MODEL,
            temperature=0.1,
            timeout=90,        # зависший запрос обрываем и повторяем, а не ждём полчаса
            max_retries=3,
            # Qwen3.x по умолчанию «думает» перед ответом: медленно и дорого по токенам.
            # Сервера на vLLM / SGLang / llama.cpp понимают этот флаг; остальные его игнорируют.
            extra_body={"chat_template_kwargs": {"enable_thinking": config.OPENAI_THINKING}},
        )
    if config.LLM_PROVIDER == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(
            model=config.OLLAMA_MODEL,
            base_url=config.OLLAMA_BASE_URL,
            temperature=0.1,
            num_ctx=config.OLLAMA_NUM_CTX,
            reasoning=False,   # без «размышлений»: быстрее и меньше токенов; ответ без <think>
        )
    if not config.GIGACHAT_CREDENTIALS:
        raise RuntimeError("Нет ключа: задайте GIGACHAT_CREDENTIALS в .env или LLM_PROVIDER=ollama")
    from langchain_gigachat.chat_models import GigaChat
    return GigaChat(
        credentials=config.GIGACHAT_CREDENTIALS,
        scope=config.GIGACHAT_SCOPE,
        model=config.GIGACHAT_MODEL,
        verify_ssl_certs=config.GIGACHAT_VERIFY_SSL,
        timeout=120,
        temperature=0.1,
    )


@lru_cache(maxsize=1)
def get_embedder():
    """None — эмбеддингов нет, поиск работает только на BM25."""
    if config.LLM_PROVIDER == "openai":
        return None   # у сервера друга только чат-модель — поиск на BM25
    if config.LLM_PROVIDER == "ollama":
        if not config.OLLAMA_EMBED_MODEL:
            return None
        from langchain_ollama import OllamaEmbeddings
        return OllamaEmbeddings(model=config.OLLAMA_EMBED_MODEL, base_url=config.OLLAMA_BASE_URL)
    if not config.GIGACHAT_CREDENTIALS:
        return None
    from langchain_gigachat import GigaChatEmbeddings
    return GigaChatEmbeddings(
        credentials=config.GIGACHAT_CREDENTIALS,
        scope=config.GIGACHAT_SCOPE,
        verify_ssl_certs=config.GIGACHAT_VERIFY_SSL,
    )
