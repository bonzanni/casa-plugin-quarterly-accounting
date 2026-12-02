# tests/test_job_surface.py
"""The job's tool surface and casa.jobs, the no-Gmail
wording, the classification and freshness notes, and a queued check made visible."""
import datetime as _dt
import json, pathlib, subprocess, sys
import unittest
from tests._base import StoreCase, ROOT



class Surface(StoreCase):
    def test_tool_lists_agree_and_old_tools_are_gone(self):
        r = subprocess.run([sys.executable, str(ROOT / "scripts/check_tool_agreement.py")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        import qa_server, tools  # noqa: F401
        for gone in ("begin_pass", "end_pass", "continue_pass", "record_step", "more_work",  # removed-name: asserted absent
                     "job_report",                      # The relay is deleted
                     "request_package", "build_quarterly_package",  # removed-name: asserted absent
                     "list_projections", "record_observation"):     # removed-name: asserted absent
            self.assertNotIn(gone, qa_server.TOOLS)
        for new in ("job_next", "job_status", "request_work", "set_aside"):
            self.assertIn(new, qa_server.TOOLS)

    def test_the_plugin_declares_no_casa_job(self):
        """The work runs as a helper of the finance specialist's conversation: the manifest
        declares no Casa job, and keeps every other casa key."""
        m = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
        self.assertNotIn("jobs", m["casa"])
        self.assertEqual(set(m["casa"]), {"resultContract", "provides_tools", "eraseTool",
                                          "protectedTools"})
        self.assertEqual(m["version"], "0.15.2")

    def test_the_readme_and_changelog_name_the_casa_floor(self):
        readme = (ROOT / "README.md").read_text()
        self.assertNotIn("quietWhenScheduled", readme)
        self.assertIn("**0.14 → 0.15: needs Casa v0.390.0.**", readme)
        log = (ROOT / "CHANGELOG.md").read_text()
        self.assertTrue(log.startswith("# Changelog\n\n## 0.15.2\n\nSame store schema (17). "
                                       "Works with the Casa versions 0.15.0 works with."))
        self.assertIn("\n## 0.15.0\n\nNeeds Casa 0.390.0.", log)
        self.assertIn("#1301, #1302 and #1303", log)
        self.assertIn("v0.344.39", log)
        self.assertIn("quietWhenScheduled", log)
        self.assertNotIn("never released", log)
        self.assertIn("## 0.10.0", log)

    def test_gmail_absent_says_not_connected_not_reauthorise(self):
        import alerts, passes, views
        tok = self.pass_("cron")
        passes.record_probe(self.conn, tok, "gmail", False, absent=True)
        text = views.build_review(self.conn, view="status")["text"]
        self.assertIn("isn't connected for the finance specialist", text)
        self.assertNotIn("Re-authorise", text)

    def test_a_waived_freshness_window_is_disclosed(self):
        import views
        tok = self.pass_("cron")
        self.end_live_pass("complete", {"read_age_min": 75})
        self.assertIn("bank read from 75 minutes",
                      views.build_review(self.conn, view="status")["text"])

    def test_payments_awaiting_classification_are_said(self):
        import views
        tok = self.pass_("cron")
        self.end_live_pass("complete", {"awaiting_classification": 3})
        self.assertIn("3 payments still await classification",
                      views.build_review(self.conn, view="status")["text"])

    def test_a_queued_request_is_visible_in_status(self):
        import asks, views
        asks.request_work(self.conn, "check", "operator")
        self.assertIn("A check is waiting to start",
                      views.build_review(self.conn, view="status")["text"])


class SurfaceBound(StoreCase):
    """The same notes on a bound store's status sheet (not the not-set-up lines)."""
    def setUp(self):
        super().setUp()
        self.bind()

    def test_the_notes_lead_the_bound_status_sheet(self):
        import asks, db, views
        tok = self.pass_("cron")
        self.end_live_pass("complete", {"read_age_min": 75,
                                               "awaiting_classification": 1})
        t0 = _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0)
        with self.patch_clock(t0):
            asks.request_work(self.conn, "check", "operator")
        with self.patch_clock(t0 + _dt.timedelta(minutes=12)):
            text = " ".join(views.build_review(self.conn, view="status")["text"].split())
        self.assertIn("These results use a bank read from 75 minutes before they were "
                      "finished.", text)
        self.assertIn("1 payment still awaits classification — it's checked again once "
                      "classified.", text)
        self.assertIn("A check is waiting to start, asked 12 minutes ago.", text)
        self.assertLess(text.index("A check is waiting"), text.index("Accounting ·"))

    def test_the_gmail_absent_alert_is_not_a_reauthorisation(self):
        import alerts, passes
        tok = self.pass_("cron")
        passes.record_probe(self.conn, tok, "gmail", False, absent=True)
        self.streak()
        speak = alerts.pending_rendering(self.conn)
        self.assertIn("Gmail isn't connected for the finance specialist — invoices aren't "
                      "being searched.", " ".join(speak["text"].split()))
        self.assertNotIn("Re-authorise", speak["text"])
        # a Gmail that stopped letting the specialist in is still the re-authorisation
        tok = self.pass_("cron", take_over=True)
        passes.record_probe(self.conn, tok, "gmail", True)
        passes.record_probe(self.conn, tok, "gmail", False, "token expired")
        self.streak()
        self.assertIn("Re-authorise Gmail", alerts.pending_rendering(self.conn)["text"])

    def streak(self):
        """The Gmail line is said once the probe failed on
        alerts.GMAIL_RUNS runs in a row."""
        import alerts, db
        with db.tx(self.conn):
            self.conn.execute("UPDATE probes SET fail_runs=? WHERE kind='gmail'",
                              (alerts.GMAIL_RUNS,))


class ToolLayer(StoreCase):
    """The new tools through qa_server.handle, against this test's store."""
    def setUp(self):
        super().setUp()
        from tests.test_tools import _fresh_conn
        _fresh_conn(self)._CONN = self.conn

    def call(self, name, **args):
        import qa_server
        out = qa_server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                "params": {"name": name, "arguments": args}})
        text = out["result"]["content"][0]["text"]
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    def test_record_probe_takes_acq_and_absent(self):
        import qa_server, tools  # noqa: F401
        props = qa_server.TOOLS["record_probe"]["schema"]["properties"]
        self.assertEqual((props["acq"]["type"], props["absent"]["type"]),
                         ("integer", "boolean"))
        self.assertIn("acq", qa_server.TOOLS["import_ledger_export"]["schema"]["properties"])
        tok = self.pass_("cron")
        self.call("record_probe", pass_token=tok, kind="gmail", ok=False, absent=True)
        row = self.conn.execute("SELECT data_json FROM probes WHERE kind='gmail'").fetchone()
        self.assertTrue(json.loads(row[0])["absent"])
        self.call("record_probe", pass_token=tok, kind="bank_sync", ok=True, acq=7)
        row = self.conn.execute("SELECT data_json FROM probes WHERE kind='bank_sync'").fetchone()
        self.assertEqual(json.loads(row[0])["acq"], 7)
        self.assertEqual(self.call("record_probe", pass_token=tok, kind="gmail", ok=False,
                                   absent="true"), "refused: absent must be true or false")
        self.assertTrue(self.call("record_probe", pass_token=tok, kind="ledger", ok=True,
                                  acq=7).startswith("refused: acq goes only with"))

    def test_request_work_then_job_status_then_job_next(self):
        out = self.call("request_work", kind="check", trigger="operator")
        self.assertEqual(out["helper_task"], "Run the accounting work that is waiting: load "
                                             "the skill quarterly-job and follow it.")
        self.assertEqual(out["line"], "Checking the bank and your email — I'll post the "
                                      "result here.")
        self.assertEqual(self.call("job_status", run="0123abcd-0000"),
                         {"done": False, "text": None})
        first = self.call("job_next")
        self.assertIsInstance(first["pass_token"], int)
        self.assertEqual(first["unit"], "probes")
        self.assertEqual(self.call("job_status", run=first["run"]),
                         {"done": False, "text": None})
        self.assertTrue(self.call("job_next").startswith("refused: "))

    def test_the_descriptions_say_keep_going_and_never_a_claim(self):
        import qa_server, tools  # noqa: F401
        nxt = " ".join(qa_server.TOOLS["job_next"]["description"].split())
        for phrase in ("for a helper whose task says to load quarterly-job",
                       "Call job_next() first: it gives a pass_token and the run's id (`run`); "
                       "keep both.",
                       "Then after each unit job_next(pass_token=…).",
                       "Whenever you hold no pass_token (after a summary of your context, or "
                       "you were resumed), job_next(run=<your run>); if you no longer know your "
                       "run, job_next() and read what it says.",
                       "A task that says to take a run over gives your first call, "
                       "job_next(run=…, take_over=true), exactly.",
                       "A refusal that there is no unfinished run with that id: call job_next() "
                       "once more with no run. Any other refusal without a pass_token that does "
                       "not name your own run (no work is waiting, among them): end with its "
                       "text as your result.",
                       "Do exactly the unit it returns: reading, probes, snapshot, erasures, "
                       "filing, payment, mirror, view, post",
                       "keep going until `complete`; a unit left unfinished comes again",
                       "At every complete (also the one a take-over with nothing to carry gives), "
                       "end with its text, word for word, as your result, then one "
                       "line on what was posted in the chat: the `about` of each post or view "
                       "whose send was delivered, or that nothing was posted."):
            self.assertIn(phrase, nxt, phrase)
        self.assertNotIn("optional", nxt)
        import re
        for gone in (r"\bbatch", r"\bturn\b", r"\breport\b", r"job_id", r"started_by"):
            self.assertIsNone(re.search(gone, nxt), gone)
        self.assertEqual(set(qa_server.TOOLS["job_next"]["schema"]["properties"]),
                         {"run", "pass_token", "take_over"})
        status = " ".join(qa_server.TOOLS["job_status"]["description"].split())
        self.assertIn("never a claim", status)
        self.assertIn("`done` once it completed (it answered `complete`, or a take-over closed "
                      "it), with its closing `text`.", status)

    def test_the_desks_tools_describe_the_work_and_its_tasks(self):
        import qa_server, tools  # noqa: F401
        req = " ".join(qa_server.TOOLS["request_work"]["description"].split())
        for phrase in ("or when a schedule's line asks for the check",
                       "(kind=check, trigger=operator; a schedule's: trigger=cron)",
                       "before any helper starts",
                       "(one before the books' start moves the start, no question asked, when "
                       "no run is unfinished; while one is, nothing is recorded and the person "
                       "asks again once the check has finished)",
                       "`running` (a run not finished: its id, started_at, last_active, "
                       "closing), `waiting` (requests no run has taken), the exact task "
                       "texts `helper_task` and `take_over_task`, and `left_open`: per quarter "
                       "of the books with something open, oldest first, `missing` (required "
                       "payments without a document, as its missing view lists them, less "
                       "those the person stopped chasing) and `to_confirm` (matches waiting "
                       "for the person's confirmation). These count the books as stored: "
                       "while setup is stopped the views show the stop instead of the "
                       "payments; null when they could not be counted.",
                       "`next`: when a finished check left documents missing, what to read "
                       "before ending the turn.",
                       "Whether to leave a working helper, resume one, or start one with "
                       "exactly one of those tasks is yours to judge."):
            self.assertIn(phrase, req, phrase)
        st = " ".join(qa_server.TOOLS["ask_state"]["description"].split())
        self.assertIn("ask_state() reads how the accounting work stands", st)
        self.assertIn("`take_over_task`, `left_open` and `next` (`next`: when a finished check "
                      "left documents missing, what to read before ending the turn), as "
                      "request_work gives them", st)
        self.assertIn("call it once each time a helper you started for the work ends, "
                      "whatever it said", st)
        self.assertEqual(qa_server.TOOLS["ask_state"]["schema"]["required"], [])


