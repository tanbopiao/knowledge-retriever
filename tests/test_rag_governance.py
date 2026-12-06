#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rag_governance 自检：覆盖 9 项第一圈算子＋边界声明用例。"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from rag_governance import (  # noqa: E402
    BM25Index, CitationGuard, DegradationGate, DisambiguationStore,
    DomainLexicon, GovernanceMonitor, PROFILES, entity_hard_filter,
    rrf_fuse, select_profile, soft_rerank,
)


class TestDomainLexicon(unittest.TestCase):
    def setUp(self):
        self.lex = DomainLexicon(
            {"知识图谱": ["KG", "图谱"], "检索增强生成": ["RAG"]},
            proper_nouns=["元极恒一", "知识图谱"])

    def test_01_normalize_variant(self):
        self.assertEqual(self.lex.normalize("KG"), "知识图谱")
        self.assertEqual(self.lex.normalize("RAG"), "检索增强生成")

    def test_02_normalize_unknown_passthrough(self):
        self.assertEqual(self.lex.normalize("别的词"), "别的词")

    def test_03_expand_contains_std_and_variants(self):
        out = self.lex.expand("KG 综述")
        self.assertIn("知识图谱", out)
        self.assertIn("KG", out)

    def test_04_protect_proper_noun(self):
        self.assertEqual(self.lex.protect("元极恒一的KG"), ["元极恒一"])


class TestBM25AndFuse(unittest.TestCase):
    def test_05_bm25_hit(self):
        bm = BM25Index()
        bm.add("d1", "知识图谱 构建实录")
        bm.add("d2", "检索增强生成 治理")
        hits = bm.search("知识图谱")
        self.assertTrue(hits)
        self.assertEqual(hits[0][0], "d1")

    def test_06_bm25_empty_query(self):
        bm = BM25Index()
        bm.add("d1", "知识图谱")
        self.assertEqual(bm.search("zzzz"), [])
        self.assertEqual(BM25Index().search("任意"), [])

    def test_07_rrf_fuse_cooccurrence_first(self):
        fused = rrf_fuse([["a", "b", "c"], ["b", "d", "a"]], top_k=3)
        self.assertEqual(len(fused), 3)
        self.assertIn(fused[0][0], ("a", "b"))
        ids = [d for d, _ in fused]
        self.assertNotIn("c", ids[:1])  # 仅单路出现的排后

    def test_08_rrf_empty(self):
        self.assertEqual(rrf_fuse([], top_k=3), [])


class TestFilterAndRerank(unittest.TestCase):
    def test_09_hard_filter_hit_and_miss(self):
        self.assertTrue(entity_hard_filter(["KG"], ["KG", "RAG"]))
        self.assertFalse(entity_hard_filter(["KG"], ["RAG"]))
        self.assertTrue(entity_hard_filter([], []))
        self.assertFalse(entity_hard_filter(["KG"], None))  # chunk 无实体即拒绝

    def test_10_soft_rerank_entity_weighted(self):
        cands = [{"id": "x", "entities": ["KG"], "confidence": 0.9},
                 {"id": "y", "entities": [], "confidence": 0.9}]
        ranked = soft_rerank(cands, ["KG"])
        self.assertEqual(ranked[0]["id"], "x")
        self.assertIn("rerank_score", ranked[0])

    def test_11_soft_rerank_no_query_entities(self):
        cands = [{"id": "z", "entities": [], "confidence": 0.5}]
        ranked = soft_rerank(cands, [])
        self.assertAlmostEqual(ranked[0]["rerank_score"], 0.8)  # 无实体要求命中按 1.0


class TestDisambiguationStore(unittest.TestCase):
    def test_12_resolve_by_tag_and_missing_tag_none(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "dis.json")
            store = DisambiguationStore(path)
            store.register("苹果", "农业", ["水果"])
            store.register("苹果", "科技", ["公司"])
            self.assertEqual(store.resolve("苹果", "科技"), ["公司"])
            self.assertIsNone(store.resolve("苹果", "金融"))  # 缺标签不猜
            store2 = DisambiguationStore(path)  # 落盘可重载
            self.assertEqual(store2.resolve("苹果", "农业"), ["水果"])


class TestCitationGuard(unittest.TestCase):
    def setUp(self):
        self.guard = CitationGuard({"约束运行时": ["约束引擎"]})

    def test_13_validate_pass(self):
        r = self.guard.validate("结论A [src: d1]", ["d1"])
        self.assertTrue(r["ok"])
        self.assertEqual(r["verdict"], "通过")

    def test_14_no_citation_forbidden(self):
        r = self.guard.validate("结论B", ["d1"])
        self.assertFalse(r["ok"])
        self.assertEqual(r["verdict"], "无引用_禁输出")

    def test_15_citation_out_of_scope(self):
        r = self.guard.validate("结论C [src: dx]", ["d1"])
        self.assertFalse(r["ok"])
        self.assertEqual(r["invalid"], ["dx"])

    def test_16_term_check(self):
        self.assertEqual(self.guard.check_terms("这个约束引擎"),
                         [("约束引擎", "约束运行时")])
        self.assertEqual(self.guard.check_terms("合规表述"), [])


class TestMonitorAndGate(unittest.TestCase):
    def test_17_monitor_full_score(self):
        mon = GovernanceMonitor()
        for _ in range(5):
            mon.record_recall(True)
            mon.record_match(True)
            mon.record_compliance(True)
        snap = mon.snapshot()
        self.assertEqual(snap["term_recall"], 1.0)
        self.assertEqual(snap["match_accuracy"], 1.0)
        self.assertEqual(snap["compliance_rate"], 1.0)

    def test_18_monitor_empty_none(self):
        snap = GovernanceMonitor().snapshot()
        self.assertIsNone(snap["term_recall"])

    def test_19_degrade_normal_to_strict(self):
        mon = GovernanceMonitor()
        for _ in range(5):
            mon.record_recall(False)
            mon.record_match(False)
            mon.record_compliance(False)
        gate = DegradationGate(mon)
        self.assertEqual(gate.evaluate(), "degraded")
        self.assertEqual(gate.evaluate(), "degraded")
        self.assertEqual(gate.evaluate(), "strict")

    def test_20_recover_to_normal(self):
        mon = GovernanceMonitor()
        for _ in range(5):
            mon.record_recall(True)
            mon.record_match(True)
            mon.record_compliance(True)
        gate = DegradationGate(mon)
        gate.state = "degraded"
        self.assertEqual(gate.evaluate(), "normal")


class TestProfiles(unittest.TestCase):
    def test_21_select_standard(self):
        self.assertTrue(select_profile("standard")["fuse"])
        self.assertEqual(PROFILES["deep"]["top_k"], 20)

    def test_22_unknown_profile_raises(self):
        with self.assertRaises(ValueError):
            select_profile("turbo")


if __name__ == "__main__":
    unittest.main()
