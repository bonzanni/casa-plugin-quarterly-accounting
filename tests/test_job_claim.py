"""A run is asked for, and its id is the store's. A helper's first job_next finds the queued
request, makes the run and gives its id; the same run claims again with that id (after a
context summary or a restart), as often as it needs, and only its newest token may act. One
unfinished run owns the store until it completes or another run takes it over by name."""
import datetime as _dt
import json
import pathlib
import re

from tests._base import StoreCase

OLD = "3f2a9c1e-0b7d-4e55-9a31-6c2f8d0e1b47"      # an id as older stores hold them
UNKNOWN = "0123abcd" * 4
INTERRUPTED = "Accounting check interrupted before it finished."
NOT_CURRENT = ("that run is no longer the current one; nothing was changed. End with this as "
               "your result.")


def in_progress(run, started_at, last_active, now) -> str:
    return (f"Another accounting run is in progress (run {run}): it started {started_at} and "
            f"its last recorded activity was {last_active} (now {now}). Nothing was claimed. "
            f"If you are the helper that was doing that run and lost your pass_token, call "
            f"job_next(run=\"{run}\"). Otherwise end with this as your result.")


def stamp(t) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def released_claim(conn, job_id, started_by="scheduled") -> int:
    """The rows the released plugin's claim wrote for `job_id`, an id its caller chose. A
    first claim made the run, started its pass and, the queue being empty, recorded a check
    and took it. A completed run's later claim only rotated the token and recorded itself,
    whatever pass was live. Returns the token."""
    import db, loop, passes
    with db.tx(conn):
        token = passes.rotate(conn)
        first = conn.execute("SELECT 1 FROM runs WHERE job_id=?", (job_id,)).fetchone() is None
        conn.execute("INSERT INTO claims(gen, job_id, at, batch, seq) VALUES (?,?,?,?,?)",
                     (token, job_id, db.now(), token, db.next_seq(conn)))
        if first:
            conn.execute("INSERT INTO runs(job_id, started_by) VALUES (?,?)",
                         (job_id, started_by))
            pass_id = loop.start_pass(conn, token, job_id)
            conn.execute("INSERT INTO work_requests(kind, trigger, doc_ids_json, created_seq,"
                         " created_at, state) VALUES ('check', ?, '[]', ?, ?, 'queued')",
                         ("operator" if started_by == "operator" else "cron",
                          db.next_seq(conn), db.now()))
            loop.take(conn, job_id, pass_id)
    return token


class RunCase(StoreCase):
    def ask(self, trigger="operator", kind="check", doc_ids=None) -> int:
        """The desk records an ask. Its request id."""
        import asks
        return asks.request_work(self.conn, kind, trigger, doc_ids)["request_id"]

    def reopen(self) -> None:
        """Another process opens the store: only what was committed is there."""
        import db, tools
        self.conn.close()
        self.conn = db.open_store()
        self.addCleanup(self.conn.close)
        tools._CONN = self.conn

    def at(self, minute):
        """The clock at 12:<minute> on one day, for the block."""
        return self.patch_clock(_dt.datetime(2026, 9, 15, 12, minute, tzinfo=_dt.timezone.utc))

    def call(self, name, **args):
        """A tool through qa_server.handle, against this test's store: its answer, or the
        text of its refusal."""
        import qa_server, tools  # noqa: F401
        out = qa_server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                "params": {"name": name, "arguments": args}})
        self.assertNotIn("isError", out["result"], out)
        text = out["result"]["content"][0]["text"]
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    def count(self, table) -> int:
        return self.conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    def counter(self) -> int:
        return self.conn.execute("SELECT value FROM counters WHERE name='pass_generation'"
                                 ).fetchone()[0]

    def run_row(self, run):
        return self.conn.execute("SELECT * FROM runs WHERE job_id=?", (run,)).fetchone()

    def requests(self) -> list:
        return [tuple(r) for r in self.conn.execute(
            "SELECT state, pass_id FROM work_requests ORDER BY request_id")]

    def acts(self, token) -> None:
        """`token` is the one that may act."""
        import db, job
        with db.tx(self.conn):
            job.check_claim(self.conn, token)

    def refused(self, token) -> None:
        import db, job
        with self.assertRaises(db.Refusal):
            with db.tx(self.conn):
                job.check_claim(self.conn, token)

    def stop_by_probe(self, token) -> dict:
        """The run's bank probe finds no bank tools: its pass stops. The unit handed next."""
        import job, passes
        self.assertEqual(job.next_unit(self.conn, token)["unit"], "probes")
        passes.record_probe(self.conn, token, "bank_tools", False, "not visible")
        return job.next_unit(self.conn, token)

    def finish(self, token, unit=None) -> dict:
        """The run's remaining units carried out until `complete` (a probes unit finds no
        bank tools; a post or a view is delivered). `unit`: one already handed out. Its
        `complete` answer."""
        import job, passes, views
        for _ in range(8):
            u = unit or job.next_unit(self.conn, token)
            unit = None
            if u["unit"] == "complete":
                return u
            if u["unit"] == "probes":
                passes.record_probe(self.conn, token, "bank_tools", False, "not visible")
            else:
                self.assertIn(u["unit"], ("post", "view"))
                for rid in u.get("render_ids") or [u["render_id"]]:
                    views.mark_rendering_delivered(self.conn, rid)
        self.fail("the run did not complete")


