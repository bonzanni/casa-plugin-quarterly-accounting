"""A run's claim and its closing words: one run is one pass; the cursor is loop.next_unit.
Every run is asked for: the desk records a request before a helper starts, and a helper's
token-less job_next claims. With nothing queued it makes no run; otherwise the store makes
the run's id and gives it with every answer. The same run claims again with that id whenever
its helper no longer holds a pass_token (after a context summary or a restart): each claim
rotates the token and records itself in `claims`, only the newest claim's token may act
(check_claim), and what a unit still owed comes again. One unfinished run owns the store
(current_run) until it completes or another run takes it over by name."""
from __future__ import annotations

import json
import re
import uuid

import db
import passes

JOB_ID_RE = re.compile(r"^[0-9a-fA-F-]{8,64}$")    # a run id; older stores hold hyphenated ones

NOTHING_WAITING = ("No accounting work is waiting: nothing was started. End with this as "
                   "your result.")
RUN_ID = "run is the id job_next gave with its answers, as given"


def live_job_pass(conn):
    m = passes._marker(conn)
    if m is None or not m["live"]:
        return None
    p = conn.execute("SELECT * FROM passes WHERE pass_id=?", (m["pass_id"],)).fetchone()
    return p if p is not None and p["protocol"] == "job" else None


def check_claim(conn, token) -> None:
    assert conn.in_transaction
    if token is None:
        raise db.Refusal("the job starts with job_next(): pass the pass_token it gave you")
    top = conn.execute("SELECT max(gen) FROM claims").fetchone()[0]
    if top is None or int(token) != top:
        raise db.Refusal("this pass_token is no longer the current one (a newer job_next(run=…) "
                         "claimed the work); nothing was written; if you no longer know your "
                         "run, call job_next() and read the refusal")
    p = live_job_pass(conn)
    if p is not None and p["holder_job"] == conn.execute(
            "SELECT job_id FROM claims WHERE gen=?", (int(token),)).fetchone()[0]:
        # the pass fence is the holder's: a claim that is not the live pass's holder (a
        # completed run on top of an older store's claims) answers only its own `complete`
        passes.check_token(conn, token)


def _completed(conn, job_id) -> bool:
    r = conn.execute("SELECT completed_at FROM runs WHERE job_id=?", (job_id,)).fetchone()
    return r is not None and r[0] is not None


def current_run(conn) -> dict | None:
    """The run that owns the store, while it is unfinished: {run, started_at, last_active,
    closing}; else None. It is the holder of the pass the marker names, live or ended (a
    completed run on top of an older store's claims has no pass of its own and never hides
    it); with no such pass, the run of the newest claim. Unfinished: its runs.completed_at
    is null, whether or not its pass is still live (a run whose pass a probe stopped still
    owes its post and its `complete`). `closing`: it takes no more asks, because its end
    message is composed or its pass has ended. `last_active` is the last activity the store
    recorded for it (its newest claim, its live pass's lease, its pass's end), not
    necessarily its helper's last call."""
    import loop
    m = passes._marker(conn)
    held = conn.execute("SELECT holder_job FROM passes WHERE pass_id=?",
                        (m["pass_id"],)).fetchone() if m is not None else None
    run_id = held[0] if held is not None else None
    if run_id is None:
        top = conn.execute("SELECT job_id FROM claims ORDER BY gen DESC LIMIT 1").fetchone()
        run_id = top[0] if top is not None else None
    run = conn.execute("SELECT * FROM runs WHERE job_id=?", (run_id,)).fetchone()
    if run is None or run["completed_at"] is not None:
        return None
    first, newest = conn.execute("SELECT min(at), max(at) FROM claims WHERE job_id=?",
                                 (run_id,)).fetchone()
    live = loop.run_pass(conn, run) is not None
    ended = conn.execute("SELECT ended_at FROM passes WHERE pass_id=?",
                         (run["pass_id"],)).fetchone()
    seen = [newest, m["lease_at"] if live else None, ended[0] if ended is not None else None]
    return {"run": run_id, "started_at": first,
            "last_active": max(t for t in seen if t is not None),
            "closing": run["end_render_id"] is not None or not live}


