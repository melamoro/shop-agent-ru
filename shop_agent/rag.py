"""Гибридный поиск по rules.md и courses.md: BM25 + эмбеддинги GigaChat, слияние через RRF.

Корпус маленький (~17 разделов), поэтому вместо FAISS/Qdrant — numpy-косинус в памяти.
Индекс строится один раз на процесс (get_rag кэширован), эмбеддинги разделов
кэшируются на диск в indexes/ — повторный запуск не ходит в API за ними.

python -m shop_agent.rag "сколько идёт возврат"   # проверить поиск
"""
import hashlib
import json
import re
import sys
from functools import lru_cache

import numpy as np
from rank_bm25 import BM25Okapi

from . import config

try:
    import snowballstemmer
    _stem = snowballstemmer.stemmer("russian").stemWord
except ImportError:  # без стемминга BM25 хуже, но работает
    _stem = lambda w: w  # noqa: E731

_WORD = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)
_STOP = set("и в во не на с со по к ко о об от до за из у же а но или что как это для то все его её их мы вы он она они ли бы".split())


def tokenize(text: str) -> list[str]:
    return [_stem(w) for w in (t.lower().replace("ё", "е") for t in _WORD.findall(text)) if w not in _STOP]


def load_chunks() -> list[dict]:
    """Один раздел «## ...» = один чанк. Заголовок раздела добавляем в текст — так поиск находит курс по названию."""
    chunks = []
    for path in config.DOCS:
        text = path.read_text(encoding="utf-8")
        doc_title = text.splitlines()[0].lstrip("# ").strip()
        for part in re.split(r"\n(?=## )", text):
            if not part.startswith("## "):
                continue
            head, _, body = part.partition("\n")
            section = head.lstrip("# ").strip()
            chunks.append({"source": path.name, "section": section,
                           "text": f"{doc_title}. {section}\n{body.strip()}"})
    return chunks


class HybridRAG:
    def __init__(self, embedder=None, rrf_k: int = 60):
        self.chunks = load_chunks()
        self.bm25 = BM25Okapi([tokenize(c["text"]) for c in self.chunks])
        self.embedder = embedder
        self.rrf_k = rrf_k
        self.emb = self._load_embeddings() if embedder is not None else None

    def _load_embeddings(self):
        key = hashlib.md5(json.dumps([c["text"] for c in self.chunks], ensure_ascii=False).encode()).hexdigest()[:12]
        path = config.INDEX_DIR / f"emb_{key}.npy"
        if path.exists():
            return np.load(path)
        try:
            vecs = np.array(self.embedder.embed_documents([c["text"] for c in self.chunks]), dtype=np.float32)
        except Exception as e:  # нет сети / ключа — работаем только на BM25
            print(f"[rag] эмбеддинги недоступны ({e}); только BM25", file=sys.stderr)
            return None
        vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
        config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
        np.save(path, vecs)
        return vecs

    @lru_cache(maxsize=256)
    def _embed_query(self, q: str):
        v = np.array(self.embedder.embed_query(q), dtype=np.float32)
        return v / (np.linalg.norm(v) + 1e-9)

    def search(self, query: str, k: int = 3) -> list[dict]:
        rankings = [np.argsort(-self.bm25.get_scores(tokenize(query)))]
        if self.emb is not None:
            try:
                rankings.append(np.argsort(-(self.emb @ self._embed_query(query))))
            except Exception as e:
                print(f"[rag] эмбеддинг запроса не получился ({e}); только BM25", file=sys.stderr)
        scores = np.zeros(len(self.chunks))
        for ranking in rankings:            # Reciprocal Rank Fusion
            for rank, idx in enumerate(ranking):
                scores[idx] += 1.0 / (self.rrf_k + rank + 1)
        return [self.chunks[i] for i in np.argsort(-scores)[:k]]


@lru_cache(maxsize=1)
def get_rag(use_embeddings: bool = True) -> HybridRAG:
    embedder = None
    if use_embeddings and config.GIGACHAT_CREDENTIALS:
        from .llm import get_embedder
        embedder = get_embedder()
    return HybridRAG(embedder)


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "сколько идут деньги при возврате"
    for h in get_rag().search(q):
        print(f"--- {h['source']} / {h['section']}\n{h['text']}\n")
