# 青禾编程班样例练习服务

教师从练习讲义发布样例正文和会合起来揭示解法的样例组。助教给固定班次登记学员与练习台，学员可以换台领取提示。值班员凭实际显示原执对账，接班人凭关轮号读取原件。

## 运行

使用 Python 3.11 标准库。从项目根目录运行完整正常回归和演示。

```text
python3 -B check_project.py
python3 -B demo.py
```

演示以临时库启动两条环回 HTTP 服务，使用 `samples/lesson.json` 与 `samples/round.json` 走完发布、开轮、离线可用券、实显失答、核回、续办和关轮。测试与演示退出时清理自己的临时目录。

手工办理时可在两个终端分别启动服务。两个 `--db` 路径须分别指向事先准备的同一临时工作目录中的 `console.sqlite3` 和 `office.sqlite3`。以下以当前临时工作目录的绝对路径为 `$scratch`，从项目根目录执行。

```sh
python3 -B -m display.local_console --db "$scratch/console.sqlite3" --port 8012
python3 -B -m rounds.local_office --db "$scratch/office.sqlite3" --port 8011 --display-url http://127.0.0.1:8012
```

服务绑定 `127.0.0.1`，面向可信的本机课堂操作者和服务间交接。使用原库路径重启即可续办，服务启动仅创建缺失表。样例文件通过 `/publish` 显式提交。现场离线指办公服务停机或两端无法互通，已装券仍能在现场服务办理。现场终端可请求 `/entries` 读取已经提交的正文，也可运行 `python3 -B -m display.local_console --db "$scratch/console.sqlite3" --show-round sat-am --console-id east`。

## 办公端 POST JSON

| 路径 | 请求字段 | 结果 |
| --- | --- | --- |
| `/publish` | `examples` 为 `{sample_id,name,text}` 数组，`groups` 为 `{group_id,members}` 数组 | 固定 `lesson_id`、样例和组清单 |
| `/lesson` | `lesson_id` | 原课例快照 |
| `/open` | `round_id`、`lesson_id`、`participants` 为 `{learner_id,consoles}` 数组 | 绑定课例的开放轮次 |
| `/round` | `round_id` | 原轮次、固定课例和台位绑定 |
| `/issue` | `round_id`、`learner_id`、`console_id`、`request_id`、`candidates` | `issued`、`pending` 或 `denied` |
| `/grant` | `round_id`、`grant_id` | 按号查阅已签出的原券 |
| `/reconcile` | `round_id`、`grant_id` | 核回现场结果，返回已采信的终局或 `pending` |
| `/retire` | `round_id`、`grant_id`、`request_id` | 请求现场结清并核回同一结果 |
| `/seal` | `round_id`、`request_id` | `pending` 和 `unsettled` 券号列表，或正式关轮原件 |
| `/record` | `record_id` | 原封存件 |

`lesson_id` 为正整数，其他请求标识为非空字符串。组成员按样例号集合保存。组成员必须在本次发布中，组不能为空。样例号和组号在课例内各自唯一。同文异号是不同样例。同轮每台只能绑定一个学员。`candidates` 是非空、无重复的样例号数组，顺序是原参的一部分。

`issued` 带 `grant` 和 `delivery`。本轮 `grant_id` 与签出该券的 `request_id` 相同。`delivery: pending` 表示已签原券等待补装，以原请求同参重试即可补送。待核请求同参重试会重新判断。已签和已明确拒绝的请求同参返回原裁决，改参冲突。轮次关闭后仍可查阅原券和复领原裁决。

资格计算针对同轮同学员。核实实显只加入原执所指样例。每张已签未核券只可能贡献其候选中的一项，也可能不贡献。新券任一选项会补齐任一组时，在该累计集合中整张券不安全。所有累计集合都安全才签出，全部不安全则拒绝，其余待核。例如解法组是 A、B、C，A 已核实，未核券可选 B 或 X，C 待核而 D 可发。核回 B 后 C 拒绝，核回 X 或确认未用后可按原号续领 C。

## 现场端 POST JSON

| 路径 | 请求字段 | 结果 |
| --- | --- | --- |
| `/install` | 办公端交付的完整 `grant` 对象 | `installed`，同参补装保留现场结局 |
| `/present` | `round_id`、`grant_id`、`console_id`、`sample_id` | `displayed` 及原执 |
| `/lookup` | `round_id`、`grant_id` | `displayed`、`unused` 或 `pending` |
| `/retire` | `round_id`、`grant_id`、`request_id` | 原实显、确认 `unused`，或待核 |
| `/entries` | `round_id`，可选 `console_id` | 已实际显示的条目，按轮内实显序返回 |

首次实显时一起提交选择、正文、轮内序和原执。原券同选项重试返回原结果，改选、越券、错台、已确认未用后的首次实显均被拒绝。现场结清和首次实显以先提交的终局为准。终局含轮次、原券、学员和目标台，实显原执另含 `receipt_id`、`sequence`、`sample_id`、`name`、`text`。现场与办公端各自提交，失答可按原号查回。未知结局返回 `pending`，无实显原执。

关轮会尝试核回缺失依据，再在提交事务内重新清点正式原券。结局不齐则保持开放。正式件带 `status: sealed`、`record_id`、`round_id`、`lesson_id`、首次成功的关轮 `request_id` 及 `entries`。同轮只产生一件，重复关轮可领取该件。正文和原执随原件保存，确实显示两次的同一样例保留两笔。

## 交卷与揭题

`/open` 可携带 `exam` 对象（`learner_id`、`console_id`、`explanation`），把一名学员的正式卷和固定解析绑定到指定台；字段与裁决细则见 [REVEAL.md](REVEAL.md)。办公端新增 `/exam/prepare`、`/exam/submit`、`/exam/reconcile`、`/exam/lookup`，现场端新增 `/exam/submit`、`/exam/reveal`、`/exam/lookup` 以及服务间交接用的 `/exam/install`、`/exam/answer`、`/exam/office/answer`、`/exam/office/reveal`。全轮只认一份正式卷，答卷原执记录原答案与实交端，揭题原执引用该答卷的 `answer_id`；欠答卷或揭题原执时 `/seal` 保持 `pending`，齐备后关轮件以 `exam` 字段保存两件原执。普通轮、普通提示和旧封件接口不变。

业务裁决使用 HTTP 200 和对应状态。格式或字段无效返回 HTTP 400，未知资源返回 HTTP 404，身份或状态冲突返回 HTTP 409，错误体含 `status: error` 和 `code`。
