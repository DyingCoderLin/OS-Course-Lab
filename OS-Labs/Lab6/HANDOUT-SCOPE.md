# CS3601 Lab6 (Option B: Concurrency, Locks & Multithreading) — Classroom Scope

> **Authoritative Scope Notice**: This 45-minute classroom lab runs on ChCore's
> 4-core AArch64 SMP kernel (`raspi3b` QEMU) and covers lectures `OS-13-sync`,
> `OS-14-sync-impl`, and `OS-15-sync-app`. Follow the Lab6 handout
> (`../Pages/Lab6.md`, i.e., `OS-Labs/Pages/Lab6.md`), this scope banner, and
> `Lab6/scores.json` as the single source of truth.

## Handout Pages

- Main TODO-driven guide (start here — no upfront reading wall): `../Pages/Lab6.md` (`OS-Labs/Pages/Lab6.md`)
- Unified on-demand reference (concepts, SVG/ASCII diagrams, and verbatim ChCore/musl/header source ordered TODO 1 -> 2 -> 3): `../Pages/Lab6/reference.md` (`OS-Labs/Pages/Lab6/reference.md`)

## Assigned Tasks (45 minutes total)

Jump directly into `user/tests/sync_lab/my_sync.c` following the just-in-time micro-primers in `../Pages/Lab6.md`, and consult `../Pages/Lab6/reference.md#todo-{1,2,3}` only when stuck or curious (no written report or reading quiz):

1. **Coding Tasks (edit ONLY `user/tests/sync_lab/my_sync.c`, ~45–60 lines):**
   - **TODO 1 (`my_ticket_lock` / `my_ticket_unlock`)**: AArch64 FIFO ticket spinlock using atomic ticket acquisition and acquire/release memory ordering (`../Pages/Lab6/reference.md#todo-1`).
   - **TODO 2 (`my_mutex_lock` / `my_mutex_unlock`)**: 3-state futex sleep mutex (`0 = UNLOCKED`, `1 = LOCKED_UNCONTEND` i.e. locked with no contention recorded, `2 = LOCKED_CONTENDED`) with a zero-syscall uncontended fast path and genuine kernel blocking via `sync_futex_wait` / `sync_futex_wake(..., 1)` (`../Pages/Lab6/reference.md#todo-2`).
   - **TODO 3 (`my_bbuf_push` / `my_bbuf_pop`)**: Bounded producer-consumer ring buffer protected by `b->lock` (`struct my_mutex`) and `b->not_empty` / `b->not_full` (`struct my_cond`) with Mesa-style `while` loops and modulo `% b->cap` wraparound on capacities 1, 3, and 8 (`../Pages/Lab6/reference.md#todo-3`).
2. **Verification & Packaging:**
   - Run `make grade` inside `Lab6/` (target: `Score: 100/100`; capture terminal screenshot `grade.png`).
   - Run `make submit` to generate `lab6.tar.gz` (fail-closed: verifies `user/tests/sync_lab/my_sync.c` is the sole regular non-empty member).
   - Submit `学号_姓名_Lab6.zip` containing `grade.png`, `lab6.tar.gz`, and `agent_logs/` (all authentic AI conversation logs).

## Grading Breakdown (`Lab6/scores.json`, Total = 100 pts)

| Case | Item | Points | Empty Scaffold |
|---|---|---:|---:|
| Case 0 | Init & futex sanity | 10 | 10 |
| Case 1 | Ticket spinlock mutual exclusion | 20 | 0 |
| Case 2 | Ticket spinlock FIFO fairness | 15 | 0 |
| Case 3 | 3-state futex sleep mutex | 30 | 0 |
| Case 4 | Bounded buffer MPMC | 25 | 0 |
| **Total** | | **100** | **10** |

> **Partial Credit & Static Audit**: `grade.py` audits `my_sync.c.o` before QEMU (disallowing unauthorized external symbols, constructor sections, and inline `svc`, and checking AArch64 acquire/release ordering on `my_ticket_*` and `my_mutex_*`). On a clean `[TIMEOUT]` (e.g., deadlock in Case 3 or Case 4) with no integrity violations, strictly completed earlier cases retain earned partial credit.

## Non-Goals & Rules

- Do **not** modify `my_sync.h`, `test_sync_driver.c.obj`, `CMakeLists.txt`, `procmgr.c`, or kernel files.
- Do **not** invoke raw `syscall(SYS_futex, ...)`, `printf`/`write`/`_exit`, constructor attributes, or `pthread_mutex_*` / `pthread_cond_*` inside `my_sync.c`; use `sync_futex_wait` / `sync_futex_wake(..., 1)` in TODO 2 and `my_mutex_*` / `my_cond_*` in TODO 3.
- **No written debugging or implementation report** is required; submit only the packaging evidence above (`grade.png`, `lab6.tar.gz`, and `agent_logs/` inside `学号_姓名_Lab6.zip`).
