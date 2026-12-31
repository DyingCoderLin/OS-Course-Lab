# Lab 6 一站式原理与源码参考（按需回查）

> **使用方式**：本页为**按需回查的单一参考手册，不必提前通读**。请先在 [Lab6.md](../Lab6.md) 直接动手写 `my_sync.c`；卡在哪个 TODO 就跳到对应小节，每一节从**问题动机 → 图解机制 → ChCore/musl 真实源码（已原样内嵌，无需跨文件查找）**一气呵成讲透，且无任何书面阅读报告要求。

- [TODO 1：Ticket Spinlock、AArch64 内存序与 `debug_lock.h` 对比](#todo-1)
- [TODO 2：三态 Futex 睡眠互斥锁、内核 `futex.h` 与 `musl` 源码](#todo-2)
- [TODO 3：Mesa 条件变量、有界环形缓冲区与公开接口契约](#todo-3)

---

<a id="todo-1"></a>
## TODO 1：Ticket Spinlock、AArch64 内存序与 `debug_lock.h` 对比

### 1.1 为什么 TAS 自旋锁不公平 & Ticket Spinlock 思想
多核并发修改共享数据需要互斥保护；但在最朴素的 `0/1` 争抢自旋锁（TAS）中，所有等待线程反复争抢同一个标志位，锁释放瞬间谁抢到全看硬件缓存行竞争——后到线程可能连续插队造成早到线程**饥饿（starvation）**，并在 Case 2 扣掉 15 分。

**Ticket Spinlock** 用两个 32 位无符号计数器 `next_ticket`（发号器）和 `now_serving`（当前叫号）解决公平性，就像银行取号机：
- **取号（加锁入口）**：对 `next_ticket` 原子自增并取回旧值，得到唯一票号 `my_ticket`。
- **等号（自旋阶段）**：只读轮询 `now_serving`，直到 `now_serving == my_ticket` 进入临界区。
- **叫下一号（解锁）**：将 `now_serving` 加 1，严格把锁移交给 `my_ticket + 1`，天然满足 **FIFO 公平性**（无符号 32 位算术自然处理回绕）。

### 1.2 AArch64 弱内存模型：`release` 单向地板 + `acquire` 单向天花板
AArch64 是**弱内存序**架构：没有显式同步约束的访存可被 CPU 和编译器乱序重排，导致临界区读写泄漏到加锁前或解锁后。

> **一句话直觉**：把 `release` 当作临界区底部的**单向地板**（上方读写不可下漏到解锁之后），把 `acquire` 当作临界区顶部的**单向天花板**（下方读写不可上漏到加锁之前）。

![AArch64 RELAXED 重排与 release/acquire 单向屏障对比](./acquire-release-diagram.svg)

> 终端或无法渲染 SVG 时，可查看纯 ASCII 兜底图解：[diagrams-ascii.txt](./diagrams-ascii.txt)（第 1 节）。

| 内存序常量 | 作用与配对语义 | AArch64 典型指令 | 典型用途 |
|---|---|---|---|
| `__ATOMIC_ACQUIRE` | 阻止**其后**的读写被重排到该加载/RMW 之前 | `ldar` / `ldaxr` / LSE `*a` | 锁获取成功时的同步点（看到前任释放锁之后） |
| `__ATOMIC_RELEASE` | 阻止**其前**的读写被重排到该存储/RMW 之后 | `stlr` / `stlxr` / LSE `*l` | 锁释放时的同步点（确保临界区修改先对外可见） |
| `__ATOMIC_RELAXED` | 仅保证单变量原子性，不约束其他变量的访存顺序 | 普通原子/访存指令 | 初始化、纯取号计数或失败分支读取 |

当解锁方对 `now_serving` 执行 **`release` 写**、下一位等待方读到新值时执行 **`acquire` 读**，两者建立 *synchronizes-with*（happens-before）关系：前任临界区的全部写入对继任者严格可见。

> [!HINT] 静态审计提示
> QEMU TCG 单机仿真有时会掩盖缺少内存序的错误，但真实 4 核 AArch64 硬件上可能出错。`grade.py` 在启动 QEMU 前会检查 `my_ticket_{lock,unlock}` 与 `my_mutex_{lock,unlock}` 是否生成了 AArch64 acquire/release/屏障指令：缺少配对不会令整卷清零，但票锁缺序会影响 **Case 1、Case 2**，互斥锁缺序会影响 **Case 3**（全用 `__ATOMIC_RELAXED` 无法通过对应项）。

### 1.3 ChCore 源码对照：AArch64 TAS 自旋锁（反例，请勿照抄）
- **文件**：`Lab6/user/chcore-libc/libchcore/arch/aarch64/debug_lock.h`（原文件 L16–34）

```c
static inline void chcore_spin_lock(volatile int *lk)
{
	for (;;) {
		if (!__atomic_test_and_set(lk, __ATOMIC_ACQUIRE))
			break;
		while (*lk)
			__asm__ __volatile__("nop" ::: "memory");
			/* TODO Set HCR_EL2.{TWE, TWI} to 0 to allow enter low power mode in user space */
			// __asm__ __volatile__("wfe" ::: "memory");
	}
}

static inline void chcore_spin_unlock(volatile int *lk)
{
	__asm__ __volatile__("dmb ish" ::: "memory");
	*lk = 0;
	/* TODO Set HCR_EL2.{TWE, TWI} to 0 to allow enter low power mode in user space */
	// __asm__ __volatile__("sev" ::: "memory");
}
```

- **看什么**：① 所有线程无序争抢同一个字节，**没有 FIFO 公平性**；② 解锁混用了手写内联汇编 `dmb ish` 与普通 `volatile` 写 `*lk = 0`，**不要当作 C11 内存序模板**——TODO 1 请统一用 `__atomic_*` 内建函数配 `__ATOMIC_ACQUIRE` / `__ATOMIC_RELEASE`。
- **可跳过**：注释掉的 `wfe`/`sev` 指令（用户态受 `HCR_EL2` 限制未启用）。

---

<a id="todo-2"></a>
## TODO 2：三态 Futex 睡眠互斥锁、内核 `futex.h` 与 `musl` 源码

### 2.1 为什么自旋锁和朴素两态（0/1）Futex 锁都不够？
自旋锁在等锁时持续烧 CPU 空转，一旦线程数大于 CPU 核数就会挤占持锁线程；而传统纯内核锁每次加解锁都陷入内核，无竞争时太慢。Futex（Fast Userspace muTEX）让无竞争走用户态快路径、有竞争才进内核睡眠。但如果锁状态只有 `0`（空闲）和 `1`（已锁）两态，仍会陷入两难：
- **每次解锁都调 `FUTEX_WAKE`**：无竞争快路径白白陷入内核，违背 Futex 零开销快路径的初衷（Case 3a 失败）。
- **解锁时跳过 `FUTEX_WAKE`**：锁字无法区分“有人拿锁”还是“有人在内核睡着等锁”，极易在检查与睡眠之间发生**丢唤醒（Lost Wakeup）**永久死锁（Case 3d 超时）。

### 2.2 经典三态协议（`0 / 1 / 2`）与状态机
将 `m->state` 扩展为三个值（宏名见 `my_sync.h`）：
- **`0` — `UNLOCKED`（`MY_MUTEX_UNLOCKED`）**：未加锁。
- **`1` — `LOCKED_NO_WAITERS`（`MY_MUTEX_LOCKED_UNCONTEND`）**：已加锁，**尚未记录等待者/竞争**。
- **`2` — `LOCKED_CONTENDED`（`MY_MUTEX_LOCKED_CONTENDED`）**：已加锁，**可能有等待者正在内核睡眠**。

![三态 Futex 互斥锁状态转换](./futex-3state-diagram.svg)

> 终端或无法渲染 SVG 时，可查看纯 ASCII 兜底图解：[diagrams-ascii.txt](./diagrams-ascii.txt)（第 2 节）。

| 当前状态 | 操作与路径 | 下一状态 | Futex 系统调用 | 核心目的 |
|---|---|---|---|---|
| `0` (`UNLOCKED`) | 无竞争 `lock`（快路径） | `1` (`LOCKED_NO_WAITERS`) | **无（0 次）** | 无竞争时纯用户态一次 CAS 获取锁 |
| `1` (`LOCKED_NO_WAITERS`) | 无竞争 `unlock`（快路径） | `0` (`UNLOCKED`) | **无（0 次）** | 未记录等待者，直接释放锁零开销 |
| `1` (`LOCKED_NO_WAITERS`) | 竞争 `lock`（慢路径） | `2` (`LOCKED_CONTENDED`) | `sync_futex_wait(&state, 2)` | 标记存在等待者并原子校验后进入内核睡眠 |
| `2` (`LOCKED_CONTENDED`) | 等待者重试/醒来仍被占用 | `2` (`LOCKED_CONTENDED`) | `sync_futex_wait(&state, 2)` | 在循环中继续睡眠直至真正抢到锁 |
| `2` (`LOCKED_CONTENDED`) | 竞争 `unlock`（慢路径） | `0` (`UNLOCKED`) | `sync_futex_wake(&state, 1)` | 释放锁并仅唤醒 **1 个**等待者（避免惊群） |
| `0` (`UNLOCKED`) | 慢路径等待者争锁成功 | `2` (`LOCKED_CONTENDED`) | 无 | 保守维持状态 `2`，防止遗漏仍在睡眠的其他等待者 |

**五个关键不变量与防死锁要点**：
1. **无竞争快路径 0 系统调用**：`0 -> 1` 加锁、`1 -> 0` 解锁，全程不触发 `sync_futex_wait` / `sync_futex_wake`。
2. **睡前必标 `2`，但切忌无条件 `store(2)`**：`sync_futex_wait(&m->state, 2)` 由内核原子校验 `*uaddr == 2`；值不符就不睡，返回后需在循环中重新争锁（**返回或唤醒都不等于已经获锁**）。注意：**不要直接用无条件 `store(2)` 覆写 `m->state`**——如果持锁者在此时刚好将锁释放回 `0`，盲目写入 `2` 会把一把已经空闲的锁改成“有人占用”，导致再也无人解锁而永久死锁；标记 `2` 必须通过原子转换确保不会把空闲的 `0` 静默覆盖掉。
3. **解锁必须原子交换回 `0`（切勿 `load` + `store(0)`）**：`my_mutex_unlock` 必须用单个原子操作（release 语义）把 `m->state` 置回 `0` 并同时拿回释放前的旧值。若拆成先 `load` 判断是否为 `2` 再 `store(0)`，在这两步之间若有等待者把 `1` 升级成 `2` 并进入睡眠，解锁者会误判旧值为 `1` 而跳过 `sync_futex_wake`，造成丢唤醒死锁。
4. **慢路径获锁后必须维持状态 `2`**：假设 B、C 同睡在锁上，A 解锁把 `2 -> 0` 且只唤醒 **1 人**（`nr_wake = 1`）。B 醒来抢锁后并不知道 C 是否还在睡；若 B 把状态改成 `1`，B 下次解锁就会跳过唤醒，导致 C 永久死锁！保守维持 `2` 可接力唤醒所有剩余等待者，无人竞争后自然回到 `0 -> 1 -> 0` 快路径。
5. **C11 CAS 细节**：`__atomic_compare_exchange_n(ptr, &expected, desired, ...)` 失败时会把读到的实际值**写回 `expected`**；且失败内存序不能强于成功内存序，也不能为 `RELEASE`/`ACQ_REL`。

### 2.3 ChCore 内核与 `musl` 源码对照

#### (a) ChCore 内核 Futex 定义
- **文件**：`Lab6/kernel/include/ipc/futex.h`（节选，原文件 L8–9, L19, L24–29）

```c
#define FUTEX_WAIT		0
#define FUTEX_WAKE		1
/* ... */
#define FUTEX_PRIVATE 128
/* ... */
struct futex_entry {
        struct notification *notific;
        int *uaddr;
        int waiter_count;
        struct hlist_node hash_node;
};
```

- **看什么**：ChCore 强制要求 `FUTEX_PRIVATE (128)`（驱动封装的 `sync_futex_wait`/`sync_futex_wake` 已自动带上）；内核按用户态地址 `uaddr` 哈希找到等待队列（`notific` + `waiter_count`），平时锁状态字完全留在用户态。

#### (b) `musl` 互斥锁无竞争快路径
- **文件**：`Lab6/user/chcore-libc/libchcore/porting/overrides/src/thread/pthread_mutex_lock.c`（原文件 L18–22）

```c
	if ((m->_m_type&15) == PTHREAD_MUTEX_NORMAL
	    && !a_cas(&m->_m_lock, 0, EBUSY))
		r = 0;
	else
		r = __pthread_mutex_timedlock(m, 0);
```

- **看什么**：无竞争时一次 `a_cas` 直接成功返回 `0`（0 次系统调用）；失败才进慢路径 `__pthread_mutex_timedlock`。

#### (c) `musl` 互斥锁竞争慢路径与睡眠循环
- **文件**：`Lab6/user/chcore-libc/libchcore/porting/overrides/src/thread/pthread_mutex_timedlock.c`（节选，原文件 L57–91；已省略 PI / robust / `ERRORCHECK` 兼容分支）
- **看什么**：先看核心循环里的四步——`a_inc(&m->_m_waiters)`、`t = r | 0x80000000` + `a_cas` 把最高位置 1 宣告“有人要睡了”、`__timedwait`（底层 `FUTEX_WAIT`）原子校验后睡眠、醒来后回到 `while` 顶部重新争锁（原文件 L83–87）。`musl` 用“最高位 + `_m_waiters` 计数”，TODO 2 精简为三态 `0 / 1 / 2`。

```c
int __pthread_mutex_timedlock(pthread_mutex_t *restrict m, const struct timespec *restrict at)
{
	if ((m->_m_type&15) == PTHREAD_MUTEX_NORMAL
	    && !a_cas(&m->_m_lock, 0, EBUSY))
		return 0;

	/* ... 省略 type / priv 初始化、trylock 与 PI/robust/ERRORCHECK 分支 ... */

	int spins = 100;
	while (spins-- && m->_m_lock && !m->_m_waiters) a_spin();

	while ((r=__pthread_mutex_trylock(m)) == EBUSY) {
		r = m->_m_lock;
		/* ... 省略 owner 与 ERRORCHECK 检查 ... */

		a_inc(&m->_m_waiters);
		t = r | 0x80000000;
		a_cas(&m->_m_lock, r, t);
		r = __timedwait(&m->_m_lock, t, CLOCK_REALTIME, at, priv);
		a_dec(&m->_m_waiters);
		if (r && r != EINTR) break;
	}
	return r;
}
```

#### (d) `musl` 互斥锁释放与条件唤醒
- **文件**：`Lab6/user/chcore-libc/libchcore/porting/overrides/src/thread/pthread_mutex_unlock.c`（原文件 L44–52）

```c
	} else {
		cont = a_swap(&m->_m_lock, new);
	}
	if (type != PTHREAD_MUTEX_NORMAL && !priv) {
		self->robust_list.pending = 0;
		__vm_unlock();
	}
	if (waiters || cont<0)
		__wake(&m->_m_lock, 1, priv);
```

- **看什么**：`cont = a_swap(&m->_m_lock, new)`（原文件 L45）原子释放锁并拿回旧值 `cont`；末尾 `if (waiters || cont<0) __wake(&m->_m_lock, 1, priv)`（原文件 L51–52）**仅在存在等待者或旧值带竞争位时**才调 `FUTEX_WAKE` 且**只唤醒 1 个线程**，无竞争解锁同样 0 次系统调用。**可跳过**：递归/错误检查/robust/PI 分支与 `__vm_unlock`。

---

<a id="todo-3"></a>
## TODO 3：Mesa 条件变量、有界环形缓冲区与公开接口契约

### 3.1 为什么光有互斥锁不够、条件变量为何不丢唤醒 & 为什么必须用 `while`？
用互斥锁保护固定容量的环形队列时，拿到锁却发现队满（`push`）或队空（`pop`），既不能抱着锁死等（别人进不来直接死锁），也不能放锁忙等（退化成烧 CPU），更不能先放锁再裸睡（放锁到入睡的缝隙里可能错过对方的唤醒）。

驱动提供的 `struct my_cond` 内部维护了一个递增版本号 `cv->seq` 来堵住这个缝隙：`my_cond_signal` 会先把 `cv->seq` 加 1 再唤醒，而 `my_cond_wait(cv, m)` 先在放锁前记下 `old = cv->seq`，再释放 `m`，最后用 `futex_wait(&cv->seq, old)` 原子检查入睡。如果放锁间隙里对方已经 `signal` 使 `cv->seq` 变大，内核发现 `cv->seq != old` 会直接返回不睡，彻底避免唤醒丢失；返回前会自动重新拿回 `m`。同时它遵循 POSIX 通用的 **Mesa 语义**，**不保证返回瞬间条件依然成立**：
- **醒后抢锁竞态**：在线程被 `signal` 唤醒到重新拿到 `b->lock` 之间，其他生产者/消费者可能先一步把空位填满或把数据取走。
- **虚假唤醒（Spurious Wakeup）**：Case 4b/4c 会**主动注入确定性虚假唤醒**，用 `if` 会立刻导致缓冲区上溢或下溢！

因此，`b->count == b->cap`（满）与 `b->count == 0`（空）的等待都必须写在 **`while` 循环**中。

### 3.2 `my_cond_signal` 分工与非 2 的幂取模 `% b->cap`
- `b->not_full` 与 `b->not_empty` 职责分离：`push` 在 `b->not_full` 上等待，写入后用 `my_cond_signal(&b->not_empty)` 唤醒 1 个消费者；`pop` 在 `b->not_empty` 上等待，读出后用 `my_cond_signal(&b->not_full)` 唤醒 1 个生产者。所有字段（`buf`/`head`/`tail`/`count`）的读写都必须在持有 `b->lock` 期间完成。
- 推进 `head` / `tail` 必须使用取模 **`% b->cap`**，**切勿**用仅对 2 的幂成立的位掩码 `& (b->cap - 1)`（Case 4 测试 `cap = 1, 3, 8`，位掩码在 `cap = 3` 立即出错）。

### 3.3 公开接口速查（完整定义见 `my_sync.h`）
- **文件**：`Lab6/user/tests/sync_lab/my_sync.h`（原文件 L78–123，就在 `my_sync.c` 同目录，直接对照查看即可）
- **驱动已提供的条件变量 API**（实现于 `test_sync_driver.c.obj`，内置确定性虚假唤醒注入）：
  - `my_cond_wait(cv, m)`：调用前**必持 `m`**；原子释放 `m` 并休眠，返回前重新获取 `m`。
  - `my_cond_signal(cv)` / `my_cond_broadcast(cv)`：唤醒 1 个 / 全部等待者。
- **`struct my_bbuf` 关键字段**：`buf`（存储数组）、`cap`（容量 `> 0`，不一定为 2 的幂）、`head`（队头读位置）、`tail`（队尾写位置）、`count`（当前元素个数）、`lock`（`struct my_mutex`）、`not_empty` / `not_full`（`struct my_cond`）。

---

> [!SUCCESS]
> 返回主指南继续编码与评测：[Lab6.md](../Lab6.md)
