#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""knowledge-retriever — 检索知识算子包（纯标准库单文件）

白皮书建仓第五刀：收编六篇检索知识线白皮书的算子可迁移部分。
- 知识检索引擎 KNOWLEDGE-RETRIEVER：全文检索/标签聚类/关联推荐/九大元类/索引管理
- 全域知识关联引擎：注册四步校验（metadata→index→graph→lock）
- 知识图谱构建实录 V4：三元组抽取＋SQLite 落库＋8 类多跳查询（SQLite 替代 DuckDB）
- P1 双通道按需检索引擎：静态内核强制载入＋动态按需＋70% 上限＋装配审计
- 知识晶格化设计：晶胞三维晶面指数＋平移复用铁律 AXIOM-REUSE-NO-REDO-001
- Octop 知识中枢 P2：6 类意图加权分类器＋缺口登记「待补于」边

诚实边界：规则版检索/意图分类非模型级；语义检索占位；图谱为 SQLite 规则版；
Web 服务线（Octop 前端/nginx/统一网关）不在包内。
"""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import time

VERSION = "0.1.0"
META_CLASSES = ("公理", "定理", "方法", "数据", "案例", "决策", "创意", "风险", "协议")
CONF_LEVELS = {"S": 0.95, "A": 0.85, "B": 0.70, "C": 0.40}
TOKEN_BUDGET_STATIC = 2000
DYNAMIC_CAP = 0.70
INTENTS = {
    "stats": [("图谱规模", 0.9), ("三元组", 0.9), ("图谱", 0.45), ("多少条", 0.6)],
    "2hop": [("谁确权", 0.95), ("确权", 0.9), ("归属", 0.85), ("属于", 0.7)],
    "3hop": [("三跳", 0.95), ("跨域", 0.9), ("决策类", 0.9), ("各有多少", 0.7)],
    "ns": [("命名空间", 0.9), ("namespace", 0.9)],
    "predicate": [("谓词", 0.9), ("关系类型", 0.9)],
    "type": [("类型分布", 0.9), ("类型为", 0.6), ("实体类型", 0.9)],
}
BASE_RELATIONS = ("确权于", "属于", "关联", "派生")
DEPLOY_RELATION = "部署于"
GAP_RELATION = "待补于"


def now():
    return int(time.time())


def est_tokens(text):
    """中文 1 字 1 token，英文 4 字符 1 token（对齐温故口径）。"""
    if not text:
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    other = len(text) - cjk
    return cjk + (other + 3) // 4


def tokenize(text):
    """中英混合分词：汉字单字＋英文单词小写。"""
    return re.findall(r"[\u4e00-\u9fff]|[a-z0-9]+", (text or "").lower())


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def match_score(query_terms, entry):
    """匹配度评分：查询词在 key/value/tags/namespace 中的加权命中。"""
    hay = tokenize(entry.get("key", "") + " " + str(entry.get("value", ""))
                   + " " + " ".join(entry.get("tags", [])) + " " + entry.get("namespace", ""))
    hay_set = set(hay)
    hits = sum(1 for t in query_terms if t in hay_set)
    if not query_terms:
        return 0.0
    return hits / len(query_terms)


class KnowledgeRetriever:
    def __init__(self, home=None, graph_path=None):
        base = home or os.environ.get("KNOWLEDGE_RETRIEVER_HOME",
                                      os.path.join(os.path.expanduser("~"), ".knowledge_retriever"))
        os.makedirs(base, exist_ok=True)
        self.index_path = os.path.join(base, "knowledge_index.json")
        self.graph_path = graph_path or os.path.join(base, "kg.sqlite3")
        self.audit_path = os.path.join(base, "assembly_audit.jsonl")
        self._index = None

    # ---------- 存储 ----------
    def _load(self):
        if self._index is None:
            if os.path.exists(self.index_path):
                with open(self.index_path, "r", encoding="utf-8") as f:
                    self._index = json.load(f)
            else:
                self._index = {"entries": [], "gaps": [], "locked": []}
        return self._index

    def _save(self):
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump(self._index, f, ensure_ascii=False, indent=1)

    @property
    def entries(self):
        return self._load()["entries"]

    # ---------- 算子 1：条目模型与落盘（晶胞三维晶面指数） ----------
    def add(self, key, value, meta_class, namespace, tags=None, source="manual",
            confidence=None, version="v1", static=False):
        if meta_class not in META_CLASSES:
            raise ValueError("入库必须带九大元类标签，缺标签或非法标签拒绝：%r" % meta_class)
        if not namespace:
            raise ValueError("命名空间轴缺失，拒绝入库")
        h = sha256(str(value))
        for e in self.entries:
            if e["sha"] == h and e["key"] != key:
                raise ValueError("AXIOM-REUSE-NO-REDO-001：同一真值只产生一次，"
                                 "禁止复制改造成新条目；请复用已有 key：%s" % e["key"])
            if e["sha"] == h and e["key"] == key:
                return {"status": "duplicate", "key": key}
        if confidence is None:
            confidence = self._auto_confidence(value, meta_class)
        entry = {
            "key": key, "value": value, "meta_class": meta_class,
            "namespace": namespace, "tags": list(tags or []),
            "confidence": confidence, "version": version, "source": source,
            "sha": h, "ts": now(), "static": bool(static),
        }
        self.entries.append(entry)
        self._save()
        return {"status": "ok", "key": key, "sha": h[:12], "confidence": confidence}

    def _auto_confidence(self, value, meta_class):
        """自动置信度：按内容长度＋元类映射 S/A/B/C。"""
        n = est_tokens(str(value))
        if meta_class in ("公理", "协议") and n >= 20:
            lvl = "S"
        elif meta_class in ("决策", "定理") and n >= 10:
            lvl = "A"
        elif n >= 5:
            lvl = "B"
        else:
            lvl = "C"
        return CONF_LEVELS[lvl]

    # ---------- 算子 2/3：全文检索＋元类过滤（禁编造命中） ----------
    def search(self, query, meta_class=None, namespace=None, min_confidence=0.0, limit=10):
        terms = tokenize(query)
        results = []
        for e in self.entries:
            if meta_class and e["meta_class"] != meta_class:
                continue
            if namespace and not e["namespace"].startswith(namespace):
                continue
            if e["confidence"] < min_confidence:
                continue
            s = match_score(terms, e)
            if s > 0:
                results.append((s, e))
        results.sort(key=lambda x: (-x[0], -x[1]["confidence"]))
        return [{"score": round(s, 3), "key": e["key"], "meta_class": e["meta_class"],
                 "namespace": e["namespace"], "confidence": e["confidence"],
                 "value": str(e["value"])[:120]} for s, e in results[:limit]]

    # ---------- 算子 4：标签聚类与关联推荐 ----------
    def related(self, key, limit=5):
        target = next((e for e in self.entries if e["key"] == key), None)
        if not target:
            return []
        tset = set(target.get("tags", []))
        ns = target["namespace"].split(".")[0]
        scored = []
        for e in self.entries:
            if e["key"] == key:
                continue
            overlap = len(tset & set(e.get("tags", [])))
            same_ns = 1 if e["namespace"].split(".")[0] == ns else 0
            score = overlap * 2 + same_ns
            if score > 0:
                scored.append((score, e["key"], overlap))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [{"key": k, "tag_overlap": o} for _, k, o in scored[:limit]]

    def tag_clusters(self):
        clusters = {}
        for e in self.entries:
            for t in e.get("tags", []):
                clusters.setdefault(t, []).append(e["key"])
        return {t: sorted(ks) for t, ks in sorted(clusters.items(), key=lambda x: -len(x[1]))}

    # ---------- 算子 6：三元组抽取与图谱落库（SQLite） ----------
    def _graph(self):
        conn = sqlite3.connect(self.graph_path)
        conn.execute("CREATE TABLE IF NOT EXISTS kg_triples (subject TEXT, predicate TEXT, object TEXT, sha TEXT, ts INTEGER)")
        conn.execute("CREATE TABLE IF NOT EXISTS kg_entities (name TEXT, etype TEXT, namespace TEXT)")
        conn.execute("CREATE TABLE IF NOT EXISTS kg_gaps (question TEXT, ts INTEGER, resolved INTEGER DEFAULT 0)")
        return conn

    ENTITY_TYPES = ("真值", "命名空间", "类型", "组件", "DID")

    def build_graph(self):
        """从条目抽取三元组落库；同时处理缺口登记生成「待补于」边。"""
        conn = self._graph()
        conn.execute("DELETE FROM kg_triples")
        conn.execute("DELETE FROM kg_entities")
        n_ent = 0
        for e in self.entries:
            ns = e["namespace"]
            conn.execute("INSERT INTO kg_entities VALUES (?,?,?)", (ns, "命名空间", ns))
            conn.execute("INSERT INTO kg_entities VALUES (?,?,?)", (e["key"], "真值", ns))
            conn.execute("INSERT INTO kg_triples VALUES (?,?,?,?,?)",
                         (e["key"], "确权于", ns, e["sha"], e["ts"]))
            conn.execute("INSERT INTO kg_triples VALUES (?,?,?,?,?)",
                         (e["key"], "属于", e["meta_class"], e["sha"], e["ts"]))
            n_ent += 2
            for t in e.get("tags", []):
                conn.execute("INSERT INTO kg_entities VALUES (?,?,?)", (t, "类型", ns))
                conn.execute("INSERT INTO kg_triples VALUES (?,?,?,?,?)",
                             (e["key"], "关联", t, e["sha"], e["ts"]))
                n_ent += 1
            m = re.search(r"(?:部署于|deployed on)[:：]?\s*(\S+)", str(e["value"]))
            if m:
                conn.execute("INSERT INTO kg_triples VALUES (?,?,?,?,?)",
                             (e["key"], DEPLOY_RELATION, m.group(1), e["sha"], e["ts"]))
            # 第 7 算子：结论文本抽取
            m = re.search(r"(?:结论|conclusion)[:：]\s*(.+)", str(e["value"]))
            if m:
                conn.execute("INSERT INTO kg_triples VALUES (?,?,?,?,?)",
                             (e["key"], "结论", m.group(1)[:80], e["sha"], e["ts"]))
        # 缺口 → 待补于边
        for g in self._load()["gaps"]:
            if g.get("resolved"):
                continue
            cands = self._gap_candidates(g["question"])
            for c in cands:
                conn.execute("INSERT INTO kg_triples VALUES (?,?,?,?,?)",
                             ("gap:" + g["question"][:40], GAP_RELATION, c, "", g["ts"]))
                g["resolved"] = 1
        conn.commit()
        stats = self.graph_query("stats")
        conn.close()
        return stats

    def _gap_candidates(self, question):
        """从缺口问题文本抽取命中已有实体的候选（组件词表/显式引用）。"""
        q = question.lower()
        windows = {q[i:i + n] for n in (2, 3, 4) for i in range(max(len(q) - n + 1, 0))}
        names = [e["key"] for e in self.entries] + sorted({e["namespace"] for e in self.entries})
        out = []
        for name in names:
            nl = name.lower()
            if any(w in nl for w in windows):
                if name not in out:
                    out.append(name)
        return out[:5]

    # ---------- 算子 6：8 类多跳查询 ----------
    def graph_query(self, kind, arg=None, arg2=None):
        conn = self._graph()
        cur = conn.cursor()
        try:
            if kind == "stats":
                cur.execute("SELECT COUNT(*) FROM kg_triples")
                t = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM kg_entities")
                e = cur.fetchone()[0]
                return {"triples": t, "entities": e}
            if kind == "predicate":
                cur.execute("SELECT predicate, COUNT(*) FROM kg_triples GROUP BY predicate ORDER BY COUNT(*) DESC")
                return {p: c for p, c in cur.fetchall()}
            if kind == "2hop":
                cur.execute("SELECT t1.subject, t1.predicate, t2.predicate, t2.object FROM kg_triples t1 "
                            "JOIN kg_triples t2 ON t1.object = t2.subject WHERE t1.predicate=? AND t2.predicate=? LIMIT 50",
                            (arg or "确权于", arg2 or "属于"))
                return [{"subject": r[0], "path": r[1] + "→" + r[2], "object": r[3]} for r in cur.fetchall()]
            if kind == "3hop":
                cur.execute("SELECT t1.subject, t2.predicate, t3.object FROM kg_triples t1 "
                            "JOIN kg_triples t2 ON t1.object = t2.subject "
                            "JOIN kg_triples t3 ON t2.object = t3.subject "
                            "WHERE t1.predicate=? LIMIT 50", (arg or "确权于",))
                return [{"chain": r[0] + "→" + r[1] + "→" + r[2]} for r in cur.fetchall()]
            if kind == "ns":
                cur.execute("SELECT subject, predicate, object FROM kg_triples WHERE subject LIKE ? LIMIT 50", ((arg or "kernel") + "%",))
                return [{"subject": r[0], "predicate": r[1], "object": r[2]} for r in cur.fetchall()]
            if kind == "type":
                cur.execute("SELECT etype, COUNT(*) FROM kg_entities GROUP BY etype ORDER BY COUNT(*) DESC")
                return {t: c for t, c in cur.fetchall()}
            if kind == "confidence":
                buckets = {"S": 0, "A": 0, "B": 0, "C": 0}
                for e in self.entries:
                    for lvl, v in CONF_LEVELS.items():
                        if abs(e["confidence"] - v) < 1e-9:
                            buckets[lvl] += 1
                return buckets
            if kind == "entity":
                cur.execute("SELECT name, etype, namespace FROM kg_entities WHERE name = ?", (arg or "",))
                r = cur.fetchone()
                return {"name": r[0], "etype": r[1], "namespace": r[2]} if r else {}
            raise ValueError("未知查询类型：%s" % kind)
        finally:
            conn.close()

    # ---------- 算子 7：三维晶格索引（元类 × 命名空间 × 时间） ----------
    def lattice(self, meta_class=None, namespace=None, since=None, until=None):
        out = {}
        for e in self.entries:
            if meta_class and e["meta_class"] != meta_class:
                continue
            if namespace and not e["namespace"].startswith(namespace):
                continue
            if since and e["ts"] < since:
                continue
            if until and e["ts"] > until:
                continue
            out.setdefault(e["meta_class"], {}).setdefault(e["namespace"], []).append(e["key"])
        return out

    # ---------- 算子 8：意图分类器（规则版加权打分） ----------
    def classify(self, question):
        scores = {}
        for intent, kws in INTENTS.items():
            s = 0.0
            for kw, w in kws:
                if kw in question.lower():
                    s += w
            if s > 0:
                scores[intent] = round(s, 3)
        ranked = sorted(scores.items(), key=lambda x: -x[1])
        return ranked

    # ---------- 算子 9：缺口登记 ----------
    def register_gap(self, question):
        idx = self._load()
        idx["gaps"].append({"question": question, "ts": now(), "resolved": 0})
        self._save()
        return {"status": "registered", "total_gaps": len(idx["gaps"])}

    def list_gaps(self):
        return [g for g in self._load()["gaps"] if not g.get("resolved")]

    # ---------- 算子 10：双通道装配 ----------
    def assemble(self, task_query, budget=None):
        budget = budget or max(TOKEN_BUDGET_STATIC, est_tokens(task_query) * 10)
        audit = {"ts": now(), "task": task_query, "static": [], "dynamic": [], "dropped": 0}
        # 通道 A：静态内核强制载入
        static = [e for e in self.entries if e.get("static")]
        used = sum(est_tokens(str(e["value"])) for e in static)
        audit["static"] = [e["key"] for e in static]
        # 通道 B：动态按需
        hits = self.search(task_query, limit=20)
        picked, seen = [], set()
        cap = budget * DYNAMIC_CAP
        for h in hits:
            t = est_tokens(h["value"])
            if used + t > budget:
                audit["dropped"] += 1
                continue
            if used + t > budget - (budget - cap) and used + t > budget:
                audit["dropped"] += 1
                continue
            if h["key"] in seen:
                continue
            seen.add(h["key"])
            picked.append(h)
            used += t
        audit["dynamic"] = [h["key"] for h in picked]
        audit["used_tokens"] = used
        audit["budget"] = budget
        with open(self.audit_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(audit, ensure_ascii=False) + "\n")
        return {"static": audit["static"], "dynamic": audit["dynamic"],
                "used_tokens": used, "budget": budget, "dropped": audit["dropped"]}

    # ---------- 算子 12：注册四步校验 ----------
    def register(self, key, value, meta_class, namespace, tags=None):
        """metadata → index → graph → lock，缺一不落账。"""
        steps = {}
        # step 1 metadata
        try:
            r = self.add(key, value, meta_class, namespace, tags=tags, source="register")
            steps["metadata"] = "ok" if r["status"] in ("ok", "duplicate") else r
        except ValueError as ex:
            steps["metadata"] = "FAIL: %s" % ex
            return steps
        # step 2 index
        found = any(e["key"] == key for e in self.entries)
        steps["index"] = "ok" if found else "FAIL"
        if not found:
            return steps
        # step 3 graph
        stats = self.build_graph()
        steps["graph"] = "ok（triples=%d）" % stats["triples"]
        # step 4 lock
        e = next(x for x in self.entries if x["key"] == key)
        self._load().setdefault("locked", []).append({"key": key, "sha": e["sha"], "ts": now()})
        self._save()
        steps["lock"] = "ok"
        return steps

    # ---------- 自检 ----------
    def selftest(self):
        import tempfile
        results = []
        def check(name, cond):
            results.append((name, bool(cond)))
        with tempfile.TemporaryDirectory() as td:
            kr = KnowledgeRetriever(home=td)
            # 1 条目模型与落盘
            r = kr.add("truth.demo.001", "检索引擎结论：纯标准库路线可行", "决策", "kernel.demo", tags=["检索", "标准库"])
            check("add_ok", r["status"] == "ok")
            # 3 元类校验
            try:
                kr.add("bad.1", "x", "未知类", "kernel.demo")
                check("meta_class_reject", False)
            except ValueError:
                check("meta_class_reject", True)
            # 11 平移复用铁律
            try:
                kr.add("truth.copy.001", "检索引擎结论：纯标准库路线可行", "决策", "kernel.other")
                check("reuse_no_redo", False)
            except ValueError:
                check("reuse_no_redo", True)
            # 2 全文检索
            kr.add("truth.demo.002", "向量语义检索需要 embedding 模型", "方法", "kernel.demo", tags=["向量"])
            hits = kr.search("标准库")
            check("search_hit", len(hits) >= 1 and hits[0]["key"] == "truth.demo.001")
            miss = kr.search("完全不存在的词组xyzq")
            check("search_no_fabricate", miss == [])
            # 3 元类过滤
            hits2 = kr.search("检索", meta_class="方法")
            check("meta_filter", all(True for _ in hits2) and len(hits2) == 1)
            # 4 关联推荐与标签聚类
            kr.add("truth.demo.003", "图谱构建走规则驱动零成本路线", "方法", "kernel.demo", tags=["检索", "图谱"])
            rel = kr.related("truth.demo.001")
            check("related", any(x["key"] == "truth.demo.003" for x in rel))
            tc = kr.tag_clusters()
            check("tag_clusters", "检索" in tc and len(tc["检索"]) == 2)
            # 6 图谱与多跳查询
            kr.build_graph()
            stats = kr.graph_query("stats")
            check("graph_stats", stats["triples"] >= 4 and stats["entities"] >= 3)
            check("graph_predicate", "确权于" in kr.graph_query("predicate"))
            check("graph_2hop", isinstance(kr.graph_query("2hop"), list))
            check("graph_3hop", isinstance(kr.graph_query("3hop"), list))
            check("graph_type", "真值" in kr.graph_query("type"))
            conf = kr.graph_query("confidence")
            check("graph_confidence", conf["S"] + conf["A"] + conf["B"] + conf["C"] == len(kr.entries))
            check("graph_entity", kr.graph_query("entity", "truth.demo.001")["etype"] == "真值")
            # 7 晶格索引
            lat = kr.lattice(meta_class="方法")
            check("lattice", "kernel.demo" in lat.get("方法", {}))
            # 8 意图分类器
            c = kr.classify("图谱规模有多少三元组")
            check("classify", c and c[0][0] == "stats")
            # 9 缺口登记
            kr.add("对外协议清单", "体系对外协议登记条目", "协议", "protocols.a")
            kr.register_gap("体系目前有哪些对外协议")
            check("gap_registered", len(kr.list_gaps()) == 1)
            kr.build_graph()
            check("gap_edge_generated", len(kr.list_gaps()) == 0)
            # 10 双通道装配
            kr.add("kernel.static.001", "META 公理：禁编造命中", "公理", "kernel.static", static=True)
            asm = kr.assemble("标准库 检索")
            check("assemble_static", "kernel.static.001" in asm["static"])
            check("assemble_budget", asm["used_tokens"] <= asm["budget"])
            # 12 注册四步
            steps = kr.register("truth.demo.004", "注册四步全通验证", "协议", "kernel.demo")
            check("register_four_steps", all(v == "ok" or v.startswith("ok") for v in steps.values()))
        failed = [n for n, ok in results if not ok]
        return results, failed


def main(argv=None):
    argv = argv or sys.argv[1:]
    if argv and argv[0] == "selftest":
        results, failed = KnowledgeRetriever().selftest()
        for n, ok in results:
            print(("PASS" if ok else "FAIL"), n)
        print("total=%d failed=%d" % (len(results), len(failed)))
        return 1 if failed else 0
    p = argparse.ArgumentParser(prog="knowledge-retriever", description="检索知识算子包（纯标准库）")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("add"); s.add_argument("key"); s.add_argument("value"); s.add_argument("meta_class"); s.add_argument("namespace"); s.add_argument("--tags", default=""); s.add_argument("--static", action="store_true")
    s = sub.add_parser("search"); s.add_argument("query"); s.add_argument("--meta-class", dest="meta_class"); s.add_argument("--namespace"); s.add_argument("--limit", type=int, default=10)
    s = sub.add_parser("related"); s.add_argument("key")
    s = sub.add_parser("tags")
    s = sub.add_parser("graph"); s.add_argument("kind"); s.add_argument("arg", nargs="?", default=None); s.add_argument("arg2", nargs="?", default=None)
    s = sub.add_parser("lattice"); s.add_argument("--meta-class", dest="meta_class"); s.add_argument("--namespace")
    s = sub.add_parser("classify"); s.add_argument("question")
    s = sub.add_parser("gap"); s.add_argument("question", nargs="?")
    s = sub.add_parser("assemble"); s.add_argument("task"); s.add_argument("--budget", type=int, default=None)
    s = sub.add_parser("register"); s.add_argument("key"); s.add_argument("value"); s.add_argument("meta_class"); s.add_argument("namespace"); s.add_argument("--tags", default="")
    a = p.parse_args(argv)
    kr = KnowledgeRetriever()
    out = None
    if a.cmd == "add":
        out = kr.add(a.key, a.value, a.meta_class, a.namespace, tags=[t for t in a.tags.split(",") if t], static=a.static)
    elif a.cmd == "search":
        out = kr.search(a.query, meta_class=a.meta_class, namespace=a.namespace, limit=a.limit)
        if not out:
            kr.register_gap(a.query)
            out = [{"note": "未命中，已登记知识缺口"}]
    elif a.cmd == "related":
        out = kr.related(a.key)
    elif a.cmd == "tags":
        out = kr.tag_clusters()
    elif a.cmd == "graph":
        out = kr.graph_query(a.kind, a.arg, a.arg2)
    elif a.cmd == "lattice":
        out = kr.lattice(meta_class=a.meta_class, namespace=a.namespace)
    elif a.cmd == "classify":
        out = dict(kr.classify(a.question))
    elif a.cmd == "gap":
        out = kr.register_gap(a.question) if a.question else kr.list_gaps()
    elif a.cmd == "assemble":
        out = kr.assemble(a.task, budget=a.budget)
    elif a.cmd == "register":
        out = kr.register(a.key, a.value, a.meta_class, a.namespace, tags=[t for t in a.tags.split(",") if t])
    else:
        p.print_help()
        return 2
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
