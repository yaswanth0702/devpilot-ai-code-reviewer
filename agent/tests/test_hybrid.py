from devpilot_agent.hybrid import HybridIndex, build_index
from devpilot_agent.repo import CodeSearchIndex


class FakeEmbedding:
    def encode(self, texts):
        return [[1.0,0.0] if ("auth" in s or "identity" in s) else [0.0,1.0] for s in texts]


def test_hybrid_semantic_match():
    index = HybridIndex({"identity.py":"def verify_identity(): pass", "math.py":"def add(a,b): return a+b"}, FakeEmbedding())
    assert index.search("auth", 1)[0][0] == "identity.py"


def test_default_remains_bm25(monkeypatch):
    monkeypatch.delenv("DEVPILOT_HYBRID_RETRIEVAL", raising=False)
    assert isinstance(build_index({"a.py":"def run(): pass"}), CodeSearchIndex)
