/*
 * SJTU CS3601 Lab6 (Option B): Concurrency, Locks & Multithreading
 *
 * Complete the three TODO sections below (~45-60 lines of C total):
 *   TODO 1: AArch64 FIFO Ticket Spinlock        (my_ticket_lock / my_ticket_unlock)
 *   TODO 2: 3-State Futex Sleep Mutex           (my_mutex_lock / my_mutex_unlock)
 *   TODO 3: Bounded Producer-Consumer Buffer    (my_bbuf_push / my_bbuf_pop)
 *
 * Hints:
 *   - Use GCC/C11 atomic built-ins (__atomic_load_n, __atomic_store_n,
 *     __atomic_fetch_add, __atomic_exchange_n, __atomic_compare_exchange_n)
 *     with explicit AArch64 memory ordering (__ATOMIC_ACQUIRE / __ATOMIC_RELEASE).
 *     Note: __atomic_compare_exchange_n overwrites *expected on failure.
 *   - In TODO 2, sleep/wake via sync_futex_wait() and sync_futex_wake() (nr_wake=1).
 *   - In TODO 3, use b->lock, b->not_empty, b->not_full with Mesa-style while loops
 *     and modulo `% b->cap` (cap may be non-power-of-two, e.g., 1, 3, or 8).
 */

#include "my_sync.h"

/* =========================================================================
 * Initialization helpers (provided - do not modify)
 * ========================================================================= */

void my_ticket_init(struct my_ticket_lock *lk)
{
    __atomic_store_n(&lk->next_ticket, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&lk->now_serving, 0, __ATOMIC_RELAXED);
}

void my_mutex_init(struct my_mutex *m)
{
    __atomic_store_n(&m->state, MY_MUTEX_UNLOCKED, __ATOMIC_RELAXED);
}

void my_bbuf_init(struct my_bbuf *b, uint64_t *storage, uint32_t cap)
{
    b->buf = storage;
    b->cap = cap;
    b->head = 0;
    b->tail = 0;
    b->count = 0;
    my_mutex_init(&b->lock);
    my_cond_init(&b->not_empty);
    my_cond_init(&b->not_full);
}

/* =========================================================================
 * TODO 1: AArch64 FIFO Ticket Spinlock
 *
 * Acquire a unique ticket from lk->next_ticket using an atomic fetch-add,
 * then spin until lk->now_serving equals your ticket (acquire ordering).
 * Unlock by advancing lk->now_serving by 1 (release ordering).
 * ========================================================================= */

void my_ticket_lock(struct my_ticket_lock *lk)
{
    /* LAB 6 TODO 1 BEGIN (ticket lock) */
    (void)lk;
    /* LAB 6 TODO 1 END (ticket lock) */
}

void my_ticket_unlock(struct my_ticket_lock *lk)
{
    /* LAB 6 TODO 1 BEGIN (ticket unlock) */
    (void)lk;
    /* LAB 6 TODO 1 END (ticket unlock) */
}

/* =========================================================================
 * TODO 2: 3-State Futex Sleep Mutex
 *
 * States:
 *   0 = MY_MUTEX_UNLOCKED
 *   1 = MY_MUTEX_LOCKED_UNCONTEND  (locked, no contention recorded)
 *   2 = MY_MUTEX_LOCKED_CONTENDED  (locked, waiters may be sleeping)
 *
 * Requirements:
 *   - Uncontended fast path: single atomic CAS 0 -> 1 with 0 futex syscalls.
 *   - Contended slow path: mark state = 2 and sleep via sync_futex_wait(&m->state, 2);
 *     when acquiring on the slow path, leave state = 2 so remaining waiters
 *     are not lost on the next unlock.
 *   - Unlock: transition state back to 0 (release ordering), and call
 *     sync_futex_wake(&m->state, 1) ONLY if the previous state was 2.
 * ========================================================================= */

void my_mutex_lock(struct my_mutex *m)
{
    /* LAB 6 TODO 2 BEGIN (mutex lock) */
    (void)m;
    /* LAB 6 TODO 2 END (mutex lock) */
}

void my_mutex_unlock(struct my_mutex *m)
{
    /* LAB 6 TODO 2 BEGIN (mutex unlock) */
    (void)m;
    /* LAB 6 TODO 2 END (mutex unlock) */
}

/* =========================================================================
 * TODO 3: Bounded Producer-Consumer Ring Buffer
 *
 * Protect all ring-buffer state with b->lock (struct my_mutex).
 *   - my_bbuf_push: wait on b->not_full while full (b->count == b->cap),
 *     store item at b->buf[b->tail], advance b->tail mod b->cap, increment
 *     b->count, and wake a waiting consumer via my_cond_signal(&b->not_empty).
 *   - my_bbuf_pop: wait on b->not_empty while empty (b->count == 0),
 *     read item from b->buf[b->head] into *out, advance b->head mod b->cap,
 *     decrement b->count, and wake a waiting producer via my_cond_signal(&b->not_full).
 * ========================================================================= */

void my_bbuf_push(struct my_bbuf *b, uint64_t item)
{
    /* LAB 6 TODO 3 BEGIN (bbuf push) */
    (void)b;
    (void)item;
    /* LAB 6 TODO 3 END (bbuf push) */
}

void my_bbuf_pop(struct my_bbuf *b, uint64_t *out)
{
    /* LAB 6 TODO 3 BEGIN (bbuf pop) */
    (void)b;
    (void)out;
    /* LAB 6 TODO 3 END (bbuf pop) */
}
