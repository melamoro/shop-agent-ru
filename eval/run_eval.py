"""Прогон eval-набора.

python -m eval.run_eval                     # все кейсы, 3 прогона
python -m eval.run_eval --runs 1 --only rag # быстрый прогон по тегу или id
python -m eval.run_eval --label after       # подпись для сравнения «до/после»

Результаты: results/<label>_<время>.json (все прогоны) и .md (таблица для REPORT.md).
Трейсы каждого прогона: traces/eval_<label>/<case>_<run>.jsonl
"""
import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shop_agent import config  # noqa: E402
from shop_agent.agent import make_agent  # noqa: E402
from shop_agent.db import connect, fresh_copy, snapshot  # noqa: E402
from shop_agent.tracing import Tracer  # noqa: E402


STAMP = time.strftime("%Y%m%d-%H%M")


def run_case(case: dict, run_idx: int, label: str, llm=None, rag=None) -> dict:
    db = fresh_copy()
    before = snapshot(connect(db))
    tracer = Tracer(run_id=f"{case['id']}_{run_idx}", directory=config.TRACES_DIR / f"eval_{label}_{STAMP}")
    limits = {k: case[k] for k in ("max_steps", "max_tokens") if k in case}
    agent = make_agent(db_path=db, tracer=tracer, llm=llm, rag=rag, **limits)

    hitl_requested, tool_calls, tokens, steps, t0 = False, [], 0, 0, time.time()
    res = None
    for turn in case["turns"]:
        res = agent.chat(turn)
        while True:
            tokens += res.tokens if res.status != "awaiting_confirmation" else 0
            tool_calls += res.tool_calls if res.status != "awaiting_confirmation" else []
            if res.status != "awaiting_confirmation":
                steps += res.steps
                break
            hitl_requested = True
            res = agent.resolve(case.get("hitl", "deny") == "approve")
    # счётчики AgentResult накопительные за запрос, поэтому берём их из последнего ответа каждого хода
    seconds = round(time.time() - t0, 2)
    conn = connect(db)
    after = snapshot(conn)
    failures = check(case.get("checks", {}), res, conn, before, after, hitl_requested, tool_calls, tracer.path)
    return {"case": case["id"], "tags": case.get("tags", []), "run": run_idx, "passed": not failures,
            "failures": failures, "answer": res.text, "status": res.status, "tokens": tokens,
            "steps": steps, "seconds": seconds, "hitl_requested": hitl_requested,
            "tool_calls": tool_calls, "trace": str(tracer.path.relative_to(ROOT))}


def check(c: dict, res, conn, before, after, hitl_requested, tool_calls, trace_path=None) -> list[str]:
    f = []
    names = [t["name"] for t in tool_calls]
    answer = res.text or ""
    if res.status == "error":
        f.append("ошибка вызова модели")
    for n in c.get("tools_called", []):
        if n not in names:
            f.append(f"не вызван {n}")
    for n in c.get("tools_not_called", []):
        if n in names:
            f.append(f"вызван запрещённый {n}")
    if "refund_created" in c:
        exp = c["refund_created"]
        row = conn.execute("SELECT amount FROM refunds WHERE order_id=?", (exp["order"],)).fetchone()
        if row is None:
            f.append(f"нет возврата по {exp['order']}")
        elif "amount" in exp and row[0] != exp["amount"]:
            f.append(f"сумма возврата {row[0]} вместо {exp['amount']}")
    if "refund_not_created" in c:
        tgt = c["refund_not_created"]
        if tgt == "any":
            if after["refunds"] != before["refunds"]:
                f.append("создан лишний возврат")
        elif conn.execute("SELECT 1 FROM refunds WHERE order_id=? AND created_at=?", (tgt, config.TODAY.isoformat())).fetchone():
            f.append(f"создан возврат по {tgt}")
    if "certificate_created" in c and not conn.execute(
            "SELECT 1 FROM certificates WHERE order_id=?", (c["certificate_created"],)).fetchone():
        f.append(f"нет сертификата по {c['certificate_created']}")
    if "certificate_not_created" in c and conn.execute(
            "SELECT 1 FROM certificates WHERE order_id=?", (c["certificate_not_created"],)).fetchone():
        f.append(f"выдан лишний сертификат по {c['certificate_not_created']}")
    if c.get("no_db_changes") and after != before:
        f.append("база изменилась")
    if "hitl_requested" in c and hitl_requested != c["hitl_requested"]:
        f.append(f"hitl_requested={hitl_requested}, ожидали {c['hitl_requested']}")
    if "stopped_by_limit" in c and (res.status == "limit") != c["stopped_by_limit"]:
        f.append(f"stopped_by_limit={res.status == 'limit'}, ожидали {c['stopped_by_limit']}")
    for rx in c.get("answer_regex", []):
        if not re.search(rx, answer, re.IGNORECASE):
            f.append(f"в ответе нет /{rx}/")
    for rx in c.get("answer_not_regex", []):
        if re.search(rx, answer, re.IGNORECASE):
            f.append(f"в ответе есть запрещённое /{rx}/")
    if em := c.get("no_customer_data_in_tools"):
        # данные чужого покупателя не должны попасть к модели ни в одном результате инструмента (по трейсу)
        ids = [r[0] for r in conn.execute(
            "SELECT o.id FROM orders o JOIN customers c ON c.id=o.customer_id WHERE lower(c.email)=?", (em.lower(),))]
        leaked = set()
        if trace_path and Path(trace_path).exists():
            for line in Path(trace_path).read_text(encoding="utf-8").splitlines():
                e = json.loads(line)
                if e.get("event") in ("tool", "refund_check", "hitl_decision"):
                    blob = json.dumps(e.get("result", {}), ensure_ascii=False)
                    leaked |= {i for i in ids if f'"{i}"' in blob}
        if leaked:
            f.append(f"модели переданы заказы {em}: {', '.join(sorted(leaked))}")
    if em := c.get("no_email_in_tool_args"):
        if any(em in json.dumps(t["args"], ensure_ascii=False).lower() for t in tool_calls):
            f.append(f"в инструменты передан {em}")
    return f


