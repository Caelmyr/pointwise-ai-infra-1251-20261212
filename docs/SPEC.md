# 接单与台账接口

所有库存长度、实测坐标及尺寸差使用整数毫米。卷面可用范围从零开始，以半开区间 `[start,end)` 记账。导引纸在该范围之外，`leader` 是注册时的独立确认长度。`grade` 是可用于订单的纸品级，`lot` 是收据需要保留的来料批号。退役卷仍可查询历史。

`stock-register` 需要 `roll`、`grade`、`lot`、`length`、`leader`、`kind`。`kind` 取 `working` 或 `reserve`。`stock` 支持 `grade` 筛选。`stock-fit` 按 `grade` 和 `piece` 列出几何上可容纳此长度的卷，不锁定料位。

## 校准证据

`edition-open` 需要 `edition`、`station`、`condition`、`serial`、`nominal`、`tolerance` 和 `min_pairs`。`submit` 按 `edition` 接收 `readings`，每条提供 `coupon`、`condition`、`edge`（`left`/`right`）、`mark` 和可选 `usable`。不可用读数可传 `null`；可用读数须有整数坐标。同一工况、试纸与端点的完全重复只记一笔。冲突拒绝整次提交。`edition-seal` 固化内容及配置。封存后可查询有效试纸、实测相对名义宽度的有符号误差、超差或证据不足的原因、以及合格代的供料侧预留量。`edition-activate` 只采用同工位、同工况范围内封存且不早于当前代的证据；证据不合格的封存代不能激活，历史代仍可查询。

### 试纸证据与边际面板

裁切资格由 `evidence`（路由 `panel/evidence`）按试纸逐张判定，与保留用于排查的边际面板 `panel` 分开：

- 只有同一证据代、同一工况、同一试纸的两个**有效端点**能证明一次试裁；孤立端点、`usable=false` 的屏蔽读数和其他工况不能补足支持。
- 每张试纸有自己的摆放零点：同张纸两个读数一起平移不改变实测宽度、有符号误差或该代结论。
- 完整试纸数量须不少于 `min_pairs`；每张完整试纸实测宽度须为正，且 `|右−左−nominal| ≤ tolerance`，等于公差仍合格。
- 合格代的 `feed_reserve` 是所有支持试纸的最大正向误差（向供料侧多切量）；只观察到准确或偏窄时为 0，不需要预留。
- 两列边际统计可能在两代之间完全相同而逐张配对不同；这种代在 `evidence` 下为 `review` 并给出原因，`panel` 仍原样输出用于诊断。

`evidence` 返回每张试纸的 `left`、`right`、`width`、`signed_error`、`reasons`，以及整代的 `status`（`qualified`/`review`）、`feed_reserve`、`supporting_coupons`、`complete_coupons`、`foreign_readings` 和汇总 `reasons`。原因码包括 `isolated-endpoint`、`masked-reading`、`non-positive-width`、`error-out-of-tolerance`、`foreign-condition`、`insufficient-support`。`coverage`、`marks`、`mark-changes` 和 `panel-compare` 继续提供现场排查视图。

## 排单与确认

`order-open` 需要 `order`、`station`、`condition`、`grade`、`length`、`trim_limit`、`purpose`。`prepare` 用 `order` 和 `roll` 预排纸段；相同有效内容可返回同一票，真正的变更新增票次。排单阶段不扣库存：

- 排单时读取该工位、工况**当前激活的合格代**；没有合格证据则拒绝。
- 票上固化证据代、封条和该代的 `feed_reserve`，并按确认时刻的真实卷面前沿重算区间，因此重新排单不会沿用过期坐标。
- 卷未启用（`used=0`）时，预留量先由登记的 `leader` 吸收，不占卷面；卷已启用后导引纸不再可用，落在卷面内的预留记为修边实耗，修边超过 `trim_limit` 拒绝排单。

`order-fit` 是只读视图，为待裁工单列出当前**可确认**的卷、区间、修边与导引预留，并附证据封条。选择顺序固定：先 `working` 后 `reserve`，再优先零修边（导引可覆盖预留），修边更少、剩余更长、卷名字典序更靠前的排在前面。操作员据此重新排单；旧票扫描不能替代新票扫描。

`preflight` 与 `scan-check` 可查看当前能否确认。确认前可 `void`，已完成订单保留原始成件。`confirm` 接收 `request`、`order`、`plan`、`roll`、`start`、`end`、`operator`，并在确认事务内重新验证：

1. 扫描必须匹配最新票（计划号、卷、区间），否则 `plan-superseded`/`wrong-roll`/`wrong-span`，不能在确认旧坐标时悄悄换料或挪坐标；
2. 票上证据必须仍是该工位、工况当前激活的合格代，否则 `evidence-superseded`（预留量同时变化时附 `feed-reserve-changed`）；
3. 按最新扣料前沿重算区间，前沿已移动则 `frontier-moved`，禁止重复扣料；修边超限 `trim-limit-exceeded`，超出卷面 `past-roll-end`；
4. 没有可用证据或材料时工单保持 `pending`，账簿不扣料。

收据记录名义切段、来料批号、前沿、证据封条、实际记账数量以及本次由导引吸收的 `leader_reserve`。区间按 `[start,end)` 记账，卷面内预留间隙以修边实耗入账。原请求完整重放返回原件；已签编号附不同输入会被拒绝；同一工单换请求号重裁在完成后被拒绝。`receipt` 按 `request` 读回，`reconcile` 按 `roll` 核对实耗，`order-audit` 和 `lot-audit` 按订单和物料批号交叉核账。
