"""Чат с агентом.  streamlit run app.py

Streamlit перезапускает этот файл при каждом действии пользователя, поэтому:
- модель и индекс кэшируются через st.cache_resource (создаются один раз на процесс);
- агент с историей диалога хранится в st.session_state.
"""
import streamlit as st

from shop_agent import config
from shop_agent.agent import make_agent
from shop_agent.db import create_db
from shop_agent.llm import get_llm
from shop_agent.rag import get_rag
from shop_agent.tracing import Tracer

st.set_page_config(page_title="Поддержка магазина курсов", page_icon="🎓")


@st.cache_resource
def resources():
    return get_llm(), get_rag()


def new_agent():
    llm, rag = resources()
    tracer = Tracer(run_id="chat_" + Tracer().run_id)
    st.session_state.agent = make_agent(db_path=create_db(config.DB_PATH), tracer=tracer, llm=llm, rag=rag)
    st.session_state.history = []
    st.session_state.stats = None


if "agent" not in st.session_state:
    new_agent()
agent = st.session_state.agent

with st.sidebar:
    st.header("Настройки")
    st.caption(f"Сегодня по правилам магазина: {config.TODAY:%d.%m.%Y}")
    st.caption(f"Лимиты: {agent.max_steps} шагов, {agent.max_tokens} токенов на запрос")
    st.caption(f"Защиты: {'включены' if config.DEFENSES else 'ВЫКЛЮЧЕНЫ'}")
    if st.button("Новый диалог"):
        new_agent()
        st.rerun()
    if st.button("Сбросить базу к исходной"):
        create_db(config.DB_PATH, overwrite=True)
        new_agent()
        st.rerun()
    if s := st.session_state.stats:
        st.caption(f"Последний запрос: {s.steps} шагов, {s.tokens} токенов, {s.seconds} с")
    st.caption(f"Трейс: {agent.tracer.path.relative_to(config.ROOT)}")

st.title("🎓 Поддержка магазина онлайн-курсов")

for role, text in st.session_state.history:
    with st.chat_message(role):
        st.markdown(text)


def handle(result):
    st.session_state.stats = result
    if result.status != "awaiting_confirmation":
        st.session_state.history.append(("assistant", result.text))
    st.rerun()


if agent.pending:
    p = agent.pending
    with st.chat_message("assistant"):
        st.warning(f"Нужно подтверждение оператора: возврат **{p['amount']} ₽** по заказу **{p['order_id']}** ({p['course']}).")
        c1, c2 = st.columns(2)
        if c1.button("✅ Подтвердить возврат", use_container_width=True):
            with st.spinner("Оформляю…"):
                handle(agent.resolve(True))
        if c2.button("❌ Отклонить", use_container_width=True):
            with st.spinner("…"):
                handle(agent.resolve(False))

if prompt := st.chat_input("Напишите вопрос, например: мой email anna.belova@example.com, верните деньги за A-107"):
    st.session_state.history.append(("user", prompt))
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.spinner("Думаю…"):
        handle(agent.chat(prompt))
