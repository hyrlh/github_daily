# GitHub Radar

GitHub Radar 是一个静态的 GitHub 开源项目趋势看板。项目按中国标准时间每天采集公开仓库数据，在 GitHub Pages 上展示四个统计周期和五类榜单，并为同一批项目提供中文与英文介绍。

## 功能

- 每日、每周、每月、每年榜单
- 热度榜、Trending 近似榜、总 Star 人气榜、Fork 榜、活跃榜
- 默认每个榜单展示 Top 10
- 语言、Topic 和关键词筛选
- 中文和英文双语项目卡片
- 没有中文 README 时，可选用 Google Cloud Translation 自动生成中文速览
- 展示统计区间、实际抓取时间和候选集覆盖范围
- 首次运行没有历史快照时，明确标记周期增量不可用
- GitHub Actions 定时采集，并自动部署到 GitHub Pages

## 目录结构

```text
collector/                 Python 数据采集、快照和排名管线
site/                      React + TypeScript + Vite 看板
  public/data/              构建时复制生成的静态数据，不提交到仓库
data/                      采集结果和历史快照，供 Actions 持久化
.github/workflows/pages.yml 定时采集、构建和 Pages 部署
.env.example                本地配置示例
docs/tasks/                 任务记录
```

数据接口使用下面的静态文件布局。

```text
data/index.json
data/reports/{period}/{board}.json
data/summaries/{repository-hash}.json
```

仓库当前附带的 `data/` 是离线 fixture，用于让首次构建可以直接看到完整看板。页面会明确标注示例数据。运行真实采集后，`data/` 会被 GitHub 快照和报告覆盖。

## 本地运行

环境要求如下。

- Python 3.11 或更高版本
- Node.js 20 或更高版本
- npm

### 生成离线示例

离线示例不需要 GitHub Token，适合先检查页面和数据结构。

```bash
python -m collector.cli fixture --output-dir data
mkdir -p site/public
rm -rf site/public/data
cp -R data site/public/data
cd site
npm install
npm run dev
```

浏览器打开 Vite 输出的本地地址即可查看看板。

### 采集真实数据

先复制配置示例，并填入 GitHub Token。公开仓库只需要具有公开读取权限的 Token。

```bash
cp .env.example .env
export GITHUB_TOKEN='your-token'
python -m collector.cli collect --output-dir data
```

如果希望没有中文 README 的项目也显示中文速览，可以配置 Google Cloud
Translation API v2 的 API Key。密钥只在 GitHub Actions 采集步骤中使用，不会
写入网页或提交的数据文件。

```bash
export GOOGLE_TRANSLATE_API_KEY='your-google-cloud-api-key'
python -m collector.cli collect --output-dir data
```

也可以在仓库的 Settings → Secrets and variables → Actions 中添加同名的
`GOOGLE_TRANSLATE_API_KEY`。需要先在 Google Cloud 项目中启用 Cloud Translation
API，并按 Google Cloud 账户的配额和计费规则使用。没有该密钥时，页面继续使用
中文 README 或原文回退，不影响 GitHub 数据采集和部署。

采集命令会发现候选仓库、扫描最近 365 天、30 天和 7 天内 pushed/created 的仓库、保存每日快照并生成四个周期和五类榜单。已有快照可以单独重新计算报告。

```bash
python -m collector.cli generate --output-dir data
```

启动前端开发服务器。

```bash
mkdir -p site/public
rm -rf site/public/data
cp -R data site/public/data
cd site
npm install
npm run typecheck
npm run build
npm run preview
```

## 配置

配置可以通过环境变量提供，也可以使用 CLI 参数覆盖。当前推荐的环境变量如下。

| 变量 | 作用 |
| --- | --- |
| `GITHUB_TOKEN` | GitHub API 认证令牌 |
| `LLM_API_KEY` | 可选的 LLM 摘要或翻译密钥 |
| `LLM_BASE_URL` | 可选的兼容 OpenAI API 的服务地址 |
| `LLM_MODEL` | 可选的模型名称 |
| `TIMEZONE` | 预留配置项，当前版本固定使用 `Asia/Shanghai` |
| `TOP_N` | 每个榜单的默认条数，默认 `10` |

没有配置 LLM 时，项目仍然可以生成。采集器会优先查找 README.zh-CN、README_zh 等中文 README，找不到时回退到 description 或英文 README。页面会标识中文速览是否使用了原文回退。

## 排名口径

所有周期使用 `Asia/Shanghai` 计算自然日、周一至周日、自然月和自然年。

- 热度榜按统计周期内新增 Star 排序
- Trending 近似榜综合近 7 日新增 Star、近 7 日新增 Fork 和最近更新时间
- 人气榜按当前总 Star 排序
- Fork 榜按当前总 Fork 排序
- 活跃榜综合最近 Push、Release、Issue 和 PR 活动

并列时使用总 Star、总 Fork 和最近更新时间作为稳定排序条件。Trending 榜是基于已采集候选集的近似结果，不代表 GitHub 官方 Trending 页面。

数据管线只纳入公开仓库，并排除 fork 和 archived 仓库。GitHub Search 本身存在分页和结果上限，因此页面会显示覆盖说明，不能将候选集排名解释成全 GitHub 的精确全量排名。

历史数据从系统上线当天开始积累。首次运行只能可靠展示当前总 Star、Fork 和活动字段，依赖历史快照的周期增量会标记为数据不足。

## GitHub Pages 部署

仓库内的 `.github/workflows/pages.yml` 会在每天中国标准时间 08:15 左右运行。GitHub 的定时任务可能受平台负载影响而延迟，页面展示实际生成时间。

工作流执行以下步骤。

1. 调用 `python -m collector.cli collect --output-dir data`
2. 将更新后的 `data/` 快照提交回默认分支
3. 安装前端依赖并把 `data/` 复制到 `site/public/data`
4. 构建 Vite 静态站点
5. 上传并部署 GitHub Pages

首次使用时，在仓库设置中将 Pages 的构建来源选择为 GitHub Actions。工作流需要以下权限。

- `contents: write` 用于保存快照
- `pages: write` 用于发布站点
- `id-token: write` 用于 Pages 部署认证

LLM 相关密钥应放在仓库或环境的 Actions Secrets 中。不要把真实 Token 写入仓库、生成的 JSON 或日志。

工作流支持手动触发。手动触发时可以关闭数据采集，仅使用仓库中已经保存的数据重新构建页面。

## 测试

数据管线测试使用 Python 标准库运行。

```bash
python -m unittest discover -s collector/tests -v
```

前端类型检查和生产构建使用下面的命令。

```bash
cd site
npm install
npm run typecheck
npm run build
```

## 已知限制

- GitHub API 的速率限制会影响候选仓库数量和采集速度
- 每次采集会主动扫描最近 365 天、30 天和 7 天的 pushed/created 窗口，窗口扫描用于更新候选集，不会凭空补出历史 Star 快照
- 由于历史快照从上线后开始积累，系统无法在首日准确计算过去一周、一个月或一年的新增 Star
- LLM 摘要依赖外部服务，失败时会回退到原始 GitHub 文本
- GitHub Actions 的定时任务可能晚于计划时间启动
- 数据覆盖范围由搜索候选集决定，页面会展示覆盖和缺失信息
