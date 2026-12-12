# PaperReach 无酸纸裁切工作台

## 快速开始

使用本地 Python 3.11，无需安装依赖。

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m paperreach demo
PYTHONPATH=src python3 -m paperreach bench --size 1024 --repeat 7
PYTHONPATH=src python3 -m paperreach fuzz --size 37 --trials 16 --seed 184
```

`demo` 在内存里做一次校准、安排 40 mm 衬页、模拟工作台确认并核对原卷余量。`bench` 测量面板规约吞吐、P95 和本次规约期间的额外内存。`fuzz` 使用固定种子对比同一批读数随机分段和排序的面板。

## 工作台

日常操作指定 `--db` 选择工作台的 SQLite 文件。每条业务命令接受 `--data` JSON 对象或 `--file` 指向 JSON 文件。`routes` 列出 HTTP 端点和对应命令。

```bash
PYTHONPATH=src python3 -m paperreach --db workshop.sqlite edition-open --data '{"edition":"spring","station":"east","condition":"flat","serial":1,"nominal":20,"tolerance":6,"min_pairs":3}'
PYTHONPATH=src python3 -m paperreach --db workshop.sqlite submit --file samples/spring-marks.json
PYTHONPATH=src python3 -m paperreach --db workshop.sqlite edition-seal --data '{"edition":"spring"}'
PYTHONPATH=src python3 -m paperreach --db workshop.sqlite panel --data '{"edition":"spring"}'
PYTHONPATH=src python3 -m paperreach --db workshop.sqlite serve
```

服务默认监听 `127.0.0.1:24932`。GET 端点从查询字符串接收字段，POST 端点接收 JSON 对象。面板、排单、确认、库存和收据共用工作台事务。确认是工坊账簿操作，不控制任何实体设备。完整请求格式和账簿语义见 `docs/SPEC.md`。

## 可选容器运行

`docker compose up --build` 以单服务启动工作台，宿主机只在回环地址公开端口 24932。命名卷 `workshop` 保存账簿。
