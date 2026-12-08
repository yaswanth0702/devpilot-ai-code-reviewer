"""Optional local embedding retrieval with BM25 reciprocal rank fusion.

No hosted embedding API is required. A pre-downloaded model is explicitly
configured and vectors may be cached in a private Redis instance.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import threading
from functools import lru_cache

from .repo import CodeSearchIndex

log = logging.getLogger(__name__)
_model_lock = threading.Lock()


@lru_cache(maxsize=2)
def _model(path):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(path, local_files_only=True)


def _dot(a, b):
    return sum(x*y for x,y in zip(a,b))


def _normalized(a):
    norm = math.sqrt(_dot(a,a)) or 1
    return [float(x/norm) for x in a]


class LocalEmbeddings:
    def __init__(self, path):
        self.path = path
        self.cache = None
        if os.getenv("DEVPILOT_REDIS_URL"):
            try:
                import redis
                self.cache = redis.Redis.from_url(os.environ["DEVPILOT_REDIS_URL"],
                                                  socket_timeout=1, socket_connect_timeout=1)
            except Exception:
                log.warning("Redis embedding cache unavailable")

    def encode(self, texts):
        results = [None] * len(texts)
        keys = ["devpilot:embedding:" + hashlib.sha256((self.path+"\x00"+t).encode()).hexdigest() for t in texts]
        if self.cache:
            try:
                results = [json.loads(v) if v else None for v in self.cache.mget(keys)]
            except Exception:
                log.warning("Embedding cache read failed")
        missing = [i for i,v in enumerate(results) if not v]
        if missing:
            with _model_lock:
                vectors = _model(self.path).encode([texts[i] for i in missing], normalize_embeddings=True)
            for i,vector in zip(missing,vectors):
                results[i] = [float(v) for v in vector]
                if self.cache:
                    try:
                        self.cache.setex(keys[i], 86400, json.dumps(results[i]))
                    except Exception:
                        log.warning("Embedding cache write failed")
        return results


class HybridIndex:
    def __init__(self, files, embedder, window=30):
        self.lexical = CodeSearchIndex(files, window=window)
        self.regions = []
        for path,text in files.items():
            lines = text.splitlines()
            for start in range(0,max(len(lines),1),window):
                chunk = lines[start:start+window]
                self.regions.append((path,start+1,start+len(chunk), "\n".join(chunk)))
        self.embedder = embedder
        self.vectors = [_normalized(v) for v in embedder.encode([r[3] for r in self.regions])] if self.regions else []

    def search(self, query, k=5):
        lexical = self.lexical.search(query, k=max(20,k*3))
        if not self.vectors or not query.strip():
            return lexical[:k]
        try:
            q = _normalized(self.embedder.encode([query])[0])
            semantic = sorted(range(len(self.regions)), key=lambda i:-_dot(q,self.vectors[i]))[:max(20,k*3)]
        except Exception:
            log.warning("Semantic query failed; falling back to BM25")
            return lexical[:k]
        scores = {}
        for rank,(path,start,end,_) in enumerate(lexical,1):
            scores[(path,start,end)] = 1/(60+rank)
        for rank,i in enumerate(semantic,1):
            key = self.regions[i][:3]
            scores[key] = scores.get(key,0)+1/(60+rank)
        return [(*key, score) for key,score in sorted(scores.items(),key=lambda x:(-x[1],x[0]))[:k]]


def build_index(files):
    if os.getenv("DEVPILOT_HYBRID_RETRIEVAL", "false").lower() == "true":
        try:
            path = os.environ["DEVPILOT_EMBEDDING_MODEL"]
            return HybridIndex(files, LocalEmbeddings(path))
        except Exception:
            log.warning("Hybrid indexing unavailable; using BM25")
    return CodeSearchIndex(files)