def _in_progress(cur) -> str:
    return (f"Another accounting run is in progress (run {cur['run']}): it started "
            f"{cur['started_at']} and its last recorded activity was {cur['last_active']} "
            f"(now {db.now()}). Nothing was claimed. If you are the helper that was doing "
            f"that run and lost your pass_token, call job_next(run=\"{cur['run']}\"). "
            "Otherwise end with this as your result.")


def _queued(conn) -> bool:
    return conn.execute("SELECT 1 FROM work_requests WHERE state='queued'").fetchone() is not None


def claim(conn, run: str | None = None, take_over: bool = False) -> tuple[int, str] | None:
    """A helper's token-less job_next. Returns (token, run id), or None when a take-over
    closed the older run and nothing was queued to start.
    Under the custody lock, taken before the transaction (the stalled-send recovery removes
    staged bytes), in one transaction whose first statements are its checks: a refusal
    recovers no send, rotates no token and writes no row. With the current run (current_run),
    exactly one of:
    - take-over (`take_over`): names the unfinished current run, else refused. That run's
      taken requests are queued again and its live pass ends `interrupted`; when anything is
      queued then, a new run starts and takes it; the older run is closed either way.
      Nothing is refused once anything was written: with nothing to carry it returns None;
    - continue (`run` is the current run): the token rotates, the claim is recorded, the
      live pass's marker moves to it and the pass takes every queued request;
    - refuse (another run is current): the refusal names it and its times;
    - start (no unfinished current run, no `run`): with nothing queued, refused; else the
      store makes the run's id, records the run, starts its one pass and takes the queue.
    Around the branch: a posted send nobody recorded is settled `uncertain` first, and a
    stalled staged send is recovered last."""
    if run is not None and (not isinstance(run, str) or not JOB_ID_RE.match(run)):
        raise db.Refusal(RUN_ID)
    import delivery
    with db.custody_lock():                 # the stalled-send recovery removes staged bytes
        with db.tx(conn):
            cur = current_run(conn)
            if take_over:
                if run is None:
                    raise db.Refusal("a take-over names the run it takes over: "
                                     "job_next(run=…, take_over=true)")
                if cur is None or cur["run"] != run:
                    raise db.Refusal("that run is no longer the current one; nothing was "
                                     "changed. End with this as your result.")
            elif cur is not None:
                if run != cur["run"]:
                    raise db.Refusal(_in_progress(cur))
            elif run is not None:
                raise db.Refusal("there is no unfinished run with that id: call job_next() "
                                 "with no run")
            elif not _queued(conn):
                raise db.Refusal(NOTHING_WAITING)
            # A posted send has left the plugin — before anything can
            # requeue its ask, it is settled `uncertain`, whatever its lease (a late
            # receipt still upgrades it; "send it again" is the only second file)
            for d in delivery.posted_unrecorded(conn):
                delivery.recover_staged(conn, d)
            if take_over:
                out = _take_over(conn, run)
            elif cur is not None:
                out = _continue(conn, run)
            else:
                out = _start(conn, uuid.uuid4().hex)
            for d in delivery.stalled_sends(conn, passes.LEASE_S):
                delivery.recover_staged(conn, d)
            return out


def _record(conn, run) -> int:
    """The claim: the token rotates and the claim is recorded under it."""
    token = passes.rotate(conn)
    # claims.batch is no longer read; NOT NULL in every existing store, so each
    # claim writes its own gen there
    conn.execute("INSERT INTO claims(gen, job_id, at, batch, seq) VALUES (?,?,?,?,?)",
                 (token, run, db.now(), token, db.next_seq(conn)))
    return token


def _continue(conn, run) -> tuple:
    """The current run claims again: its live pass's marker moves to the new token and the
    pass takes what was queued meanwhile. A pass that has ended takes nothing more."""
    import loop
    token = _record(conn, run)
    live = loop.run_pass(conn, conn.execute("SELECT * FROM runs WHERE job_id=?",
                                            (run,)).fetchone())
    if live is not None:
        conn.execute("UPDATE pass_marker SET generation=? WHERE id=1", (token,))
        loop.take(conn, run, live["pass_id"])
    return token, run


