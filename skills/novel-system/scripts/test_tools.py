#!/usr/bin/env python3
"""扩展层工具的单元测试。运行：python tools/test_tools.py"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import ledger  # noqa: E402
import revision  # noqa: E402


def run(mod, argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = mod.main(argv)
    return code, buf.getvalue()


def base_ledger():
    return {
        "schema": ledger.LEDGER_SCHEMA,
        "golden_finger": {
            "name": "测试金手指",
            "rules": [{"id": "R1", "text": "死后重开一世", "locked": False}],
            "counters": {"重开次数": {"max": 3, "start": 0}},
            "feedback_every_n_chapters": 5,
        },
        "resources": {"寿元": {"start": 60, "min": 0, "unit": "年"}},
        "locked_digest": None,
        "usage_log": [],
    }


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.d = self.tmp / "扩展"
        self.d.mkdir()
        ledger.save_json(self.d / ledger.LEDGER_FILE, base_ledger())
        ledger.save_json(self.d / ledger.KNOWLEDGE_FILE, {"schema": ledger.KNOWLEDGE_SCHEMA, "facts": []})
        self.D = ["--dir", str(self.d)]

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_use_and_derive(self):
        self.assertEqual(run(ledger, self.D + ["use", "--chapter", "4", "--counter", "重开次数", "--reason", "被暗算"])[0], 0)
        self.assertEqual(run(ledger, self.D + ["use", "--chapter", "6", "--resource", "寿元", "--delta", "-5", "--reason", "燃寿"])[0], 0)
        used, values = ledger.derive(ledger.load_json(self.d / ledger.LEDGER_FILE))
        self.assertEqual(used["重开次数"], 1)
        self.assertEqual(values["寿元"], 55)

    def test_counter_over_max_rejected(self):
        for ch in (1, 2, 3):
            self.assertEqual(run(ledger, self.D + ["use", "--chapter", str(ch), "--counter", "重开次数", "--reason", "x"])[0], 0)
        code, out = run(ledger, self.D + ["use", "--chapter", "4", "--counter", "重开次数", "--reason", "x"])
        self.assertEqual(code, 1)
        self.assertIn("超过上限", out)
        self.assertEqual(len(ledger.load_json(self.d / ledger.LEDGER_FILE)["usage_log"]), 3)

    def test_resource_below_min_rejected(self):
        code, out = run(ledger, self.D + ["use", "--chapter", "1", "--resource", "寿元", "--delta", "-61", "--reason", "x"])
        self.assertEqual(code, 1)
        self.assertIn("低于下限", out)

    def test_no_backfill(self):
        run(ledger, self.D + ["use", "--chapter", "10", "--feedback", "--reason", "x"])
        code, out = run(ledger, self.D + ["use", "--chapter", "8", "--feedback", "--reason", "x"])
        self.assertEqual(code, 1)
        self.assertIn("不回改", out)

    def test_unknown_counter(self):
        code, out = run(ledger, self.D + ["use", "--chapter", "1", "--counter", "不存在", "--reason", "x"])
        self.assertEqual(code, 1)
        self.assertIn("未定义", out)

    def test_lock_detects_tamper(self):
        self.assertEqual(run(ledger, self.D + ["lock"])[0], 0)
        self.assertEqual(run(ledger, self.D + ["check", "--no-git"])[0], 0)
        data = ledger.load_json(self.d / ledger.LEDGER_FILE)
        data["golden_finger"]["counters"]["重开次数"]["max"] = 999
        ledger.save_json(self.d / ledger.LEDGER_FILE, data)
        code, out = run(ledger, self.D + ["check", "--no-git"])
        self.assertEqual(code, 1)
        self.assertIn("锁定", out)
        self.assertEqual(run(ledger, self.D + ["lock"])[0], 1)
        self.assertEqual(run(ledger, self.D + ["lock", "--force", "--reason", "作者决定提高上限"])[0], 0)
        self.assertEqual(run(ledger, self.D + ["check", "--no-git"])[0], 0)
        self.assertEqual(len(ledger.load_json(self.d / ledger.LEDGER_FILE)["lock_history"]), 1)

    def test_feedback_gap_warning(self):
        run(ledger, self.D + ["use", "--chapter", "2", "--feedback", "--reason", "x"])
        code, out = run(ledger, self.D + ["check", "--no-git", "--current-chapter", "9"])
        self.assertEqual(code, 0)
        self.assertIn("没有体现", out)

    def test_facts_knows_and_gap(self):
        self.assertEqual(run(ledger, self.D + ["fact", "add", "--id", "K1", "--fact", "师姐会背刺", "--since", "1", "--who", "师姐"])[0], 0)
        self.assertEqual(run(ledger, self.D + ["fact", "learn", "--id", "K1", "--who", "主角", "--at", "4"])[0], 0)
        self.assertIn("0 条", run(ledger, self.D + ["knows", "--who", "主角", "--at", "3"])[1])
        self.assertIn("K1", run(ledger, self.D + ["knows", "--who", "主角", "--at", "4"])[1])
        self.assertIn("K1", run(ledger, self.D + ["gap", "--a", "师姐", "--b", "主角", "--at", "3"])[1])
        self.assertIn("0 条", run(ledger, self.D + ["gap", "--a", "师姐", "--b", "主角", "--at", "5"])[1])
        self.assertEqual(run(ledger, self.D + ["fact", "learn", "--id", "K1", "--who", "主角", "--at", "9"])[0], 1)

    def test_knowledge_append_only(self):
        old = {"schema": ledger.KNOWLEDGE_SCHEMA, "facts": [
            {"id": "K1", "fact": "甲", "truth": "作者真相", "since_chapter": 1, "known_by": [{"who": "读者", "since": 2}]}]}
        changed = json.loads(json.dumps(old))
        changed["facts"][0]["fact"] = "乙"
        errors, _ = ledger.check_knowledge(changed, old)
        self.assertTrue(any("改动" in e for e in errors))
        removed = {"schema": ledger.KNOWLEDGE_SCHEMA, "facts": []}
        errors, _ = ledger.check_knowledge(removed, old)
        self.assertTrue(any("删除" in e for e in errors))
        appended = json.loads(json.dumps(old))
        appended["facts"].append({"id": "K2", "fact": "丙", "since_chapter": 3, "known_by": []})
        appended["facts"][0]["known_by"].append({"who": "主角", "since": 5})
        errors, _ = ledger.check_knowledge(appended, old)
        self.assertEqual(errors, [])

    def test_template_files_pass(self):
        tpl = HERE.parent / "templates" / "book" / "扩展"
        if not tpl.exists():  # 在书项目里运行时，模板已复制到 扩展/
            tpl = HERE.parent / "扩展"
        code, out = run(ledger, ["--dir", str(tpl), "check", "--no-git"])
        self.assertEqual(code, 0, out)


class RevisionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cwd = os.getcwd()
        os.chdir(self.tmp)
        Path("正文").mkdir()
        self.ch = Path("正文/第012章_测试.md")
        self.ch.write_text("他深吸一口气，眼中闪过一丝坚定。\n主角拔剑。\n这一夜，注定无人入眠。\n", encoding="utf-8")

    def tearDown(self):
        os.chdir(self.cwd)
        shutil.rmtree(self.tmp)

    def test_edit_ratio(self):
        self.assertEqual(revision.edit_ratio("abc", "abc"), 0.0)
        self.assertEqual(revision.edit_ratio("a b c", "abc"), 0.0)
        self.assertGreater(revision.edit_ratio("abcdef", "uvwxyz"), 0.9)

    def test_snapshot_record_stats_phrases(self):
        self.assertEqual(run(revision, ["snapshot", str(self.ch)])[0], 0)
        self.ch.write_text("主角拔剑。\n剑尖还在滴血。\n", encoding="utf-8")
        code, out = run(revision, ["record", str(self.ch), "--reason", "删套话", "--tag", "套话", "--minutes", "12"])
        self.assertEqual(code, 0, out)
        rows = revision.read_jsonl(Path("修改库/修改记录.jsonl"))
        self.assertEqual(rows[0]["chapter"], 12)
        self.assertGreater(rows[0]["edit_ratio"], 0)
        self.assertTrue(Path("修改库/diff/第012章_测试.diff").exists())
        code, out = run(revision, ["stats", "--threshold", "0.05"])
        self.assertEqual(code, 0)
        self.assertIn("套话×1", out)
        segs = revision.removed_segments("他深吸一口气，眼中闪过一丝坚定。主角拔剑。", "主角拔剑。")
        self.assertTrue(any("深吸一口气" in s for s in segs))

    def test_record_requires_snapshot(self):
        code, out = run(revision, ["record", str(self.ch)])
        self.assertEqual(code, 1)
        self.assertIn("snapshot", out)

    def test_bad_tag(self):
        run(revision, ["snapshot", str(self.ch)])
        self.assertEqual(run(revision, ["record", str(self.ch), "--tag", "乱写"])[0], 2)

    def test_switch_signal(self):
        rows = [{"edit_ratio": r} for r in (0.3, 0.04, 0.03, 0.02)]
        s = revision.summarize(rows, window=3, threshold=0.05)
        self.assertEqual(s["below_threshold_streak"], 3)
        self.assertTrue(s["switch_signal"])
        s = revision.summarize(rows, window=4, threshold=0.05)
        self.assertFalse(s["switch_signal"])

    def test_prefer(self):
        a, b = Path("a.md"), Path("b.md")
        a.write_text("甲", encoding="utf-8")
        b.write_text("乙", encoding="utf-8")
        self.assertEqual(run(revision, ["prefer", "--a", "a.md", "--b", "b.md", "--winner", "a", "--reason", "b 反派降智"])[0], 0)
        self.assertEqual(len(revision.read_jsonl(Path("修改库/偏好.jsonl"))), 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