class RefusalsNameNoRemovedTool(StoreCase):
    """A refusal the job can reach names the job's own
    tools, never a removed one."""
    def test_an_import_without_a_token_points_at_job_next(self):
        import db, ledger
        with self.assertRaises(db.Refusal) as cm:
            ledger.import_ledger_export(self.conn, path="x.csv", token=None,
                                        ledger_instance="whatever")
        self.assertEqual(str(cm.exception), "an import belongs to a pass: pass the "
                                            "pass_token job_next handed out")


class WhatAPostIsAbout(StoreCase):
    """A unit that posts says what its message is about: the first line of the rendering it
    offers, as the person reads it (views.displayed of the stored text's first line), cut
    at 120 characters. The helper reports it; it never sees more of the message."""

    def stored_first_line(self, rid) -> str:
        import views
        line = self.render_text(rid).split("\n", 1)[0]
        return views.clip(views.displayed(line), 120)

    def offered(self, units, kind):
        u = [x for x in units if x["unit"] == kind][-1]
        return u, (u["render_id"] if kind == "view" else u["render_ids"][0])

    def test_every_unit_that_posts_says_what_its_message_is_about(self):
        from tests.sim_job import JobDriver
        self.bind()
        drv = JobDriver(self, payments=1)
        # an actionable result: the end card, as a view
        u, rid = self.offered(drv.run_job(), "view")
        self.assertEqual(u["about"], self.stored_first_line(rid))
        self.assertTrue(u["about"].startswith("Q3 checked · 1 payment"), u["about"])
        # a run that never progresses, scheduled three times in a row: its pending alert
        # is posted alone
        real, drv._payment = drv._payment, (lambda u, token: None)
        for _ in range(3):
            units = drv.run_job(started_by="scheduled")
        u, alert = self.offered(units, "post")
        self.assertEqual(self.conn.execute("SELECT kind FROM alerts WHERE render_id=?",
                                           (alert,)).fetchone()[0], "run-incomplete")
        self.assertEqual(u["about"], self.stored_first_line(alert))
        self.assertIn("search incomplete", u["about"])
        alert_about = u["about"]
        # a plain result: everything accounted for, nothing to tap
        drv._payment = real
        self.setUp()
        self.bind()
        drv = JobDriver(self, payments=1)
        drv.gmail.invoice("Zapier", 1000, "EUR", "2026-07-05", "ORIGINAL")
        u, plain = self.offered(drv.run_job(), "post")
        self.assertIsNone(self.conn.execute("SELECT 1 FROM alerts WHERE render_id=?",
                                            (plain,)).fetchone())
        self.assertEqual(u["about"], self.stored_first_line(plain))
        self.assertTrue(u["about"].startswith("Q3 complete"), u["about"])
        self.assertNotEqual(u["about"], alert_about)

    def test_about_is_cut_at_120_characters(self):
        import loop
        long = "**" + "Zapier " * 40 + "** · 1 Dec 09:00:00\nsecond line"
        rid = self.insert_render("end", long)
        about = loop.about(self.conn, rid)
        self.assertEqual(len(about), 120)
        self.assertEqual(about, ("Zapier " * 40)[:119] + "…")
        short = self.insert_render("end", "**Q3 checked** · 1 Dec 09:00:00\nmore")
        self.assertEqual(loop.about(self.conn, short), "Q3 checked · 1 Dec 09:00:00")