class FirstClaim(RunCase):
    def test_a_first_claim_with_a_queued_request_makes_the_run_and_its_id(self):
        import job
        for trigger, starter in (("operator", "operator"), ("cron", "scheduled")):
            with self.subTest(trigger=trigger):
                self.setUp()
                self.ask(trigger)
                token, run = job.claim(self.conn)
                self.assertIsInstance(token, int)
                self.assertIsNotNone(re.fullmatch(r"[0-9a-f]{32}", run))
                self.assertEqual([tuple(r) for r in self.conn.execute(
                    "SELECT job_id, started_by FROM runs")], [(run, starter)])
                self.assertEqual(self.conn.execute("SELECT job_id FROM claims WHERE gen=?",
                                                   (token,)).fetchone()[0], run)

    def test_a_run_is_the_operators_when_any_request_it_first_takes_is(self):
        import job
        self.ask("cron")
        self.ask("operator", "handover", [self.doc()])
        self.ask("cron")
        _, run = job.claim(self.conn)
        self.assertEqual(self.run_row(run)["started_by"], "operator")
        p = self.conn.execute("SELECT trigger, reply FROM passes WHERE pass_id=?",
                              (self.run_row(run)["pass_id"],)).fetchone()
        self.assertEqual(tuple(p), ("operator", "telegram"))

    def test_a_first_claim_with_nothing_queued_makes_no_run(self):
        import db, job
        self.assertEqual(job.NOTHING_WAITING, "No accounting work is waiting: nothing was "
                                              "started. End with this as your result.")
        before = self.counter()
        with self.assertRaises(db.Refusal) as cm:
            job.claim(self.conn)
        self.assertEqual(str(cm.exception), job.NOTHING_WAITING)
        self.reopen()
        self.assertEqual((self.count("claims"), self.count("runs"), self.count("passes"),
                          self.count("work_requests")), (0, 0, 0, 0))
        self.assertEqual(self.counter(), before)

    def test_a_helper_that_arrives_after_another_ran_its_ask_starts_no_second_check(self):
        import db, job
        self.ask("operator")
        self.ask("operator")
        token, a = job.claim(self.conn)                 # A takes both asks
        self.assertEqual(self.finish(token)["unit"], "complete")
        with self.assertRaises(db.Refusal) as cm:
            job.claim(self.conn)                        # the second ask's helper
        self.assertEqual(str(cm.exception), job.NOTHING_WAITING)
        self.reopen()
        self.assertEqual([r[0] for r in self.conn.execute(
            "SELECT state FROM work_requests ORDER BY request_id")], ["reported", "reported"])
        self.assertEqual((self.count("runs"), self.count("claims")), (1, 1))

    def test_a_handover_alone_records_a_check_for_a_scheduled_run_or_a_store_never_imported(self):
        """A run that takes only handovers reads no bank when the operator asked for it on
        a store already imported; otherwise its first claim records a check too."""
        import job
        for trigger, imported, kinds in (("operator", True, ["handover"]),
                                         ("operator", False, ["handover", "check"]),
                                         ("cron", True, ["handover", "check"])):
            with self.subTest(trigger=trigger, imported=imported):
                self.setUp()
                if imported:
                    self.import_again()
                self.ask(trigger, "handover", [self.doc()])
                _, run = job.claim(self.conn)
                self.assertEqual(self.run_row(run)["started_by"],
                                 "operator" if trigger == "operator" else "scheduled")
                self.assertEqual([tuple(r) for r in self.conn.execute(
                    "SELECT kind, trigger, state FROM work_requests ORDER BY request_id")],
                    [(k, trigger, "taken") for k in kinds])