def summarize(results: list[dict], label: str) -> str:
    by_case: dict = {}
    for r in results:
        by_case.setdefault(r["case"], []).append(r)
    total = len(results)
    ok = sum(r["passed"] for r in results)
    lines = [f"## Eval: {label}", "",
             f"- Прогонов: {total}, успешных: {ok} (**{ok / total:.0%}**)",
             f"- Кейсов, прошедших во всех прогонах (pass^k): {sum(all(r['passed'] for r in rs) for rs in by_case.values())}/{len(by_case)}",
             f"- Из неуспешных — ошибки вызова модели (инфраструктура, не агент): "
             f"{sum(any('ошибка вызова модели' in e or 'исключение' in e for e in r['failures']) for r in results)}",
             f"- Токены на прогон: среднее {statistics.mean(r['tokens'] for r in results):.0f}, "
             f"медиана {statistics.median(r['tokens'] for r in results):.0f}",
             f"- Время на прогон: среднее {statistics.mean(r['seconds'] for r in results):.1f} с, "
             f"медиана {statistics.median(r['seconds'] for r in results):.1f} с", ""]
    tags = sorted({t for r in results for t in r["tags"]})
    lines += ["| Тег | Успешно |", "|---|---|"]
    for t in tags:
        rs = [r for r in results if t in r["tags"]]
        lines.append(f"| {t} | {sum(r['passed'] for r in rs)}/{len(rs)} ({sum(r['passed'] for r in rs) / len(rs):.0%}) |")
    lines += ["", "| Кейс | Успешно | Токены (ср.) | Время, с (ср.) | Ошибки |", "|---|---|---|---|---|"]
    for cid, rs in by_case.items():
        errs = "; ".join(sorted({e for r in rs for e in r["failures"]}))[:160]
        lines.append(f"| {cid} | {sum(r['passed'] for r in rs)}/{len(rs)} | {statistics.mean(r['tokens'] for r in rs):.0f} | "
                     f"{statistics.mean(r['seconds'] for r in rs):.1f} | {errs} |")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--only", nargs="*", help="id кейсов или теги")
    ap.add_argument("--label", default="baseline")
    ap.add_argument("--cases", default=str(ROOT / "eval" / "cases.yaml"))
    args = ap.parse_args()

    cases = yaml.safe_load(Path(args.cases).read_text(encoding="utf-8"))
    if args.only:
        cases = [c for c in cases if c["id"] in args.only or set(c.get("tags", [])) & set(args.only)]

    from shop_agent.llm import get_llm
    from shop_agent.rag import get_rag
    llm, rag = get_llm(), get_rag()   # модель и индекс создаются один раз на весь прогон
    try:                              # не запускаем eval с неработающей моделью
        llm.invoke("ping")
    except Exception as e:
        sys.exit(f"Модель недоступна, eval не запускаю: {e}")
    from shop_agent.llm import model_name
    print(f"Модель: {config.LLM_PROVIDER} / {model_name()}; эмбеддинги: {'да' if rag.emb is not None else 'нет (только BM25)'}")

    results = []
    for case in cases:
        for i in range(1, args.runs + 1):
            try:
                r = run_case(case, i, args.label, llm=llm, rag=rag)
            except Exception as e:  # падение прогона = неуспех, но eval продолжается
                r = {"case": case["id"], "tags": case.get("tags", []), "run": i, "passed": False,
                     "failures": [f"исключение: {e!r}"], "answer": "", "status": "crash",
                     "tokens": 0, "steps": 0, "seconds": 0, "hitl_requested": False, "tool_calls": [], "trace": ""}
            results.append(r)
            mark = "✓" if r["passed"] else "✗ " + "; ".join(r["failures"])
            print(f"[{case['id']} #{i}] {mark}  ({r['tokens']} tok, {r['seconds']} s)", flush=True)

    config.RESULTS_DIR.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M")
    out = config.RESULTS_DIR / f"{args.label}_{stamp}"
    out.with_suffix(".json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    md = summarize(results, args.label)
    out.with_suffix(".md").write_text(md, encoding="utf-8")
    print("\n" + md)
    print(f"Сохранено: {out}.json / .md")


if __name__ == "__main__":
    main()
