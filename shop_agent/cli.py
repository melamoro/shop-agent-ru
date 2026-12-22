"""Чат в терминале.  python -m shop_agent.cli"""
from .agent import make_agent
from .tracing import Tracer


def main():
    tracer = Tracer()
    agent = make_agent(tracer=tracer)
    print(f"Агент поддержки. Пустая строка — выход. Трейс: {tracer.path}\n")
    while True:
        text = input("Вы: ").strip()
        if not text:
            break
        res = agent.chat(text)
        while res.status == "awaiting_confirmation":
            ans = input(f"[Оператор] {res.text} Подтвердить? (y/n): ").strip().lower()
            res = agent.resolve(ans in ("y", "yes", "д", "да"))
        print(f"Агент: {res.text}\n   ({res.steps} шагов, {res.tokens} токенов, {res.seconds} с)\n")


if __name__ == "__main__":
    main()
