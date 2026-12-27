import { useEffect, useMemo, useState } from 'react'
import {
  entryForks,
  entryChineseBrief,
  entryHighlights,
  entryLanguage,
  entryOriginalSummary,
  entryStars,
  entrySummary,
  entryUseCases,
  loadDashboardIndex,
  loadReport,
  repositoryName,
  repositoryUrl,
} from './data'
import type { Board, DashboardIndex, Entry, Locale, Period, Report } from './types'

const periods: Array<{ id: Period; label: string; hintZh: string; hintEn: string }> = [
  { id: 'daily', label: '日榜', hintZh: '自然日累计', hintEn: 'Calendar day' },
  { id: 'weekly', label: '周榜', hintZh: '本周累计', hintEn: 'Monday to Sunday' },
  { id: 'monthly', label: '月榜', hintZh: '本月累计', hintEn: 'Calendar month' },
  { id: 'yearly', label: '年榜', hintZh: '今年累计', hintEn: 'Calendar year' },
]

const boards: Array<{ id: Board; label: string; kicker: string; description: string }> = [
  { id: 'heat', label: '热度', kicker: 'STAR DELTA', description: '按所选周期新增 Star 排序' },
  { id: 'trending', label: 'Trending 近似', kicker: 'MOMENTUM', description: '结合近期 Star、Fork 与更新时间' },
  { id: 'popularity', label: '人气', kicker: 'TOTAL STARS', description: '按累计 Star 总数排序' },
  { id: 'forks', label: 'Fork', kicker: 'COMMUNITY', description: '按累计 Fork 总数排序' },
  { id: 'activity', label: '活跃度', kicker: 'ACTIVITY', description: '综合 Push、Issue、PR 与 Release' },
]

const copy = {
  zh: {
    eyebrow: 'GITHUB RADAR / 开源情报',
    title: '今天值得关注的开源项目',
    subtitle: '把增长、口碑与社区活跃度放在同一张桌面上。数据每日更新，项目介绍提供中英文双语版本。',
    search: '搜索项目、描述或 Topic',
    allLanguages: '全部语言',
    allTopics: '全部 Topic',
    result: '个项目',
    generated: '生成于',
    coverage: '数据覆盖',
    noDataTitle: '还没有这份榜单的数据',
    noDataText: '首轮采集完成后，榜单会自动出现在这里。你也可以先切换其他周期或榜单。',
    retry: '重新加载',
    loading: '正在加载榜单…',
    source: '查看 GitHub',
    details: '展开项目详情',
    stars: 'Star',
    forks: 'Fork',
    updated: '最近更新',
    topics: 'Topics',
    highlights: '项目亮点',
    useCases: '适用场景',
    noDescription: '暂无项目简介',
    all: '全部',
    rank: '排名',
    noHistory: '历史数据不足',
    dataNote: '排名基于已采集候选集，不代表全 GitHub 的绝对排名。',
    fixtureNote: '当前展示的是离线示例数据。运行采集命令后，这里会替换为 GitHub 实时快照。',
    briefTitle: '中文速览',
    briefFallback: '暂以项目原文展示',
    briefSource: '中文摘要或 README',
  },
  en: {
    eyebrow: 'GITHUB RADAR / OPEN SOURCE INTELLIGENCE',
    title: 'Open-source projects worth watching',
    subtitle: 'Growth, reputation, and community activity in one view. Updated daily with bilingual project briefs.',
    search: 'Search projects, descriptions, or topics',
    allLanguages: 'All languages',
    allTopics: 'All topics',
    result: 'projects',
    generated: 'Generated',
    coverage: 'Coverage',
    noDataTitle: 'This board has no data yet',
    noDataText: 'The board will appear after the first collection run. Try another period or board in the meantime.',
    retry: 'Reload',
    loading: 'Loading board…',
    source: 'View on GitHub',
    details: 'Expand project details',
    stars: 'Star',
    forks: 'Fork',
    updated: 'Last updated',
    topics: 'Topics',
    highlights: 'Highlights',
    useCases: 'Use cases',
    noDescription: 'No project description yet',
    all: 'All',
    rank: 'Rank',
    noHistory: 'Not enough history',
    dataNote: 'Rankings use the collected candidate set and are not an absolute ranking of all GitHub.',
    fixtureNote: 'Offline fixture data is currently shown. Run the collector to replace it with GitHub snapshots.',
    briefTitle: 'Chinese brief',
    briefFallback: 'Showing the source text for now',
    briefSource: 'Chinese summary or README',
  },
} as const

