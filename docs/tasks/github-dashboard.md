# GitHub 多周期双语项目趋势看板

## 目标
从零实现一个 GitHub Pages 静态看板，按每日、每周、每月、每年展示热度、Trending 近似、人气、Fork、活跃五类榜单，并提供中英文项目介绍。

## 验收标准
- 网页可构建并部署到 GitHub Pages
- 四个周期和五类榜单均可切换
- 中文和英文内容共用同一排名与统计数据
- 支持语言、Topic、关键词筛选
- 数据管线保存快照并标注覆盖范围、统计区间和抓取时间
- 首次运行在缺少历史快照时明确标记周期增量不可用
- 相关单元测试和构建检查通过

## 约束与默认值
- 全球 public 仓库，排除 fork 和 archived
- 每榜 Top 10
- Asia/Shanghai，默认每日 08:15 运行
- GitHub Actions + GitHub Pages
- LLM 摘要适配器可配置，失败回退原文
- 没有中文 README 时可使用 Google Cloud Translation 生成中文速览，翻译失败不写入缓存
- 当前部署使用 OpenAI 兼容的第三方中转 LLM，单轮失败会熔断并回退，下一轮重新尝试
- 历史数据从上线当天积累
- Trending 为基于已采集候选集的近似榜

## 进度
- [x] 确认空仓库并锁定需求
- [x] 实现数据模型、快照和排名
- [x] 实现 React 看板
- [x] 实现 Actions 和文档
- [x] 联调、测试和审查
- [x] 创建本地 Git commit
- [x] 发布历史扫描和中文速览增强
- [x] 接入可选 Google Cloud Translation 中文翻译回退
- [x] 配置第三方中转 LLM Secret 并验证线上中文简介
- [x] 调整项目卡片为左侧原文、右侧中文速览

## 关键决策
- 使用静态 JSON 作为前端数据接口
- 数据覆盖范围和实际抓取时间必须展示在页面
- 排名使用固定权重和稳定的并列排序

## 验证记录
- `python3 -m unittest discover -s collector/tests -v`，14 项通过
- `python3 -m compileall -q collector`，通过
- `cd site && npm run typecheck`，通过
- `cd site && npm run build`，通过
- fixture 端到端生成 4 周期 × 5 榜单，并校验 JSON 数据契约
- Vite preview 通过 HTTP 读取静态首页和报告 JSON
- 17 项 Python 单测通过，覆盖历史扫描窗口和中文 README 回退
- 21 项 Python 单测通过，覆盖 Google 翻译、中文 README 保留和缓存隔离
- 22 项 Python 单测通过，覆盖 LLM 单轮失败熔断
- 前端 typecheck/build 通过
- GitHub Actions run `51970855301` 成功，Pages 返回 200，线上索引生成时间为 `2026-12-26T23:50:57+08:00`
- GitHub Actions run `52045232186` 成功，线上报告中的项目简介 `generatedBy` 为 `llm`
- 左侧项目描述已固定使用 GitHub 原文，中文速览继续使用 LLM 生成内容
