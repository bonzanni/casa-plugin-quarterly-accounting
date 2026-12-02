# Changelog

## 0.15.2

Same store schema (17). Works with the Casa versions 0.15.0 works with.

- **After a check that left documents missing, the plugin's state answer tells the desk what
  to read before it ends its turn.**

## 0.15.1

Same store schema (17). Works with the Casa versions 0.15.0 works with.

- **After a check, the plugin's state answer also says what the books still lack, per quarter.**
  The finance specialist sees how many required payments still have no document (leaving
  out those you stopped chasing) and how many matches wait for your confirmation.

## 0.15.0

Needs Casa 0.390.0. Same store schema (17).

- **The accounting check runs as a helper of the finance specialist's own conversation**,
  no longer as a separate Casa job. When you ask for a check, or send a document to file,
  the finance specialist records the ask and starts the work itself; you get the same short
  answer and, at the end, the same result.
- **The weekly check is a schedule addressed to the finance specialist.** It records its
  check like any other ask, so a schedule that fires while a check is running adds to it
  instead of starting a second one.
- **An ask made while a check is finishing is kept.** You are told it starts right after the
  check that is finishing, and it does. Before, it could be answered "busy just now" and
  had to be asked again. One exception stays: asking to do a quarter before the books'
  start while a check is running records nothing; ask again when that check has finished.
- **A check that stopped halfway is picked up.** When the finance specialist finds that the
  check it started has ended early, it carries it on or starts a fresh one that takes over
  what was left; when you stopped the work, it waits for the next ask.
- **A colleague who asked for the work gets one message when it is done**, saying what was
  posted in the chat.

### Upgrading from 0.14

1. Update Casa to 0.390.0 or newer first.
2. Upgrade the plugin while no accounting check is running.
3. Make sure the finance specialist's own chat is set up and that you have opened it (send
   it a message). Casa refuses a schedule addressed to an agent without its own chat, and a
   schedule for a chat never opened does not run; do this before removing the old trigger.
4. Replace the old job trigger by the new schedule, under the same name: ask the
   configurator to remove the trigger `quarterly-check` (the one with
   `job: "quarterly-accounting:work"`) from the assistant, and add
   `name: quarterly-check, type: cron, schedule: "0 9 * * 1", channel: telegram,
   to: finance, prompt: "Run the weekly accounting check."`
5. A check the old version left unfinished is taken over at the first ask; nothing else is
   needed.

## 0.14.1

Same store schema (17). Works with the Casa versions 0.14.0 works with.

- **What the plugin hands to Casa says which tool call it belongs to.** Each value the
  plugin deposits with Casa now names the call it was made in, so Casa can tell the calls
  apart when several of its sessions use the plugin at the same time. A Casa that does not
  read it ignores it, and a call that carries no id sends exactly what it sent before.

## 0.14.0

Needs Casa 0.376.0: an older Casa shows the tables as raw text and refuses the longer cards.
Same store schema (17).

- **Lists of payments are tables.** What is missing, not classified yet, waiting on the bank,
  nice to have and older still open are each a narrow table: payment, amount (right-aligned),
  date, and a note column only when a row has a note.
- **One message holds about three times as much.** A list, a card's pages and the job's
  notices fill Casa's 12,000-character message instead of Telegram's old 4,096-character
  page, so a long list comes in far fewer messages. A card and its pages stay within the
  64 KiB Casa takes in one post; the rest follows on "more", as before. Cards and tap
  answers keep their 4,000-character bound, because Casa posts a tap's answer whole only up
  to that.
- **A reply to a post binds it again.** Casa quotes the post a reply answers in at most 600
  characters, and may give a labelled post's label and title back on one line. Both are read
  correctly, so "all good" or "Adobe is wrong" in reply to a list applies to that list.
- **Your own replies about the books follow the formatting guide** Casa gives every agent:
  payments, categories and totals in a narrow table, long detail in a fold, a short answer
  in one short line.
- Underscores in names and links are no longer escaped (Casa sends them safely itself), so a
  download link with an underscore opens as written. `=` and `+` in a vendor's name are
  escaped, so they never turn into a highlight or a list.

## 0.13.1

Same store schema (17). Text and card fixes only.

