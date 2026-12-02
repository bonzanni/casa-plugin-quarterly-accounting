# tests/test_desk_asks.py
"""Every ask returns its request_id and kind, and says how the work stands: the unfinished
run, the requests no run has taken, and the exact task to start a helper with. ask_state
reads the same, for one ask or for the work as a whole; desk filing."""
import re

from tests._base import StoreCase
from tests import test_job_claim as jc

HELPER = "Run the accounting work that is waiting: load the skill quarterly-job and follow it."


NEXT = ("Documents are still missing (left_open). Before you end this turn, read them: "
        "build_review(view=\"missing\", quarter=\u2026) for each of {quarters}. Whether to chase "
        "any of them, and with whom, is your call and your role's rules'; if you already "
        "chased exactly these and nothing changed, do nothing. Nothing you write in this turn "
        "is shown to the person: if they should know something the result card does not say, "
        "send it with send_message.")


CARD_POSTED = "The result card is posted in the chat; there is nothing to add."
CARD_POSTED_MISSING = ("The result card is posted in the chat. Documents are still missing: the "
                       "desk calls ask_state() and, when it gives a next, follows it before "
                       "ending the turn.")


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
                                      + re.escape(job.CARD_POSTED) + "|"
                                      + re.escape(job.CARD_POSTED_MISSING))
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
        self.assertEqual(set(during), {"running", "waiting", "helper_task", "take_over_task",
                                       "left_open", "next"})
        self.assertEqual((during["running"]["run"], during["waiting"]), (run, 1))
        self.assertEqual(during["take_over_task"], take_over(run))
        self.finish(token, owed)
        after = asks.ask_state(self.conn)
        self.assertEqual(after, {"running": None, "waiting": 1, "helper_task": HELPER,
                                 "take_over_task": None, "left_open": [], "next": None})
        # through the tool, with no argument
        self.assertEqual(self.call("ask_state"), after)
        # nothing queued: nothing to start
        self.setUp()
        self.assertEqual(asks.ask_state(self.conn), {"running": None, "waiting": 0,
                                                     "helper_task": None,
                                                     "take_over_task": None,
                                                     "left_open": [], "next": None})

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


