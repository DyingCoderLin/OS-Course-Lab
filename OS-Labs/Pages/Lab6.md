# Lab 6：并发同步原语与多线程编程

在 ChCore 4 核 AArch64 SMP 环境下亲手实现三类用户态同步原语（对应 **`OS-13-sync`、`OS-14-sync-impl`、`OS-15-sync-app`**，课堂时长 **45 分钟**，**无书面报告与思考题**）。

_**你不需要先通读长篇前置文档！直接从下面的 TODO 1 开始写代码，每个 TODO 前都有一段极简行前速览；遇到卡点或想看完整原理图与 ChCore/musl 源码时，点开对应的一站式按需参考 [reference.md](./Lab6/reference.md) 即可。**_

---

## 一屏速启（Quickstart）

- **唯一编辑文件**：`Lab6/user/tests/sync_lab/my_sync.c`（约 45–60 行 C 代码；完整接口注释见同目录只读头文件 `my_sync.h`，**请勿修改其他文件**）。
- **保留 AI 对话记录**：如果使用 AI Agent 辅助，请从一开始保存完整原始对话记录（提交时放入 `agent_logs/`，多 Session 全部保留），避免临交前遗漏。
- **构建与评测**（在 `ipads/oslab:25.03` 容器的 `OS-Labs` 根目录）：

```bash
cd Lab6
make grade    # 自动依赖 make build；空脚手架基线 10/100（Case 0 已通过），满分 100/100
```

- **任务与计分总览（`Lab6/scores.json`）**：

| 顺序 | 任务 | 实现函数（均在 `my_sync.c`） | 对应测试与分值 | 累计目标分 |
|---|---|---|---|---:|
| 基线 | 初始化与 Futex 环境检查 | 已提供（勿修改） | Case 0（10 分） | 10 / 100 |
| **TODO 1** | AArch64 FIFO 排队自旋锁 | `my_ticket_lock` / `my_ticket_unlock` | Case 1（20）+ Case 2（15） | 45 / 100 |
| **TODO 2** | 三态 Futex 睡眠互斥锁 | `my_mutex_lock` / `my_mutex_unlock` | Case 3（30 分） | 75 / 100 |
| **TODO 3** | 有界生产者-消费者缓冲区 | `my_bbuf_push` / `my_bbuf_pop` | Case 4（25 分） | 100 / 100 |

<a id="hard-rules"></a>
> [!HINT] 两条硬规则（编码边界 & 死锁部分得分）
> 1. **外部调用只限公开接口**：`my_sync.c` 中除调用你自己实现的函数（例如 TODO 3 调用 `my_mutex_lock` / `my_mutex_unlock`）与 `__atomic_*` 原子内建外，外部调用仅限 `my_sync.h` 声明的驱动辅助函数（`sync_futex_wait`、`sync_futex_wake`、`my_cond_*`）；不要调用 `printf`/`write`/`_exit`/`pthread_*`/`syscall`/`usys_*`，也不要添加额外的启动初始化代码或内联系统调用，否则评测前检查会直接拦截并判 `0/100`。
> 2. **死锁超时保留部分得分**：静态检查通过且输出正常时，若某用例死锁触发 `[TIMEOUT]`，`grade.py` 会**保留此前已严格通过用例的得分**（例如 Case 3 死锁仍保留 `45/100`）。

---

## TODO 1：AArch64 FIFO 排队自旋锁（Ticket Spinlock，35 分）

- **为什么不能只抢一个 `0/1` 锁位？** 多个 CPU 核同时改共享数据会互相覆盖，最朴素的做法是所有核反复争抢同一个 `0/1` 标志位（TAS 自旋锁）。但在 4 核高竞争下，刚释放锁的核本地缓存最热，往往又能第一时间抢回锁，导致别的核长期饿死（不公平，Case 2 会直接扣 15 分）。**票锁（Ticket Spinlock）**把它改造成**银行叫号机**：维护两个递增序号 `next_ticket`（发号）和 `now_serving`（当前叫号）。线程进来先原子领走一个唯一票号，再原地等待叫到自己；退出临界区时把 `now_serving` 加 1 叫下一位，天然先来先得、不会饥饿。
- **为什么 AArch64 必须写 `acquire` / `release`？** AArch64 是弱内存序架构，CPU 和编译器为了提速会乱序重排没有同步约束的读写。如果不加内存序，临界区里的读写可能被提前搬到加锁之前，或者推迟漏到解锁之后，别的核就会看到改了一半的脏数据。因此加锁成功处要用 `__ATOMIC_ACQUIRE`（**单向天花板**：下方读写不可上漏到加锁之前），解锁处要用 `__ATOMIC_RELEASE`（**单向地板**：上方读写不可下漏到解锁之后），把临界区里的读写严丝合缝关在加解锁之间（全用 `__ATOMIC_RELAXED` 会被静态内存序审计拦截）。
- **你要做的**：补全 `my_ticket_lock` 和 `my_ticket_unlock`。

