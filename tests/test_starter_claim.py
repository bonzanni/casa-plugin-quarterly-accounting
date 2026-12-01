# tests/test_starter_claim.py
"""A run takes the asks that are queued and records none of its own; check and handover asks
carry over to the run that takes another over; a stalled staged send is recovered by any
claim; no drain, no cancel record, no orphan, no job_report."""
from tests._base import StoreCase


class Claim(StoreCase):
    def test_a_claim_with_an_ask_queued_records_nothing_more(self):
        import asks, job
        asks.request_work(self.conn, "check", "operator")
        job.claim(self.conn)
        self.assertEqual([tuple(r) for r in self.conn.execute(
            "SELECT kind, trigger, state FROM work_requests")], [("check", "operator", "taken")])

    def test_a_completed_runs_later_claim_never_adds_a_check(self):
        import db, job
        self.run_job_to_complete()
        with self.assertRaises(db.Refusal):
            job.claim(self.conn, self.job_id)
        with self.assertRaises(db.Refusal):
            job.claim(self.conn)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM work_requests").fetchone()[0], 1)

    def test_check_and_handover_asks_carry_over(self):
        import asks, job
        asks.request_work(self.conn, "check", "operator")
        asks.request_work(self.conn, "handover", "operator", [self.doc()])
        _, a = job.claim(self.conn)                   # A's pass takes both, then A dies
        _, b = job.claim(self.conn, a, take_over=True)     # B takes A over: both carry over
        b_pass = self.conn.execute("SELECT pass_id FROM runs WHERE job_id=?", (b,)).fetchone()[0]
        self.assertEqual([tuple(r) for r in self.conn.execute(
            "SELECT state, pass_id FROM work_requests ORDER BY request_id")],
            [("taken", b_pass), ("taken", b_pass)])

    def test_no_drain_no_cancel_records_no_job_report(self):
        import qa_server, tools  # noqa: F401
        self.claim_run()
        keys = {r[0] for r in self.conn.execute("SELECT key FROM meta")}
        self.assertNotIn("drain", keys)
        self.assertNotIn("job_report", qa_server.TOOLS)
        import passes
        for gone in ("is_cancelled", "check_revoked", "cancelled_key"):
            self.assertFalse(hasattr(passes, gone), gone)

    def test_completion_stamps_the_run(self):
        import job
        self.run_job_to_complete()
        self.assertIsNotNone(self.conn.execute(
            "SELECT completed_at FROM runs WHERE job_id=?", (self.job_id,)).fetchone()[0])

    def test_a_stalled_staged_send_is_recovered_by_any_claim(self):
        import pathlib
        import qa_server, tools  # noqa: F401
        from tests.test_tools import _fresh_conn
        did = self.staged_package(lapsed=True)        # staged, lease older than LEASE_S
        _, run = self.claim_run()                     # a first claim
        d = self.conn.execute("SELECT status FROM deliveries WHERE delivery_id=?",
                              (did,)).fetchone()
        self.assertEqual(d[0], "uncertain")
        # the same run claims again (its helper lost its token): it recovers one too
        did = self.staged_package(lapsed=True)
        staged = pathlib.Path(self.conn.execute(
            "SELECT staged_path FROM deliveries WHERE delivery_id=?", (did,)).fetchone()[0])
        self.assertTrue(staged.exists())
        _fresh_conn(self)._CONN = self.conn
        out = qa_server.TOOLS["job_next"]["fn"]({"run": run})
        self.assertEqual(out["run"], run)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM runs").fetchone()[0], 1)
        self.assertEqual(self.conn.execute("SELECT status FROM deliveries WHERE delivery_id=?",
                                           (did,)).fetchone()[0], "uncertain")
        self.assertFalse(staged.exists())