class LeftOpen(jc.RunCase):
    """After a check, the state answer also says what the books still lack, per quarter:
    the payments its missing view lists and the matches the views ask the person to
    confirm. The numbers are the views' own, checked here against the views of the same
    store."""

    def setUp(self):
        super().setUp()
        from tests.test_quarter_e2e import pin_clock
        pin_clock(self)

    def books(self, watermark="2026-07-01"):
        """A bound store and a bank with no payments yet (tests/sim_job.py)."""
        from tests.sim_job import JobDriver
        self.bind(watermark=watermark)
        self.drv = JobDriver(self, payments=0)
        return self.drv

    def check(self):
        """One check run to its end, as a helper runs it."""
        import job
        units = self.drv.run_job(started_by="operator")
        self.assertEqual(units[-1]["unit"], "complete")
        self.assertIsNone(job.current_run(self.conn))

    def pages(self, view, quarter) -> list:
        """Every page of `view` for `quarter`, the first one asked for and each next one
        through the continuation the page before returned."""
        import views
        r = views.build_review(self.conn, view=view, quarter=quarter, page=1)
        out = [r]
        while r["next"] is not None:
            r = views.build_review(self.conn, **r["next"])
            out.append(r)
        return out

    def seen(self, quarter) -> tuple:
        """What the person is shown for `quarter`, over every page: the rows of the missing
        view's Missing table (its first section; the rows after the "Not classified yet"
        title are not missing ones), and the matches of that quarter the check view asks to
        confirm."""
        import views, work
        missing = 0
        for r in self.pages("missing", quarter):
            section = r["text"].split("**Not classified yet**")[0]
            missing += sum(1 for line in section.split("\n") if line.startswith("| ")
                           and not line.startswith(("| Payment |", "| ---")))
        confirm = sum(1 for r in self.pages("check", quarter)
                      for p in views.render_items(self.conn, r["render_id"])
                      if work.describe(self.conn, p)["quarter"] == quarter)
        return missing, confirm

    def test_the_state_answer_lists_what_a_finished_check_left_open(self):
        import asks, views, work
        drv = self.books()
        rows = drv.quarter_fixture()       # Twilio: nothing anywhere; OpenRouter: a USD look-alike
        mailchimp = drv.pay_once("Mailchimp", 1300, "2026-08-14")        # nothing anywhere
        self.check()
        left = asks.ask_state(self.conn)["left_open"]
        self.assertEqual(left, [{"quarter": "2026-Q3", "missing": 2, "to_confirm": 1}])
        # the views' own numbers for the same store
        self.assertEqual(views.show_counts(self.conn, "2026-Q3"), (2, 1))
        self.assertEqual(work.list_quarter_state(self.conn, "2026-Q3")["counts"]["proposed"], 1)
        self.assertEqual(self.seen("2026-Q3"), (2, 1))
        self.assertEqual({d["pid"] for d in (work.describe(self.conn, p) for p in
                                             (rows[4], drv.pid_of(mailchimp)))
                          if views._is_missing(d)}, {rows[4], drv.pid_of(mailchimp)})

    def test_a_quarter_with_nothing_open_is_not_listed(self):
        import asks, views
        drv = self.books()
        drv.pay_once("Adobe", 10000, "2026-07-03")
        drv.gmail.invoice("Adobe", 10000, "EUR", "2026-07-03", "ADB-07")
        drv.pay_once("Savings", 50000, "2026-07-10", tags="internal-transfer")
        self.check()
        self.assertEqual(asks.ask_state(self.conn)["left_open"], [])
        self.assertEqual(views.show_counts(self.conn, "2026-Q3"), (0, 0))
        self.assertEqual(len(views.membership(self.conn, "status", "2026-Q3")), 2)

    def test_nice_to_have_payments_are_not_counted_as_missing(self):
        import asks, views
        drv = self.books()
        drv.pay_once("Adobe", 10000, "2026-07-03")
        drv.gmail.invoice("Adobe", 10000, "EUR", "2026-07-03", "ADB-07")
        tax = drv.pay_once("Belastingdienst", 50000, "2026-07-31", tags="taxes,vat")
        self.check()
        self.assertEqual(asks.ask_state(self.conn)["left_open"], [])
        # it is unmatched, and the nice-to-have list shows it
        r = views.build_review(self.conn, view="rest", quarter="2026-Q3")
        self.assertEqual(views.render_items(self.conn, r["render_id"]), [drv.pid_of(tax)])

    def test_a_payment_no_longer_chased_is_not_counted_as_missing(self):
        """The person stopped chasing a missing document: the missing view still lists it
        ("No longer chased.") and the button still counts it, but it is no longer open work."""
        import asks, views, work
        drv = self.books()
        twilio = drv.pay_once("Twilio", 2000, "2026-07-21")              # nothing anywhere
        mailchimp = drv.pay_once("Mailchimp", 1300, "2026-08-14")        # nothing anywhere
        self.check()
        self.assertEqual(asks.ask_state(self.conn)["left_open"],
                         [{"quarter": "2026-Q3", "missing": 2, "to_confirm": 0}])
        self.granted(work.leave_missing_in_tx, [drv.pid_of(twilio)])
        self.assertEqual(asks.ask_state(self.conn)["left_open"],
                         [{"quarter": "2026-Q3", "missing": 1, "to_confirm": 0}])
        self.assertEqual(views.show_counts(self.conn, "2026-Q3"), (2, 0))
        r = views.build_review(self.conn, view="missing", quarter="2026-Q3")
        self.assertIn("No longer chased.", r["text"])
        self.assertEqual(len(views.render_items(self.conn, r["render_id"])), 2)
        self.granted(work.leave_missing_in_tx, [drv.pid_of(mailchimp)])
        self.assertEqual(asks.ask_state(self.conn)["left_open"], [])
        # one stopped while it also asks who the payment was to: still not open work (the
        # view prints the question instead of "No longer chased.")
        adobe = drv.pay_once("Adobe", 1700, "2026-09-02")
        self.check()
        self.assertEqual(asks.ask_state(self.conn)["left_open"],
                         [{"quarter": "2026-Q3", "missing": 1, "to_confirm": 0}])
        import db
        with db.tx(self.conn):
            self.conn.execute("UPDATE projections SET identity_question=1 WHERE pid=?",
                              (drv.pid_of(adobe),))
        self.granted(work.leave_missing_in_tx, [drv.pid_of(adobe)])
        self.assertTrue(work.describe(self.conn, drv.pid_of(adobe))["identity_question"])
        self.assertEqual(asks.ask_state(self.conn)["left_open"], [])

    def test_a_long_missing_list_is_counted_over_every_page_of_the_view(self):
        """More missing payments than one page of the view holds: the count is every row of
        every page, followed through the continuation, never one page's."""
        import asks
        self.small_pages()
        drv = self.books()
        for i in range(70):
            drv.pay_once(f"Supplier {i:02d} with a rather long trading name", 1000 + i,
                         f"2026-08-{i % 28 + 1:02d}")
        self.check()
        self.assertGreater(len(self.pages("missing", "2026-Q3")), 1)
        self.assertEqual(self.seen("2026-Q3"), (70, 0))
        self.assertEqual(asks.ask_state(self.conn)["left_open"],
                         [{"quarter": "2026-Q3", "missing": 70, "to_confirm": 0}])

    def test_an_unclassified_payment_is_not_counted_as_missing(self):
        """A payment not classified yet is no missing document: the missing view says nothing
        is missing and lists it under "Not classified yet"."""
        import asks
        drv = self.books()
        drv.pay_once("Parked", 1500, "2026-07-11", tags="awaiting-operator")
        self.check()
        (page,) = self.pages("missing", "2026-Q3")
        self.assertIn("Nothing is missing.", page["text"])
        self.assertIn("**Not classified yet**", page["text"])
        self.assertEqual(self.seen("2026-Q3"), (0, 0))
        self.assertEqual(asks.ask_state(self.conn)["left_open"], [])

    def test_a_closing_check_gives_the_counts_too(self):
        """A check whose end message is composed while its pass is still live: both desk
        calls give the books' counts, the same as the views show."""
        import asks
        drv = self.books()
        drv.quarter_fixture()
        self._job_driver = drv
        units = self.drive(stop_before="view")
        self.assertEqual(units[-1]["unit"], "view")
        want = [{"quarter": "2026-Q3", "missing": 1, "to_confirm": 1}]
        state = asks.ask_state(self.conn)
        self.assertTrue(state["running"]["closing"])
        self.assertEqual(state["left_open"], want)
        out = asks.request_work(self.conn, "check", "operator")
        self.assertEqual((out["line"], out["left_open"]), (asks.CLOSING, want))
        self.assertEqual(self.seen("2026-Q3"), (1, 1))

    def test_a_payment_before_the_start_of_the_books_is_not_counted(self):
        """A bank date written without dashes (20260330) is a day before the books' start
        (1 July): outside the books, never counted."""
        import asks
        drv = self.books()
        drv.pay_once("Twilio", 2000, "2026-07-21")                       # nothing anywhere
        drv.pay_once("Early", 1500, "20260330")                          # nothing anywhere
        self.check()
        self.assertEqual(asks.ask_state(self.conn)["left_open"],
                         [{"quarter": "2026-Q3", "missing": 1, "to_confirm": 0}])
        self.assertEqual(self.seen("2026-Q1"), (0, 0))

    def test_a_payment_with_an_unreadable_date_does_not_break_the_state_answer(self):
        """A bank row dated 2026-09-31 is no day and so in no quarter: it is left out, the
        readable payments are counted, and both desk calls answer and record."""
        import asks
        drv = self.books()
        drv.pay_once("Twilio", 2000, "2026-07-21")                       # nothing anywhere
        self.check()
        odd = drv.pay_once("Odd", 1500, "2026-09-31")
        self._job_driver = drv
        self.drive(stop_before="filing")               # the next run imports it
        self.assertIsNotNone(drv.pid_of(odd))
        want = [{"quarter": "2026-Q3", "missing": 1, "to_confirm": 0}]
        self.assertEqual(asks.ask_state(self.conn)["left_open"], want)
        before = self.count("work_requests")
        out = asks.request_work(self.conn, "check", "operator")
        self.assertEqual(out["left_open"], want)
        self.assertEqual(self.count("work_requests"), before + 1)
        self.assertIsNotNone(self.conn.execute("SELECT 1 FROM work_requests WHERE request_id=?",
                                               (out["request_id"],)).fetchone())

    def test_a_failure_while_counting_leaves_the_answer_whole(self):
        """Counting fails for a reason of its own: `left_open` is null (unknown), every other
        fact is as before, the ask is recorded, and one line says why."""
        import asks, contextlib, io, views
        drv = self.books()
        drv.pay_once("Twilio", 2000, "2026-07-21")
        self.check()

        def broken(conn):
            raise RuntimeError("counting failed")
        self.patch(views, "left_open", broken)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            state = asks.ask_state(self.conn)
            before = self.count("work_requests")
            out = asks.request_work(self.conn, "check", "operator")
        self.assertEqual(state, {"running": None, "waiting": 0, "helper_task": None,
                                 "take_over_task": None, "left_open": None, "next": None})
        self.assertEqual((out["line"], out["waiting"], out["helper_task"], out["left_open"]),
                         (asks.LINES["check"], 1, HELPER, None))
        self.assertEqual(self.count("work_requests"), before + 1)
        self.reopen()                                  # committed, not rolled back
        self.assertEqual(self.count("work_requests"), before + 1)
        self.assertEqual(err.getvalue().count("left_open: not counted (RuntimeError"), 2)

    def test_a_failed_diagnostic_write_does_not_break_the_state_answer(self):
        """Counting fails and so does the line that says so (stderr is a pipe nobody reads
        any more): the answer still says `left_open` is null, and the ask is recorded."""
        import asks, contextlib, views

        class Closed:
            def write(self, text):
                raise OSError("the reader has gone")

            def flush(self):
                raise OSError("the reader has gone")

        def failing(conn):
            raise RuntimeError("counting failed")
        self.bind()
        self.patch(views, "left_open", failing)
        before = self.count("work_requests")
        with contextlib.redirect_stderr(Closed()):
            self.assertIsNone(asks.ask_state(self.conn)["left_open"])
            out = asks.request_work(self.conn, "check", "operator")
        self.assertIsNone(out["left_open"])
        self.reopen()
        self.assertEqual(self.count("work_requests"), before + 1)

    def test_the_counting_guard_lets_an_interrupt_through(self):
        """Only an ordinary error while counting gives null: an interrupt or an exit raised
        inside the counting stops the call, as it would without this fact."""
        import asks, contextlib, io, views
        self.bind()
        for stop in (KeyboardInterrupt, SystemExit):
            def raising(conn, stop=stop):
                raise stop()
            with self.subTest(stop=stop.__name__), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                self.patch(views, "left_open", raising)
                with self.assertRaises(stop):
                    asks.ask_state(self.conn)
                self.assertEqual(err.getvalue(), "")

        def failing(conn):
            raise RuntimeError("counting failed")
        self.patch(views, "left_open", failing)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertIsNone(asks.ask_state(self.conn)["left_open"])

    def test_a_payment_on_the_first_day_of_the_books_is_counted(self):
        """The books' first day is in the books; a quarter's last day and the next one's
        first day each land in their own quarter."""
        import asks
        drv = self.books(watermark="2026-07-01")
        drv.pay_once("First day", 2000, "2026-07-01")                    # nothing anywhere
        drv.pay_once("Last day", 2100, "2026-09-30")                     # nothing anywhere
        drv.pay_once("Next quarter", 2200, "2026-10-01")                 # nothing anywhere
        self.check()
        self.assertEqual(asks.ask_state(self.conn)["left_open"],
                         [{"quarter": "2026-Q3", "missing": 2, "to_confirm": 0},
                          {"quarter": "2026-Q4", "missing": 1, "to_confirm": 0}])
        self.assertEqual((self.seen("2026-Q3"), self.seen("2026-Q4")), ((2, 0), (1, 0)))

    def test_the_start_of_the_books_is_compared_as_a_day_in_any_date_format(self):
        """A bank date in ISO week form (2026-W14-1, Monday 30 March) is a day before the
        books' start (1 July): its text sorts after any dashed or undashed date, its day does
        not. Outside the books, never counted."""
        import asks
        drv = self.books()
        drv.pay_once("Twilio", 2000, "2026-07-21")                       # nothing anywhere
        drv.pay_once("Week dated", 1500, "2026-W14-1")                   # nothing anywhere
        self.check()
        self.assertEqual(asks.ask_state(self.conn)["left_open"],
                         [{"quarter": "2026-Q3", "missing": 1, "to_confirm": 0}])

    def test_a_required_credit_note_without_a_document_is_counted(self):
        """Money back on a refund needs a credit note (required): without one it is a row of
        the missing view's Missing table, and counted as missing."""
        import asks, work
        drv = self.books()
        (refund,) = drv._add_rows([("Webshop", 2500, "2026-08-10", "refund", "BOOK", "CRDT")])
        self.check()
        d = work.describe(self.conn, drv.pid_of(refund))
        self.assertEqual(d["expectation"]["kind"], "credit-note")
        self.assertEqual(d["expectation"]["tier"], "required")
        self.assertEqual(self.seen("2026-Q3"), (1, 0))
        self.assertEqual(asks.ask_state(self.conn)["left_open"],
                         [{"quarter": "2026-Q3", "missing": 1, "to_confirm": 0}])

    def steps_to(self, unit) -> dict:
        """The claimed run's units carried out until one of kind `unit` is handed out."""
        for _ in range(400):
            u = self.drv.next()
            if u["unit"] == unit:
                return u
            self.assertNotEqual(u["unit"], "complete", unit)
            self.drv.do(u, self.drv.token)
        raise AssertionError(f"no {unit} unit")

    def test_the_next_text(self):
        import asks
        self.assertEqual(asks.NEXT_MISSING, NEXT)

    def test_next_names_the_missing_view_after_a_check_that_left_documents_missing(self):
        import asks
        drv = self.books()
        drv.pay_once("Twilio", 2000, "2026-07-21")                       # nothing anywhere
        self.check()
        state = asks.ask_state(self.conn)
        self.assertEqual(state["left_open"],
                         [{"quarter": "2026-Q3", "missing": 1, "to_confirm": 0}])
        self.assertEqual(state["next"], NEXT.format(quarters="2026-Q3"))
        self.assertEqual(self.call("ask_state")["next"], NEXT.format(quarters="2026-Q3"))

    def test_next_is_null_while_work_runs_or_waits(self):
        import asks
        drv = self.books()
        drv.pay_once("Twilio", 2000, "2026-07-21")                       # nothing anywhere
        self.check()
        out = asks.request_work(self.conn, "check", "operator")         # waits
        self.assertEqual((out["waiting"], out["next"]), (1, None))
        self.assertEqual(asks.ask_state(self.conn)["next"], None)
        drv.claim(started_by="operator")                                 # takes it: runs
        self.steps_to("snapshot")
        state = asks.ask_state(self.conn)
        self.assertIsNotNone(state["running"])
        self.assertTrue(state["left_open"])
        self.assertIsNone(state["next"])
        self.steps_to("view")                                            # closing
        state = asks.ask_state(self.conn)
        self.assertTrue(state["running"]["closing"])
        self.assertTrue(state["left_open"])
        self.assertIsNone(state["next"])

    def test_next_is_null_when_nothing_is_missing(self):
        import asks
        drv = self.books()
        drv.pay_once("Adobe", 10000, "2026-07-03")
        drv.gmail.invoice("Adobe", 10000, "EUR", "2026-07-03", "ADB-07")
        self.check()
        state = asks.ask_state(self.conn)
        self.assertEqual((state["left_open"], state["next"]), ([], None))
        drv.pay_once("OpenRouter", 1899, "2026-07-14")                   # a USD look-alike
        drv.gmail.invoice("OpenRouter", 2200, "USD", "2026-07-13", "OR-551")
        self.check()
        state = asks.ask_state(self.conn)
        self.assertEqual(state["left_open"],
                         [{"quarter": "2026-Q3", "missing": 0, "to_confirm": 1}])
        self.assertIsNone(state["next"])

    def test_next_names_every_quarter_with_missing_documents_oldest_first(self):
        import asks
        drv = self.books(watermark="2026-04-01")
        drv.pay_once("OpenRouter", 1899, "2026-05-14")                   # a USD look-alike
        drv.gmail.invoice("OpenRouter", 2200, "USD", "2026-05-13", "OR-551")
        drv.pay_once("Twilio", 2000, "2026-07-21")                       # nothing anywhere
        self.check()
        # the run's stored closing words: a document is missing in Q3, not in Q2
        self.assertEqual(self.run_row(drv.run)["end_text"], CARD_POSTED_MISSING)
        state = asks.ask_state(self.conn)
        self.assertEqual(state["left_open"],
                         [{"quarter": "2026-Q2", "missing": 0, "to_confirm": 1},
                          {"quarter": "2026-Q3", "missing": 1, "to_confirm": 0}])
        self.assertEqual(state["next"], NEXT.format(quarters="2026-Q3"))
        drv.pay_once("Mailchimp", 1300, "2026-05-21")                    # nothing anywhere
        self.check()
        state = asks.ask_state(self.conn)
        self.assertEqual([(e["quarter"], e["missing"]) for e in state["left_open"]],
                         [("2026-Q2", 1), ("2026-Q3", 1)])
        self.assertEqual(state["next"], NEXT.format(quarters="2026-Q2, 2026-Q3"))

    def test_next_is_null_when_the_count_failed(self):
        import asks, contextlib, io, views
        drv = self.books()
        drv.pay_once("Twilio", 2000, "2026-07-21")                       # nothing anywhere
        self.check()
        self.assertIsNotNone(asks.ask_state(self.conn)["next"])

        def failing(conn):
            raise RuntimeError("counting failed")
        self.patch(views, "left_open", failing)
        with contextlib.redirect_stderr(io.StringIO()):
            state = asks.ask_state(self.conn)
        self.assertEqual((state["left_open"], state["next"]), (None, None))

    def test_the_closing_texts(self):
        import job
        self.assertEqual((job.CARD_POSTED, job.CARD_POSTED_MISSING),
                         (CARD_POSTED, CARD_POSTED_MISSING))

    def test_the_closing_text_points_at_next_when_documents_are_missing(self):
        import asks, job
        drv = self.books()
        drv.pay_once("Twilio", 2000, "2026-07-21")                       # nothing anywhere
        units = drv.run_job(started_by="operator")
        self.assertEqual(units[-1], {**units[-1], "unit": "complete",
                                     "text": CARD_POSTED_MISSING})
        self.assertEqual(job.status(self.conn, drv.run)["text"], CARD_POSTED_MISSING)
        self.assertEqual(asks.ask_state(self.conn)["next"], NEXT.format(quarters="2026-Q3"))

    def test_the_closing_text_is_plain_when_nothing_is_missing(self):
        import asks, job
        drv = self.books()
        drv.pay_once("Adobe", 10000, "2026-07-03")
        drv.gmail.invoice("Adobe", 10000, "EUR", "2026-07-03", "ADB-07")
        drv.pay_once("OpenRouter", 1899, "2026-07-14")                   # only to confirm
        drv.gmail.invoice("OpenRouter", 2200, "USD", "2026-07-13", "OR-551")
        units = drv.run_job(started_by="operator")
        self.assertEqual((units[-1]["unit"], units[-1]["text"]), ("complete", CARD_POSTED))
        self.assertEqual(job.status(self.conn, drv.run)["text"], CARD_POSTED)
        self.assertEqual(asks.ask_state(self.conn)["left_open"],
                         [{"quarter": "2026-Q3", "missing": 0, "to_confirm": 1}])

    def test_the_closing_text_is_plain_when_the_count_failed(self):
        import contextlib, io, job, views
        drv = self.books()
        drv.pay_once("Twilio", 2000, "2026-07-21")                       # nothing anywhere

        def failing(conn):
            raise RuntimeError("counting failed")
        self.patch(views, "left_open", failing)
        with contextlib.redirect_stderr(io.StringIO()):
            units = drv.run_job(started_by="operator")
        self.assertEqual((units[-1]["unit"], units[-1]["text"]), ("complete", CARD_POSTED))
        self.assertEqual(job.status(self.conn, drv.run)["text"], CARD_POSTED)

    def test_two_quarters_are_listed_oldest_first(self):
        import asks, views
        drv = self.books(watermark="2026-04-01")
        q3 = drv.pay_once("Mailchimp", 1300, "2026-08-14")               # nothing anywhere
        self.check()
        q2 = drv.pay_once("Twilio", 2000, "2026-05-21")                  # nothing anywhere
        self.check()
        self.assertLess(drv.pid_of(q3), drv.pid_of(q2))      # the newer quarter's came first
        self.assertEqual(asks.ask_state(self.conn)["left_open"],
                         [{"quarter": "2026-Q2", "missing": 1, "to_confirm": 0},
                          {"quarter": "2026-Q3", "missing": 1, "to_confirm": 0}])
        self.assertEqual((views.show_counts(self.conn, "2026-Q2")[0],
                          views.show_counts(self.conn, "2026-Q3")[0]), (1, 1))

    def test_a_guessed_pairing_is_to_confirm_as_the_check_view_shows_it(self):
        """A machine pairing it was not sure of is matched, and the check view still asks the
        person about it: it counts as to confirm, as the [Show matches to confirm] count does."""
        import asks, views
        self.sheet_fixture(guesses=2)
        self.assertEqual(asks.ask_state(self.conn)["left_open"],
                         [{"quarter": "2026-Q3", "missing": 0, "to_confirm": 2}])
        self.assertEqual(views.show_counts(self.conn, "2026-Q3"), (0, 2))
        self.assertEqual(self.seen("2026-Q3"), (0, 2))

    def test_request_work_carries_left_open_too(self):
        import asks, job
        drv = self.books()
        drv.quarter_fixture()
        self.check()
        left = asks.ask_state(self.conn)["left_open"]
        self.assertTrue(left)
        out = asks.request_work(self.conn, "check", "operator")
        self.assertEqual(out["left_open"], left)
        self.assertEqual(self.call("request_work", kind="check", trigger="cron")["left_open"],
                         left)
        # while a run is unfinished the books as stored are still given
        _, run = job.claim(self.conn)
        out = asks.request_work(self.conn, "check", "operator")
        self.assertEqual((out["running"]["run"], out["left_open"]), (run, left))
        self.assertEqual(self.call("ask_state")["left_open"], left)

    def test_reading_the_state_writes_nothing(self):
        import asks
        drv = self.books()
        drv.quarter_fixture()
        self.check()
        dump, changes = list(self.conn.iterdump()), self.conn.total_changes
        left = asks.ask_state(self.conn)["left_open"]
        self.assertEqual(self.call("ask_state")["left_open"], left)      # no pass token
        self.assertTrue(left)
        self.assertEqual(self.conn.total_changes, changes)
        self.assertEqual(list(self.conn.iterdump()), dump)

    def test_no_books_yet_gives_an_empty_list(self):
        import asks
        self.assertEqual(asks.ask_state(self.conn)["left_open"], [])       # nothing bound
        self.assertEqual(self.call("ask_state")["left_open"], [])
        self.bind()                                                        # no quarter covered
        self.assertEqual(asks.ask_state(self.conn)["left_open"], [])
        self.assertEqual(asks.request_work(self.conn, "check", "operator")["left_open"], [])


