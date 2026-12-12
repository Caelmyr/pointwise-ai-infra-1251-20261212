# 接单与台账接口

所有库存长度、实测坐标及尺寸差使用整数毫米。卷面可用范围从零开始，以半开区间 `[start,end)` 记账。导引纸在该范围之外，`leader` 是注册时的独立确认长度。`grade` 是可用于订单的纸品级，`lot` 是收据需要保留的来料批号。退役卷仍可查询历史。

`stock-register` 需要 `roll`、`grade`、`lot`、`length`、`leader`、`kind`。`kind` 取 `working` 或 `reserve`。`stock` 支持 `grade` 筛选。`stock-fit` 按 `grade` 和 `piece` 列出几何上可容纳此长度的卷，不锁定料位。

`edition-open` 需要 `edition`、`station`、`condition`、`serial`、`nominal`、`tolerance` 和 `min_pairs`。`submit` 按 `edition` 接收 `readings`，每条提供 `coupon`、`condition`、`edge`（`left`/`right`）、`mark` 和可选 `usable`。不可用读数可传 `null`；可用读数须有整数坐标。同一工况、试纸与端点的完全重复只记一笔。冲突拒绝整次提交。`edition-seal` 固化内容及配置；`edition-activate` 只采用同工位、同工况范围内封存且不早于当前代的证据。`panel` 接受 `edition`。边际均值和总体方差输出精确有理数字符串，空列的数值为 `null`。

`order-open` 需要 `order`、`station`、`condition`、`grade`、`length`、`trim_limit`、`purpose`。`prepare` 用 `order` 和 `roll` 预排纸段；相同有效内容可返回同一票，真正的变更新增票次。多个排单能指向同一前沿，排单阶段不扣库存。`preflight` 与 `scan-check` 可查看当前能否确认。确认前可 `void`，已完成订单保留原始成件。

`confirm` 接收 `request`、`order`、`plan`、`roll`、`start`、`end`、`operator`。收据记录名义切段、来料批号、前沿、证据封条及实际记账数量。原请求完整重放返回原件。已签编号附不同输入会被拒绝。`receipt` 按 `request` 读回，`reconcile` 按 `roll` 核对实耗，`order-audit` 和 `lot-audit` 按订单和物料批号交叉核账。
