# tests/test_desk_asks.py
"""Every ask returns its request_id and kind, and says how the work stands: the unfinished
run, the requests no run has taken, and the exact task to start a helper with. ask_state
reads the same, for one ask or for the work as a whole; desk filing."""
import re

from tests._base import StoreCase
from tests import test_job_claim as jc

HELPER = "Run the accounting work that is waiting: load the skill quarterly-job and follow it."


def take_over(run) -> str:
    return (HELPER + f" The earlier run {run} died: take it over with "
            f"job_next(run=\"{run}\", take_over=true).")


class Asks(StoreCase):
    def test_an_ask_returns_its_id_and_kind(self):
        import asks
        w = asks.request_work(self.conn, "check", "operator")
        self.assertEqual((w["kind"], type(w["request_id"])), ("work", int))

    def test_ask_state_queued_with_nothing_running_says_the_asks_line(self):
        import asks
        asks.request_work(self.conn, "check", "operator")
        self.run_job_to_complete()       # a run that answered complete
        r2 = asks.request_work(self.conn, "check", "operator")
        s = asks.ask_state(self.conn, "work", r2["request_id"])
        self.assertEqual((s["state"], s["running"], s["waiting"]), ("queued", None, 1))
        self.assertEqual(s["line"], asks.LINES["check"])
        self.assertEqual(s["helper_task"], HELPER)

    def test_ask_state_with_a_live_run_says_the_asks_line(self):
        import asks, job
        asks.request_work(self.conn, "check", "operator")
        _, run = job.claim(self.conn)                 # a live run, not complete
        r2 = asks.request_work(self.conn, "check", "operator")
        s = asks.ask_state(self.conn, "work", r2["request_id"])
        self.assertEqual(s["running"]["run"], run)
        self.assertFalse(s["running"]["closing"])
        self.assertEqual(s["line"], asks.LINES["check"])

    def test_job_status_is_done_once_the_run_completed(self):
        """A, job_status says `done` once the run answered
        `complete` (runs.completed_at) — never for a live run; it stamps nothing itself."""
        import job
        self.bind()
        _, live = self.claim_run()
        self.assertFalse(job.status(self.conn, live)["done"])
        self.assertIsNone(self.conn.execute("SELECT completed_at FROM runs WHERE job_id=?",
                                            (live,)).fetchone()[0])
        self.drive(take_over=live)
        out = job.status(self.conn, self.job_id)
        self.assertTrue(out["done"])
        # #47; 0.11.2: job.CARD_POSTED after a delivered end card
        self.assertRegex(out["text"], r"^Q\d \d{4} checked: |^Nothing to check |"
                                      + re.escape(job.CARD_POSTED))
        self.assertIsNone(job.current_run(self.conn))

    def test_ask_state_taken_done_and_refusals(self):
        """A: a taken work ask says its line; a finished one is done; unknown kinds and
        ids are refused in words."""
        import asks, db
        r = asks.request_work(self.conn, "check", "operator")
        with db.tx(self.conn):
            self.conn.execute("UPDATE work_requests SET state='taken' WHERE request_id=?",
                              (r["request_id"],))
        s = asks.ask_state(self.conn, "work", r["request_id"])
        self.assertEqual((s["state"], s["line"]), ("taken", asks.LINES["check"]))
        with db.tx(self.conn):
            self.conn.execute("UPDATE work_requests SET state='done' WHERE request_id=?",
                              (r["request_id"],))
        s = asks.ask_state(self.conn, "work", r["request_id"])
        self.assertEqual((s["state"], s["line"]), ("done", asks.DONE_ALREADY))
        # Package asks are gone with their requests
        for kind, rid in (("email", r["request_id"]), ("package", r["request_id"]),
                          ("work", 9999), ("work", None), (None, r["request_id"])):
            with self.assertRaises(db.Refusal):
                asks.ask_state(self.conn, kind, rid)

    def test_desk_filing_needs_no_token_and_resident_is_refused(self):
        import documents, db
        path = self.publish("inv.pdf", b"%PDF-1.4 x", producer="casa")
        out = documents.ingest_document(self.conn, source_path=path, kind="invoice",
                                        source="manual-telegram", extraction_author="desk")
        self.assertIn("doc_id", out)
        with self.assertRaises(db.Refusal):
            documents.ingest_document(self.conn, source_path=path, kind="invoice",
                                      source="manual-telegram", extraction_author="resident")