class SameRun(RunCase):
    def test_the_same_run_claims_again_with_its_id(self):
        import job
        self.ask()
        t1, a = job.claim(self.conn)
        t2, again = job.claim(self.conn, a)
        self.assertGreater(t2, t1)
        self.assertEqual(again, a)
        self.acts(t2)
        self.refused(t1)

    def test_the_same_run_claims_again_and_again(self):
        """A helper whose context is summarised or restarted several times: every claim with
        the run's id keeps the one run, its one pass and the requests it took."""
        import job
        self.ask()
        t, a = job.claim(self.conn)
        pass_id = self.run_row(a)["pass_id"]
        for _ in range(5):
            t, again = job.claim(self.conn, a)
            self.assertEqual(again, a)
        self.assertEqual((self.count("runs"), self.count("passes"),
                          self.count("work_requests")), (1, 1, 1))
        self.assertEqual(self.run_row(a)["pass_id"], pass_id)
        self.assertEqual(self.requests(), [("taken", pass_id)])

    def test_a_claim_writes_its_own_gen_into_the_kept_batch_column(self):
        """claims.batch is NOT NULL in every existing store and no longer read: each claim
        writes its own gen there."""
        import job
        self.ask()
        t1, a = job.claim(self.conn)
        t2, _ = job.claim(self.conn, a)
        batch = lambda t: self.conn.execute("SELECT batch FROM claims WHERE gen=?",
                                            (t,)).fetchone()[0]
        self.assertEqual((batch(t1), batch(t2)), (t1, t2))

    def test_a_malformed_run_id_is_refused(self):
        import db, job
        self.ask()
        for bad in ("x", 7, "not an id!"):
            with self.assertRaises(db.Refusal):
                job.claim(self.conn, bad)
        self.assertEqual((self.count("claims"), self.count("runs")), (0, 0))

    def test_check_claim_runs_the_pass_fence_while_a_job_pass_is_live(self):
        import db, job
        self.ask()
        _, a = job.claim(self.conn)                  # the run's pass starts with its claim
        t, _ = job.claim(self.conn, a)
        self.assertIsNone(self.conn.execute("SELECT lease_at FROM pass_marker").fetchone()[0])
        self.acts(t)                            # the pass fence renews the holder's lease
        self.assertIsNotNone(self.conn.execute("SELECT lease_at FROM pass_marker").fetchone()[0])
        with db.tx(self.conn):                  # the marker no longer under the newest claim
            self.conn.execute("UPDATE pass_marker SET generation=generation+1 WHERE id=1")
        self.refused(t)

    def test_a_stale_token_is_told_how_to_find_its_run(self):
        import db, job
        self.ask()
        t1, a = job.claim(self.conn)
        job.claim(self.conn, a)
        with self.assertRaises(db.Refusal) as cm:
            with db.tx(self.conn):
                job.check_claim(self.conn, t1)
        self.assertEqual(str(cm.exception),
                         "this pass_token is no longer the current one (a newer "
                         "job_next(run=…) claimed the work); nothing was written; if you no "
                         "longer know your run, call job_next() and read the refusal")