- **A handover check no longer ends by answering your original request.** Its closing text
  is the plugin's own, word for word. Before, a check started after an invoice was filed
  could end by saying that invoice was still unfiled (#131).
- **The handover card says "filed", not "you sent", for a document a colleague fetched** from
  a vendor's website (#132).
- **One message fewer after a filing request.** When the check's end only says its card is
  posted, the specialist adds nothing (#133).

## 0.13.0

Same store schema (17). Works with the Casa versions 0.12.0 works with.

- **A file a colleague fetched from a vendor's website can be filed as `portal`.**
  `ingest_document` takes `source="portal"` beside `gmail`, `manual-telegram` and
  `manual-email`, for a file the browser specialist downloaded when the finance specialist
  asked it. The finance specialist's own guidance (casa-specialist-finance 0.31.0) says when
  to use it and to record such a vendor as a website-only vendor with its link, so the next
  check leaves that vendor out of the mail search and lists its payments with the link.

## 0.12.0

Needs Casa 0.355.0. Not backward compatible: a job running under the old version does not
carry over; start it again after the upgrade. Same store schema (17).

- **The accounting check runs as one session.** Casa 0.355.0 runs a background job as one
  long session instead of batches of turns, so the job's manifest entry no longer declares
  `batches`, `turnsPerBatch` or `session`. Casa 0.355.0 refuses a manifest that still does,
  and an older Casa refuses this one.
- The check asks for its next step until the work is done, then completes. After its
  context is summarised or Casa restarts, it carries on where it was: a step it had not
  finished comes again.
- Your messages reach the check while it works: it answers them in the job's topic and
  carries on.
- The check posts a short progress line as it works, regularly: Casa keeps a
  long job going only while it reports progress. The "Work saved" lines are gone.

## 0.11.31

Same store schema (17) and behaviour. Now needs Casa v0.347.0 or newer through current finance.

- Each version now gets a published GitHub release, marked latest.
- The README states one Casa minimum and how to install by asking in chat.
- Internal planning documents and notes are gone from the repository.

## 0.11.30

Same store schema (17) and Casa floor (v0.344.67).

- **The quarter you ask about is the one you see (#126).** When Finance shows a view without
  naming a quarter, it shows a default one (the quarter your last check named, when it named
  one), which is how "how's Q3?" could bring up the Q2 sheet. Finance is now told to pass the quarter you
  named to every view, and each view's answer tells Finance which quarter it showed, with a
  note when that was the default, so it can show yours instead.

## 0.11.29

Same store schema (17) and Casa floor (v0.344.67).

- **The card is the whole answer (#123).** Finance is now told that every line it writes
  reaches you, also while it works, so it rarely adds a line of its own under a card (its
  reading of your words, an internal payment number such as "pid 43", "the view is
  posted"). In testing such lines dropped from about 1 reply in 8 to about 1 in 20.
- Finance is told that a change waiting for your Apply is not done yet, so it does not
  describe it as done (#124).

## 0.11.28

Same store schema (17) and Casa floor (v0.344.67).

- **Say it your way (#121).** What you tell Finance about the books — "Zapier's match is off",
  "looks right, go ahead with all of them", "all fine apart from Figma", "that charge doesn't
  need any paperwork", "Notion va bene" — is read by Finance itself, in any wording or
  language, instead of having to fit a fixed set of phrases. Nothing changes until you tap
  Apply on the card that lists every change, as before; Cancel still applies nothing.
  Finance asks which payment you mean only when several fit, and no message tells you words
  to type any more.
- A change that reaches several payments (a vendor that never needs a document, whose
  payment it is) lists every payment it changes on the Apply card, not the first eight.
- "Show me the Zapier payment", "more", "send it again" and "rebuild it" go straight to the
  view or the file.
- A reading card left open from an earlier version answers Apply with "Something changed
  since I read your message — nothing was applied." Say it again.

## 0.11.27

Same store schema (17) and Casa floor (v0.344.67).

- **A payment you classify is not asked about again (#115).** The books learn a payment's bank
  tags only when a check reads the bank. Since 0.11.26 telling Finance what a payment is starts
  that check (also when the payment was tagged already), so the next card no longer asks
  "what is it?" about a payment the bank ledger already classifies.
- **Cards that agree with themselves (#117).**
  - A payment still pending at the bank is "waiting on the bank" on every card and list: its
    own "Waiting on the bank" lines on the quarter's sheet, "+1 older waiting on the bank (Q2)"
    for an earlier quarter's, "Waiting on the bank." on its own card. It is never asked about
    ("what is it?", "still right?") until the bank books it.
  - The quarter's sheet says "Everything matched cleanly." only when nothing else is open,
    older quarters and nice-to-haves included; otherwise "Everything else matched cleanly.".
  - "What's still missing in Q3?" shows the missing list, not the quarter's status card.
  - Cards and notices no longer tell you words to type ("say \"show the rest\""): they say
    what is there ("+3 more not shown", "I can send it again"); ask in your own words.

## 0.11.26

Same store schema (17) and Casa floor (v0.344.67).

- **Saying what a payment is gets it classified (#116).** Words like "that's wage tax" or "yes,
  classify wage tax as nice to have" are about the payment being discussed: Finance tags it
  in the bank ledger and starts the check for that payment's quarter, instead of trying to read
  the words as a correction, saying it could not apply them, and asking you to reply to the
  payment's own message. It asks which payment only when several fit. It also knows what a
  classification means for the paperwork (taxes or fees need a statement, salary a payslip,
  both nice to have), so "wage tax is nice to have" is answered as already true. It no longer
  asks "Run the check now?" first.
- **A status card stays on the quarter being talked about (#116).** Asked where things stand
  without naming a quarter, Finance shows the quarter the conversation is about, not the
  newest one.

## 0.11.25

Same store schema (17) and Casa floor (v0.344.67).

- **A payment the bank gave no payee for reads by its name (#113).** The cards, notes.md and
  ledger.csv all name it by the name its SEPA bank text carries ("Loonadministratie NL"), not
  by the clipped start of that text with a hash on the end, and ledger.csv no longer says
  "Unknown payee" for it. Its ledger.csv row carries the whole bank text in `notes`
  ("bank: SEPA Overboeking Naam: … Omschrijving: LH 2026-09 …"). A bank text without a name
  field is used whole, as before.

## 0.11.24

Same store schema (17) and Casa floor (v0.344.67).

- **Residuals after 0.11.23 (#111).**
  - A payment not classified yet asks "what is it?" on its own card, on the lists and on the
    status card ("check Q3" names it now, not only a count); its own card no longer says
    "Not searched yet.", and the lists no longer say "Not classified yet" twice.
  - A payment the bank gave no payee for is named by its bank description
    ("Loonadministratie NL"), not "Unknown payee", on the cards and in notes.md.
  - After a merge or a rename, the card shown is the vendor's latest payment with an amount
    (never a EUR 0.00 one), and a payment's card no longer replaces another payment's card
    that is still open.
  - notes.md no longer ends a nice-to-have line with "— None".
  - The Missing, Nice-to-have and older lists no longer open with a coverage line ("Not
    checked yet."); the quarter's sheet keeps it, as "Bank not checked yet".
  - "Use the invoice names for all my vendors" answers one line per part, and names vendors
    that read as one ("Anthropic and Anthropic, PBC may be one vendor: say …").
  - "That's wage tax" is answered with one question: "Run the check now?".

## 0.11.23

Same store schema (17) and Casa floor (v0.344.67).

- **Merge two vendors that are one (#90).** Tell Finance "merge Ryanair Mtw0 into Ryanair DAC"
  (or "Anthropic and Claude.ai Subscription are the same vendor"). The first vendor's bank
  texts, documents and rules join the second, its payments show the second's name, and Finance
  posts "Ryanair Mtw0 is now part of Ryanair DAC." with the vendor's card. When your words fit
  several vendors, Finance names them instead of guessing. A card posted before the merge
  answers once with the card again, under the merged name.
- **"Use the invoice names for all my vendors" says who has each kept name (#90):** "Ryanair
  Mtw0 → Ryanair DAC", and that you can ask to merge them.

## 0.11.22

Same store schema (17) and Casa floor (v0.344.67).

- **Clearer wording after 0.11.18 (#106).**
  - The "not classified yet" line names the payment and asks what it is ("that's wage tax").
  - The bank ledger's note for a nice-to-have payment says "nice to have", as the cards do.
  - Finance no longer adds a message describing a list it has just posted.
  - "That's wage tax" classifies the payment and offers a check instead of starting one.
  - A suggested match shows the document's number when it is a short one.

## 0.11.21

Same store schema (17) and Casa floor (v0.344.67).

- **A payment whose category is not settled is never a missing invoice (#105).** That covers
  a payment with no category, one waiting for your answer, and one whose categories
  disagree (wage tax tagged both payroll and taxes). The cards, the package and the bank
  ledger all say "not classified yet", and the quarter stays open. The check no longer
  searches for a payment that has no category yet. For one whose categories disagree, it
  judges from the payment and its history: wage tax needs no invoice, so it becomes nice
  to have.

## 0.11.20

Same store schema (17) and Casa floor (v0.344.67).

- **The rest of the cards follow the house style (#102).** The "To check" list asks its
  question once ("Are these the right documents?") instead of "Not sure — say if it's wrong."
  under every item. The missing list has one title, not a second "Missing" heading.
  [Show matches to confirm] says how many are this quarter's and how many earlier, so the
  number matches the card it is on. Tapping a "Show …" button turns the card into that list
  instead of first sending a lone line. After "All good" the confirmation has a title and one
  line per payment, named as the card named it. A match in another currency names whose
  document it is. "Is Q3 ready for my accountant?" now opens with "Q3 is ready for your
  accountant." or "Not ready yet."

## 0.11.19

Same store schema (17) and Casa floor (v0.344.67).

- **"Check Q3" answers with the quarter's status (#103).** It is a question about where the
  quarter stands, also when the assistant passes it on as "run the
  check". Finance posts the status card and runs nothing. The accounting check starts when
  you ask for the work, for instance "do the Q3 accounting".

## 0.11.18

Same store schema (17) and Casa floor (v0.344.67).

- **A payment that was never classified is no longer called a missing invoice (#98).** When
  the bank sync says rows still await the classifier, the check classifies them first, the
  way the classifier itself does (it uses the payment's history, so a monthly wage-tax
  payment is recognised from the earlier ones). A payment it still cannot place shows as
  "not classified yet", never as a missing invoice, and it keeps the quarter open.
- **Tell Finance what a payment is (#98).** "That's wage tax" classifies it, and a fresh
  check takes it out of the missing list.
- **Money back from the tax authority is nice to have (#97).** The check judges, from the
  payment itself, when money is coming back from a tax authority, and lists its document as
  nice to have instead of a missing credit note. If the payment's details change later, it
  is judged again. A rule you set for the payer still wins.

## 0.11.17

Same store schema (17) and Casa floor (v0.344.67).

- **Cards share one light house style (#99).** Every card and list opens with a bold title
  that says what it is or what happened ("3 documents you sent", "Q3 checked · 6 payments").
  A question stands on its own line right above the list it asks about ("Confirm these
  matches?"). Items are one tight line each, with blank lines only between groups. The line
  explaining the buttons is gone: the buttons say it. Documents are named by issuer, date
  and amount, not by provider ids, and a section with nothing useful in it is left out.
- **Close sits beside a card's buttons, never alone (#93).** A card you can act on also
  offers Close, so you can dismiss it without acting. A card with nothing to act on, such as
  a list of missing invoices with nothing to confirm, now comes as a plain message with no
  buttons.
- **Get package only when you ask for the package (#94).** A check's end card and its
  completion notice no longer offer it. A quarter's status card offers it when your words
  make clear you want the package, for instance "is Q3 ready for the accountant?".
  "Send the Q3 package" works as before.
- **Each proposed match is stated once (#96).** A document you sent that needs your yes or
  no appears only in the numbered list that Review and Confirm all refer to.

## 0.11.16

Same store schema (17) and Casa floor (v0.344.67).

- **"Call Informatique by the name on its invoice" renames it, also when its cards already
  show that name (#92).** A vendor you have not named only borrows the name on its invoice,
  so it could change with a later invoice; Finance took the shown name as done and changed
  nothing. Now the rename happens and keeps the name.

## 0.11.15

Same store schema (17) and Casa floor (v0.344.67).

- **A rename shows its own outcome (#89).** Renaming one vendor now posts "Aws Emea is now
  called Amazon Web Services EMEA SARL." with the vendor's card, straight from the rename;
  Finance adds nothing. "Use the invoice names for all my vendors" renames them in one go and
  posts one short message: how many were renamed, which keep their bank names because another
  vendor has the invoice name, which keep the name you gave them, and which have no invoice
  yet.
- **"Call Informatique by the name on its invoice" renames it (#89).** Part of a name or a
  bank text is enough; when the words fit several vendors, Finance says which ones instead of
  guessing.
- **A customer is never renamed after your own company.** The name on a sales invoice is its
  recipient, not you; a payslip or a bank statement gives no vendor name.

## 0.11.14

Same store schema (17) and Casa floor (v0.344.67).

- **"Call Informatique by the name on its invoice" works (#86).** Finance looked for a vendor
  named exactly "Informatique", found none and gave up, although the vendor's invoice name was
  known. Finance now always starts from the full list of vendors, so part of a name or a bank
  text is enough, and it no longer repeats what an earlier conversation concluded.
- **Naming replies are short (#87).** Renaming one vendor gets one line ("Aws Emea is now called
  Amazon Web Services EMEA SARL.") and then the vendor's card. "Use the invoice names for all my
  vendors" gets one short message: how many were renamed, which keep their bank names and why,
  and which have no invoice yet.

## 0.11.13

Store schema 17 (a vendor records that you named it). Same Casa floor (v0.344.67).

- **You can rename any vendor (#84).** Tell Finance "call LINKEDIN 'LinkedIn'", "call Aws Emea
  by the name on its invoice" or "use the invoice names for all my vendors". A vendor Finance
  already knows is renamed in place: it keeps its search hints and your rules, and the bank's
  text still finds it. The name you give wins over an invoice's issuer, also when it differs
  only in capitals. A vendor with no matched invoice is named as such; Finance does not guess.
  A card posted before a rename answers once with the card again, under its new name.
- **Finance sees every vendor at once (#84),** with its current name and the issuer printed on
  its matched invoice, so "all my vendors" covers all of them in one go.
- **"Show me the Coolblue payment" and "anything to check?" get the card (#83),** not a
  description in Finance's own words.

## 0.11.12

Same store schema (16) and Casa floor (v0.344.67).

- **A payment's card says its invoice once (#79).** A matched payment's card read "Invoice … is
  filed with it." and then "Matched to invoice … (15 Sep)."; a suggested one read "Paired
  with …, not confirmed." and then "Suggested: …". Now only the second line stays.
- **"To check" no longer opens with "Not checked yet." (#79).** That line was one quarter's
  bank coverage; the list spans every quarter, so it is gone from there.
- **The last answer of a walk of cards is just its receipt (#80).** Before, the quarter's
  status card followed it unasked. Ask "how's Q3?" to see it.
- **Finance has a one-line description of each view (#80),** so two wordings of one question
  ("anything to check?", "what's to check?") should get the same view.

## 0.11.11

Same store schema (16) and Casa floor (v0.344.67).

- **A document whose date is corrected to another period lets go of its payment (#73).**
  Before, an invoice the check had matched or proposed while its reading said one date (say
  15 Apr) stayed on that payment after a later reading corrected the date to another period
  (15 Sep), and the payment it really belongs to could not take it. Now the check releases
  its own pairing as soon as the document's date no longer fits the payment's period, and
  the next check matches the document where it belongs.
  A pairing you confirmed always stays. A pairing across periods left over from before
  0.11.8 is released the same way.

## 0.11.10

Same store schema (16) and Casa floor (v0.344.67).

- **A handed-over invoice the check is sure of is matched for you.** Before,
  every handed-over invoice waited for your confirmation. Now the check reads it, looks at every
  payment it could fit, with the nearest date first, and matches it when it is sure. It still
  proposes it when it isn't sure, for example with several monthly charges of the same amount.
  The card says so plainly: "matched automatically to the 13 Jul EUR 131.17 payment (OpenAI)".
  A proposal reads "proposed for … — confirm?". To undo an automatic match, open that payment
  ("show me the OpenAI payment") and tap [Wrong].
- **A reissued invoice is recognised by its recipient (#77).** The check now records the
  "Bill to" name when it reads an invoice, so a reissue addressed to the company is no longer
  called "already filed": it reaches Keep current / Use new, which shows the recipient change.
- The "To check" list no longer names a quarter: it holds every quarter's matches to confirm
  (#77).

## 0.11.9

A long list arrives in full. Same store schema (16); **Casa v0.344.67 or newer is required**
(plain pages before a card, #1377; the Close button, #1375). On a Casa older than v0.344.64
a list's card is refused; on v0.344.64–66 a long list shows only its action card.

- **A long list is sent whole, with its actions on a card of their own (#66).** A list that
  does not fit one message (the payments still missing an invoice, the matches to confirm,
  one payment's possible documents) now comes as plain messages in a row, up to six, with
  no [More] button to tap. A separate card follows them, saying how many items are listed
  above. Its buttons act on the whole list: [All good] confirms every match on every page,
  and if any of them changed since it was shown, nothing is applied. A list that fits one
  message is still one card with its buttons. A list longer than six messages ends its card
  with 'say "more"' for the rest.
- **The next-step buttons say what they show.** "What's missing" and "Anything to check?"
  are now [Show missing invoices (N)] and [Show matches to confirm (N)], with the number of
  items each list holds. Each appears only when its list is not empty.
- **[Close] on every list card.** It removes the card's buttons when you are done with it,
  and changes nothing else.

## 0.11.8

Requires **Casa v0.344.64 or newer** (#1375, Casa's Close button). Same store schema (16).

- **A handed-over invoice goes to the payment it belongs to (#72).** For a charge that repeats
  every month at the same amount, a September invoice could be proposed for the April payment,
  which then blocked the September one. An invoice is now only offered to a payment whose period
  it can belong to (from two months before that payment's quarter to a month after it), and the
  check weighs its reference, billing period and date among the payments it could fit.
- **A payment still pending at the bank is named** ("not matched yet — a payment of EUR 0.46 to
  modal.com on 26 Sep is still pending at the bank") instead of "no payment of EUR 0.46".
- **Every hand-off result is posted.** A card with nothing to tap (an invoice already filed, one
  that could not be read) carries a Close button; before, Casa refused it and you saw only a
  generic line.
- Each proposal line names the payment's date and amount ("proposed for LINKEDIN · 15 Sep ·
  EUR 57.84"); the Keep current / Use new card says what differs ("Differs: recipient …"); the
  assistant's reply to a hand-off is one short line.

## 0.11.7

Store schema 16 (a run's handed-over documents; migrated on start). Same Casa floor (v0.344.39).

- **A handed-over invoice is read and matched to the payments it could fit (#67).** When you
  send invoices to the assistant, the check reads each one first (also when it was filed
  without a reading), then works only the payments those invoices could fit, and proposes
  each match for you to confirm. It no longer syncs the bank, searches your mail or works
  every open payment for a hand-off; ask for a check when you want that. Send several
  invoices at once and they are handled in one go ("Filed 3 documents. Checking them…").
- **The result names each invoice.** One line per invoice, with its issuer, number, date and
  amount as read, and what happened to it: matched to which payment, proposed for one, already
  filed as #N (the same invoice, read the same in every field), could not be read, or no payment
  of that amount in the books yet. [Get package] appears only for the quarter of a payment an
  invoice now backs, never for an unrelated quarter.
- A reissued invoice (same number, something read differently, such as the recipient) is not
  treated as a copy: on a payment that already has the earlier one, you are asked whether to
  keep the current one or use the new one.

## 0.11.6

Same store schema and Casa floor (v0.344.39; [See PDF] keeps its card on v0.344.58 or newer).

- **A running check no longer sends documents to the chat (#68).** While the accounting check
  ran, it could post a filed invoice into your chat, unrelated to anything you asked. While a
  check is running, the plugin now refuses to send a document unless you asked for it: the
  check reads documents without posting them. Your [See PDF] button still sends the file at
  any time. A [See PDF] button on a card posted before 0.11.6, tapped while a check is
  running, answers that a check is running; tap it again when the check has finished.
  "Show me that invoice" at the desk works the same way.

## 0.11.5

Same store schema and Casa floor (v0.344.39).

- **A vendor card's legend shows the vendor's name as written (#60).** When a vendor's bank
  text holds a character the chat reads as formatting, such as `*` or `_` ("PAYPAL *ACME"),
  the legend's "Never for …" entry could show part of the name in italics or with characters
  missing. It now reads exactly as the [Never for …] button does.

## 0.11.4

See the proposed document. Same store schema and Casa floor (v0.344.39); [See PDF] keeps its
card only on Casa v0.344.58 or newer (#1362).

- **[See PDF] on a to-confirm card (#56).** A card that proposes one document has a
  [See PDF] button ([See document] for an image). Tapping it sends the filed document into the
  chat, and the card stays as it was: [Confirm], [Wrong] and [Leave for now] still work, so
  you can look and then answer. At the desk, "show me that invoice" sends it the same way.
  Nothing is recorded: showing a document is not a delivery. On a Casa older than v0.344.58
  the tap still sends the document, but the card's buttons close as for [Get package].
- **Vendors named like a website (#62).** A reply that names a vendor as the card prints it,
  such as "no invoices ever for Twilio.com", is read with the name whole: a period inside a
  vendor name the plugin knows (an open payment's name, or a name in its knowledge base) no
  longer ends the sentence. Every other period splits sentences as before.
- **Credit-note card legend (#63).** On a vendor card whose missing documents are credit
  notes, the legend's first entry now names the button that is there ("No document needed:
  these need none").

## 0.11.3

Cards that read right, and the invoice links. Same store schema and Casa floor (v0.344.39);
the in-place updates need Casa v0.344.48 (#1339) and fall back to a receipt and a new card
on an older Casa.

- **[Invoice links] (#57).** The quarter's card ([Review] [Confirm all] [Get package]) has
  one more button while the quarter has missing invoices. Tapping it turns the same card
  into the card plus "Where to download the missing invoices:", one line per vendor with
  its download link and link note, or "no link known". The links are the ones the check
  learns for a vendor whose invoices sit behind a login. The card's other buttons stay.
- **One card, updated in place (Casa #1339).** [Next page], [Apply to all quarters],
  [Only this quarter] and [Invoice links] change only what the card shows, so the tapped
  card becomes the new one: no receipt, no second card. Taps that decide something keep
  their receipt and post the next card as before.
- **Readable vendor names (#59).** A card names a vendor by the name given in the
  knowledge base, else by the issuer printed on a document matched to another of its
  payments, else by the bank's text ("Google Cloud EMEA" rather than
  "Google*workspace Lesin"). A payment's own suggested or matched document never names
  it. Rules ([Never for …]) still apply to the bank's payee.
- **Plainer vendor cards (#59).** The download link reads "Where to download: …". A vendor
  whose missing documents are credit notes reads "missing credit notes", with [No document
  needed for these] and its legend and receipt naming credit notes. "Also in other
  quarters: 7 payments (Q2)" adds "· Never for X would also change them".
- **No narration after a card (#59).** The desk's reply after a reading or a view is
  `<silent/>` only, with no sentence saying that something was posted.
- **Not in this release: the proposed document's PDF (#56).** A file button's tap ends
  the card it sits on (Casa settles the whole keyboard and posts no next card after a
  file), so [See PDF] would leave the to-confirm card without [Confirm]. It waits on a
  Casa change.

## 0.11.2

The card the operator reads, and an agreed conversation script. Same Casa floor (v0.344.39) and store schema 15.

- **Two intents about a quarter (#55).** Where a quarter stands: `show_view(view="open",
  quarter=…)` posts one status card for that quarter: its payments, non-zero counts, its
  own proposals and missing invoices, one line per other quarter with open items, and
  [Get package] only when the quarter has a payment. Nothing runs. For a quarter before the
  books' start it posts nothing and answers one line ("Q3 2026 isn't in the books yet…"),
  as `{"view": null, "say": …}`, Casa's no-deposit statement. Getting a quarter done:
  `request_work(check, operator, quarter)`. For a quarter before the books' start it moves
  the start to the quarter's first day in the same transaction, with no question: "Starting
  the books from 1 Jul 2026 and checking Q3 — I'll post the result here." While a check is
  running, nothing moves and nothing is asked ("A check is running right now. When it has
  finished, ask me again to do Q3.": the running check read the bank from the old start).
  The "start from …" reading and its grant-only start setter are removed. The desk skill
  describes the two intents in prose, with no phrase lists. The run's end card is the
  quarter's card: its own items, every other quarter one line. After a delivered end card,
  the run's completion text is "The result card is posted in the chat; there is nothing to
  add." (Casa ha-casa-app#1332 owns the resident's restatement).
- **The render tag is a day and time (#53).** Every card's first line ends with
  " · 8 Oct 21:04:37", the moment it was composed, in CASA_TZ, then TZ, then UTC; it
  replaces the bare render number. Residual: the same card shown twice in
  the same second (within a year) is refused visibly when replied to, never bound wrongly.
- **One purchase is one line (#52).** The proposal line counts purchases (issuer +
  number, #48's unit), so an invoice and a receipt with the same number read as one
  document, and the Review card shows one line and one button per purchase. When one email
  carries an invoice and its own receipt, the job uses the invoice and never offers the
  receipt; when unsure which is the invoice it proposes, so the operator confirms (a skill judgment — no server rule; the #48 floor is 0.11.1's). A stored
  alternative set aside since it was stored is no longer offered.
- **A quarter's vendor card lists only that quarter.** The vendor's payments of other
  quarters are a frozen count on the card ("Also missing in other quarters: 2 (Q2, Q4)"),
  bound like a line; [Never] binds the shown and the counted. One switch, ⟦Apply to all
  quarters⟧, makes the card's next answer ([No invoice needed for these], [Leave missing])
  cover the other quarters' missing ones too: a short receipt ("All quarters on.") and the
  same card switched on (⟦✓ All quarters⟧, "· answers will cover them"). An answer refuses
  when a counted payment moved.
- **Reading fixes.**
  - One number per thing: the legend and the "Reviewing …" receipt print only the counts
    line's numbers.
  - A vendor card lists its missing payments, without the bank's payee text on each line,
    and puts the others [Never] would change on one line. It also has ⟦Leave for now⟧, and
    its receipts name the payments.
  - Words: "documents fit", the document's own kind in the Confirm legend, "Reject the
    suggested document for …" on a proposal, "waiting on the bank".
  - The switch-back button reads ⟦Only this quarter⟧.
  - The pick legend reads "A document button: use that document".
- **Whole lines (#54).** No fixed-width hard breaks: `views._wrap` and `WIDTH` are gone, and
  every line is one item that the client wraps.
- **Plain words and buttons.** Zero counts are not shown. Buttons carry no counts
  (⟦Review⟧ ⟦Confirm all⟧ ⟦Get package⟧), and every card that carries buttons (and a
  reading, and the account choice) ends with one line saying what each button shown does:
  "Review: go through the 5 to confirm and the 12 missing, one at a time". A run that took
  an operator's check gets the operator's card, whoever started it. Corrections
  read "Remove the match for …", "Rule out …", "Matched to …"; a proposal reads
  "Suggested: …".

## 0.11.1

Two floors at the job's decide. Same Casa floor: v0.344.39.
Store schema 15 (the run's work queue admits an `email` item; the upgrade copies a live
run's rows).

- **One purchase backs at most one payment (#48).** A purchase is every document with the
  same issuer and the same document number (an invoice and its receipt filed from one email);
  a document with no number is a purchase of its own. The job's match or proposal of a
  document whose purchase already backs another payment is refused, and the refusal names
  that payment, so the job searches for this payment's own document. The candidates show such
  a twin as held by another payment, the exact fit skips it, a card's alternatives leave it
  out, and the job's `replace` answer to a handover refuses it (an open replace question
  whose purchase another payment took since is retired). The job's own reading
  (`update_document_metadata` with the pass token) is refused when its issuer or number would
  move a held document into a purchase another payment backs. The operator's taps and edits
  are not limited by it. No date window: Google's month shift and a March invoice paid in
  April stay legitimate. It refuses a wrong proposal such as July with May's receipt or September with August's.
  *Accepted cost:* first claim wins within a run. If a later payment
  wrongly takes an earlier `missing` payment's purchase, the earlier payment stays missing
  until the next check; the operator rejects the wrong proposal, as with 0.11.0.
- **`missing` waits for the emails a payment's own reference search returned (#50).**
  `record_search` carries `emails`: on the search by the payment's own reference or order
  number, every vendor email it returned and whether its attachments were listed. `missing`
  is refused while one is unlisted, and the refusal names it; the hand-out carries them
  (`emails_to_list`). A listing is reported with no queries and is not a search. This is a
  reminder the model fills in: it catches a skipped listing on an honest report, never an
  email left out of the report or a query mislabelled — the server does not see Gmail.
  Re-run #3: refuses 2 of 31 `missing` decisions — Megekko 1 (its shipped email carries the
  invoice) and one Amazon payment whose outcome does not change.

## 0.11.0

The simple loop. Casa v0.344.37 carries the three features: #1301 `quietWhenScheduled`
(v0.344.36), #1302 a tap's receipt posts the next card (v0.344.35), #1303 a file-delivering
button (v0.344.37). v0.344.38 (#1308): a tap's pinned turn is the operator's tap, not a
delegation (stored-call taps no longer refuse on the specialist's role scope). v0.344.39
(#1312): a re-posted plugin message with a known `key` is not sent twice. There is no
Casa min-version field: an older Casa refuses the manifest (`casa.jobs invalid: entry 1 field
quietWhenScheduled`) and the plugin does not load.

Requires Casa v0.344.39 or newer (the release carrying #1301, #1302 and #1303, and #1312).

0.10.0 was released separately (quarterly accounting off Ellen); this release
builds on it.

- **The loop.** One pass per run: probes, a snapshot, the erase checks, filing, the payments
  one at a time in date order, the mirror and the post. The job entry gains
  `quietWhenScheduled` (a scheduler-started run is silent unless it has something to say) and a
  real batch cap, `"batches": 20`. Each payment comes with its candidate documents and their
  stored reading; when nothing fits, the job searches that vendor's mail (at most three
  searches a payment), files every invoice it finds, and decides the payment in one call.
  Progress is one definition, read by Casa's batch report and by the hand-outs alike. There
  is no call budget: work is handed until Casa ends the batch at its turn limit, and a
  standalone `report` step reports the work since the last report (a batch Casa cut is
  reported by the next one). A live run showed that a budget the model must count for is
  fragile.
- **Owed work survives a cut.** Everything a unit owes is a server row from the moment it is
  known: each erase candidate, the own-mail search and every attachment it found, every
  attachment a payment's search found (`record_search` carries `refs`, recorded right after
  the search). A payment is decided only once its found attachments are filed or set aside; a
  unit handed twice without progress gives its items up, visibly ("N attachments found but not
  filed", "Your own mail was not read", "N erased bank rows not confirmed"), and a run that gave
  anything up says its missing payments are "search incomplete". `set_aside` closes an
  attachment that is no invoice or a row bank-feed still has; the filing's own closing tool is
  gone (filing ends when its queue is empty). A payment decided missing is walked again in
  the same run when a later search files its invoice.
- **The floor and decide.** A match needs the same currency and the exact amount; another
  currency is only proposed; a document is held only by a match or a proposal's chosen
  document (a proposal's alternatives hold nothing); a no-op re-decision changes nothing.
  `record_missing` records a payment with no document. A document is filed first, then read
  through `read_document` (a download itself cannot be read) and its reading recorded with
  only what it prints — never the payment's amount; a document a cut left unread is handed
  `unread` and read before it is judged; two readings of the same
  file that disagree make its amount unknown for good, and such a document is only ever
  proposed (a machine match on it turns into a proposal).
- **Later documents and handovers.** A document found later by mail never reopens a match or a
  proposal: it is filed and listed in the package as unmatched. A document the operator hands
  over for a payment that already has one gets ONE card — "… already has an invoice. Current: …
  New: …" [Keep current] [Use new] — bound to what it showed; nothing is replaced without the
  tap.
- **The mirror.** The bank ledger's `acct::` tags and notes are written as a diff against what
  was last mirrored, in plain note text, in grouped calls (`record_mirror`, after each chunk
  of 8); rows that left scope lose their tags. A cut inside a chunk may repeat up to 8 calls:
  a repeated tag call changes nothing, a repeated note call adds an identical line.
- **One delivery per message.** Every view and results deposit carries a key (`view:<store
  id>:<render id>`, `results:<store id>:<render ids>`): with Casa #1312, a message re-posted after Casa cut the batch
  before its delivery was marked is not sent twice (Casa v0.344.39).
- **An empty check says why (#47).** A check with no payment in its quarter says so plainly
  — "Nothing to check for Q2 2026: the books start 1 Oct 2026. Say 'start from Q2 2026' to
  include it." — in the operator's end message and in the completion text an assistant
  relays (whoever started the run); a check that worked completes with "Q3 2026 checked: N
  matched, M to confirm, K missing".
- **The end message and its cards.** One message ends a run, with a Review order, paged vendor
  cards and an open-items card; a tap's receipt posts the next card (#1302), and the ready
  notice announces a finished package.
- **`get_package`.** The package is built from the store at the request, always sent with one
  dated caption line, open items or not; the delivered file is the receipt (#1303).
- **The deletions.** The sweep, the chunk carry, the judge, credits, nested passes, package
  requests and the delegation protocol are gone, with their tables
  dropped by schema 12.

Upgrade notes:
- Schema 12 migrates the store on first start; open package requests are told at the upgrade.
- The first run writes one plain note per ledger row.
- Buttons on messages posted before this version go stale once; ask for the view again.

## 0.10.0

The quarterly accounting moved off Ellen onto the finance specialist, with the
typed reading and its bound rendering, the job's starter line and the desk/job split.
