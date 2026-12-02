# casa-plugin-quarterly-accounting

A Casa plugin that prepares a B.V.'s quarterly accounting. It matches every transaction on the
business bank account (from bank-feed) to the document it needs, keeps `acct::` tags and
accounting notes current in the bank ledger, answers from its own store when asked, and builds
a quarter's zip (SnelStart-ready `invoices/`, `ledger.csv`, `ledger.xlsx`, `notes.md`) on
request. The server registers 46 tools.

The checking runs on the finance specialist, as a background helper of its own conversation
(skill `skills/quarterly-job/SKILL.md`): one pass per run that reads the bank, searches Gmail
vendor by vendor, matches invoices to payments, keeps the bank ledger's notes current
(`record_mirror`) and ends with one message and its cards. Every run is asked for: the
finance specialist's desk (skill `skills/quarterly-accounting/SKILL.md`) records each ask
with `request_work` (the operator's, one a colleague relays, or the weekly schedule's; an
ask for a quarter before the books' start only while no check is unfinished). Whether it
then starts a helper depends on the answer: with nothing running and work waiting it gives
the task to start one with (`helper_task`). The helper asks `job_next` for each step
until `complete`; the plugin makes the run's id and every answer for a claimed run carries
it (a take-over with nothing left to carry answers `complete` with no run), and the
helper claims again with it after its context is summarised or it is resumed, picking up
what a step still owed. One unfinished run owns the store; a run whose helper is gone is
taken over by name. Each time a helper ends, the desk reads how the work stands
(`ask_state()`), with what the books still lack per quarter (`left_open`: payments still
chased for a required document, matches to confirm; after a check that left documents
missing, `next` names the views to read first), and does what still fits. A scheduled
run is quiet and speaks only when there is something to say. The operator's taps (`verdict`)
are recorded at once and each answer posts the next card; the bank ledger's tags and notes
follow at the next check. The desk also answers the operator with posted views and their
buttons, reads the operator's words into explicit operations on the payments
(`reading_context`) posted as a reading to Apply (`propose_reading`), and files the
documents the operator sends. `get_package` builds the freshest quarter package from the
store on request and sends it as a file in Telegram, open items or not; nothing is emailed.
`job_status` answers, read-only, whether a run has finished; `set_aside` closes an item of
the run no other write closes (an attachment that is no invoice, a row bank-feed still has).

## Requirements
- **Casa v0.390.0 or newer.** The weekly check is a schedule addressed to the finance
  specialist (`to: finance`, Install step 2), which Casa accepts from that version on.
  Casa has no minimum-version field and there is no fallback.
- The finance specialist ([casa-specialist-finance](https://github.com/bonzanni/casa-specialist-finance)),
  which brings bank-feed. bank-feed **0.20.0** or newer is required (it arrives with the
  specialist's v0.21.0); an older one's export is refused. The business account must be
  linked, labelled `company`, and synced.
- The [gmail plugin](https://github.com/bonzanni/casa-plugin-gmail) (0.9.0 or newer) on the
  finance specialist, for the check's searches. Read access is enough: from gmail 0.11.0 you can
  assign it with its `read` profile. Without it, checks still run and say "Gmail isn't
  connected for the finance specialist — invoices aren't being searched." Packages are never
  emailed: they arrive as a file in Telegram.

## Install
You install by asking in chat; Casa's configurator does the work. With the finance specialist
installed and its business account linked (see its README):
1. Ask for this plugin: "Add the plugin `quarterly-accounting` from
   `bonzanni/casa-plugin-quarterly-accounting`, latest version, to `specialist:finance`."
   Assign it to the finance specialist only; the assistant sends accounting questions to Finance.
2. Ask for the weekly check, a schedule on the assistant addressed to Finance. First have the
   finance specialist's own chat set up, and open it (send it a message): Casa refuses a
   schedule addressed to an agent without its own chat, and a schedule for a chat never
   opened does not run (Casa tells you once). The work runs on Finance, so the assistant
   needs no assignment of the plugin:
   `name: quarterly-check, type: cron, schedule: "0 9 * * 1", channel: telegram,`
   `to: finance, prompt: "Run the weekly accounting check."`

Nothing is asked at install. The account binds itself when exactly one company account exists.
The package name and the start quarter are defaulted and changeable by asking.

## Upgrade notes
To update, ask the configurator to update the plugin to the latest version.
- **0.14 → 0.15: needs Casa v0.390.0.** Update Casa first, and upgrade the plugin while no
  accounting check is running. Make sure the finance specialist's own chat is set up and
  that you have opened it (Install, step 2) before you touch the old trigger: the new
  schedule cannot reach Finance otherwise. Then replace the old job trigger by the schedule of Install,
  step 2, under the same name: ask the configurator to remove the trigger `quarterly-check`
  (the one with `job: "quarterly-accounting:work"`) from the assistant and add the new
  entry. A run the old version left unfinished is taken over at the first ask. The store
  schema (17) is unchanged.
- **0.13 → 0.14: needs Casa v0.376.0.** Update Casa first. The store schema (17) is
  unchanged, and cards already posted keep working.
- **0.11 → 0.12: needs Casa v0.355.0.** Not backward compatible: an accounting check running
  under the old version does not carry over; start it again after the upgrade. The store
  schema (17) is unchanged.
- **0.10 → 0.11:** schema 12. The first run writes one plain note per bank-ledger row (the
  notes are plain text now). Buttons on cards already posted go stale once. Package requests
  still open at the upgrade are told so.
- **0.9 → 0.10: move the plugin to Finance and remove the old prompt cron.** Assign the plugin
  to `specialist:finance` and unassign it from the main assistant. The weekly prompt trigger
  `quarterly_accounting_pass` on the main assistant (the 0.9 install's
  `name: quarterly_accounting_pass, type: cron, schedule: 0 9 * * 1, prompt: Run the
  quarterly-accounting background pass…`) survives the plugin upgrade: Casa keeps a
  role's triggers whatever plugin is updated. Left in place it keeps firing every Monday
  at 09:00 and asks the main assistant to run the accounting, beside the new job trigger.
  Ask Casa's configurator to remove it ("remove the trigger quarterly_accounting_pass from
  the assistant"): it runs `config_trigger_delete(role="assistant",
  name="quarterly_accounting_pass")` and reloads that role's triggers. Then check that only
  `quarterly-check` (Install, step 2) remains.

## Uninstall
The plugin declares `reset_store` as its Casa `eraseTool`. Uninstalling asks
Keep data / Erase everything / Cancel; "Erase everything" runs `reset_store()` and removes the
plugin only once it reports complete. `reset_store` takes no arguments and is protected (Casa
asks the operator for one tap); it may refuse while another session holds the documents lock
(filing or erasing), or answer `incomplete` while another session still reads the store — in
either case nothing is lost, and the same request can be made again. It erases this plugin's
own store, documents and packages; it does not remove the `acct::` tags and accounting notes
already written into bank-feed's ledger, nor Home Assistant backups.

## Development
- `python3 -m unittest discover -s tests -t .` — the whole suite, standard library only.
- `tests/upstream/` holds test-only copies of bank-feed (component v0.21.0, and v0.13.2 for the
  below-floor case) and gmail's sent log. Refresh with `scripts/vendor-bankfeed.sh <tag>`.
- `git config core.hooksPath .githooks` — tool-list agreement and the identifier scan.
- `scripts/check_tool_agreement.py` — the server's registry, `casa.provides_tools` and
  `casa.resultContract.tools` must name exactly the same 46 tools.
- `scripts/scan_identifiers.py .` — fails the build on an IBAN-shaped token anywhere outside
  `tests/upstream/`. No IBAN, company name, vendor list or operator identity belongs in this
  tree; when in doubt, run the script.
- CI (`.github/workflows/ci.yml`) runs the suite, both scripts, and a pinned gitleaks over the
  whole history. Accepted findings are declared by fingerprint in `.gitleaksignore`.

## Releasing
The version is `.claude-plugin/plugin.json`'s `version`. To release, bump it (MAJOR.MINOR.PATCH)
and merge to `main`. When `ci` passes on that push, `.github/workflows/release.yml` tags the
commit `v<version>` and publishes a GitHub release marked latest, with that version's
`CHANGELOG.md` entry as its notes; Casa's `latest` resolves to that release. A version that
already has a tag keeps it, and a tag with no release yet gets its release. Tags are never
pushed by hand.

## Starting over
Quiesce first (no accounting check running, no conversation with Finance in progress), then, if the bank
ledger must go back too, restore bank-feed's install backup for `acct@<this version>`
(`list_backups`, then `restore_backup`, one operator tap — bank-feed's own tools). Then ask the
finance specialist to erase the accounting store: `reset_store()` (one operator tap; may refuse
while another session holds the documents lock, or answer `incomplete` while one still reads
the store — try again). Then upgrade, or say "test install" on the finance desk
(`skills/quarterly-accounting/SKILL.md`, "Test install": `check_setup`, then a check ask); the
check's first write mints the new install backup.