class OneRunOwnsTheStore(RunCase):
    def test_a_second_run_is_refused_while_one_is_unfinished(self):
        import db, delivery, job, posting
        from tests.fakebroker import FakeBroker
        self.ask()
        with self.at(0) as t0:
            token, a = job.claim(self.conn)
        # a send that was posted and never recorded, its lease lapsed: both recoveries of
        # a claim would settle it and remove its staged file
        did = self.staged_package(lapsed=True)
        with FakeBroker():
            posting.post_package(self.conn, did)
        staged = self.conn.execute("SELECT staged_path FROM deliveries WHERE delivery_id=?",
                                   (did,)).fetchone()[0]
        self.assertTrue(pathlib.Path(staged).exists())
        self.assertEqual([d["delivery_id"] for d in delivery.posted_unrecorded(self.conn)],
                         [did])
        self.ask()                                   # the second helper's ask is waiting
        with self.at(7) as t1:
            with self.assertRaises(db.Refusal) as cm:
                job.claim(self.conn)
        self.assertEqual(str(cm.exception), in_progress(a, stamp(t0), stamp(t0), stamp(t1)))
        self.reopen()
        self.assertEqual((self.count("claims"), self.count("runs")), (1, 1))
        self.acts(token)
        self.assertTrue(pathlib.Path(staged).exists())
        self.assertEqual(self.conn.execute("SELECT status FROM deliveries WHERE delivery_id=?",
                                           (did,)).fetchone()[0], "staged")
        self.assertEqual([s for s, _ in self.requests()], ["taken", "queued"])

    def test_a_run_whose_pass_was_stopped_still_owns_the_store_until_it_completes(self):
        import db, job
        self.ask()
        token, a = job.claim(self.conn)
        u = self.stop_by_probe(token)
        self.assertEqual(u["unit"], "post")          # its pass has ended; it owes its post
        self.assertEqual(self.conn.execute("SELECT live FROM pass_marker").fetchone()[0], 0)
        self.ask()
        with self.assertRaises(db.Refusal) as cm:
            job.claim(self.conn)
        self.assertIn(f"(run {a})", str(cm.exception))
        self.acts(token)                             # A's token still acts
        self.assertEqual(self.finish(token, u)["unit"], "complete")
        t2, b = job.claim(self.conn)                 # the waiting ask starts the next run
        self.assertNotEqual(b, a)
        self.assertGreater(t2, token)
        self.assertEqual(self.count("runs"), 2)

    def test_a_claim_without_token_or_id_names_the_unfinished_run(self):
        import db, job
        self.ask()
        _, a = job.claim(self.conn)
        with self.assertRaises(db.Refusal) as cm:
            job.claim(self.conn)
        self.assertIn(a, str(cm.exception))
        self.assertIn(f'job_next(run="{a}")', str(cm.exception))

    def test_another_runs_id_is_refused_while_one_is_unfinished(self):
        import db, job
        self.ask()
        token, a = job.claim(self.conn)
        with self.assertRaises(db.Refusal) as cm:
            job.claim(self.conn, UNKNOWN)
        self.assertIn(f"(run {a})", str(cm.exception))
        self.assertEqual(self.count("claims"), 1)
        self.acts(token)

    def test_an_unknown_run_id_is_refused_and_makes_no_run(self):
        import db, job
        self.ask()
        with self.assertRaises(db.Refusal) as cm:
            job.claim(self.conn, UNKNOWN)
        self.assertEqual(str(cm.exception), "there is no unfinished run with that id: call "
                                            "job_next() with no run")
        self.reopen()
        self.assertEqual((self.count("claims"), self.count("runs")), (0, 0))
        self.assertEqual(self.requests(), [("queued", None)])

    def test_a_completed_runs_id_claims_nothing(self):
        import db, job
        self.ask()
        token, a = job.claim(self.conn)
        self.finish(token)
        self.ask()
        before = (self.counter(), self.count("claims"))
        with self.assertRaises(db.Refusal) as cm:
            job.claim(self.conn, a)
        self.assertEqual(str(cm.exception), "there is no unfinished run with that id: call "
                                            "job_next() with no run")
        self.assertEqual((self.counter(), self.count("claims")), before)

    def test_the_current_run_says_when_it_started_and_was_last_active(self):
        import job
        self.assertIsNone(job.current_run(self.conn))
        self.ask()
        with self.at(0) as t0:
            token, a = job.claim(self.conn)
        self.assertEqual(job.current_run(self.conn),
                         {"run": a, "started_at": stamp(t0), "last_active": stamp(t0),
                          "closing": False})
        with self.at(3) as t1:
            token, _ = job.claim(self.conn, a)
        self.assertEqual(job.current_run(self.conn),
                         {"run": a, "started_at": stamp(t0), "last_active": stamp(t1),
                          "closing": False})
        with self.at(5) as t2:
            u = self.stop_by_probe(token)
        self.assertEqual(job.current_run(self.conn),
                         {"run": a, "started_at": stamp(t0), "last_active": stamp(t2),
                          "closing": True})
        self.finish(token, u)
        self.assertIsNone(job.current_run(self.conn))

    def test_a_run_is_closing_once_its_message_is_composed_or_its_pass_has_ended(self):
        import db, job, loop
        self.ask()
        token, a = job.claim(self.conn)
        self.assertFalse(job.current_run(self.conn)["closing"])
        with db.tx(self.conn):                       # ended before any message is composed
            loop.end_pass(self.conn, token, "stopped", {})
        self.assertIsNone(self.run_row(a)["end_render_id"])
        self.assertTrue(job.current_run(self.conn)["closing"])
        self.setUp()
        self.drive(stop_before="view")               # its message composed, its pass live
        self.assertEqual(self.conn.execute("SELECT live FROM pass_marker").fetchone()[0], 1)
        self.assertIsNotNone(self.run_row(self.job_id)["end_render_id"])
        cur = job.current_run(self.conn)
        self.assertEqual((cur["run"], cur["closing"]), (self.job_id, True))


