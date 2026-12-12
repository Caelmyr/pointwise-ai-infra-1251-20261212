# PaperReach 无酸纸裁切工作台

## 快速开始

使用本地 Python 3.11，无需安装依赖。

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m paperreach demo
PYTHONPATH=src python3 samples/rehearsal.py
PYTHONPATH=src python3 samples/rehearsal.py --http
PYTHONPATH=src python3 -m paperreach bench --size 1024 --repeat 7
PYTHONPATH=src python3 -m paperreach fuzz --size 37 --trials 16 --seed 184
```

`demo` 在内存里做一次校准、安排 40 mm 衬页、模拟工作台确认并核对原卷余量。`rehearsal.py` 从正常入口复跑完整工坊叙事：三代试纸证据（含拆分上传与摆放平移）、校准换代后的待裁工单、两种交付做法、服务重开、过期扫描拒绝与对账；`--http` 改走真实 HTTP 服务并在换代后关闭再打开。`bench` 测量面板规约吞吐、P95 和本次规约期间的额外内存。`fuzz` 使用固定种子对比同一批读数随机分段和排序的面板。

## 工作台

日常操作指定 `--db` 选择工作台的 SQLite 文件。每条业务命令接受 `--data` JSON 对象或 `--file` 指向 JSON 文件。`routes` 列出 HTTP 端点和对应命令。

```bash
PYTHONPATH=src python3 -m paperreach --db workshop.sqlite edition-open --data '{"edition":"spring","station":"east","condition":"flat","serial":1,"nominal":20,"tolerance":6,"min_pairs":3}'
PYTHONPATH=src python3 -m paperreach --db workshop.sqlite submit --file samples/spring-marks.json
PYTHONPATH=src python3 -m paperreach --db workshop.sqlite edition-seal --data '{"edition":"spring"}'
PYTHONPATH=src python3 -m paperreach --db workshop.sqlite evidence --data '{"edition":"spring"}'
PYTHONPATH=src python3 -m paperreach --db workshop.sqlite panel --data '{"edition":"spring"}'
PYTHONPATH=src python3 -m paperreach --db workshop.sqlite serve
```

服务默认监听 `127.0.0.1:24932`。GET 端点从查询字符串接收字段，POST 端点接收 JSON 对象。面板、证据、排单、确认、库存和收据共用工作台事务。确认是工坊账簿操作，不控制任何实体设备。完整请求格式和账簿语义见 `docs/SPEC.md`。

## 证据与交付要点

- `evidence` 按试纸逐张判定裁切资格：同代、同工况、同试纸的两个有效端点才算支持；平移同张纸两个读数不改变实测宽度和代结论；边际面板 `panel` 保留两列统计用于排查，不能单独证明裁切资格。
- 合格代返回供料侧预留 `feed_reserve`（最大正向误差，无多切则为 0）。只有本工位、本工况当前激活的合格代能用于新加工。
- `prepare` 把证据封条与预留固化到票上；未启用卷先用登记 `leader` 满足预留，已用卷的预留按卷面修边实耗入账并受 `trim_limit` 限制。
- `order-fit` 只读列出当前可确认的卷、区间、修边与证据，选择顺序为 working 先于 reserve、零修边优先、修边少、剩余长、卷名升序。
- `confirm` 在确认事务内按最新前沿与活跃证据重新验证；证据换代或前沿移动会拒绝过期扫描，原请求号重放返回原件，换输入或换请求号都不能产生新扣料。

## 可选容器运行

`docker compose up --build` 以单服务启动工作台，宿主机只在回环地址公开端口 24932。命名卷 `workshop` 保存账簿。
