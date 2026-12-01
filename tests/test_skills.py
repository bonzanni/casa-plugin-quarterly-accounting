# tests/test_skills.py
"""Closes #41 — no skill or tool description assigns filing, asking or answering
to Ellen or a resident; the desk skill fits a fresh session; every flow is in it; the job skill names the simple loop's units."""
import re
from tests._base import ROOT

import unittest

DESK = (ROOT / "skills/quarterly-accounting/SKILL.md").read_text()
JOB = (ROOT / "skills/quarterly-job/SKILL.md").read_text()


# What Casa no longer offers a plugin's agents, and the brief lines it no longer writes
GONE = ("start_job", "emit_completion", "report_job_progress", "job_busy", "Job id",
        "Started by")


class Skills(unittest.TestCase):
    def test_nothing_served_names_a_tool_casa_no_longer_offers(self):
        import qa_server, tools  # noqa: F401
        served = [(str(p), p.read_text()) for p in sorted((ROOT / "skills").glob("**/SKILL.md"))]
        served += [(name, t["description"]) for name, t in qa_server.TOOLS.items()]
        self.assertGreater(len(served), 40)
        for where, text in served:
            for gone in GONE:
                self.assertNotIn(gone, text, (where, gone))

    def test_no_skill_names_ellen_or_a_resident(self):
        for p in sorted((ROOT / "skills").glob("*/SKILL.md")):
            t = p.read_text().replace('extraction_author="resident"', "")
            self.assertNotIn("Ellen", t, p)
            self.assertNotIn("resident", t.lower(), p)

    def test_the_desk_skill_fits_a_fresh_session(self):
        # 0.15.0: the desk starts the helper and judges the work's state (+1,800)
        self.assertLessEqual(len(DESK), 12_000)

    def test_the_desk_files_a_routed_file_itself(self):
        for s in ("list_inbound_files", "share_inbound_file", "ingest_document",
                  'extraction_author="desk"', 'source="manual-telegram"',
                  'request_work(kind="handover"', "helper_task"):
            self.assertIn(s, DESK, s)

    def test_the_desk_flows(self):
        for s in ("show_view", "propose_reading", "post_results", "post_package",
                  "record_delivery", "ask_state", "get_package", "propose_account",
                  "mark_rendering_delivered", "<silent/>", "forward it from Telegram",
                  'show_view(view="open")',
                  "Where a quarter stands",            # 0.11.2: intents, not phrases
                  "#1305", "check_setup",
                  'quarter=<the quarter named, else the one talked about'):  # #116
            self.assertIn(s, DESK, s)
        for gone in ("job_report", "apply_reply", "build_review(", "send_media", "email it",
                     "request_package", "note_render_id"):  # removed-name: asserted absent
            self.assertNotIn(gone, DESK, gone)

    def test_the_desk_never_calls_a_buttons_tool(self):
        for t in ("verdict", "apply_reading", "cancel_reading", "bind_account"):
            self.assertIsNone(re.search(rf"`{t}\(", DESK), t)

    def test_the_job_skill_has_the_simple_loops_units_and_no_relay(self):
        for unit in ("probes", "snapshot", "filing", "payment", "mirror", "post", "view"):
            self.assertIn(f"### `{unit}`", JOB, unit)
        for s in ("post_results", "show_view", "decide(", "record_mirror"):
            self.assertIn(s, JOB, s)
        # The job never builds or sends a package; the old units are gone
        for s in ("### `build`", "### `deliver`", "### `item`", "### `judge`",
                  "### `gmail-probe`", "post_package", "build_quarterly_package",  # removed-name: asserted absent
                  "stage_for_delivery"):
            self.assertNotIn(s, JOB, s)
        self.assertNotIn("job_report", JOB)
        self.assertNotIn("asking for work and relaying it", JOB.lower())


class T16DelegatedStart(unittest.TestCase):
    """A delegation asking finance to start the accounting check (naming
    quarterly-accounting:work) is the desk's check ask, never the helper's."""

    def test_the_run_skill_turns_a_turn_without_a_helpers_task_back_to_the_desk(self):
        body = JOB.split("---", 2)[2]
        head = " ".join(body[:600].split())
        self.assertIn("Only when your task says to load this skill.", head)
        self.assertIn("load skill quarterly-accounting", head)
        self.assertIn('`request_work(kind="check", trigger="operator")`, and the desk starts '
                      "a helper", head)

    def test_the_desk_asks_name_the_delegated_start(self):
        asks = DESK[DESK.index("## Asks"):DESK.index("## A file the operator sent")]
        flat = " ".join(asks.split())
        self.assertIn("a delegate relaying the operator's ask for that work (even naming "
                      "`quarterly-accounting:work`)", flat)                   # #103
        self.assertIn("never ask the delegate to", flat)

    def test_request_work_names_the_delegated_start(self):
        import qa_server, tools  # noqa: F401
        d = " ".join(qa_server.TOOLS["request_work"]["description"].split())
        self.assertIn("when the operator asks for the work, also relayed by a delegate (even "
                      "naming quarterly-accounting:work)", d)                # #103
        self.assertIn('A bare "check Q3" asks where the quarter stands', d)
        self.assertIn("kind=check, trigger=operator", d)