class TakeOver(RunCase):
    def test_take_over_closes_the_named_run_and_carries_its_requests(self):
        import job
        self.ask()
        self.ask("operator", "handover", [self.doc()])
        ta, a = job.claim(self.conn)                 # A's pass takes both, then A dies
        a_pass = self.run_row(a)["pass_id"]
        tb, b = job.claim(self.conn, a, take_over=True)
        self.reopen()
        self.assertIsNotNone(re.fullmatch(r"[0-9a-f]{32}", b))
        self.assertNotEqual(b, a)
        p = self.conn.execute("SELECT * FROM passes WHERE pass_id=?", (a_pass,)).fetchone()
        self.assertIsNotNone(p["ended_at"])
        self.assertEqual(p["outcome"], "interrupted")
        self.assertEqual(json.loads(p["report_json"]), {"interrupted_by": b})
        self.assertIsNotNone(self.run_row(a)["completed_at"])
        self.assertEqual(self.run_row(a)["end_text"], INTERRUPTED)
        b_pass = self.run_row(b)["pass_id"]
        self.assertNotEqual(b_pass, a_pass)
        self.assertEqual(self.requests(), [("taken", b_pass), ("taken", b_pass)])
        self.assertEqual(self.run_row(b)["started_by"], "operator")
        self.assertIsNone(self.run_row(b)["completed_at"])
        self.acts(tb)
        self.refused(ta)
        self.assertEqual(job.current_run(self.conn)["run"], b)

    def test_a_take_over_moves_the_fence_to_the_new_run(self):
        import db, job, passes
        self.ask()
        ta, a = job.claim(self.conn)                 # A's run and its pass
        tb, b = job.claim(self.conn, a, take_over=True)
        self.acts(tb)
        with self.assertRaises(db.Refusal):
            with db.tx(self.conn):
                passes.check_token(self.conn, ta)
        with self.assertRaises(db.Refusal):
            passes.record_probe(self.conn, ta, "bank_tools", True)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM probes WHERE kind='bank_tools'")
                         .fetchone()[0], 0)

    def test_take_over_with_nothing_to_carry_closes_the_run_and_makes_none(self):
        import job
        self.ask()
        ta, a = job.claim(self.conn)
        self.stop_by_probe(ta)                       # its pass ended: its ask is reported
        self.assertEqual([s for s, _ in self.requests()], ["reported"])
        before = self.counter()
        self.assertIsNone(job.claim(self.conn, a, take_over=True))
        self.reopen()
        self.assertIsNotNone(self.run_row(a)["completed_at"])
        self.assertEqual(self.run_row(a)["end_text"], INTERRUPTED)
        self.assertEqual((self.count("runs"), self.count("claims"), self.counter()),
                         (1, 1, before))
        self.assertIsNone(job.current_run(self.conn))
        self.ask()
        tc, c = job.claim(self.conn)                 # no take-over is needed any more
        self.assertNotEqual(c, a)
        self.acts(tc)

    def test_a_take_over_of_a_run_that_is_no_longer_current_touches_nothing(self):
        import db, delivery, job, posting
        from tests.fakebroker import FakeBroker
        self.ask()
        ta, a = job.claim(self.conn)
        tb, b = job.claim(self.conn, a, take_over=True)
        b_pass = self.run_row(b)["pass_id"]
        # a package B posted and has not recorded yet: a claim's recovery would settle it
        # and remove its staged file
        did = self.staged_package()
        with FakeBroker():
            posting.post_package(self.conn, did)
        staged = self.conn.execute("SELECT staged_path FROM deliveries WHERE delivery_id=?",
                                   (did,)).fetchone()[0]
        self.assertEqual([d["delivery_id"] for d in delivery.posted_unrecorded(self.conn)],
                         [did])
        self.ask()                                   # a late helper told to take A over
        before = self.counter()
        sent = pathlib.Path(staged).read_bytes()
        changes = self.conn.total_changes
        with self.assertRaises(db.Refusal) as cm:
            job.claim(self.conn, a, take_over=True)
        self.assertEqual(str(cm.exception), NOT_CURRENT)
        self.assertEqual(self.conn.total_changes, changes)   # refused before any write
        self.reopen()
        self.assertEqual(self.conn.execute("SELECT status FROM deliveries WHERE delivery_id=?",
                                           (did,)).fetchone()[0], "staged")
        self.assertEqual(pathlib.Path(staged).read_bytes(), sent)
        self.assertEqual((self.count("runs"), self.count("claims"), self.counter()),
                         (2, 2, before))
        self.acts(tb)                                # B's token still acts
        self.assertEqual(job.next_unit(self.conn, tb)["unit"], "probes")
        self.assertEqual(self.requests()[0], ("taken", b_pass))
        self.assertIsNone(self.run_row(b)["completed_at"])
        self.assertIsNone(self.conn.execute("SELECT ended_at FROM passes WHERE pass_id=?",
                                            (b_pass,)).fetchone()[0])

    def test_a_take_over_of_a_completed_or_unknown_run_touches_nothing(self):
        import db, job
        self.ask()
        ta, a = job.claim(self.conn)
        self.finish(ta)
        self.ask()
        for gone in (a, UNKNOWN):
            with self.assertRaises(db.Refusal) as cm:
                job.claim(self.conn, gone, take_over=True)
            self.assertEqual(str(cm.exception), NOT_CURRENT)
        self.assertEqual((self.count("runs"), self.count("claims")), (1, 1))
        self.assertEqual(self.requests()[-1], ("queued", None))

    def test_a_take_over_without_a_run_is_refused(self):
        import db, job
        for unfinished in (False, True):
            with self.subTest(unfinished=unfinished):
                self.setUp()
                self.ask()
                token = job.claim(self.conn)[0] if unfinished else None
                before = (self.count("claims"), self.count("runs"), self.counter())
                with self.assertRaises(db.Refusal) as cm:
                    job.claim(self.conn, take_over=True)
                self.assertEqual(str(cm.exception), "a take-over names the run it takes "
                                                    "over: job_next(run=…, take_over=true)")
                self.assertEqual((self.count("claims"), self.count("runs"), self.counter()),
                                 before)
                if unfinished:
                    self.acts(token)


