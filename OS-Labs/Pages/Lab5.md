# Lab5 虚拟文件系统与路径解析

应用打开 `/mnt/data/a.txt` 时，如何找到负责这个文件的文件系统？本次实验沿用 Lab4 的 IPC 机制，跟踪一次文件打开请求，再补全文件系统管理器（FSM）的路径解析逻辑。

课堂用时约 45 分钟。只需完成以下两项任务，保留原讲义的练习编号。无需实验报告。

## 任务一　阅读 openat 的调用过程（练习 1）

阅读 [POSIX 适配](Lab5/posix.md) 和 [file.c](../Lab5/user/chcore-libc/libchcore/porting/overrides/src/chcore-port/file.c) 中的 `chcore_openat`、`parse_full_path`，再查看 [fs_client.c](../Lab5/user/chcore-libc/libchcore/porting/overrides/src/chcore-port/fs_client.c) 中的 `fsm_parse_path_forward`。关注每次 IPC 发给谁、携带哪些信息，以及客户端如何使用返回结果。读完即可继续，无需修改代码或提交书面回答。

## 任务二　补全 FSM 路径解析（练习 3）

阅读 [FSM 说明](Lab5/FSM.md)。只修改 [fsm.c](../Lab5/user/system-services/system-servers/fsm/fsm.c) 中 `resolve_mount` 的两处 TODO。

- **3a　查找挂载点。** 根据请求中的绝对路径选择匹配的最长挂载点。目录名必须完整匹配。
- **3b　返回路径信息。** 将挂载点路径和客户端应跳过的前缀长度写入回复，保留字符串结束符。根挂载点要保留原路径开头的斜杠。

挂载、加锁、能力管理和 IPC 返回已提供。其他源文件中的历史练习、FS_Base 和预取优化均不在课堂范围内。

## 评分与提交

在容器的 `OS-Labs/Lab5` 目录执行 `make grade`。Mount lookup 占 40 分，Mount reply 占 30 分（需先通过查找），File system integration 占 30 分。以三项实际输出及总分为准。

保存完整评分截图，运行 `make submit` 生成 `lab5.tar.gz`。将截图、原始代码包和所有会话的完整 Agent 对话记录打包为 `学号_姓名_Lab5.zip`。详见[作业说明](Lab5/assignment.md)。
