# Shopee 巴西客服自动回复技能 · 2.0

本页保留原有运营总控入口。打开 [完整技能](br-buyer-replies/SKILL.md) 处理任务。安装或复用时保留整个 [br-buyer-replies 目录](br-buyer-replies/)，使相对链接和脚本可用。

## 执行要点

- 默认交一条巴葡草稿，通常一到三句。先读全段，回答买家最关心的问题。要翻译、解释、统计或定话术时按指定形式交付。不要把内部信息发给买家。
- 按店铺、会话、订单和规格核查。分清打单、实际揽收、预计送达和实际送达。普通仓按圣保罗当地时间，非节假日周一至周五 15:00 前通常当天 18:00 前发，周六 10:00 前通常当天发。周日顺延至周一，节假日顺延至节后首个工作日。卡点、过点、Full 和例外订单查后台。不可承诺未核实的到货、库存或质保。
- 已签收却未收到和部分漏发分开处理。只追问缺失信息，不重复索图、重复引导已完成的操作。资金、补寄、争议、伤害、隐私及复杂投诉交人工。使用真实售后原因，不诱导改评价、站外交易或规避过滤。
- 只读统计按店分开，跨店只复用已确认的通用表达。普通对话不发消息。只有店主明确授权、接入受控渠道并通过发送前复核后，才允许处理首次问候、时效查询入口、已核实随机色和选款单套这四类简单问题。未确认回执立即暂停该店，禁止盲重发。

## 使用入口

| 任务 | 资源 |
|---|---|
| 回复、投诉、公开评价 | [巴葡场景库](br-buyer-replies/references/cases.md) |
| 规格、证据、订单和规则核查 | [事实依据与官方入口](br-buyer-replies/references/facts.md) |
| 对接、隔离、授权、停发和交接 | [运行约定](br-buyer-replies/references/operations.md) |
| 离线分类、汇总、发送前复核 | [Python 模块](br-buyer-replies/scripts/shopee_br.py) |
| 模拟店铺回归验证 | [测试](../tests/test_shopee_br.py) |

在仓库根目录运行 `python3 -B -m unittest discover -s tests -p 'test_shopee_br.py'`。测试使用虚构数据和本地模拟适配器。脚本命令行只出草稿。真实店铺接入和定时服务需另行配置。

## 参考项目与取舍

独立编写规则、示例和实现，借鉴以下工作方法。未打包第三方源码，不要求安装这些项目。

| 参考 | 在本版中的用途 |
|---|---|
| [Anthropic Customer Support](https://github.com/anthropics/knowledge-work-plugins/tree/main/customer-support) | 优先级、重复问题识别、内部交接与知识复盘 |
| [RevenueOS Customer Service](https://github.com/unempyd/revenueos/blob/main/skills/operations/customer-service/SKILL.md) | 分场景组织售前、售后、FAQ 和公开评价 |
| [Shopee Especialista](https://github.com/thgcosta/Skill-Shopee-Especialista) | 巴西站订单、聊天、物流的数据归属和权限核对 |
| [Shopee AutoChat](https://github.com/cobacobiy/autochat) | 多店隔离、消息过滤、知识缺口和防重，去除他站默认配置 |
| [Clawic Customer Support](https://github.com/clawic/skills/blob/main/skills/customer-support/SKILL.md) | 按情绪调整语气、先看上下文、只追问关键缺项 |