class EarlierStores(RunCase):
    def test_an_unfinished_run_from_before_the_upgrade_is_named_and_can_be_taken_over(self):
        import db, job
        old = released_claim(self.conn, OLD, "operator")
        old_pass = self.run_row(OLD)["pass_id"]
        with self.assertRaises(db.Refusal) as cm:
            job.claim(self.conn)
        self.assertIn(f"(run {OLD})", str(cm.exception))
        self.assertIn(f'job_next(run="{OLD}")', str(cm.exception))
        token, run = job.claim(self.conn, OLD)       # its helper continues it
        self.assertEqual(run, OLD)
        self.assertGreater(token, old)
        self.acts(token)
        self.assertEqual(self.requests(), [("taken", old_pass)])
        self.ask()                                   # asked while it was running
        tb, b = job.claim(self.conn, OLD, take_over=True)
        self.reopen()
        b_pass = self.run_row(b)["pass_id"]
        self.assertEqual(self.requests(), [("taken", b_pass), ("taken", b_pass)])
        self.assertIsNotNone(self.run_row(OLD)["completed_at"])
        self.assertEqual(self.run_row(OLD)["end_text"], INTERRUPTED)
        self.assertIsNotNone(re.fullmatch(r"[0-9a-f]{32}", b))
        self.acts(tb)
        self.refused(token)

    def test_the_markers_pass_names_the_current_run_whatever_the_newest_claim_is(self):
        """A completed run that claimed again under the released plugin sits on top of the
        claims without a pass of its own. It never hides the run whose pass the marker
        names: live, or stopped by a probe and still owing its post."""
        import db, job, loop
        A, B = "aaaaaaaa-1", "bbbbbbbb-2"
        for stopped in (False, True):
            with self.subTest(stopped=stopped):
                self.setUp()
                ta = released_claim(self.conn, A)
                with db.tx(self.conn):
                    loop.end_pass(self.conn, ta, "complete")
                self.assertEqual(job.next_unit(self.conn, ta)["unit"], "complete")
                tb = released_claim(self.conn, B, "operator")
                if stopped:
                    self.assertEqual(self.stop_by_probe(tb)["unit"], "post")
                top = released_claim(self.conn, A)       # the completed run claims again
                marker = self.conn.execute("SELECT * FROM pass_marker").fetchone()
                self.assertEqual(self.conn.execute("SELECT job_id FROM claims ORDER BY gen"
                                                   " DESC LIMIT 1").fetchone()[0], A)
                self.assertEqual((marker["pass_id"], bool(marker["live"])),
                                 (self.run_row(B)["pass_id"], not stopped))
                self.assertEqual(job.current_run(self.conn)["run"], B)
                self.assertEqual(job.current_run(self.conn)["closing"], stopped)
                self.assertTrue(self.call("job_next").startswith(
                    f"refused: Another accounting run is in progress (run {B})"))
                self.assertEqual(self.count("claims"), 3)
                u = self.call("job_next", run=B)
                self.assertEqual((u["run"], u["unit"]), (B, "post" if stopped else "probes"))
                self.assertGreater(u["pass_token"], top)
                done = self.finish(u["pass_token"], u)
                self.assertEqual(done["unit"], "complete")
                self.assertIsNotNone(self.run_row(B)["completed_at"])
                self.assertIsNone(job.current_run(self.conn))