def _start(conn, run) -> tuple:
    """Run `run`'s first claim (the caller found a request queued): it is the operator's
    when any queued request is, else scheduled; its one pass starts under the claim's token
    and takes the queue."""
    import loop
    token = _record(conn, run)
    operator = conn.execute("SELECT 1 FROM work_requests WHERE state='queued' AND"
                            " trigger='operator'").fetchone() is not None
    conn.execute("INSERT INTO runs(job_id, started_by) VALUES (?,?)",
                 (run, "operator" if operator else "scheduled"))
    pass_id = loop.start_pass(conn, token, run)
    # #67: a handover alone makes a narrow run (loop.handover_only) only when the
    # operator asked for it on a store already imported; a scheduled run, or a store
    # never imported, records its check too — fixed here, never re-judged mid-run
    kinds = {r[0] for r in conn.execute("SELECT DISTINCT kind FROM work_requests WHERE"
                                        " state='queued'")}
    if kinds == {"handover"} and (
            not operator or conn.execute("SELECT 1 FROM snapshots").fetchone() is None):
        conn.execute("INSERT INTO work_requests(kind, trigger, doc_ids_json, created_seq,"
                     " created_at, state) VALUES ('check', ?, '[]', ?, ?, 'queued')",
                     ("operator" if operator else "cron", db.next_seq(conn), db.now()))
    loop.take(conn, run, pass_id)
    return token, run


def _take_over(conn, old) -> tuple | None:
    """Run `old`, the unfinished current run, is replaced. The requests its pass took are
    queued again; when anything is queued then, a new run takes it (_start). `old` is closed
    either way: its pass, if live, ended `interrupted` (naming the run that replaces it,
    when there is one), its completion stamped and its end text stored, so a later
    job_next(run=old) or job_status(old) answers from the store. Returns the new run's
    (token, id), or None when nothing was queued."""
    import asks, loop
    asks.requeue_taken(conn, conn.execute("SELECT pass_id FROM runs WHERE job_id=?",
                                          (old,)).fetchone()[0])
    new = uuid.uuid4().hex if _queued(conn) else None
    report = {"interrupted_by": new} if new is not None else {}
    # before the new run's pass starts: the marker names one pass. No token is checked
    # here: the run that held this pass is the one being replaced
    loop.end_pass(conn, None, "interrupted", report)
    conn.execute("UPDATE runs SET completed_at=?, end_text=? WHERE job_id=?",
                 (db.now(), _end_line("interrupted", report), old))
    return _start(conn, new) if new is not None else None


def next_unit(conn, token) -> dict:
    """The cursor is loop.next_unit's."""
    import loop
    return loop.next_unit(conn, token)


# --- the job posts its own results -------------------------------------------
OFFER_MAX = 2              # hand-outs of one rendering per run (a broken channel)
POST_MAX = 3               # renderings one post may join, within POST_CHARS together
# Casa's MAX_MESSAGE_CHARS 12,000 for an operator_message body, less room for the label line
# (= views.BODY_LIMIT: one rendering always fits one post; longer joins are refused)
POST_CHARS = 11_900


def offers(conn, render_id, job_id) -> int:
    """How often run `job_id` handed rendering `render_id` out (the accounts unit is keyed
    "accounts")."""
    r = conn.execute("SELECT n FROM post_offers WHERE render_id=? AND job_id=?",
                     (render_id, job_id)).fetchone()
    return r[0] if r else 0


def _offer(conn, render_id, job_id) -> None:
    conn.execute("INSERT INTO post_offers(render_id, job_id, n) VALUES (?,?,1) ON CONFLICT"
                 "(render_id, job_id) DO UPDATE SET n=n+1", (render_id, job_id))


