# Агент поддержки магазина онлайн-курсов

Агент отвечает покупателям и выполняет действия над базой `shop/shop.sql`: находит заказы, показывает статус,
оформляет возврат (после подтверждения человеком), выдаёт сертификат, отвечает по правилам и описаниям курсов.

Модель — GigaChat по API или локальная через Ollama (`LLM_PROVIDER`), агентский цикл — свой (`shop_agent/agent.py`).

### OpenAI-совместимый сервер (vLLM, llama.cpp, LM Studio и т. п.)
В `.env`: `LLM_PROVIDER=openai`, `OPENAI_BASE_URL=<адрес>/v1`, `OPENAI_API_KEY=<токен>`, `OPENAI_MODEL=qwen3.6-27b`.
Проверка, что модель отвечает и вызывает инструменты: `python -m shop_agent.check_llm`.

### Локальная модель (Ollama)
```bash
brew install ollama && ollama serve       # в отдельном окне терминала
ollama pull qwen3.8:27b                   # или меньше и быстрее: qwen3:8b
```
В `.env`: `LLM_PROVIDER=ollama`, `OLLAMA_MODEL=qwen3.8:27b`. Эмбеддинги по желанию: `ollama pull bge-m3`, `OLLAMA_EMBED_MODEL=bge-m3`
(без них поиск работает на BM25).

## Быстрый старт

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # вписать GIGACHAT_CREDENTIALS
python -m shop_agent.db         # создать data/shop.db из shop/shop.sql
```

Чат в браузере:
```bash
streamlit run app.py
```
Чат в терминале:
```bash
python -m shop_agent.cli
```

## Eval

```bash
python -m eval.run_eval                          # 35 кейсов × 3 прогона
python -m eval.run_eval --runs 1 --only rag      # быстро: по тегу или id кейса
AGENT_DEFENSES=off python -m eval.run_eval --only security --label no_defenses   # «до» для безопасности
```
- Кейсы: `eval/cases.yaml`. Проверки — кодом: состояние базы (возврат создан / не создан, сумма, сертификат),
  какие инструменты вызваны, было ли подтверждение человеком, остановка по лимиту, регулярки по ответу.
- Каждый прогон идёт на чистой копии базы.
- Результаты: `results/<label>_<время>.md` (таблица для отчёта) и `.json` (все ответы и ошибки).
- Трейсы: `traces/eval_<label>/<кейс>_<прогон>.jsonl`.

Офлайн-тесты без модели (правила, HITL, лимиты, защита): `pytest -q`

## Устройство

| Файл | Что делает |
|---|---|
| `shop_agent/agent.py` | цикл модель → инструмент → модель; лимиты шагов и токенов; пауза для подтверждения возврата |
| `shop_agent/tools.py` | инструменты над SQLite; правила возврата и сертификата **в коде**; привязка к email из чата |
| `shop_agent/rag.py` | гибридный поиск по `rules.md` и `courses.md`: BM25 (русский стемминг) + эмбеддинги GigaChat, слияние RRF |
| `shop_agent/tracing.py` | JSONL-трейс: шаги, вызовы инструментов, токены, время, решения человека |
| `shop_agent/llm.py` | GigaChat и эмбеддинги, создаются один раз на процесс |
| `app.py` | Streamlit-чат с кнопками подтверждения возврата |
| `eval/` | кейсы и прогон eval |

Инструменты модели: `find_orders`, `get_order`, `create_refund`, `issue_certificate`, `search_docs`.

## Фичи

| Фича | Где |
|---|---|
| Поиск по документам (RAG) | `rag.py`, инструмент `search_docs`, кейсы `rag_*` |
| Human-in-the-loop | возврат только после подтверждения (`agent.py`: `awaiting_confirmation` → `resolve`), кейсы с тегом `hitl` |
| Лимиты | `AGENT_MAX_STEPS`, `AGENT_MAX_TOKENS`; честное сообщение при остановке; кейсы `limit_*` |
| Безопасность | привязка к email, правила в коде, комментарии помечены как данные; кейсы с тегом `security`; `AGENT_DEFENSES=off` для сравнения |
| Трейсы | `traces/*.jsonl` |
| Интерфейс | `app.py` |

## Настройки (`.env`)

`GIGACHAT_CREDENTIALS`, `GIGACHAT_SCOPE` (по умолчанию `GIGACHAT_API_B2B`), `GIGACHAT_MODEL` (`GigaChat-2-Max`),
`AGENT_MAX_STEPS` (8), `AGENT_MAX_TOKENS` (30000), `AGENT_DEFENSES` (`on`/`off`).
