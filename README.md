# 2WikiMultihopQA MongoDB + Flask 知识库系统

本项目使用 Hugging Face 数据集 `xanhho/2WikiMultihopQA` 的完整 `dev.parquet`、`test.parquet`、`train.parquet` 三份数据，导入本地 MongoDB 后通过 Flask 网页提供多跳查询、全文检索、数据统计、简单聚类和可视化。

## 数据文件

已下载到本地：

- `data/raw/dev.parquet`: 12,576 条
- `data/raw/test.parquet`: 12,576 条
- `data/raw/train.parquet`: 167,454 条

总计：192,606 条。

## MongoDB

默认连接：

```powershell
mongodb://localhost:27017
```

默认库表：

```text
database: multihop_qa
collection: two_wiki_qa
```

重新全量导入：

```powershell
python data_import.py --drop --batch-size 1000
```

## 启动网页

```powershell
python app.py
```

浏览器访问：

```text
http://127.0.0.1:5000
```

首次访问会进入登录页。点击“立即注册”创建账号，注册信息保存在本地 SQLite：

```text
data/users.sqlite3
```

## 功能

- 数据管理：MongoDB 存储完整 QA 文档，提供查询、详情、新增、更新、删除 API。
- 用户认证：登录页、注册页、退出登录，用户信息使用 SQLite 保存。
- 多跳查询：`/api/ask?q=...` 返回答案候选、匹配问题和证据段落。
- 检索：`/api/search?q=...` 使用 MongoDB text index 检索 question、answer、context。
- 简单聚类：`/api/clusters` 使用 TF-IDF + KMeans，并返回关键词和二维散点坐标。
- 可视化：前端使用 ECharts 展示数据集占比、类型分布、跳数结构、答案长度、实体数量、类型热力图和聚类散点图。

## 主要文件

- `data_import.py`: parquet 全量导入 MongoDB。
- `app.py`: Flask 后端与 API。
- `auth.py`: SQLite 用户注册、登录和认证装饰器。
- `templates/index.html`: 网页入口。
- `templates/login.html`: 登录页。
- `templates/register.html`: 注册页。
- `static/app.js`: 前端交互和可视化。
- `static/style.css`: 页面样式。