class TheWork(jc.RunCase):
    """What an ask and ask_state() say about the work: facts for the desk, which decides
    whether to start, resume or take over a helper."""

    def test_the_task_texts(self):
        import asks
        self.assertEqual(asks.HELPER_TASK, HELPER)
        self.assertEqual(asks.take_over_task("abc123"), take_over("abc123"))
        self.assertEqual(asks.CLOSING, "A check is just finishing. This is recorded and "
                                       "starts right after it.")

    def test_an_ask_with_nothing_running_says_what_to_start(self):
        import asks
        out = asks.request_work(self.conn, "check", "operator")
        self.assertEqual(out["line"], asks.LINES["check"])
        self.assertIsNone(out["running"])
        self.assertEqual(out["waiting"], 1)
        self.assertEqual(out["helper_task"], HELPER)
        self.assertIsNone(out["take_over_task"])
        self.assertNotIn("start_job", out)
        # a schedule's check asked beside it: still one task, two waiting
        out = asks.request_work(self.conn, "check", "cron")
        self.assertEqual((out["waiting"], out["helper_task"]), (2, HELPER))

    def test_an_ask_during_a_run_that_takes_it_starts_nothing(self):
        import asks, job
        self.ask()
        token, run = job.claim(self.conn)
        out = asks.request_work(self.conn, "check", "operator")
        self.assertEqual(out["line"], asks.LINES["check"])
        self.assertEqual(out["running"]["run"], run)
        self.assertFalse(out["running"]["closing"])
        self.assertEqual(set(out["running"]), {"run", "started_at", "last_active", "closing"})
        self.assertEqual(out["waiting"], 1)              # until the run's next job_next
        self.assertIsNone(out["helper_task"])
        self.assertEqual(out["take_over_task"], take_over(run))
        job.next_unit(self.conn, token)                  # the live pass takes it
        self.assertEqual(self.conn.execute("SELECT state FROM work_requests WHERE"
                                           " request_id=?", (out["request_id"],)).fetchone()[0],
                         "taken")

    def closing_by_probe(self):
        """A run whose pass a probe stopped: (its token, its id, the post it owes)."""
        import job
        self.ask()
        token, run = job.claim(self.conn)
        u = self.stop_by_probe(token)
        self.assertEqual(u["unit"], "post")
        return token, run, u

    def closing_by_message(self):
        """A run whose end message is composed while its pass is live: (its token, its id,
        the card it owes)."""
        self.bind()
        units = self.drive(stop_before="view")
        run = self.job_id
        self.assertEqual(units[-1]["unit"], "view")
        self.assertEqual(self.conn.execute("SELECT live FROM pass_marker").fetchone()[0], 1)
        self.assertIsNotNone(self.run_row(run)["end_render_id"])
        return self._job_driver.token, run, units[-1]

    def test_an_ask_during_a_closing_run_is_recorded_and_says_so(self):
        import asks, job
        for how in ("message", "probe"):
            with self.subTest(how=how):
                self.setUp()
                self._job_driver = None
                token, run, owed = getattr(self, f"closing_by_{how}")()
                pass_id = self.run_row(run)["pass_id"]
                out = asks.request_work(self.conn, "check", "operator")
                self.assertEqual(out["line"], asks.CLOSING)
                self.assertTrue(out["running"]["closing"])
                self.assertEqual(out["running"]["run"], run)
                self.assertEqual(out["waiting"], 1)
                self.assertIsNone(out["helper_task"])
                self.assertEqual(out["take_over_task"], take_over(run))
                rid = out["request_id"]
                self.assertEqual(self.conn.execute(
                    "SELECT state FROM work_requests WHERE request_id=?", (rid,)).fetchone()[0],
                    "queued")
                self.assertEqual(self.conn.execute(
                    "SELECT count(*) FROM work_requests WHERE request_id=? AND pass_id=?",
                    (rid, pass_id)).fetchone()[0], 0)
                s = asks.ask_state(self.conn, "work", rid)
                self.assertEqual((s["state"], s["line"]), ("queued", asks.CLOSING))
                # the closing run completes without taking it; the next run takes it
                self.assertEqual(self.finish(token, owed)["unit"], "complete")
                self.assertEqual(self.conn.execute(
                    "SELECT state FROM work_requests WHERE request_id=?", (rid,)).fetchone()[0],
                    "queued")
                _, nxt = job.claim(self.conn)
                self.assertNotEqual(nxt, run)
                self.assertEqual(tuple(self.conn.execute(
                    "SELECT state, pass_id FROM work_requests WHERE request_id=?",
                    (rid,)).fetchone()), ("taken", self.run_row(nxt)["pass_id"]))

    def test_ask_state_without_arguments_reads_the_work(self):
        import asks
        token, run, owed = self.closing_by_probe()
        asks.request_work(self.conn, "check", "operator")
        during = asks.ask_state(self.conn)
        self.assertEqual(set(during), {"running", "waiting", "helper_task", "take_over_task"})
        self.assertEqual((during["running"]["run"], during["waiting"]), (run, 1))
        self.assertEqual(during["take_over_task"], take_over(run))
        self.finish(token, owed)
        after = asks.ask_state(self.conn)
        self.assertEqual(after, {"running": None, "waiting": 1, "helper_task": HELPER,
                                 "take_over_task": None})
        # through the tool, with no argument
        self.assertEqual(self.call("ask_state"), after)
        # nothing queued: nothing to start
        self.setUp()
        self.assertEqual(asks.ask_state(self.conn), {"running": None, "waiting": 0,
                                                     "helper_task": None,
                                                     "take_over_task": None})

    def test_a_run_that_never_called_in_still_offers_its_take_over(self):
        """A run whose helper claimed and was never heard of again: every ask names it and
        offers the task that takes it over, and that task's call does take it over."""
        import asks, job
        self.ask()
        _, run = job.claim(self.conn)                    # its helper never calls again
        out = asks.request_work(self.conn, "check", "operator")
        self.assertEqual(out["running"]["run"], run)
        self.assertEqual(out["take_over_task"], take_over(run))
        self.assertEqual(asks.ask_state(self.conn)["take_over_task"], take_over(run))
        answer = self.call("job_next", run=run, take_over=True)
        self.assertEqual(answer["unit"], "probes")
        self.assertNotEqual(answer["run"], run)
        self.assertIsNotNone(self.run_row(run)["completed_at"])

    def test_a_before_the_books_ask_against_an_unfinished_run_records_nothing_and_says_so(self):
        import asks, job
        self.bind(watermark="2026-07-01")
        self.ask()
        _, run = job.claim(self.conn)
        n = self.count("work_requests")
        out = asks.request_work(self.conn, "check", "operator", quarter="2026-Q2")
        self.assertIsNone(out["request_id"])
        self.assertEqual(out["line"], "A check is running right now, so nothing was recorded. "
                                      "When it has finished, ask me again to do Q2.")
        self.assertEqual(out["running"]["run"], run)
        self.assertEqual(out["waiting"], 0)
        self.assertIsNone(out["helper_task"])
        self.assertEqual(out["take_over_task"], take_over(run))
        self.assertEqual(self.count("work_requests"), n)
        self.assertEqual(self.conn.execute("SELECT watermark FROM binding").fetchone()[0],
                         "2026-07-01")
