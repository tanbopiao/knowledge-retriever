#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""knowledge-retriever 自检：覆盖 12 项第一圈算子＋边界声明用例。"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from knowledge_retriever import KnowledgeRetriever, est_tokens, tokenize, sha256  # noqa: E402


class TestKnowledgeRetriever(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.kr = KnowledgeRetriever(home=self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def test_01_entry_model(self):
        r = self.kr.add("t.1", "结论：纯标准库路线可行", "决策", "kernel.demo", tags=["a"])
        self.assertEqual(r["status"], "ok")
        self.assertIn("sha", r)

    def test_02_meta_class_required(self):
        with self.assertRaises(ValueError):
            self.kr.add("t.2", "x", "未知类", "kernel.demo")
        with self.assertRaises(ValueError):
            self.kr.add("t.3", "x", "决策", "")

    def test_03_reuse_no_redo(self):
        self.kr.add("t.1", "同一段真值文本", "决策", "kernel.a")
        with self.assertRaises(ValueError):
            self.kr.add("t.copy", "同一段真值文本", "决策", "kernel.b")
        r = self.kr.add("t.1", "同一段真值文本", "决策", "kernel.a")
        self.assertEqual(r["status"], "duplicate")

    def test_04_search_hit_and_no_fabricate(self):
        self.kr.add("t.1", "向量语义检索需要 embedding", "方法", "kernel.a")
        self.assertEqual(len(self.kr.search("embedding")), 1)
        self.assertEqual(self.kr.search("完全不存在的词组xyzq"), [])

    def test_05_meta_filter_and_confidence(self):
        self.kr.add("t.a", "方法条目内容较长一些", "方法", "kernel.a")
        self.kr.add("t.b", "风险条目内容", "风险", "kernel.a")
        hits = self.kr.search("条目", meta_class="方法")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["meta_class"], "方法")
        conf = self.kr.graph_query("confidence")
        self.assertEqual(conf["S"] + conf["A"] + conf["B"] + conf["C"], 2)

    def test_06_namespace_prefix_filter(self):
        self.kr.add("t.a", "内核命名空间条目", "数据", "kernel.a")
        self.kr.add("t.b", "协议命名空间条目", "协议", "protocols.a")
        hits = self.kr.search("命名空间条目", namespace="protocols")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["namespace"], "protocols.a")

    def test_07_related_and_clusters(self):
        self.kr.add("t.1", "检索引擎条目一", "方法", "kernel.a", tags=["检索", "图谱"])
        self.kr.add("t.2", "检索引擎条目二", "方法", "kernel.a", tags=["检索"])
        rel = self.kr.related("t.1")
        self.assertTrue(any(x["key"] == "t.2" and x["tag_overlap"] >= 1 for x in rel))
        tc = self.kr.tag_clusters()
        self.assertEqual(tc["检索"], ["t.1", "t.2"])

    def test_08_graph_build_and_stats(self):
        self.kr.add("t.1", "部署于：hub 节点。结论：图谱零成本可行", "决策", "kernel.a", tags=["图谱"])
        stats = self.kr.build_graph()
        self.assertGreaterEqual(stats["triples"], 4)
        self.assertGreaterEqual(stats["entities"], 3)

    def test_09_graph_multihop(self):
        self.kr.add("t.1", "多跳查询样例", "决策", "kernel.a", tags=["x"])
        self.kr.build_graph()
        self.assertIsInstance(self.kr.graph_query("2hop"), list)
        self.assertIsInstance(self.kr.graph_query("3hop"), list)
        self.assertIn("确权于", self.kr.graph_query("predicate"))
        self.assertIn("真值", self.kr.graph_query("type"))
        self.assertEqual(self.kr.graph_query("entity", "t.1")["etype"], "真值")
        self.assertIsInstance(self.kr.graph_query("ns", "kernel"), list)

    def test_10_deploy_and_conclusion_extraction(self):
        self.kr.add("t.1", "部署于：hub 节点。结论：抽取成功", "决策", "kernel.a")
        self.kr.build_graph()
        preds = self.kr.graph_query("predicate")
        self.assertIn("部署于", preds)
        self.assertIn("结论", preds)

    def test_11_lattice(self):
        self.kr.add("t.a", "晶格索引条目甲", "方法", "kernel.a")
        self.kr.add("t.b", "晶格索引条目乙", "决策", "protocols.b")
        lat = self.kr.lattice(meta_class="方法")
        self.assertIn("kernel.a", lat.get("方法", {}))
        lat2 = self.kr.lattice(namespace="protocols")
        self.assertNotIn("方法", lat2)

    def test_12_classify(self):
        c = self.kr.classify("图谱规模有多少三元组")
        self.assertTrue(c and c[0][0] == "stats")
        c2 = self.kr.classify("谁确权这个组件")
        self.assertTrue(c2 and c2[0][0] == "2hop")

    def test_13_gap_registration(self):
        self.kr.add("对外协议清单", "体系对外协议登记条目", "协议", "protocols.a")
        self.kr.register_gap("体系目前有哪些对外协议")
        self.assertEqual(len(self.kr.list_gaps()), 1)
        self.kr.build_graph()
        self.assertEqual(len(self.kr.list_gaps()), 0)

    def test_14_assemble_dual_channel(self):
        self.kr.add("s.1", "META 公理：禁编造命中", "公理", "kernel.static", static=True)
        self.kr.add("t.1", "动态检索命中条目标准库", "数据", "kernel.a")
        asm = self.kr.assemble("标准库 检索")
        self.assertIn("s.1", asm["static"])
        self.assertIn("t.1", asm["dynamic"])
        self.assertLessEqual(asm["used_tokens"], asm["budget"])
        self.assertTrue(os.path.exists(self.kr.audit_path))

    def test_15_assemble_budget_cap(self):
        for i in range(30):
            self.kr.add("t.%02d" % i, "动态预算截断测试条目%d" % i, "数据", "kernel.a", tags=["预算"])
        asm = self.kr.assemble("预算", budget=100)
        self.assertLessEqual(asm["used_tokens"], 100)
        self.assertGreater(asm["dropped"], 0)

    def test_16_register_four_steps(self):
        steps = self.kr.register("t.reg", "注册四步全通验证", "协议", "kernel.a")
        self.assertEqual(set(steps), {"metadata", "index", "graph", "lock"})
        self.assertTrue(all(str(v).startswith("ok") for v in steps.values()))
        locked = self.kr._load()["locked"]
        self.assertEqual(len(locked), 1)

    def test_17_register_reject_no_commit(self):
        steps = self.kr.register("t.bad", "x", "非法类", "kernel.a")
        self.assertIn("FAIL", steps["metadata"])
        self.assertEqual(len(self.kr.entries), 0)

    def test_18_token_estimation(self):
        self.assertEqual(est_tokens("四个汉字"), 4)
        self.assertEqual(est_tokens("abcd"), 1)
        self.assertEqual(est_tokens(""), 0)

    def test_19_tokenize(self):
        toks = tokenize("Hello 世界")
        self.assertIn("hello", toks)
        self.assertIn("世", toks)

    def test_20_selftest_builtin(self):
        results, failed = KnowledgeRetriever().selftest()
        self.assertEqual(failed, [], "内置自检有失败项：%s" % failed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
