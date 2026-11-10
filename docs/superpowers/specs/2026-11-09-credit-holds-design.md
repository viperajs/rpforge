# Credit holds on record — design

Date: 2026-11-09. Branch `fix/audit-hardening`.

Owner decision (2026-11-09): every credit hold gets a row, written with the debit, and
a hold whose run died is given back automatically.

## The problem

`_reserve_credits` debits `users` in one conditional UPDATE and returns. Until the run
ends, nothing in the database says a hold exists: how much, from which bucket, for whom.
A process killed mid-run (a deploy's SIGKILL, out of memory) releases nothing, so the
credits are gone and the admin has no row to restore them from. Since 2026-11-09 each
hold and release is a log line (`credits.hold` / `credits.release`), which only helps
someone who reads Render's logs in time.

## What changes

### 1. Table `credit_holds` (`models.CreditHold`, created by `create_all`)

| column | meaning |
|---|---|
| `id` | |
| `user_id` | indexed |
| `cost` | credits held, the sum of the four parts |
| `trial`, `carry`, `fresh`, `paid` | how many came from `trial_credits`, `sub_carry_credits`, `sub_credits`, `credits` |
| `status` | `held` → `kept` (the run was delivered and charged) or `released` (given back) |
| `reason` | for `released`: `refund` (the run's own release) or `swept` (the sweeper's) |
| `generation_id` | the delivered generation, for `kept` |
| `created_at`, `settled_at` | |

Index on (`status`, `created_at`) for the sweeper.

### 2. The handle (`credit_holds.Hold`)

`_reserve_credits` returns a `Hold` (frozen dataclass: `id`, `cost`, `trial`, `carry`,
`fresh`, `paid`) instead of `True` / `False` / `SubHold`. It is truthy exactly when the
trial paid, as before, so `if trial:` code is unchanged, and it travels through the same
`trial=` parameter every release path already passes back. No call site changes.
`hold.bucket` is `"trial"`, `"plan"` or `"paid"`; `hold.sub` is the old `SubHold` for a
plan hold.

### 3. One row, three ways to settle it

Each is one conditional `UPDATE credit_holds … WHERE id = ? AND status = 'held'`, in the
same transaction as the money it stands for. Whoever matches the row settles the hold;
anyone later matches nothing and moves no credits.

- **Open** (`_reserve_credits`, `_reserve_with_subscription`): the row is inserted after
  the conditional debit matched and before its commit. A debit never commits without
  its row, and a refused hold (402) writes none.
- **Release** (`_refund_credits` with a `Hold`): close the row as `released`/`refund`,
  then add each part back to its own column, one commit. A hold already settled is not
  refunded again (logged as an error): until now a second release added the credits
  twice.
- **Keep** (`_save_generation` with usable output and a `Hold`): close the row as `kept`
  with the generation's id, in the commit that inserts the generation.
- **Sweep** (`credit_holds.sweep`, from `main.lifespan` every 10 minutes): a row still
  `held` `HOLD_STALE_AFTER` (2 hours) after it was written is closed as
  `released`/`swept` and its parts go back to their columns, one commit per hold, with a
  `credits.hold_swept` log line.

`_refund_credits` and `_save_generation` still accept the old `True` / `False` /
`SubHold` values (direct callers in tests): they move the credits as before and touch no
row.

### 4. Why an age, not "everything open at startup"

On a Render deploy the new instance starts while the old one is still finishing its
open streams (SIGTERM is graceful). A sweep of every open hold at startup would refund
runs that are alive and about to be delivered. No run lives two hours: the longest is an
RPForge 2.0 build with its retry, around half an hour, and the chat already treats a
placeholder as dead after 60 minutes (`chat_store.PENDING_STALE_AFTER`). So "open for
two hours" means the process that took the hold is gone, on any instance, with no
in-memory state to keep in step.

A run that does finish after its hold was swept is delivered and recorded with
`credits_charged = 0` and an error log: the credits already went back, and the row
refuses the second settlement.

### 5. What the user sees

`chat_store.STALE_PENDING_TEXT` says the credits come back on their own, about two hours
after the build started, and to contact support if they do not (a build that was running
when this shipped has no row).

### 6. Deleting a user

`/admin/users/{id}` deletes the user's `credit_holds` rows with the rest.

## Not in scope

No admin screen: the rows and the log line are the record. Holds taken before this
change have no row and stay as they were.

## Tests (`backend/tests/test_credit_holds.py`)

- A hold from each bucket writes one `held` row with the right parts; a 402 writes none.
- Release: the row is `released`/`refund`, each part back in its column; a second
  release of the same hold moves nothing.
- Keep: `_save_generation` with output closes the row as `kept` with the generation id;
  without output it releases.
- Sweep: a `held` row older than two hours is refunded to its buckets and closed as
  `swept`; a younger one is left alone; `kept` and `released` rows are never touched;
  sweeping twice refunds once; a hold of a deleted user is closed without error.
- A run that finishes after the sweep: delivered, `credits_charged` 0, nothing debited.
- Sweep racing the run's own release on a file SQLite with real threads: exactly one
  refund.
- No path leaves a hold open: after a delivered and a failed `/generate/script`, a
  delivered, failed, cancelled and never-started stream, a chat build/convert/fix and a
  UI edit, no `credit_holds` row is `held`.
- Structure: every `_save_generation` / `_fail_no_charge` / `_refund_credits` /
  `_sse_response` / `_release_chat_hold` call in `main.py` made by a function that takes
  a hold passes it on as `trial=`.
- The stale chat text names the automatic return.
- `test_subscriptions.py`: the assertions that compared the gate's return value with
  `True` / `False` / `SubHold(...)` read `hold.bucket` / `hold.sub`.
