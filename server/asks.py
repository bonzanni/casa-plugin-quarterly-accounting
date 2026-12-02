"""What the desk asks for, recorded before any helper starts so no ask is lost, and what
becomes of it. A request is queued, taken by the run's live pass only, and settled reported
at that pass's end: the run's one message is its result. Every answer about an ask also says
how the work stands (work_state): the unfinished run, if any, the requests no run has taken,
the exact task to start a helper with, and what the books still lack."""
from __future__ import annotations

import json
import sys

import db

LINES = {"check": "Checking the bank and your email — I'll post the result here.",
         "handover": "Filed. Checking it against the payments — I'll post what I find."}
CLOSING = "A check is just finishing. This is recorded and starts right after it."
DONE_ALREADY = "That's done already — ask me for the status to see it."
HELPER_TASK = "Run the accounting work that is waiting: load the skill quarterly-job and follow it."
# `next`, when a finished check left documents missing: what to read before ending the turn
NEXT_MISSING = ("Documents are still missing (left_open). Before you end this turn, read them: "
                "build_review(view=\"missing\", quarter=\u2026) for each of {quarters}. Whether "
                "to chase any of them, and with whom, is your call and your role's rules'; if you "
                "already chased exactly these and nothing changed, do nothing. Nothing you "
                "write in this turn is shown to the person: if they should know something the "
                "result card does not say, send it with send_message.")


def take_over_task(run) -> str:
    """The task for a helper that takes over the unfinished run `run`: its first call is
    the take-over."""
    return HELPER_TASK + (f" The earlier run {run} died: take it over with "
                          f"job_next(run=\"{run}\", take_over=true).")


def work_state(conn) -> dict:
    """How the work stands: `running`, the unfinished run (job.current_run) or None;
    `waiting`, the requests no run has taken; `helper_task`, the task to start a helper with
    when nothing runs and something waits; `take_over_task`, the task for a helper that takes
    the unfinished run over; `left_open`, what the books still lack per quarter, as the views
    count it (views.left_open), or None when it could not be counted; `next`, when nothing
    runs or waits and documents are missing, what to read before ending the turn (_next).
    Which of them to act on is the desk's judgment."""
    import job
    running = job.current_run(conn)
    waiting = conn.execute("SELECT count(*) FROM work_requests WHERE state='queued'"
                           ).fetchone()[0]
    left_open = counted_left_open(conn)
    return {"running": running, "waiting": waiting,
            "helper_task": HELPER_TASK if running is None and waiting > 0 else None,
            "take_over_task": take_over_task(running["run"]) if running is not None else None,
            "left_open": left_open,
            "next": _next(running, waiting, left_open)}


def _next(running, waiting, left_open):
    """NEXT_MISSING naming every quarter with a missing document, oldest first (left_open's
    order), only when nothing runs, nothing waits and `left_open` was counted; else None.
    Read from the facts already in the answer: it adds no query and cannot fail on its own."""
    if running is not None or waiting or not left_open:
        return None
    quarters = [e["quarter"] for e in left_open if e["missing"] > 0]
    return NEXT_MISSING.format(quarters=", ".join(quarters)) if quarters else None


def counted_left_open(conn):
    """views.left_open, or None (unknown) when counting fails: the fact must never cost the
    answer it rides on, nor an ask its record. One line on stderr says why, when it can."""
    import views
    try:
        return views.left_open(conn)
    except Exception as exc:  # noqa: BLE001 — the rest of the answer stands
        try:
            print(f"left_open: not counted ({type(exc).__name__}: {exc})", file=sys.stderr,
                  flush=True)
        except Exception:  # noqa: BLE001 — the line is best-effort; the answer is not
            pass
        return None


def _closing(state) -> bool:
    """An unfinished run that takes no more asks: what is recorded now waits for the next."""
    return state["running"] is not None and state["running"]["closing"]


