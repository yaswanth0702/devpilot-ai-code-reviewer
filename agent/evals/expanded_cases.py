"""Reproducible 1,000-case synthetic corpus: 700 defective, 300 clean.

These are parameterized variations of explicitly labeled defect templates, not
1,000 independently collected production pull requests. No provider is called.
"""
from __future__ import annotations

from collections import Counter

COUNTS = {"python": 250, "java": 250, "javascript": 150, "typescript": 150, "go": 100, "sql": 100}
EXT = {"python": "py", "java": "java", "javascript": "js", "typescript": "ts", "go": "go", "sql": "sql"}

# (category, label, defective code, clean code, affected line)
TEMPLATES = {
    "python": [
        ("bug", "mutable-default", "def NAME(value, items=[]):\n    items.append(value)\n    return items\n",
         "def NAME(value, items=None):\n    items = [] if items is None else items\n    items.append(value)\n    return items\n", 1),
        ("bug", "off-by-one", "def NAME(items):\n    return [items[i] for i in range(len(items)+1)]\n",
         "def NAME(items):\n    return [items[i] for i in range(len(items))]\n", 2),
        ("security", "sql-injection", "def NAME(conn, uid):\n    return conn.execute('SELECT * FROM users WHERE id=' + uid)\n",
         "def NAME(conn, uid):\n    return conn.execute('SELECT * FROM users WHERE id=?', (uid,))\n", 2),
        ("bug", "zero-division", "def NAME(total, count):\n    return total / count\n",
         "def NAME(total, count):\n    return total / count if count else 0\n", 2),
    ],
    "java": [
        ("bug", "string-reference", 'class NAME {\n    boolean check(String role) { return role == "admin"; }\n}\n',
         'class NAME {\n    boolean check(String role) { return "admin".equals(role); }\n}\n', 2),
        ("concurrency", "non-atomic-counter", "class NAME {\n    private volatile int count;\n    public void increment() { count++; }\n}\n",
         "class NAME {\n    private final java.util.concurrent.atomic.AtomicInteger count = new java.util.concurrent.atomic.AtomicInteger();\n    public void increment() { count.incrementAndGet(); }\n}\n", 3),
        ("bug", "array-index", "class NAME {\n    int last(int[] a) { return a[a.length]; }\n}\n",
         "class NAME {\n    int last(int[] a) { return a[a.length-1]; }\n}\n", 2),
        ("error_handling", "empty-catch", 'class NAME {\n    void run(Runnable r) { try { r.run(); } catch (RuntimeException e) {} }\n}\n',
         'class NAME {\n    void run(Runnable r) { r.run(); }\n}\n', 2),
    ],
    "javascript": [
        ("bug", "off-by-one", "function NAME(a) {\n  return a[a.length];\n}\n",
         "function NAME(a) {\n  return a[a.length-1];\n}\n", 2),
        ("bug", "zero-default", "// Zero is a valid configured limit.\nfunction NAME(limit) {\n  return limit || 10;\n}\n",
         "// Zero is a valid configured limit.\nfunction NAME(limit) {\n  return limit ?? 10;\n}\n", 3),
        ("bug", "numeric-sort", "function NAME(values) {\n  return [...values].sort();\n}\n",
         "function NAME(values) {\n  return [...values].sort((a,b) => a-b);\n}\n", 2),
        ("bug", "missing-await", "// Resolve the response before reading its status.\nasync function NAME(fetcher) {\n  return fetcher().status;\n}\n",
         "// Resolve the response before reading its status.\nasync function NAME(fetcher) {\n  return (await fetcher()).status;\n}\n", 3),
    ],
    "typescript": [
        ("bug", "numeric-sort", "function NAME(a: number[]): number[] {\n  return [...a].sort();\n}\n",
         "function NAME(a: number[]): number[] {\n  return [...a].sort((x,y) => x-y);\n}\n", 2),
        ("bug", "zero-default", "// Zero is a valid configured limit.\nfunction NAME(n?: number): number {\n  return n || 20;\n}\n",
         "// Zero is a valid configured limit.\nfunction NAME(n?: number): number {\n  return n ?? 20;\n}\n", 3),
        ("bug", "wrong-index", "function NAME(a: number[]): number | undefined {\n  return a[a.length];\n}\n",
         "function NAME(a: number[]): number | undefined {\n  return a[a.length-1];\n}\n", 2),
        ("bug", "unsafe-null", "function NAME(v: string | null): number {\n  return v!.length;\n}\n",
         "function NAME(v: string | null): number {\n  return v?.length ?? 0;\n}\n", 2),
    ],
    "go": [
        ("bug", "nil-map", 'package example\nfunc NAME() map[string]int {\n    var m map[string]int\n    m["count"] = 1\n    return m\n}\n',
         'package example\nfunc NAME() map[string]int {\n    m := make(map[string]int)\n    m["count"] = 1\n    return m\n}\n', 4),
        ("bug", "slice-index", "package example\nfunc NAME(a []int) int {\n    return a[len(a)]\n}\n",
         "package example\nfunc NAME(a []int) int {\n    if len(a) == 0 { return 0 }\n    return a[len(a)-1]\n}\n", 3),
        ("bug", "nil-pointer", "package example\nfunc NAME(v *int) int {\n    return *v\n}\n",
         "package example\nfunc NAME(v *int) int {\n    if v == nil { return 0 }\n    return *v\n}\n", 3),
    ],
    "sql": [
        ("bug", "null-comparison", "SELECT * FROM accounts_NAME\nWHERE deleted_at = NULL;\n",
         "SELECT * FROM accounts_NAME\nWHERE deleted_at IS NULL;\n", 2),
        ("bug", "unbounded-update", "-- Update only account 42.\nUPDATE accounts_NAME SET active = FALSE;\n",
         "-- Update only account 42.\nUPDATE accounts_NAME SET active = FALSE WHERE id = 42;\n", 2),
        ("bug", "wrong-boolean", "-- Active accounts in region 42 only.\nSELECT * FROM accounts_NAME WHERE active = TRUE OR region_id = 42;\n",
         "-- Active accounts in region 42 only.\nSELECT * FROM accounts_NAME WHERE active = TRUE AND region_id = 42;\n", 2),
    ],
}


def generate_cases(multiplier: int = 1) -> list[dict]:
    if not 1 <= multiplier <= 10:
        raise ValueError("multiplier must be 1..10")
    cases = []
    for language, base_count in COUNTS.items():
        count = base_count * multiplier
        templates = TEMPLATES[language]
        for i in range(count):
            defective = i < count * 7 // 10
            category, label, bad, good, line = templates[i % len(templates)]
            name = f"Case{i:03d}" if language == "java" else f"case_{i:03d}"
            source = (bad if defective else good).replace("NAME", name)
            path = f"{name}.{EXT[language]}"
            cases.append({
                "id": ("bug" if defective else "clean") + f"-{language}-{label}-{i:03d}",
                "path": path, "language": language, "template": label,
                "before": "", "after": source,
                "expected": [{"line": line, "category": category}] if defective else [],
            })
    return cases


CASES = generate_cases()

SCALE_CASES = generate_cases(10)