class LeftOpenMatrix(jc.RunCase):
    """`left_open` against an independent reading of the views, over a store holding every
    payment state the views treat differently, at three moments of a run."""

    Q2, Q3 = "2026-Q2", "2026-Q3"

    def at_day(self, days):
        """The store's clock from `days` after the pinned day on (one weekly check apart)."""
        import datetime
        from tests.test_quarter_e2e import TODAY, pin_clock
        pin_clock(self, TODAY + datetime.timedelta(days=days))

    def run_check(self):
        import job
        units = self.drv.run_job(started_by="operator")
        self.assertEqual(units[-1]["unit"], "complete")
        self.assertIsNone(job.current_run(self.conn))

    def step_to(self, unit) -> dict:
        """The running check's units carried out until one of kind `unit` is handed out
        (not done). That unit."""
        for _ in range(400):
            u = self.drv.next()
            if u["unit"] == unit:
                return u
            self.assertNotEqual(u["unit"], "complete", unit)
            self.drv.do(u, self.drv.token)
        raise AssertionError(f"no {unit} unit")

    def read_views(self, quarter) -> tuple:
        """What the person reads for `quarter`, from the rendered views only: the rows of the
        missing view's Missing table over every page (the rows after the "Not classified
        yet" title are not missing ones), less the rows marked "No longer chased."; and the
        rows of that quarter on the check view, over every page."""
        import views, work
        missing, printed = 0, set()
        r = views.build_review(self.conn, view="missing", quarter=quarter, page=1)
        while True:
            printed |= set(views.render_items(self.conn, r["render_id"]))
            table = r["text"].split("**Not classified yet**")[0]
            missing += sum(1 for line in table.split("\n")
                           if line.startswith("| ") and "No longer chased." not in line
                           and not line.startswith(("| Payment |", "| ---")))
            if r["next"] is None:
                break
            r = views.build_review(self.conn, **r["next"])
        # The view prints only "Who was this payment to?" for a payment that asks it, even
        # when the person stopped chasing that payment (it omits "No longer chased."): that
        # one is taken off by its id.
        missing -= sum(1 for p in self.stopped_asking if p in printed)
        confirm = 0
        r = views.build_review(self.conn, view="check", quarter=quarter, page=1)
        while True:
            confirm += sum(1 for p in views.render_items(self.conn, r["render_id"])
                           if work.describe(self.conn, p)["quarter"] == quarter)
            if r["next"] is None:
                break
            r = views.build_review(self.conn, **r["next"])
        return missing, confirm

    def assert_agrees(self, moment, next_=None):
        """Both desk calls give, per quarter, what the views show; no other quarter. `next_`:
        the ask_state answer's `next` (the request_work answer queues an ask, so its `next`
        is null)."""
        import asks
        seen = {q: self.read_views(q) for q in (self.Q2, self.Q3)}
        for how, answer, nxt in (
                ("ask_state", asks.ask_state(self.conn), next_),
                ("request_work", asks.request_work(self.conn, "check", "operator"), None)):
            self.assertEqual(answer["next"], nxt, (moment, how))
            left = {e["quarter"]: (e["missing"], e["to_confirm"]) for e in answer["left_open"]}
            self.assertLessEqual(set(left), set(seen), (moment, how, left))
            for q in seen:
                self.assertEqual(left.get(q, (0, 0)), seen[q], (moment, how, q))
        return seen

    def tap_item(self, pid, label):
        """The payment's own card posted (show_view, item) and the person's tap on `label`."""
        import posting, qa_server, tools  # noqa: F401
        from tests.fakebroker import FakeBroker
        with FakeBroker() as b:
            posting.show_view(self.conn, view="item", pid=pid)
        button = next(x for x in b.proposal()["buttons"] if x["label"] == label)
        out = qa_server.TOOLS[button["call"]["tool"]]["fn"](button["call"]["arguments"])
        self.assertNotIn("refused", out, out)
        return out

    def state_of(self, no) -> dict:
        import work
        return work.describe(self.conn, self.drv.pid_of(no))

    def test_left_open_equals_the_views_over_every_payment_state(self):
        import asks, db, job, views, work
        from tests.sim_job import JobDriver
        self.at_day(0)
        self.bind(watermark="2026-04-01")
        drv = self.drv = JobDriver(self, payments=0)
        self._job_driver = drv
        g = drv.gmail
        rows = dict(zip(
            ("first_day", "proposed", "goes_pending", "guessed", "confirmed", "matched",
             "stopped", "stopped_asking", "before_week", "before_basic",
             "credit_note", "sales_invoice", "exempted", "nice", "zero", "unclassified",
             "no_document", "waiting", "receipt"),
            drv._add_rows([
                # Q2, the older quarter, holds the proposals
                ("First Day Co", 3100, "2026-04-01", "software"),      # the books' first day
                ("OpenRouter", 1899, "2026-05-14", "software"),        # a USD look-alike
                ("Replicate", 2850, "2026-05-20", "software"),         # one, later pending
                ("Guessco", 4400, "2026-06-03", "software"),           # paired by a guess
                ("Surely BV", 4700, "2026-06-05", "software"),         # a guess, confirmed
                ("Adobe", 10000, "2026-06-04", "software"),            # its exact invoice
                ("Twilio", 2000, "2026-06-21", "software"),            # left missing
                ("Mystery", 1750, "2026-06-25", "software"),           # who? and left missing
                ("Week dated", 1500, "2026-W03-1", "software"),        # 12 Jan: before
                ("Undashed", 1600, "20260115", "software"),            # 15 Jan: before
                # Q3
                ("Webshop", 2500, "2026-08-10", "refund", "BOOK", "CRDT"),  # credit note
                ("Acme BV", 250000, "2026-08-06", "income", "BOOK", "CRDT"),  # sales invoice
                ("Exempt Co", 2300, "2026-08-20", "software"),         # "No invoice needed"
                ("Belastingdienst", 50000, "2026-07-31", "taxes,vat"),  # nice to have
                ("Visa auth", 0, "2026-08-15", "software"),            # 0.00: nice to have
                ("Parked", 1500, "2026-07-11", "awaiting-operator"),   # not classified
                ("Savings", 50000, "2026-07-10", "internal-transfer"),  # needs no document
                ("Figma", 1200, "2026-09-28", "software", "PDNG"),     # waiting on the bank
                ("Zapier", 999, "2026-08-11", "software")])))          # its receipt
        g.invoice("OpenRouter", 2200, "USD", "2026-05-13", "OR-551")
        g.invoice("Replicate", 3300, "USD", "2026-05-19", "RP-77")
        g.invoice("Adobe", 10000, "EUR", "2026-06-04", "ADB-06")
        g.invoice("Zapier", 999, "EUR", "2026-08-11", "ZAP-R-88", kind="receipt")
        self.run_check()                                          # week 0
        # the person's answers, and a pairing the job was not sure of
        self.granted(work.leave_missing_in_tx, [drv.pid_of(rows["stopped"])])
        with db.tx(self.conn):   # an unknown payee, as record_search(identity_unknown) marks it
            self.conn.execute("UPDATE projections SET identity_question=1 WHERE pid=?",
                              (drv.pid_of(rows["stopped_asking"]),))
        self.granted(work.leave_missing_in_tx, [drv.pid_of(rows["stopped_asking"])])
        self.stopped_asking = [drv.pid_of(rows["stopped_asking"])]
        doc = self.doc(counterparty="Guessco", issuer="Guessco", amount_minor=4400,
                       document_date="2026-06-02")
        self.machine_entry(drv.pid_of(rows["guessed"]), doc, labels=("guessed",))
        doc = self.doc(counterparty="Surely BV", issuer="Surely BV", amount_minor=4700,
                       document_date="2026-06-04")
        self.machine_entry(drv.pid_of(rows["confirmed"]), doc, labels=("guessed",))
        # the person answers on the payment's own card: "Right" (the guess confirmed), and
        # "No invoice needed" for a searched payment (stored as an exemption, as the vendor
        # page's [No invoice needed for these] stores it: matches.set_exemption_in_tx)
        self.tap_item(drv.pid_of(rows["confirmed"]), "Right")
        self.tap_item(drv.pid_of(rows["exempted"]), "No invoice needed")
        self.at_day(7)
        self.run_check()                                          # week 1
        rows["active"] = drv.pay_once("Mailchimp", 1300, "2026-08-14")
        self.at_day(14)
        self.run_check()                                          # week 2: three fruitless
        # the bank now has Replicate's payment pending again; a new payment arrives
        drv._spec[rows["goes_pending"]]["status"] = "PDNG"
        drv._fetch_spec()
        rows["unsearched"] = drv.pay_once("Notion", 960, "2026-09-02")
        # tags that disagree (payroll and taxes): the job leaves it ("leave"), as its
        # payment unit is told when the classification is not settled
        rows["conflict"] = drv.pay_once("Payroll tax", 30000, "2026-07-25", tags="payroll,taxes")
        sim_payment = drv._payment

        def payment(u, token):
            if u["pid"] != drv.pid_of(rows["conflict"]):
                return sim_payment(u, token)
            out = drv._tool("decide", {"pass_token": token, "entries": [
                {"pid": u["pid"], "expected_revision": u["revision"], "outcome": "leave"}]})
            self.assertEqual(out["refused"], 0, out)
        drv._payment = payment
        # booked with no booking date, only a value date (the last fetch: the vendored
        # bank-feed cannot re-fetch a booked row without one)
        no = max(drv._spec) + 1
        drv._spec[no] = {"vendor": "Hetzner", "amount": 3870, "status": "BOOK", "date": None,
                         "value_date": "2026-08-12", "remittance": "", "direction": "DBIT",
                         "ref": f"Q{no:03d}", "tags": ["software"]}
        drv._fetch_spec()
        rows["value_date_only"] = no
        self.at_day(21)
        drv.claim(started_by="operator")                          # week 3
        self.step_to("payment")                                   # imported, not searched
        unfinished = self.assert_agrees("unfinished")
        st = {k: self.state_of(n) for k, n in rows.items()}
        self.assertEqual(st["unsearched"]["search"].get("last_searched_at"), None)
        self.assertTrue(views.waiting(st["goes_pending"]))
        self.assertEqual(st["goes_pending"]["status"], "proposed")
        self.assertEqual(st["first_day"]["search_state"], "aged-out")
        self.assertEqual(st["active"]["search_state"], "active")
        self.assertEqual((st["stopped"]["search_state"], st["stopped_asking"]["search_state"]),
                         ("accepted-missing", "accepted-missing"))
        self.assertTrue(st["stopped_asking"]["identity_question"])
        self.assertIsNone(st["value_date_only"]["row_snapshot"]["booking_date"])
        self.assertEqual(st["credit_note"]["expectation"]["kind"], "credit-note")
        self.assertEqual((st["nice"]["status"], st["zero"]["status"]), ("optional", "optional"))
        self.assertIsNone(st["unclassified"]["expectation"]["kind"])
        self.assertEqual(st["guessed"]["current"]["labels"], ["guessed"])
        self.assertEqual((st["proposed"]["status"], st["matched"]["status"]),
                         ("proposed", "matched"))
        self.assertIn(st["before_week"]["quarter"], (None, "2026-Q1"))
        self.assertEqual((st["sales_invoice"]["expectation"]["kind"],
                          st["sales_invoice"]["expectation"]["tier"],
                          st["sales_invoice"]["status"]), ("sales-invoice", "required", "open"))
        self.assertTrue(st["sales_invoice"]["search"].get("last_searched_at"))
        self.assertEqual((st["confirmed"]["status"], st["confirmed"]["current"]["author"],
                          st["confirmed"]["current"]["labels"]),
                         ("matched", "operator", ["guessed"]))
        self.assertEqual(st["guessed"]["current"]["author"], "auto")
        self.assertEqual(st["exempted"]["status"], "exempt")
        self.assertTrue(st["exempted"]["search"].get("last_searched_at"))
        self.assertEqual((st["conflict"]["status"], st["conflict"]["expectation"]["kind"]),
                         ("open", None))
        self.assertEqual(st["conflict"]["expectation"]["row"], 5)       # tags that conflict
        closing = self.step_to("view")                            # the end message composed
        self.assertTrue(job.current_run(self.conn)["closing"])
        self.assert_agrees("closing")
        self.drv.do(closing, self.drv.token)
        for _ in range(50):
            u = self.drv.next()
            if u["unit"] == "complete":
                break
            self.drv.do(u, self.drv.token)
        self.assertEqual((u["unit"], u["text"]), ("complete", CARD_POSTED_MISSING))
        # completed, with the ask made while it was closing still waiting: no `next`
        done = self.assert_agrees("completed")
        self.run_check()                                   # the waiting asks' check
        self.assertEqual(asks.ask_state(self.conn)["next"],
                         NEXT.format(quarters=f"{self.Q2}, {self.Q3}"))
        # the matrix is not empty: both quarters have something open at the end
        self.assertTrue(done[self.Q2][1] and done[self.Q3][0], done)
        self.assertTrue(unfinished[self.Q2][1] and unfinished[self.Q3][0], unfinished)
