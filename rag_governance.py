# -*- coding: utf-8 -*-
"""RAG 检索失效治理算子包（规则版，纯标准库零依赖）。

来源归属：算子化自体系自有白皮书《RAG 垂直领域检索失效 · 全链路适配治理白皮书》V1.0
（2026-10 发布，https://www.huodouai.com/whitepaper/rag-whitepaper.html ，2026-12 并入本仓）。
核心主张：检索失效是「分词→召回→精排→生成→校验」的集体失配；可靠不靠提示词。

诚实边界：词典扩展/消歧/术语比对均为规则版，非模型级语义能力；
Dense 向量召回与 Cross-Encoder 精排仅留接口占位（第二圈），不伪造召回质量。

九项算子（第一圈）：
  1 DomainLexicon        行业词典查询扩展（同义/缩写归一＋专名最大匹配保护）
  2 rrf_fuse             RRF 倒数排名融合（多路去重，Dense 路留占位）
  3 BM25Index            Sparse 召回打分（倒排＋BM25 规则版）
  4 entity_hard_filter   实体硬过滤（核心实体不命中即丢弃）
  5 soft_rerank          规则版软重排（实体命中数×置信度）
  6 DisambiguationStore  领域消歧库（多义词→行业标签→候选过滤）
  7 CitationGuard        生成校验护栏（强制引用＋术语比对规则版）
  8 GovernanceMonitor    监控与降级（三指标＋降级状态机）
  9 PROFILES/select_profile  三档选型器（快速/标准/深度）
"""

import argparse
import json
import math
import os
import re
import sys
from collections import Counter

__version__ = "0.2.0"

# ---------------------------------------------------------------- 算子 1


class DomainLexicon:
    """行业词典：同义词/缩写归一＋专名最大匹配分词保护。"""

    def __init__(self, synonyms=None, proper_nouns=None):
        # synonyms: {标准词: [变体...]}；proper_nouns: 专名列表（最长优先匹配）
        self._syn = {}
        self._std = set()  # 显式记录标准词（词典定义侧的键）
        for std, variants in (synonyms or {}).items():
            self._std.add(std)
            self._syn[std] = set(variants)
            for v in variants:
                self._syn.setdefault(v, set()).add(std)
        self._proper = sorted(set(proper_nouns or []), key=len, reverse=True)

    def normalize(self, term):
        """变体→标准词；无映射原样返回。"""
        return term if term not in self._syn else self._pick_std(term)

    def _pick_std(self, term):
        cands = self._syn[term]
        # 标准词定义为：不作为其他词变体出现的那个；退化取字典序最小保证确定性
        stds = [c for c in cands if self._is_std(c)]
        return sorted(stds)[0] if stds else sorted(cands)[0]

    def _is_std(self, c):
        return c in self._std

    def expand(self, query):
        """查询扩展：归一后追加同义词，返回去词表（保序）。"""
        terms = re.findall(r"[\w\u4e00-\u9fff]+", query, re.UNICODE)
        out = []
        for t in terms:
            std = self.normalize(t)
            for cand in [std] + sorted(self._syn.get(std, set())):
                if cand and cand not in out:
                    out.append(cand)
        return out

    def protect(self, text):
        """专名最大匹配：返回文本中的专名片段（按长度优先、位置去重）。"""
        found, spans = [], []
        for p in self._proper:
            i = text.find(p)
            while i >= 0:
                span = (i, i + len(p))
                if not any(a < span[1] and span[0] < b for a, b in spans):
                    spans.append(span)
                    found.append(p)
                i = text.find(p, i + 1)
        return sorted(found, key=lambda p: (-len(p), text.find(p)))


# ---------------------------------------------------------------- 算子 3


class BM25Index:
    """Sparse 召回：倒排索引＋BM25 规则版（k1=1.5, b=0.75）。"""

    def __init__(self, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self._docs = {}      # doc_id -> Counter(term)
        self._inv = {}       # term -> set(doc_id)
        self._len = {}

    @staticmethod
    def _terms(text):
        return re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", text.lower())

    def add(self, doc_id, text):
        terms = self._terms(text)
        self._docs[doc_id] = Counter(terms)
        self._len[doc_id] = len(terms)
        for t in set(terms):
            self._inv.setdefault(t, set()).add(doc_id)

    def search(self, query, top_k=10):
        q = [t for t in self._terms(query) if t in self._inv]
        if not q:
            return []
        n = len(self._docs)
        avg = (sum(self._len.values()) / n) if n else 1.0
        scores = Counter()
        for t in q:
            idf = math.log(1.0 + (n - len(self._inv[t]) + 0.5) / (len(self._inv[t]) + 0.5))
            for d in self._inv[t]:
                tf = self._docs[d][t]
                dl = self._len[d] or 1
                scores[d] += idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * dl / avg))
        return scores.most_common(top_k)


# ---------------------------------------------------------------- 算子 2