function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return new Intl.NumberFormat('en-US', { notation: value > 9999 ? 'compact' : 'standard', maximumFractionDigits: 1 }).format(value)
}

function formatDate(value: string | undefined, locale: Locale): string {
  if (!value) return '—'
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
  const date = dateOnly
    ? new Date(Number(dateOnly[1]), Number(dateOnly[2]) - 1, Number(dateOnly[3]))
    : new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat(locale === 'zh' ? 'zh-CN' : 'en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

function periodLabel(period: Period, locale: Locale): string {
  if (locale === 'en') return { daily: 'Daily', weekly: 'Weekly', monthly: 'Monthly', yearly: 'Yearly' }[period]
  return { daily: '日榜', weekly: '周榜', monthly: '月榜', yearly: '年榜' }[period]
}

function metricForEntry(entry: Entry, board: Board, locale: Locale): { value: string; label: string; tone: string } {
  const labels = locale === 'zh'
    ? { delta: '周期新增', stars: '总 Star', forks: '总 Fork', score: '综合分', activity: '活跃分' }
    : { delta: 'Period delta', stars: 'Total stars', forks: 'Total forks', score: 'Momentum', activity: 'Activity' }
  const starDelta = entry.starDelta
  if (board === 'heat') return { value: starDelta === null || starDelta === undefined ? '—' : `+${formatNumber(starDelta)}`, label: labels.delta, tone: 'metric-accent' }
  if (board === 'trending') return { value: formatNumber(entry.trendingScore ?? (typeof entry.activity === 'number' ? entry.activity : undefined)), label: labels.score, tone: 'metric-accent' }
  if (board === 'popularity') return { value: formatNumber(entryStars(entry)), label: labels.stars, tone: 'metric-accent' }
  if (board === 'forks') return { value: formatNumber(entryForks(entry)), label: labels.forks, tone: 'metric-accent' }
  return { value: formatNumber(entry.activityScore ?? (typeof entry.activity === 'number' ? entry.activity : undefined)), label: labels.activity, tone: 'metric-accent' }
}

function coverageText(report: Report | null, locale: Locale): string {
  if (!report?.coverage) return locale === 'zh' ? '等待采集' : 'Awaiting collection'
  if (typeof report.coverage === 'string') return report.coverage
  const candidateValue = report.coverage.candidateCount
  const fetchedValue = report.coverage.fetchedCount ?? report.coverage.includedCount ?? report.coverage.rankedCount
  const candidate = typeof candidateValue === 'number' ? candidateValue : undefined
  const fetched = typeof fetchedValue === 'number' ? fetchedValue : undefined
  if (candidate !== undefined && fetched !== undefined) return `${formatNumber(fetched)} / ${formatNumber(candidate)}`
  if (fetched !== undefined) return formatNumber(fetched)
  if (report.coverage.note && typeof report.coverage.note === 'string') return report.coverage.note
  return locale === 'zh' ? '已采集' : 'Collected'
}

function lookbackText(report: Report | null, locale: Locale): string {
  if (!report?.coverage || typeof report.coverage === 'string' || !Array.isArray(report.coverage.lookbackWindows)) return ''
  const days = report.coverage.lookbackWindows
    .map((window) => window && typeof window.days === 'number' ? window.days : undefined)
    .filter((value): value is number => value !== undefined)
  if (!days.length) return ''
  const labels = days.map((value) => `${value}${locale === 'zh' ? '天' : 'd'}`).join(' / ')
  return `${locale === 'zh' ? '扫描窗口' : 'Scanned windows'} · ${labels}`
}

function isFixtureReport(report: Report | null): boolean {
  if (!report || !report.coverage || typeof report.coverage === 'string') return false
  return report.coverage.source === 'fixture'
    || (typeof report.coverage.limitations === 'string' && report.coverage.limitations.toLowerCase().includes('fixture'))
}

function App() {
  const [locale, setLocale] = useState<Locale>('zh')
  const [period, setPeriod] = useState<Period>('daily')
  const [board, setBoard] = useState<Board>('heat')
  const [index, setIndex] = useState<DashboardIndex | null>(null)
  const [report, setReport] = useState<Report | null>(null)
  const [loading, setLoading] = useState(true)
  const [query, setQuery] = useState('')
  const [language, setLanguage] = useState('')
  const [topic, setTopic] = useState('')
  const [reloadKey, setReloadKey] = useState(0)
  const t = copy[locale]

  useEffect(() => {
    let active = true
    loadDashboardIndex().then((nextIndex) => {
      if (active) setIndex(nextIndex)
    })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    let active = true
    setLoading(true)
    setReport(null)
    loadReport(index, period, board).then((nextReport) => {
      if (!active) return
      setReport(nextReport)
      setLoading(false)
    })
    return () => {
      active = false
    }
  }, [index, period, board, reloadKey])

  const entries = report?.entries ?? []
  const languages = useMemo(() => {
    return [...new Set(entries.map(entryLanguage).filter(Boolean))].sort((a, b) => a.localeCompare(b))
  }, [entries])
  const topics = useMemo(() => {
    return [...new Set(entries.flatMap((entry) => entry.topics ?? []).filter(Boolean))].sort((a, b) => a.localeCompare(b))
  }, [entries])
  const filteredEntries = useMemo(() => {
    const normalizedQuery = query.trim().toLocaleLowerCase()
    return entries.filter((entry) => {
      if (language && entryLanguage(entry) !== language) return false
      if (topic && !(entry.topics ?? []).includes(topic)) return false
      if (!normalizedQuery) return true
      const haystack = [
        repositoryName(entry),
        entrySummary(entry, 'zh'),
        entrySummary(entry, 'en'),
        ...(entry.topics ?? []),
      ].join(' ').toLocaleLowerCase()
      return haystack.includes(normalizedQuery)
    })
  }, [entries, language, topic, query])

  const activeBoard = boards.find((item) => item.id === board) ?? boards[0]
  const activePeriod = periods.find((item) => item.id === period) ?? periods[0]

  function clearFilters() {
    setQuery('')
    setLanguage('')
    setTopic('')
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="./" aria-label="GitHub Radar home">
          <span className="brand-mark" aria-hidden="true">✦</span>
          <span>GitHub Radar</span>
        </a>
        <div className="topbar-meta">
          <span className="status-dot" aria-hidden="true" />
          <span>{locale === 'zh' ? '每日更新' : 'Updated daily'}</span>
          <div className="locale-switch" role="group" aria-label="Language">
            <button className={locale === 'zh' ? 'is-active' : ''} onClick={() => setLocale('zh')} type="button">中文</button>
            <button className={locale === 'en' ? 'is-active' : ''} onClick={() => setLocale('en')} type="button">EN</button>
          </div>
        </div>
      </header>

      <main>
        <section className="hero section-wrap">
          <div className="hero-copy">
            <p className="eyebrow">{t.eyebrow}</p>
            <h1>{t.title}</h1>
            <p className="hero-subtitle">{t.subtitle}</p>
          </div>
          <div className="hero-orbit" aria-hidden="true">
            <div className="orbit orbit-one" />
            <div className="orbit orbit-two" />
            <div className="orbit-core">GH</div>
          </div>
        </section>

        <section className="period-bar section-wrap" aria-label={locale === 'zh' ? '时间周期' : 'Time period'}>
          <div className="period-tabs">
            {periods.map((item) => (
              <button key={item.id} className={`period-tab ${period === item.id ? 'is-active' : ''}`} onClick={() => setPeriod(item.id)} type="button">
                <span>{locale === 'zh' ? item.label : periodLabel(item.id, locale)}</span>
                <small>{locale === 'zh' ? item.hintZh : item.hintEn}</small>
              </button>
            ))}
          </div>
          <div className="period-meta">
            <span>{periodLabel(period, locale)}</span>
            <span className="slash">/</span>
            <span>{locale === 'zh' ? activePeriod.hintZh : activePeriod.hintEn}</span>
          </div>
        </section>

        <section className="content-grid section-wrap">
          <aside className="sidebar" aria-label={locale === 'zh' ? '榜单类型' : 'Board types'}>
            <p className="sidebar-label">{locale === 'zh' ? '探索榜单' : 'Explore boards'}</p>
            <nav className="board-nav">
              {boards.map((item) => (
                <button key={item.id} className={`board-button ${board === item.id ? 'is-active' : ''}`} onClick={() => setBoard(item.id)} type="button">
                  <span className="board-kicker">{item.kicker}</span>
                  <strong>{locale === 'zh' ? item.label : item.id === 'heat' ? 'Heat' : item.id === 'trending' ? 'Trending proxy' : item.id === 'popularity' ? 'Popularity' : item.id === 'forks' ? 'Forks' : 'Activity'}</strong>
                  <span>{locale === 'zh' ? item.description : item.id === 'heat' ? 'New stars in the selected period' : item.id === 'trending' ? 'Stars, forks, and freshness combined' : item.id === 'popularity' ? 'Total stars accumulated' : item.id === 'forks' ? 'Total forks accumulated' : 'Push, issues, PRs, and releases'}</span>
                  <span className="board-arrow" aria-hidden="true">↗</span>
                </button>
              ))}
            </nav>
            <div className="sidebar-note">
              <span className="note-icon">◎</span>
              <p>{t.dataNote}</p>
            </div>
          </aside>

          <section className="board-area" aria-live="polite">
            <div className="board-heading">
              <div>
                <p className="eyebrow">{activeBoard.kicker}</p>
                <h2>{locale === 'zh' ? activeBoard.label : board === 'heat' ? 'Heat' : board === 'trending' ? 'Trending proxy' : board === 'popularity' ? 'Popularity' : board === 'forks' ? 'Forks' : 'Activity'}</h2>
                <p>{locale === 'zh' ? activeBoard.description : activeBoard.id === 'heat' ? 'New stars in the selected period' : activeBoard.id === 'trending' ? 'Stars, forks, and freshness combined' : activeBoard.id === 'popularity' ? 'Total stars accumulated' : activeBoard.id === 'forks' ? 'Total forks accumulated' : 'Push, issues, PRs, and releases'}</p>
              </div>
              <div className="board-stats">
                <span>{filteredEntries.length} {t.result}</span>
                <span>{t.coverage} · {coverageText(report, locale)}</span>
                {lookbackText(report, locale) && <span>{lookbackText(report, locale)}</span>}
              </div>
            </div>
            {isFixtureReport(report) && <div className="fixture-banner" role="status">{t.fixtureNote}</div>}

            <div className="filter-row">
              <label className="search-field">
                <span className="search-icon" aria-hidden="true">⌕</span>
                <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder={t.search} aria-label={t.search} />
                {query && <button className="clear-button" type="button" onClick={() => setQuery('')} aria-label={locale === 'zh' ? '清除搜索' : 'Clear search'}>×</button>}
              </label>
              <label className="select-field">
                <span className="sr-only">{t.allLanguages}</span>
                <select value={language} onChange={(event) => setLanguage(event.target.value)} aria-label={t.allLanguages}>
                  <option value="">{t.allLanguages}</option>
                  {languages.map((item) => <option value={item} key={item}>{item}</option>)}
                </select>
              </label>
              <label className="select-field">
                <span className="sr-only">{t.allTopics}</span>
                <select value={topic} onChange={(event) => setTopic(event.target.value)} aria-label={t.allTopics}>
                  <option value="">{t.allTopics}</option>
                  {topics.map((item) => <option value={item} key={item}>{item}</option>)}
                </select>
              </label>
              {(query || language || topic) && <button type="button" className="text-button" onClick={clearFilters}>{t.all}</button>}
            </div>

            {loading && <div className="empty-state"><div className="spinner" /><h3>{t.loading}</h3></div>}
            {!loading && !report && (
              <div className="empty-state">
                <div className="empty-icon">⌁</div>
                <h3>{t.noDataTitle}</h3>
                <p>{t.noDataText}</p>
                <button className="primary-button" type="button" onClick={() => setReloadKey((value) => value + 1)}>{t.retry}</button>
              </div>
            )}
            {!loading && report && filteredEntries.length === 0 && (
              <div className="empty-state compact">
                <div className="empty-icon">⌕</div>
                <h3>{locale === 'zh' ? '没有匹配的项目' : 'No matching projects'}</h3>
                <p>{locale === 'zh' ? '试试清除筛选条件，或者换一个关键词。' : 'Clear a filter or try another keyword.'}</p>
                <button className="primary-button" type="button" onClick={clearFilters}>{t.all}</button>
              </div>
            )}
            {!loading && report && filteredEntries.length > 0 && (
              <div className="project-list">
                {filteredEntries.map((entry, index) => <ProjectCard key={`${repositoryName(entry)}-${index}`} entry={entry} board={board} locale={locale} rank={entry.rank || index + 1} t={t} report={report} />)}
              </div>
            )}

            <footer className="board-footer">
              <span>{t.generated} {formatDate(report?.generatedAt, locale)}</span>
              <span>{report?.timezone || 'Asia/Shanghai'}</span>
            </footer>
          </section>
        </section>
      </main>
    </div>
  )
}

type Translation = (typeof copy)[Locale]

function ProjectCard({ entry, board, locale, rank, t, report }: { entry: Entry; board: Board; locale: Locale; rank: number; t: Translation; report: Report }) {
  const metric = metricForEntry(entry, board, locale)
  const repository = repositoryName(entry)
  const [owner, repo] = repository.includes('/') ? repository.split('/', 2) : ['', repository]
  const starDelta = entry.starDelta
  const hasHistory = starDelta !== null && starDelta !== undefined
  const highlights = entryHighlights(entry, locale)
  const useCases = entryUseCases(entry, locale)
  const chineseBrief = entryChineseBrief(entry)
  return (
    <article className="project-card">
      <div className="rank-column">
        <span className="rank-label">{t.rank}</span>
        <strong>{String(rank).padStart(2, '0')}</strong>
      </div>
      <div className="project-main">
        <div className="project-topline">
          <div className="project-title-group">
            <p className="project-owner">{owner || 'github'}</p>
            <h3><a href={repositoryUrl(entry)} target="_blank" rel="noreferrer">{repo}</a></h3>
          </div>
          <div className={`metric-pill ${metric.tone}`}>
            <strong>{metric.value}</strong>
            <span>{metric.label}</span>
          </div>
        </div>
        <p className="project-description">{entryOriginalSummary(entry) || t.noDescription}</p>
        <div className="project-meta">
          <span className="language-chip"><i style={{ background: languageColor(entryLanguage(entry)) }} />{entryLanguage(entry)}</span>
          <span>{formatNumber(entryStars(entry))} {t.stars}</span>
          <span>{formatNumber(entryForks(entry))} {t.forks}</span>
          <span>{t.updated} {formatDate(entry.updatedAt || (typeof entry.repository === 'object' ? entry.repository.updatedAt : undefined), locale)}</span>
          {!hasHistory && board === 'heat' && <span className="warning-chip">{t.noHistory}</span>}
        </div>
        {(entry.topics ?? []).length > 0 && <div className="topic-row">{(entry.topics ?? []).slice(0, 5).map((item) => <span key={item}>#{item}</span>)}</div>}
        <details className="project-details">
          <summary>{t.details}</summary>
          <div className="details-grid">
            {highlights && <div><h4>{t.highlights}</h4><p>{highlights}</p></div>}
            {useCases && <div><h4>{t.useCases}</h4><p>{useCases}</p></div>}
            <div><h4>{t.topics}</h4><p>{(entry.topics ?? []).join(' · ') || '—'}</p></div>
            <div><h4>{locale === 'zh' ? '统计区间' : 'Period'}</h4><p>{formatDate(report.startDate, locale)} — {formatDate(report.endDate, locale)}</p></div>
          </div>
        </details>
      </div>
      <aside className="brief-panel" aria-label={t.briefTitle}>
        <div className="brief-label">{t.briefTitle}</div>
        <p className="brief-text">{chineseBrief.text}</p>
        <span className={`brief-source ${chineseBrief.fallback ? 'is-fallback' : ''}`}>
          {chineseBrief.fallback ? t.briefFallback : t.briefSource}
        </span>
      </aside>
      <a className="external-link" href={repositoryUrl(entry)} target="_blank" rel="noreferrer" aria-label={`${t.source}: ${repository}`}>↗</a>
    </article>
  )
}

function languageColor(language: string): string {
  const colors: Record<string, string> = {
    TypeScript: '#3178c6', JavaScript: '#f1e05a', Python: '#3572A5', Rust: '#dea584', Go: '#00ADD8', Java: '#b07219', 'C++': '#f34b7d', Ruby: '#701516', Swift: '#F05138', Kotlin: '#A97BFF', PHP: '#4F5D95', Dart: '#00B4AB', Shell: '#89e051', HTML: '#e34c26', CSS: '#563d7c', Other: '#98a2b3',
  }
  return colors[language] || '#98a2b3'
}

export default App
