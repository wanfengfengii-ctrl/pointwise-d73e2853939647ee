# 交卷与揭题

教师在 `/open` 请求中可加 `exam` 对象，提交 `learner_id`、`console_id` 和 `explanation`。学员和台位须在本轮原绑定中相符。每轮只登记这一名学员，解析随开轮固定，由教师单独提交。普通样例和解法组仍由固定课例提供。省略 `exam` 时使用原开轮方式。开轮及普通查询响应不返回待揭解析。

以下业务入口仍使用 POST JSON。各入口均收 `round_id` 和 `learner_id`。表内列的是额外字段，所有列出的标识及文本均为非空字符串。两端继续各用自己的 SQLite 库，经原环回 HTTP 服务办理。

| 办理端 | 路径 | 额外字段 | 正常结果 |
| --- | --- | --- | --- |
| 办公 | `/exam/prepare` | `request_id` | `ready` 或 `pending`，并带原请求号 `request_id` |
| 办公 | `/exam/submit` | `request_id`、`answer` | `submitted` 及 `answer_receipt`，或 `pending` |
| 现场 | `/exam/submit` | `console_id`、`request_id`、`answer` | `submitted` 及 `answer_receipt`，或 `pending` |
| 现场 | `/exam/reveal` | `console_id`、`request_id`、`answer_id` | `revealed` 及 `reveal_receipt`，或 `pending` |
| 办公 | `/exam/reconcile` | 无 | 核对现场原执，返回 `verified` 或 `pending` |
| 办公、现场 | `/exam/lookup` | `kind`、`request_id`，现场另收 `console_id` | 读取本端已知的原请求结果 |

`ready` 表示指定台已有在办公停机期间办完交卷和揭题所需的资格。办公已定稿时，这项资格只承接那份正式卷。办公端能确认现场不能离线首交时应接收办公答案。结果不明时可返回 `pending` 并按原参续办。备妥不会产生答卷或揭题执。

`answer_receipt` 含 `answer_id`、`round_id`、`learner_id`、原 `request_id`、原 `answer` 及 `source`。`source` 用 `office` 或 `console` 标明实交端，`answer_id` 可区分不同轮次的正式卷。`reveal_receipt` 含 `receipt_id`、`round_id`、`learner_id`、`console_id`、原 `request_id`、实际 `answer_id` 及 `explanation`。指定台按与本轮、本学员相符的实际正式卷办理一次揭题。交卷之前和揭题尚未办成时，学员端取不到解析。

查件的 `kind` 用 `prepare`、`office_submit`、`site_submit` 或 `reveal` 指明所查原操作，`prepare` 在办公端查。已在本端成立或已核实的结果原样返回，已知待办可返回 `pending`。查询只读。核回入口可更新办公端所知原据，已核实的答卷或揭题原执分别用 `answer_receipt`、`reveal_receipt` 返回，两件均核实才返回 `verified`。原件如何在两端交接由实现决定。

每端的办理号按操作、轮次和学员区分。成功后的原号同参重投，包括失答或原库重开后，返回原结果。同一已受理请求改参、串用其他轮或台的资格、另立正式卷、另办首次揭题均返回 HTTP 409。未知引用返回 HTTP 404，字段无效返回 HTTP 400，已知操作暂欠依据时沿用 HTTP 200 和 `pending`。

沿原 `/seal` 关轮，普通券按原规则核齐。欠正式卷或揭题原执时保持开放并返回 `pending`。两件原执核齐后，正式关轮件以 `exam` 字段保存 `answer_receipt` 和 `reveal_receipt`，原 `entries` 继续记录普通实显。沿 `/record` 原样读取，普通轮和既有封件沿原接口读取。

## 本地演练

先用 `samples/lesson.json` 发布普通课例，再把 `samples/reveal.json` 的 `round` 连同返回的 `lesson_id` 送入 `/open`。样例的两份合成答案在 `answers` 中。

- 现场尚未备包且停机，在办公端提交 `first` 并领原执。现场恢复并备妥后，只能凭这份卷在东台揭题。用 `second` 首交或在西台揭题均被拒绝。
- 在另一轮先备妥，停办公端，在东台提交 `first`。丢弃成功回包，重开现场后按原号领回并揭题。恢复办公端但暂时隔断现场回报，办公端不能把 `second` 另定为正式卷。核回后封件里只有 `first` 的答卷执及引用它的揭题执。
- 对照备包请求未到与现场已返回而响应丢失。观察现场是否已有首交资格，以及办公端在能排除现场首交时能否继续收卷。无论哪端先成立正式卷，都用原号复领验证。尝试在交卷前直接揭题及读取普通资料，并分别在欠答卷、欠揭题原执时关轮。

`reveal_lab.answer_lab()` 提供与原 `Lab` 相同的双端调用和原库重开方法。办公端到现场的请求经过 `lab.link_url`，学员请求也可用 `http_json.request_json` 发到该地址。`link.arm('before', path)` 会在转发前断开，`link.arm('after', path)` 会在取得现场响应后断开。省略路径可匹配任一请求，`skip` 可跳过指定次数的匹配。`link.events` 记录路径、断点和已收到的上游 HTTP 状态。`python3 -B reveal_lab.py` 用原提示业务核对夹具。项目运行方式沿用 README。交付后的运行清单应能通过真实请求核验及展示交卷揭题，并继续运行原回归。
