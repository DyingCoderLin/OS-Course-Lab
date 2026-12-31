/*
 * SJTU CS3601 Lab6 (Option B): Concurrency, Locks & Multithreading
 *
 * Public interface for the three synchronization primitives implemented in
 * user/tests/sync_lab/my_sync.c.
 *
 * Do NOT modify this header; only user/tests/sync_lab/my_sync.c is submitted.
 */

#ifndef SYNC_LAB_MY_SYNC_H
#define SYNC_LAB_MY_SYNC_H

#include <stdint.h>

/* =========================================================================
 * Provided futex wrappers (implemented in precompiled test_sync_driver.c.obj)
 *
 * Both helpers invoke ChCore's SYS_futex (with FUTEX_PRIVATE) while tracking
 * wait/wake counts so the grader can verify fast-path zero-syscall behavior,
 * wake width, and genuine contended blocking.
 *
 * API contracts:
 *   - sync_futex_wait(uaddr, expected):
 *       Atomically checks (*uaddr == expected). If equal, sleeps in the
 *       kernel until woken by sync_futex_wake() (or a spurious wakeup) and
 *       returns 0. If (*uaddr != expected), returns immediately without
 *       sleeping (-EAGAIN, or -1 with errno == EAGAIN). Callers MUST loop
 *       and re-check the lock state after return.
 *   - sync_futex_wake(uaddr, nr_wake):
 *       Wakes up to nr_wake threads currently sleeping on uaddr and returns
 *       the number of woken threads (>= 0). For TODO 2 my_mutex_unlock(),
 *       pass nr_wake == 1 (do not wake all waiters).
 *
 * C11 / GCC atomic CAS reminder for TODO 2:
 *   - __atomic_compare_exchange_n(ptr, &expected, desired, weak, succ, fail)
 *     overwrites `expected` with the observed value on failure.
 *   - `fail` memory order cannot be stronger than `succ` and cannot be
 *     __ATOMIC_RELEASE or __ATOMIC_ACQ_REL (e.g., use __ATOMIC_ACQUIRE on
 *     success and __ATOMIC_RELAXED on failure).
 *
 * Use these helpers in TODO 2 instead of calling syscall(SYS_futex, ...)
 * directly. Do NOT call printf/write/_exit/pthread_* inside my_sync.c.
 * ========================================================================= */
int sync_futex_wait(volatile int *uaddr, int expected);
int sync_futex_wake(volatile int *uaddr, int nr_wake);

/* =========================================================================
 * TODO 1: AArch64 FIFO Ticket Spinlock
 * ========================================================================= */
struct my_ticket_lock {
    uint32_t next_ticket;
    uint32_t now_serving;
};

void my_ticket_init(struct my_ticket_lock *lk);
void my_ticket_lock(struct my_ticket_lock *lk);
void my_ticket_unlock(struct my_ticket_lock *lk);

/* =========================================================================
 * TODO 2: 3-State Futex Sleep Mutex
 *
 *   MY_MUTEX_UNLOCKED         (0): unlocked
 *   MY_MUTEX_LOCKED_UNCONTEND (1): locked (no contention recorded)
 *   MY_MUTEX_LOCKED_CONTENDED (2): locked (waiters may be sleeping)
 * ========================================================================= */
#define MY_MUTEX_UNLOCKED         0
#define MY_MUTEX_LOCKED_UNCONTEND 1
#define MY_MUTEX_LOCKED_CONTENDED 2

struct my_mutex {
    volatile int state;
};

void my_mutex_init(struct my_mutex *m);
void my_mutex_lock(struct my_mutex *m);
void my_mutex_unlock(struct my_mutex *m);

/* =========================================================================
 * Provided Condition Variable (implemented in precompiled test_sync_driver.c.obj)
 *
 * Mesa-style condition variable built on top of your struct my_mutex and
 * ChCore's SYS_futex.
 *
 * API contracts:
 *   - my_cond_wait(cv, m):
 *       Precondition: caller MUST hold mutex m.
 *       Atomically releases m and sleeps on cv, then re-acquires m before
 *       returning. Spurious wakeups may occur; callers MUST re-check their
 *       predicate in a `while` loop.
 *   - my_cond_signal(cv):    wakes one waiter sleeping on cv (if any).
 *   - my_cond_broadcast(cv): wakes all waiters sleeping on cv (if any).
 * ========================================================================= */
struct my_cond {
    volatile int seq;
};

void my_cond_init(struct my_cond *cv);
void my_cond_wait(struct my_cond *cv, struct my_mutex *m);
void my_cond_signal(struct my_cond *cv);
void my_cond_broadcast(struct my_cond *cv);

/* =========================================================================
 * TODO 3: Bounded Producer-Consumer Ring Buffer
 *
 * Preconditions:
 *   - cap MUST be > 0 (not required to be a power of two; use `% b->cap`).
 *   - storage must hold at least cap uint64_t elements and outlive all
 *     my_bbuf_push / my_bbuf_pop calls.
 * ========================================================================= */
struct my_bbuf {
    uint64_t *buf;
    uint32_t cap;
    uint32_t head;
    uint32_t tail;
    uint32_t count;
    struct my_mutex lock;
    struct my_cond not_empty;
    struct my_cond not_full;
};

void my_bbuf_init(struct my_bbuf *b, uint64_t *storage, uint32_t cap);
void my_bbuf_push(struct my_bbuf *b, uint64_t item);
void my_bbuf_pop(struct my_bbuf *b, uint64_t *out);

#endif /* SYNC_LAB_MY_SYNC_H */
