"""Модель и эмбеддинги GigaChat. Создаются один раз на процесс."""
from functools import lru_cache

from . import config


def _check_key():
    if not config.GIGACHAT_CREDENTIALS:
        raise RuntimeError("Нет ключа: задайте GIGACHAT_CREDENTIALS в .env (см. .env.example)")


@lru_cache(maxsize=1)
def get_llm():
    _check_key()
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
    _check_key()
    from langchain_gigachat import GigaChatEmbeddings
    return GigaChatEmbeddings(
        credentials=config.GIGACHAT_CREDENTIALS,
        scope=config.GIGACHAT_SCOPE,
        verify_ssl_certs=config.GIGACHAT_VERIFY_SSL,
    )