def request_work(conn, kind, trigger, doc_ids=None, quarter=None) -> dict:
    """`quarter`: an operator check that names a quarter ("check Q2") makes it
    the run's main quarter — the end message's header and its [Get package] quarter.
    The line: the ask's own while nothing runs or the running check takes it; CLOSING while
    the unfinished run takes nothing more."""
    if kind not in ("check", "handover"):
        raise db.Refusal("kind is 'check' or 'handover'")
    if trigger not in ("cron", "operator"):
        raise db.Refusal("trigger is 'cron' or 'operator'")
    import cards, dates, job, work
    if quarter is not None:
        if kind != "check":
            raise db.Refusal("quarter goes with a check")
        dates.parse_quarter(quarter)
    ids = list(doc_ids or [])
    if kind == "handover" and (not ids or not all(isinstance(i, int) and not isinstance(i, bool)
                                                  for i in ids)):
        raise db.Refusal("a handover names the documents you just filed: doc_ids=[…]")
    with db.tx(conn):
        # a handover names documents that are filed: an id the
        # run can never find would leave the handover owed forever
        unknown = [i for i in ids if conn.execute("SELECT 1 FROM documents WHERE doc_id=?",
                                                  (i,)).fetchone() is None]
        if unknown:
            raise db.Refusal(
                f"{'documents' if len(unknown) > 1 else 'document'} "
                f"{', '.join(str(i) for i in unknown)} {'are' if len(unknown) > 1 else 'is'} "
                "not among the filed documents: pass the ids the filing gave you. Nothing "
                "was asked")
        line = LINES[kind]
        if kind == "handover" and len(set(ids)) > 1:
            # #67: the operator sees the ask covers every file they sent
            line = (f"Filed {len(set(ids))} documents. Checking them against the payments — "
                    "I'll post what I find.")
        if quarter is not None and trigger == "operator" and cards.before_the_books(conn, quarter):
            # #55: getting a quarter
            # before the books' start done moves the start to its first day, then checks it
            if job.current_run(conn) is not None:
                # An unfinished check read the bank from the old start; its list
                # cannot take the newly included payments, so nothing moves and nothing
                # is recorded: the operator asks again when it has finished
                return {"request_id": None, "kind": "work",
                        "line": f"A check is running right now, so nothing was recorded. "
                                f"When it has finished, ask me again to do "
                                f"{cards._qn(quarter)}.",
                        **work_state(conn)}
            first = work.start_from_in_tx(conn, quarter)
            line = (f"Starting the books from {dates.long_day(first)} and checking "
                    f"{cards._qn(quarter)} — I'll post the result here.")
        rid = conn.execute("INSERT INTO work_requests(kind, trigger, doc_ids_json, created_seq,"
                           " created_at, state, quarter) VALUES (?,?,?,?,?, 'queued', ?)",
                           (kind, trigger, json.dumps(ids), db.next_seq(conn),
                            db.now(), quarter)).lastrowid
        state = work_state(conn)
    return {"request_id": rid, "kind": "work",
            "line": CLOSING if _closing(state) else line, **state}


def ask_state(conn, kind=None, request_id=None) -> dict:
    """Read-only. With no arguments: how the work stands (work_state). With an ask's kind and
    request_id, also that ask's `state` and the line to say: `taken`, or `queued` while
    nothing runs or the running check takes it, says the ask's own line; `queued` behind a
    run that is finishing, CLOSING; anything else is `done` (DONE_ALREADY)."""
    if kind is None and request_id is None:
        return work_state(conn)
    if kind != "work":
        raise db.Refusal("kind is 'work', as the ask returned it")
    r = conn.execute("SELECT * FROM work_requests WHERE request_id=?",
                     (request_id,)).fetchone()
    if r is None:
        raise db.Refusal("there is no such ask: pass the request_id the ask returned")
    work = work_state(conn)
    state = {"taken": "taken", "queued": "queued"}.get(r["state"], "done")
    if state == "taken":
        line = LINES[r["kind"]]
    elif state == "queued":
        line = CLOSING if _closing(work) else LINES[r["kind"]]
    else:
        line = DONE_ALREADY
    return {"state": state, "line": line, **work}


def take_queued(conn, pass_id) -> list:
    """The queued work requests the run's pass takes (one pass per run): all
    of them, at its claim and at every job_next — a handover asked during the run joins
    that run's list."""
    assert conn.in_transaction
    ids = [r[0] for r in conn.execute("SELECT request_id FROM work_requests WHERE"
                                      " state='queued' ORDER BY request_id")]
    for i in ids:
        conn.execute("UPDATE work_requests SET state='taken', pass_id=? WHERE request_id=?",
                     (pass_id, i))
    return ids


def settle_taken(conn, pass_id, outcome) -> None:
    """The run's pass ended: every request it took is done, and reported
    at once — the run's one message is its result; nothing else is posted for it."""
    assert conn.in_transaction
    conn.execute("UPDATE work_requests SET state='reported', outcome=? WHERE pass_id=? AND"
                 " state='taken'", (outcome, pass_id))


def requeue_taken(conn, pass_id) -> None:
    """A run another run takes over: the requests its pass took are queued again, for the
    pass of the run that replaces it (job.claim)."""
    assert conn.in_transaction
    conn.execute("UPDATE work_requests SET state='queued', pass_id=NULL WHERE pass_id=? AND"
                 " state='taken'", (pass_id,))
