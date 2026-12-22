# Lab5 作业说明｜虚拟文件系统与路径解析

本次实验在课上完成，预计用时 45 分钟。只需阅读一段调用链、补全一个函数的两处 TODO。无需提交实验报告。

[Lab 仓库](https://github.com/DyingCoderLin/OS-Course-Lab/tree/IEEE26)　[Lab5 总览](https://github.com/DyingCoderLin/OS-Course-Lab/blob/IEEE26/OS-Labs/Pages/Lab5.md)　[POSIX 适配](https://github.com/DyingCoderLin/OS-Course-Lab/blob/IEEE26/OS-Labs/Pages/Lab5/posix.md)　[FSM 练习说明](https://github.com/DyingCoderLin/OS-Course-Lab/blob/IEEE26/OS-Labs/Pages/Lab5/FSM.md)　[Tutor 安装说明](https://github.com/DyingCoderLin/OS-Lab-Tutor/blob/master/README.md)

## 1　获取代码并进入实验环境

已有仓库的同学，请在仓库根目录依次运行以下命令。

```bash
git switch IEEE26
git pull --ff-only
cd OS-Labs
```

如果本地没有仓库，请在准备存放实验的目录运行以下命令。

```bash
git clone -b IEEE26 https://github.com/DyingCoderLin/OS-Course-Lab.git
cd OS-Course-Lab/OS-Labs
```

用编辑器打开 OS-Labs，沿用前几次实验的 Docker 环境。进入容器后，在 OS-Labs 下执行 `cd Lab5`。编译、运行、调试、评分和打包均在容器的 Lab5 目录中进行。可先编译（`make build`），同时开始阅读。

## 2　更新或安装 OS Lab Tutor

在运行 Agent 的环境中更新 Tutor。全局安装使用 `npx skills update tutor -g`，项目安装则在原项目目录使用 `npx skills update tutor -p`。

首次安装请运行 `npx skills add DyingCoderLin/OS-Lab-Tutor -g`，按提示选择所用的 Agent。确认技能目录中有 `references/lab5-guide.md`。新建会话并加载 tutor，例如在 Codex 中输入以下内容。

```text
$tutor 请带我完成 Lab5。
```

Tutor 可以讲解实现思路、运行编译和测试、解释输出、导出真实记录并打包。请自己编写代码、定位问题并完成调试。Tutor 不会提供可直接照抄的代码或代为修复。

**请勿绕过 Tutor 的限制。须提交全部实验对话记录，发现明显绕过行为，本次 Lab 可能判为 0 分。**

## 3　完成两项课堂任务

**任务一　阅读文件打开流程（练习 1）**。在 file.c 中从 `chcore_openat` 跟到 `parse_full_path`，再查看 fs_client.c 中的 `fsm_parse_path_forward`。关注请求发给谁、携带哪些信息、回复如何被使用。读完即可继续，无需书面回答。

**任务二　补全路径解析（练习 3）**。只修改下列文件中 `resolve_mount` 的两处 TODO。具体接口和路径示例见首页的 FSM 练习说明。

```text
user/system-services/system-servers/fsm/fsm.c
```

- **3a**　选择与请求路径匹配的最长挂载点，注意完整目录名的边界。
- **3b**　返回以空字符结束的挂载点路径和应跳过的前缀长度。根挂载点要保留原路径开头的斜杠。

## 4　评分与打包

在 Lab5 目录运行 `make grade`，查看三项结果和总分。满分为 100 分。

- 挂载点查找（Mount lookup）占 40 分。
- 路径信息返回（Mount reply）占 30 分，需先通过挂载点查找。
- 文件系统集成测试（File system integration）占 30 分。

若有项目未通过，可将完整输出交给 Tutor 询问观察位置，修改后重新评分。保存完整评分截图，再运行 `make submit` 生成 `lab5.tar.gz`。保留脚本生成的原始文件。

## 5　提交要求

将下列材料统一打包，文件名为 **学号_姓名_Lab5.zip**。提交前请解压检查，确保截图清晰、代码包可打开、对话记录齐全。

```text
学号_姓名_Lab5.zip
├── grade.png
├── lab5.tar.gz
└── agent_logs/
    ├── session_1.json
    └── session_2.json
```

grade.png 须清晰展示三项评分和总分。agent_logs/ 应包含所有实验会话的完整记录，可请 Agent 协助导出。建议使用 JSON，也可保留原始导出格式。示例中的会话数量仅供参考。