```c
/* 定义于 user/tests/sync_lab/my_sync.h（只读） */
struct my_ticket_lock {
    uint32_t next_ticket;
    uint32_t now_serving;
};
/* 常用 GCC/C11 原子内建：__atomic_fetch_add / __atomic_load_n / __atomic_store_n */
```

> [!CODING] TODO 1（建议 8 分钟）
> 在 `user/tests/sync_lab/my_sync.c` 的 `LAB 6 TODO 1` 区域实现：
> - `my_ticket_lock(struct my_ticket_lock *lk)`：原子递增 `lk->next_ticket` 领取唯一票号，随后以 acquire 语义自旋等待 `lk->now_serving` 等于自己的票号。
> - `my_ticket_unlock(struct my_ticket_lock *lk)`：以 release 语义将 `lk->now_serving` 加 1，将锁移交给下一位排队者。

- **阶段验收**：运行 `make grade`，通过 Case 0–2 达到 **`45/100`**。
- **遇到卡点 / 看完整原理、图解与源码（按需）**：[TODO 1 详解（Ticket Lock + AArch64 内存序 + `debug_lock.h` 对比）](./Lab6/reference.md#todo-1)

---

## TODO 2：三态 Futex 睡眠互斥锁（3-State Futex Mutex，30 分）

- **两难问题（为什么 TODO 1 不够用）**：传统纯内核锁每次加解锁都要系统调用进内核，没人抢锁时也慢；而 TODO 1 的自旋锁虽然无竞争很快，但一旦持锁时间较长或线程数超过 CPU 核数（比如 4 核跑 8 个线程），等锁线程就会死烧 CPU 空转，甚至把真正拿着锁干活的线程挤得跑不起来。
- **Futex 是什么（Fast Userspace muTEX）**：核心思路是**“无竞争纯用户态，有竞争才进内核睡觉”**。锁本身只是用户态内存里的一个普通整数 `m->state`，内核只在发生竞争时提供两个原语（本实验包装为 `sync_futex_wait` 和 `sync_futex_wake`）：
  - `sync_futex_wait(uaddr, expected)`：内核**原子地**检查 `*uaddr == expected`，相等才把当前线程挂起睡眠、让出 CPU；如果进内核前值已经变了，就立刻返回不睡。这一步专门防止“刚看完锁还被占着、正准备去睡的那一瞬间，对方刚好解锁并喊完唤醒”导致的**唤醒丢失**。
  - `sync_futex_wake(uaddr, nr_wake)`：叫醒正在该地址上睡觉的最多 `nr_wake` 个线程（本 TODO 解锁时传 `1`，避免惊群）。
- **为什么必须拆成 `0 / 1 / 2` 三个状态，不能只有 `0 / 1`？** 如果只有 `0`（未锁）和 `1`（已锁），持锁者解锁把状态改回 `0` 时，根本不知道内核里有没有人在睡，只能每次解锁都盲调一次 `wake` 系统调用，无竞争快路径就废了。把“已锁”拆成两种状态就能两头兼顾：
  - `0`（`MY_MUTEX_UNLOCKED`）：未加锁；
  - `1`（`MY_MUTEX_LOCKED_UNCONTEND`）：已加锁且无竞争，解锁改回 `0` 后 **0 次系统调用**直接返回；
  - `2`（`MY_MUTEX_LOCKED_CONTENDED`）：已加锁且有竞争（可能有人在内核睡觉），解锁改回 `0` 后才调 `sync_futex_wake(&m->state, 1)` 叫醒 1 人。
- **三个防死锁要点**：
  1. **不能盲写 `store(2)`**：竞争时若直接无条件把 `m->state` 写成 `2`，万一持锁者刚好把锁解锁成了 `0`，盲写 `2` 会把一把没人拿的锁覆盖成“有人占用”，从此再无人解锁、全员永久睡死；
  2. **解锁必须原子交换成 `0` 并看旧值**：如果拆成先 `load` 检查是否为 `2` 再 `store(0)`，在这两步的缝隙里若有等待者刚把 `1` 升级成 `2` 并去睡觉，解锁者就会错过这次升级而漏掉唤醒；
  3. **`wait` 返回不等于拿到锁，且慢路径获锁后须保持 `2`**：醒来或返回后必须回到循环里重新争锁；而且从慢路径抢到锁时，等待队列里可能还睡着其他线程，若把状态写回 `1`，下次解锁就会漏叫它们导致永久死锁。
  *(另注：`__atomic_compare_exchange_n` 失败时会覆写 `expected`，且失败内存序不能强于成功内存序。)*

```c
/* 驱动封装的 Futex 接口（已自带 FUTEX_PRIVATE，切勿直接调 syscall/usys_*） */
int sync_futex_wait(volatile int *uaddr, int expected); /* *uaddr == expected 才休眠，值不符就不睡；返回后需重新争锁，唤醒不等于获锁 */
int sync_futex_wake(volatile int *uaddr, int nr_wake);  /* 唤醒最多 nr_wake 个等待者；本 TODO 传 1 */
```

> [!CODING] TODO 2（建议 14 分钟）
> 在 `user/tests/sync_lab/my_sync.c` 的 `LAB 6 TODO 2` 区域实现：
> - `my_mutex_lock(struct my_mutex *m)`：无竞争快路径一次 CAS `0 -> 1` 直接返回（0 系统调用）；竞争慢路径在不把空闲锁 `0` 盲目覆写为 `2` 的前提下标记 `2` 并循环调用 `sync_futex_wait(&m->state, 2)` 直到成功获锁，且慢路径获锁后保持 `state = 2`（acquire 语义）。
> - `my_mutex_unlock(struct my_mutex *m)`：用单个原子交换操作（release 语义）将 `m->state` 置回 `0` 并取回旧值，仅当旧值为 `2` 时调用 `sync_futex_wake(&m->state, 1)`。

- **阶段验收**：运行 `make grade`，通过 Case 0–3 达到 **`75/100`**。
- **遇到卡点 / 看完整原理、图解与源码（按需）**：[TODO 2 详解（三态状态机 + 内核 `futex.h` + `musl` 源码）](./Lab6/reference.md#todo-2)

---

## TODO 3：有界生产者-消费者环形缓冲区（Bounded Buffer，25 分）

- **光有互斥锁（TODO 2）为什么不够？** 互斥锁只管“同一时刻只有一个人改队列”，管不了“拿到锁后发现队满（`push` 塞不进）或队空（`pop` 取不到），该怎么安全等条件成立”。如果不用条件变量，三种土办法全都会出事：
  1. **抱着锁原地等**：消费者拿不到锁、取不走数据，**直接死锁**；
  2. **放锁再加锁循环查**：又退化成**狂烧 CPU 忙轮询**，还和真正干活的线程抢锁；
  3. **先解锁再自己去睡**：刚 `unlock` 还没睡下去的那一微秒，如果对方刚好改完队列、喊完唤醒，你就错过通知、**永久睡死（唤醒丢失）**。
- **条件变量（`my_cond_*`，驱动已为你实现）为什么不会丢唤醒？** 条件变量内部维护一个递增版本号 `cv->seq`：
  - `my_cond_signal(cv)`：改完队列后，先把 `cv->seq` 加 1，再调 `futex_wake` 叫醒一个等待者；
  - `my_cond_wait(cv, lock)`：在持锁时先抄下当前版本号 `old = cv->seq`，再**释放 `lock`** 让别人进来干活，最后调 `futex_wait(&cv->seq, old)`。如果在“刚放锁到刚要睡”的缝隙里，对方已经改完队列并调用了 `signal`（把 `cv->seq` 加 1），内核原子检查发现 `cv->seq != old` 就会立刻返回不睡，彻底堵住唤醒丢失；真正醒来返回前还会**自动帮你重新拿回 `lock`**。（这套机制驱动已经封装好了，TODO 3 直接调用即可。）
- **两个紧扣机制的设计点**：
  1. **拆两个条件变量（`b->not_full` 和 `b->not_empty`）**：生产者队满等 `not_full`，消费者队空等 `not_empty`，避免生产者放完数据误叫醒另一个生产者；
  2. **等待条件必须用 `while` 而不是 `if`（Mesa 语义）**：从被叫醒到重新抢回 `lock` 之间，刚腾出的空位或刚放入的数据可能被别的线程插队抢走（Case 4 还会主动注入虚假唤醒），返回后必须再检查一次条件。
- **你要做的**：组合你的 `b->lock` 与现成的 `my_cond_*` 补全 `my_bbuf_push` 和 `my_bbuf_pop`（注意容量 `b->cap` 不一定是 2 的幂，Case 4 会测 `1 / 3 / 8`，索引回绕必须用 `% b->cap`）。

```c
/* 驱动提供的 Mesa 条件变量（调用 my_cond_wait 前必须持有 m，内部原子释放并在返回前重获 m） */
void my_cond_wait(struct my_cond *cv, struct my_mutex *m);
void my_cond_signal(struct my_cond *cv);
void my_cond_broadcast(struct my_cond *cv);
```

> [!CODING] TODO 3（建议 10 分钟）
> 在 `user/tests/sync_lab/my_sync.c` 的 `LAB 6 TODO 3` 区域实现（字段细节见 `my_sync.c` 注释）：
> - `my_bbuf_push(struct my_bbuf *b, uint64_t item)`：在 `b->lock` 保护下以 `while` 循环在 `b->not_full` 上等待缓冲区非满，按 FIFO 写入队尾（`% b->cap` 回绕）并唤醒等待的消费者（`b->not_empty`）。
> - `my_bbuf_pop(struct my_bbuf *b, uint64_t *out)`：在 `b->lock` 保护下以 `while` 循环在 `b->not_empty` 上等待缓冲区非空，按 FIFO 从队头取出元素写入 `*out`（`% b->cap` 回绕）并唤醒等待的生产者（`b->not_full`）。

- **阶段验收**：运行 `make grade`，通过 Case 0–4 达到 **`100/100`**。
- **遇到卡点 / 看完整原理、图解与源码（按需）**：[TODO 3 详解（Mesa 条件变量 + 环形缓冲区 + 接口契约）](./Lab6/reference.md#todo-3)

---

## 遇到问题速查表

| 观察到的现象 / 报错 | 最常见原因 | 直达回查 |
|---|---|---|
| Case 1 / Case 2 失败，或提示缺少 AArch64 acquire/release 审计指令 | `my_ticket_{lock,unlock}` 全用了 `RELAXED` 或普通读写，缺少 `acquire`/`release` 配对（会影响 Case 1 与 Case 2） | [TODO 1 详解](./Lab6/reference.md#todo-1) |
| Case 2 公平性失败（Case 2 扣 15 分） | 用了 TAS 抢锁或未按递增票号顺序放行，导致后到线程插队 | [TODO 1 详解](./Lab6/reference.md#todo-1) |
| Case 3a 失败（快路径 `waits`/`wakes` 非 0） | 无竞争加锁/解锁路径误调用了 `sync_futex_wait` 或 `sync_futex_wake` | [TODO 2 详解](./Lab6/reference.md#todo-2) |
| Case 3b 失败（`slept == 0` 或 `bad_w != 0`） | 竞争时未真正调用 `sync_futex_wait(&m->state, 2)` 休眠，或 `sync_futex_wake` 未传 `nr_wake = 1` | [TODO 2 详解](./Lab6/reference.md#todo-2) |
| Case 3d 卡死 / `[TIMEOUT]`（保留 45/100） | 死锁/丢唤醒：盲目 `store(2)` 覆写了 `0`、解锁用了非原子 `load + store(0)`，或慢路径获锁后把 `state` 改成了 `1` | [TODO 2 详解](./Lab6/reference.md#todo-2) |
| Case 4a 在 `cap = 3` 失败 | 用了 `& (b->cap - 1)` 位掩码代替 `% b->cap` 取模 | [TODO 3 详解](./Lab6/reference.md#todo-3) |
| Case 4b/4c 虚假唤醒出错、数据错位或死锁 | 用 `if` 代替 `while`、`not_full`/`not_empty` 弄反，或缓冲区读写不在 `b->lock` 内 | [TODO 3 详解](./Lab6/reference.md#todo-3) |
| 启动 QEMU 前静态检查报错直接 `0/100` | `my_sync.c` 调用了禁止函数（如 `printf`/`pthread_*`/`syscall`/`usys_*`）或添加了额外启动代码/内联系统调用 | [两条硬规则](#hard-rules) |

---

## 打包与提交

确认 `make grade` 输出满意分数（目标 `Score: 100/100`），截取完整终端图为 `grade.png`，然后打包：

```bash
make submit    # 校验 my_sync.c 非空且唯一，生成 lab6.tar.gz
```

将 `grade.png`、`lab6.tar.gz` 与 `agent_logs/`（与 AI Agent 的完整原始对话记录，保留原始格式，建议 `.json`）打包为 `学号_姓名_Lab6.zip` 上传至 Canvas。

> [!SUCCESS]
> 一站式按需参考手册：[Lab6/reference.md](./Lab6/reference.md)
