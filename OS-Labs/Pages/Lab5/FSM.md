# FSM 如何解析路径

文件系统管理器（FSM）维护一张挂载表。一个挂载点对应一个目录和提供服务的文件系统。客户端发出 `FSM_REQ_PARSE_PATH` 请求后，FSM 选择挂载点，客户端再向相应文件系统发送打开请求。

## 练习 3　从完整路径到文件系统内部路径

假设已挂载 `/`、`/mnt` 和 `/mnt/data`。以下是三次请求应得到的结果。

| 完整路径 | 匹配挂载点 | 应跳过的字节数 | 剩余路径 |
| --- | --- | ---: | --- |
| `/mnt/data/x` | `/mnt/data` | 9 | `/x` |
| `/mnt/database` | `/mnt` | 4 | `/database` |
| `/mnt2/file` | `/` | 0 | `/mnt2/file` |

注意第二行的 `data` 只是目录名的一部分。第三行中，挂载点路径仍是 `/`，但客户端无需去掉任何字符。

### 3a　选择挂载点

在 [fsm.c](../../Lab5/user/system-services/system-servers/fsm/fsm.c) 的 `resolve_mount` 中，使用已有的挂载点查询接口，让局部变量 `mp` 指向匹配节点。查阅 [mount_info.h](../../Lab5/user/system-services/system-servers/fsm/mount_info.h) 的节点定义和 [mount_info.c](../../Lab5/user/system-services/system-servers/fsm/mount_info.c) 的查询逻辑。客户端传入以空字符结束的绝对路径，不保证初始化 `path_len`。无需重新遍历链表。

### 3b　填写回复

查看 [fs_defs.h](../../Lab5/user/chcore-libc/libchcore/porting/overrides/include/chcore-internal/fs_defs.h) 的 `struct fsm_request`。在同一函数中填写 `mount_path` 和 `mount_path_len`，分别表示完整的挂载点字符串和客户端要跳过的字节数。不要改写请求的原路径。查阅 `parse_full_path` 验证这两个字段的含义。

框架负责调用该函数、持有挂载表锁、处理文件系统能力并返回 IPC 消息。只填写两处 TODO，保留检查逻辑。完成后回到 [Lab5 总览](../Lab5.md) 评分。