def rrf_fuse(rank_lists, k=60, top_k=10):
    """RRF 倒数排名融合：多路排名列表融合去重。

    rank_lists: [[doc_id 按名次排列], ...]；Dense 路可直接传入外部排名（接口占位）。
    返回 [(doc_id, rrf_score)] 按分降序。
    """
    fused = Counter()
    for lst in rank_lists:
        for rank, doc_id in enumerate(lst):
            fused[doc_id] += 1.0 / (k + rank + 1)
    return fused.most_common(top_k)


# ---------------------------------------------------------------- 算子 4/5


def entity_hard_filter(query_entities, chunk_entities):
    """实体硬过滤：query 核心实体必须全部命中 chunk 实体集，否则 False。"""
    q = set(query_entities)
    c = set(chunk_entities or [])
    return q.issubset(c) if q else True


def soft_rerank(candidates, query_entities, weight_entity=0.6, weight_conf=0.4):
    """规则版软重排：得分 = 实体命中率×w_e + 置信度×w_c。

    candidates: [{"id":..., "entities":[...], "confidence":0~1, ...}]
    返回按融合分降序的新列表（附 "rerank_score"）。
    """
    q = set(query_entities)
    out = []
    for c in candidates:
        ents = set(c.get("entities") or [])
        hit = (len(q & ents) / len(q)) if q else 1.0
        conf = float(c.get("confidence", 0.0))
        rec = dict(c)
        rec["rerank_score"] = round(hit * weight_entity + conf * weight_conf, 6)
        out.append(rec)
    out.sort(key=lambda r: -r["rerank_score"])
    return out


# ---------------------------------------------------------------- 算子 6


class DisambiguationStore:
    """领域消歧库：多义词 → 行业标签 → 候选集过滤（规则版语义空间切分）。"""

    def __init__(self, path=None):
        self.path = path
        self._table = {}  # word -> {industry_tag: [候选...]}
        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                self._table = json.load(f)

    def register(self, word, industry_tag, candidates):
        self._table.setdefault(word, {})[industry_tag] = list(candidates)
        self._save()

    def resolve(self, word, industry_tag):
        """按行业标签取候选；标签缺失返回 None（调用方降级，不猜）。"""
        return self._table.get(word, {}).get(industry_tag)

    def _save(self):
        if self.path:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self._table, f, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- 算子 7


class CitationGuard:
    """生成校验护栏：来源强制引用＋术语比对（规则版）。"""

    _CITE = re.compile(r"\[(?:src|来源)[::]\s*([^\]]+)\]", re.IGNORECASE)

    def __init__(self, terminology=None):
        # terminology: {标准术语: [禁用/易混写法...]}
        self.terminology = dict(terminology or {})

    def validate(self, answer, source_ids):
        """结论必须带 [src: <id>] 引用且 id 在来源集合内；无据判定禁输出。"""
        cites = [c.strip() for c in self._CITE.findall(answer or "")]
        if not cites:
            return {"ok": False, "verdict": "无引用_禁输出", "citations": [],
                    "invalid": []}
        invalid = [c for c in cites if c not in set(source_ids)]
        return {"ok": not invalid, "verdict": "通过" if not invalid else "引用越界",
                "citations": cites, "invalid": invalid}

    def check_terms(self, text):
        """术语比对：返回 [(原文写法, 标准术语)]；规则版只查字面混写。"""
        hits = []
        for std, bads in sorted(self.terminology.items()):
            for b in bads:
                if b in (text or ""):
                    hits.append((b, std))
        return hits


# ---------------------------------------------------------------- 算子 8


class GovernanceMonitor:
    """监控三指标：术语召回率 / 匹配准确率 / 合规率。"""

    def __init__(self):
        self.hits, self.total = 0, 0          # 术语召回
        self.correct, self.matched = 0, 0     # 匹配准确
        self.compliant, self.checked = 0, 0   # 合规

    def record_recall(self, hit):
        self.total += 1
        self.hits += 1 if hit else 0

    def record_match(self, correct):
        self.matched += 1
        self.correct += 1 if correct else 0

    def record_compliance(self, ok):
        self.checked += 1
        self.compliant += 1 if ok else 0

    def snapshot(self):
        return {
            "term_recall": round(self.hits / self.total, 4) if self.total else None,
            "match_accuracy": round(self.correct / self.matched, 4) if self.matched else None,
            "compliance_rate": round(self.compliant / self.checked, 4) if self.checked else None,
        }


class DegradationGate:
    """降级策略状态机：normal →（指标越限）→ degraded →（持续越限）→ strict。

    degraded：宽召回＋通用重排；strict：宽召回＋严格约束＋人工抽检标记。
    """

    THRESHOLD = 0.6   # 指标低于此值触发
    LIMIT = 3         # 连续越限次数进入 strict

    def __init__(self, monitor):
        self.monitor = monitor
        self.state = "normal"
        self._breach = 0
        self.log = []

    def evaluate(self):
        snap = self.monitor.snapshot()
        metrics = [v for v in (snap["term_recall"], snap["match_accuracy"],
                               snap["compliance_rate"]) if v is not None]
        bad = bool(metrics) and all(v < self.THRESHOLD for v in metrics)
        if bad:
            self._breach += 1
            if self.state == "normal" or (self.state == "degraded" and self._breach >= self.LIMIT):
                self.state = "strict" if (self.state == "degraded" and self._breach >= self.LIMIT) else "degraded"
        else:
            self._breach = 0
            if self.state != "normal":
                self.state = "normal"
        self.log.append({"state": self.state, "snapshot": snap})
        return self.state