def status(conn, run) -> dict:
    """Never a claim (ha-casa-app#1180; ): may this run's helper end now? `done` once the run
    is completed (runs.completed_at: it answered `complete`, or a take-over closed it), with
    its end text as the store keeps it."""
    if not isinstance(run, str) or not JOB_ID_RE.match(run):
        raise db.Refusal(RUN_ID)
    with db.tx(conn):
        ok = _completed(conn, run)
        return {"done": ok, "text": run_end(conn, run)[0] if ok else None}


RUN_FINISHED = "Accounting work finished."
TOPIC_MAX = 200     # one topic line: Casa keeps a summary's or completion's first line, cut
                    # at 300 characters; the full stop line is posted by the job


CARD_POSTED = "The result card is posted in the chat; there is nothing to add."
# the run ends with a document still missing: the desk reads ask_state()'s `next`
CARD_POSTED_MISSING = ("The result card is posted in the chat. Documents are still missing: "
                       "the desk calls ask_state() and, when it gives a next, follows it before "
                       "ending the turn.")
HANDOVER_DONE = "The handed-over documents are filed; ask me where the quarter stands to see them."

def run_end(conn, job_id) -> tuple:
    """THE closing words of job run `job_id`: (the completion's text, its
    progress summary), shared by job_next's `complete` and job_status. Once the run is closed
    its text is the stored one (runs.end_text), as it was said at its completion or by the
    take-over that closed it, never re-derived. The run has one pass: "Finished" when it
    ended complete (or never started), else its end in the operator's words, with the stored
    stop reason."""
    import loop, views
    r = conn.execute("SELECT p.outcome, p.report_json FROM runs u JOIN passes p ON"
                     " p.pass_id=u.pass_id WHERE u.job_id=? AND p.ended_at IS NOT NULL",
                     (job_id,)).fetchone()
    kept = conn.execute("SELECT end_text FROM runs WHERE job_id=?", (job_id,)).fetchone()
    said = kept[0] if kept is not None and kept[0] else None
    if r is None or r["outcome"] == "complete":
        # issue #47: what happened, for whoever started the run (an assistant relays it)
        if said is not None:
            return said, loop.WORDS["complete"]
        import binding, cards
        if binding.get(conn) is None:
            return RUN_FINISHED, loop.WORDS["complete"]
        shown = conn.execute("SELECT 1 FROM runs u JOIN renders r ON r.render_id="
                             "u.end_render_id WHERE u.job_id=? AND r.delivered_at IS NOT NULL",
                             (job_id,)).fetchone()
        if shown is not None:
            # 0.11.2 (one answer per ask; Casa #1332): the end card says it all — unless the
            # books still miss a document (decided here, as the run ends: the text is then
            # stored); a count that fails is the plain text
            return _card_posted(conn), loop.WORDS["complete"]
        if loop.handover_only(conn, job_id):
            # #67: a run that took only handovers checked no quarter — never "Qn checked"
            return HANDOVER_DONE, loop.WORDS["complete"]
        line = views.clip(cards.checked_line(conn, cards.main_quarter(conn, job_id)),
                          TOPIC_MAX)
        return line, loop.WORDS["complete"]
    text = said or views.clip(_end_line(r["outcome"], json.loads(r["report_json"] or "{}")),
                              TOPIC_MAX)
    return text, text


def _card_posted(conn) -> str:
    """CARD_POSTED, or CARD_POSTED_MISSING when a quarter of the books still has a missing
    document (asks.counted_left_open: the count the state answer gives, None when it
    failed)."""
    import asks
    left = asks.counted_left_open(conn)
    return CARD_POSTED_MISSING if left and any(e["missing"] > 0 for e in left) else CARD_POSTED


def _end_line(outcome, rep) -> str:
    """One pass's end, in the operator's words."""
    if outcome == "stopped":
        reason = " ".join(str(rep.get("stopped_reason") or "").split()).rstrip(". ")
        return f"Accounting check stopped: {reason}." if reason else "Accounting check stopped."
    if outcome == "interrupted":
        if "checked" in rep and "total" in rep:
            return (f"Accounting check interrupted: {int(rep['checked'])} of "
                    f"{int(rep['total'])} new payments checked.")
        return "Accounting check interrupted before it finished."
    return "Accounting check failed."