class ToolLayer(RunCase):
    """job_next and job_status through qa_server.handle."""

    def test_the_tools_take_run_and_take_over(self):
        import qa_server, tools  # noqa: F401
        nxt = qa_server.TOOLS["job_next"]["schema"]
        self.assertEqual({k: nxt["properties"][k]["type"]
                          for k in ("run", "pass_token", "take_over")},
                         {"run": "string", "pass_token": "integer", "take_over": "boolean"})
        self.assertEqual(nxt["required"], [])
        status = qa_server.TOOLS["job_status"]["schema"]
        self.assertEqual((list(status["properties"]), status["required"]), (["run"], ["run"]))

    def test_a_job_id_and_a_starter_line_are_not_read(self):
        """A caller that still sends an id of its own and a starter line gets the store's
        id, and the run is whose its request was."""
        self.ask("cron")
        first = self.call("job_next", job_id="aaaaaaaa-1", started_by="Started by: operator")
        self.assertIsNotNone(re.fullmatch(r"[0-9a-f]{32}", first["run"]))
        self.assertEqual([tuple(r) for r in self.conn.execute(
            "SELECT job_id, started_by FROM runs")], [(first["run"], "scheduled")])

    def test_job_next_returns_the_run_id_with_every_answer(self):
        import job
        self.ask()
        first = self.call("job_next")
        run = first["run"]
        self.assertIsNotNone(re.fullmatch(r"[0-9a-f]{32}", run))
        self.assertEqual(first["unit"], "probes")
        self.assertIsInstance(first["pass_token"], int)
        again = self.call("job_next", run=run)       # the same run, after a lost token
        self.assertEqual((again["run"], again["unit"]), (run, "probes"))
        self.assertGreater(again["pass_token"], first["pass_token"])
        tok = again["pass_token"]
        self.call("record_probe", pass_token=tok, kind="bank_tools", ok=False)
        seen = []
        for _ in range(6):
            u = self.call("job_next", pass_token=tok)
            self.assertEqual((u["run"], u["pass_token"]), (run, tok), u)
            seen.append(u["unit"])
            if u["unit"] == "complete":
                break
            self.call("mark_rendering_delivered", render_ids=u["render_ids"])
        self.assertEqual(seen, ["post", "complete"])
        self.assertEqual(self.call("job_next", pass_token=tok)["run"], run)
        self.assertEqual(self.call("job_next", run=run)["run"], run)   # its replay
        # a refusal is plain text, as every refusal of this server is
        self.assertEqual(self.call("job_next"), "refused: " + job.NOTHING_WAITING)

    def test_job_status_takes_the_run(self):
        self.ask()
        self.assertEqual(self.call("job_status", run="0123abcd-0000"),
                         {"done": False, "text": None})
        first = self.call("job_next")
        self.assertEqual(self.call("job_status", run=first["run"]),
                         {"done": False, "text": None})
        self.assertEqual(self.call("job_status"), "refused: missing argument(s): run")
        self.assertTrue(self.call("job_status", run="x").startswith("refused: "))

    def test_job_next_for_a_completed_run_replays_its_completion_and_rotates_nothing(self):
        import job
        self.ask()
        ta, a = job.claim(self.conn)
        said = self.finish(ta)["text"]               # A completes
        self.ask()
        b = self.call("job_next")                    # B is running
        before = (self.counter(), self.count("claims"))
        self.assertEqual(self.call("job_next", run=a),
                         {"unit": "complete", "text": said, "run": a})
        self.assertEqual((self.counter(), self.count("claims")), before)
        self.assertEqual(self.call("job_next", pass_token=b["pass_token"])["run"], b["run"])
        # the same for a run a take-over closed
        c = self.call("job_next", run=b["run"], take_over=True)
        self.assertNotIn(c["run"], (a, b["run"]))
        before = (self.counter(), self.count("claims"))
        self.assertEqual(self.call("job_next", run=b["run"]),
                         {"unit": "complete", "text": INTERRUPTED, "run": b["run"]})
        self.assertEqual((self.counter(), self.count("claims")), before)
        self.assertEqual(self.call("job_next", pass_token=c["pass_token"])["run"], c["run"])

    def test_status_and_replay_agree_on_a_taken_over_run(self):
        import job
        self.ask()
        ta, a = job.claim(self.conn)
        self.assertEqual(self.stop_by_probe(ta)["unit"], "post")   # a probe stopped its pass
        self.assertEqual(self.conn.execute("SELECT outcome FROM passes").fetchone()[0],
                         "stopped")
        self.assertIsNone(job.claim(self.conn, a, take_over=True))
        status = self.call("job_status", run=a)
        replay = self.call("job_next", run=a)
        self.assertEqual(status, {"done": True, "text": INTERRUPTED})
        self.assertEqual(replay, {"unit": "complete", "text": status["text"], "run": a})

    def test_a_take_over_that_is_not_a_boolean_takes_nothing_over(self):
        import job
        self.ask()
        ta, a = job.claim(self.conn)
        self.ask()
        before = (self.counter(), self.count("claims"), self.count("runs"))
        for bad in ("false", "true", 1, None):
            with self.subTest(take_over=bad):
                self.assertEqual(self.call("job_next", run=a, take_over=bad),
                                 "refused: take_over must be true or false")
                self.assertEqual((self.counter(), self.count("claims"), self.count("runs")),
                                 before)
                self.assertEqual(job.current_run(self.conn)["run"], a)   # A owns the store
                self.acts(ta)
        self.assertEqual(self.call("job_next", run=a, take_over=False)["run"], a)

    def test_a_take_over_with_nothing_to_carry_answers_after_it_is_stored(self):
        import job
        self.ask()
        ta, a = job.claim(self.conn)
        self.stop_by_probe(ta)
        self.assertEqual(self.call("job_next", run=a, take_over=True),
                         {"unit": "complete", "text": job.NOTHING_WAITING, "run": None})
        self.reopen()
        self.assertIsNotNone(self.run_row(a)["completed_at"])
        self.assertEqual(self.run_row(a)["end_text"], INTERRUPTED)
        self.assertEqual(self.call("job_next"), "refused: " + job.NOTHING_WAITING)

    def test_last_active_moves_with_an_accepted_call(self):
        import job
        self.ask()
        with self.at(0) as t0:
            first = self.call("job_next")
        self.assertEqual(job.current_run(self.conn)["last_active"], stamp(t0))
        with self.at(9) as t1:
            self.call("record_probe", pass_token=first["pass_token"], kind="gmail", ok=True)
        self.assertEqual(job.current_run(self.conn)["last_active"], stamp(t1))
        with self.at(20) as t2:
            self.assertEqual(self.call("job_next"), "refused: " + in_progress(
                first["run"], stamp(t0), stamp(t1), stamp(t2)))

    def test_last_active_does_not_go_back_when_a_probe_stops_the_pass(self):
        import job
        self.ask()
        with self.at(0) as t0:
            first = self.call("job_next")
        tok = first["pass_token"]
        with self.at(9) as t1:                       # the clock advanced before the stop
            self.call("record_probe", pass_token=tok, kind="bank_tools", ok=False)
            self.assertEqual(self.call("job_next", pass_token=tok)["unit"], "post")
        self.assertIsNone(self.conn.execute("SELECT lease_at FROM pass_marker").fetchone()[0])
        cur = job.current_run(self.conn)
        self.assertEqual((cur["last_active"], cur["closing"]), (stamp(t1), True))
        with self.at(20) as t2:
            self.assertEqual(self.call("job_next"), "refused: " + in_progress(
                first["run"], stamp(t0), stamp(t1), stamp(t2)))