# ---------------------------------------------------------------- 算子 9

PROFILES = {
    "fast":     {"expand": False, "fuse": False, "hard_filter": True,
                 "rerank": False, "disambiguate": False, "citation": True,
                 "top_k": 5},
    "standard": {"expand": True, "fuse": True, "hard_filter": True,
                 "rerank": True, "disambiguate": True, "citation": True,
                 "top_k": 10},
    "deep":     {"expand": True, "fuse": True, "hard_filter": True,
                 "rerank": True, "disambiguate": True, "citation": True,
                 "top_k": 20},
}


def select_profile(name):
    """三档选型器：fast/standard/deep；未知档位报错不猜。"""
    if name not in PROFILES:
        raise ValueError("未知档位: %s（可选 %s）" % (name, "/".join(PROFILES)))
    return dict(PROFILES[name])


# ---------------------------------------------------------------- selftest


def selftest():
    """内置自检：九算子主路径＋边界，全绿返回 True。"""
    results = []

    def check(name, cond):
        results.append((name, bool(cond)))

    lex = DomainLexicon({"知识图谱": ["KG", "图谱"], "检索增强生成": ["RAG"]},
                        proper_nouns=["元极恒一", "知识图谱"])
    check("词典_归一", lex.normalize("KG") == "知识图谱")
    check("词典_扩展含标准词", "知识图谱" in lex.expand("KG 综述"))
    check("专名保护", lex.protect("元极恒一的KG") == ["元极恒一"])

    bm = BM25Index()
    bm.add("d1", "知识图谱 构建实录")
    bm.add("d2", "检索增强生成 治理")
    bm.add("d3", "知识图谱 检索")
    hits = bm.search("知识图谱")
    check("BM25_命中", hits and hits[0][0] in ("d1", "d3"))
    check("BM25_空查询", bm.search("zzzz") == [])

    fused = rrf_fuse([["a", "b", "c"], ["b", "d", "a"]], top_k=3)
    check("RRF_共现居前", fused[0][0] in ("a", "b") and len(fused) == 3)

    check("硬过滤_命中", entity_hard_filter(["KG"], ["KG", "RAG"]))
    check("硬过滤_不命中", not entity_hard_filter(["KG"], ["RAG"]))
    check("硬过滤_无实体放行", entity_hard_filter([], []))

    cands = [{"id": "x", "entities": ["KG"], "confidence": 0.9},
             {"id": "y", "entities": [], "confidence": 0.9}]
    ranked = soft_rerank(cands, ["KG"])
    check("软重排_实体加权", ranked[0]["id"] == "x")

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        store = DisambiguationStore(os.path.join(td, "dis.json"))
        store.register("苹果", "农业", ["水果"])
        store.register("苹果", "科技", ["公司"])
        check("消歧_按标签", store.resolve("苹果", "科技") == ["公司"])
        check("消歧_缺标签不猜", store.resolve("苹果", "金融") is None)

    guard = CitationGuard({"约束运行时": ["约束引擎"]})
    ok = guard.validate("结论A [src: d1]", ["d1"])
    bad = guard.validate("结论B", ["d1"])
    over = guard.validate("结论C [src: dx]", ["d1"])
    check("引用_通过", ok["ok"])
    check("引用_无据禁输出", not bad["ok"] and bad["verdict"] == "无引用_禁输出")
    check("引用_越界", not over["ok"])
    check("术语比对", guard.check_terms("这个约束引擎") == [("约束引擎", "约束运行时")])

    mon = GovernanceMonitor()
    for _ in range(5):
        mon.record_recall(True)
        mon.record_match(True)
        mon.record_compliance(True)
    snap = mon.snapshot()
    check("监控_满分", snap["term_recall"] == 1.0 and snap["compliance_rate"] == 1.0)
    gate = DegradationGate(mon)
    check("降级_健康常态", gate.evaluate() == "normal")
    low = GovernanceMonitor()
    for _ in range(5):
        low.record_recall(False)
        low.record_match(False)
        low.record_compliance(False)
    gate2 = DegradationGate(low)
    check("降级_触发", gate2.evaluate() == "degraded")
    check("降级_持续转严", gate2.evaluate() == "degraded" and gate2.evaluate() == "strict")

    check("选型_标准档", select_profile("standard")["fuse"] is True)
    try:
        select_profile("turbo")
        check("选型_未知档报错", False)
    except ValueError:
        check("选型_未知档报错", True)

    failed = [n for n, c in results if not c]
    print("selftest: total=%d failed=%d" % (len(results), len(failed)))
    for n in failed:
        print("  FAIL:", n)
    return not failed


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: rag_governance selftest | version")
        return 0
    if argv[0] == "selftest":
        return 0 if selftest() else 1
    if argv[0] == "version":
        print(__version__)
        return 0
    print("unknown command:", argv[0])
    return 2


if __name__ == "__main__":
    sys.exit(main())
