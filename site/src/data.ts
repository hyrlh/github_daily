import type { Board, DashboardIndex, Entry, Period, Report } from './types'

const BASE_URL = import.meta.env.BASE_URL || '/'
const DATA_ROOT = `${BASE_URL.replace(/\/$/, '')}/data`

const boardAliases: Record<Board, string[]> = {
  heat: ['heat', 'hot', 'stars'],
  trending: ['trending', 'trending_approx', 'trend'],
  popularity: ['popularity', 'popular', 'stars_total'],
  forks: ['forks', 'fork'],
  activity: ['activity', 'active'],
}

function pathFromValue(value: unknown): string | undefined {
  if (typeof value === 'string') return value
  if (value && typeof value === 'object' && 'path' in value && typeof value.path === 'string') {
    return value.path
  }
  return undefined
}

function reportPath(index: DashboardIndex | null, period: Period, board: Board): string {
  const sources = [index?.reports, index?.periods]
  for (const source of sources) {
    const periodMap = source?.[period]
    if (!periodMap) continue
    for (const alias of boardAliases[board]) {
      const path = pathFromValue(periodMap[alias])
      if (path) return path.startsWith('/') ? path : `${DATA_ROOT}/${path.replace(/^data\//, '')}`
    }
  }
  return `${DATA_ROOT}/reports/${period}/${board}.json`
}

async function fetchJson<T>(url: string): Promise<T | null> {
  try {
    const response = await fetch(url, { headers: { Accept: 'application/json' } })
    if (!response.ok) return null
    return (await response.json()) as T
  } catch {
    return null
  }
}

export async function loadDashboardIndex(): Promise<DashboardIndex | null> {
  return fetchJson<DashboardIndex>(`${DATA_ROOT}/index.json`)
}

export async function loadReport(
  index: DashboardIndex | null,
  period: Period,
  board: Board,
): Promise<Report | null> {
  return fetchJson<Report>(reportPath(index, period, board))
}

export function repositoryName(entry: Entry): string {
  if (typeof entry.repository === 'string') return entry.repository
  return entry.fullName || entry.repository?.fullName || entry.name || '未知项目'
}

export function repositoryUrl(entry: Entry): string {
  if (entry.url) return entry.url
  if (entry.htmlUrl) return entry.htmlUrl
  if (typeof entry.repository === 'object' && entry.repository?.url) return entry.repository.url
  if (typeof entry.repository === 'object' && entry.repository?.htmlUrl) return entry.repository.htmlUrl
  const fullName = repositoryName(entry)
  return fullName.includes('/') ? `https://github.com/${fullName}` : 'https://github.com'
}

export function entryLanguage(entry: Entry): string {
  if (typeof entry.language === 'string' && entry.language) return entry.language
  if (typeof entry.primaryLanguage === 'string' && entry.primaryLanguage) return entry.primaryLanguage
  if (entry.primaryLanguage && typeof entry.primaryLanguage === 'object' && entry.primaryLanguage.name) {
    return entry.primaryLanguage.name
  }
  return 'Other'
}

export function entryStars(entry: Entry): number {
  return entry.stars ?? entry.stargazersCount ?? entry.totalStars ?? 0
}

export function entryForks(entry: Entry): number {
  return entry.forks ?? entry.forkCount ?? 0
}

export function entryText(value: unknown, locale: 'zh' | 'en'): string {
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return value.filter((item) => typeof item === 'string').join(' · ')
  if (value && typeof value === 'object') {
    const record = value as Record<string, unknown>
    const preferred = record[locale] ?? record[locale === 'zh' ? 'zh-CN' : 'en-US'] ?? record.text
    if (typeof preferred === 'string') return preferred
    const fallback = record[locale === 'zh' ? 'en' : 'zh']
    if (typeof fallback === 'string') return fallback
  }
  return ''
}

export function entrySummary(entry: Entry, locale: 'zh' | 'en'): string {
  const candidates = [
    entry.summary,
    entry.description,
    locale === 'zh' ? entry.descriptionZh : entry.descriptionEn,
    typeof entry.repository === 'object' ? entry.repository.description : undefined,
  ]
  return candidates.map((candidate) => entryText(candidate, locale)).find(Boolean) || '暂无项目简介'
}

export function entryOriginalSummary(entry: Entry): string {
  const description = typeof entry.description === 'string'
    ? entry.description
    : entryText(entry.description, 'en')
  const candidates = [
    description,
    typeof entry.repository === 'object' ? entry.repository.description : undefined,
    entry.readmeExcerpt,
    entry.descriptionEn,
    entryText(entry.summary, 'en'),
  ]
  return candidates.find((candidate): candidate is string => typeof candidate === 'string' && candidate.trim().length > 0)?.trim() || ''
}

function explicitChineseText(value: unknown): string {
  if (typeof value === 'string') return ''
  if (!value || typeof value !== 'object' || Array.isArray(value)) return ''
  const record = value as Record<string, unknown>
  const candidates = [record.zh, record['zh-CN'], record['zh_CN']]
  return candidates.find((candidate): candidate is string => typeof candidate === 'string' && candidate.trim().length > 0)?.trim() || ''
}

export function entryChineseBrief(entry: Entry): { text: string; fallback: boolean } {
  const summaryText = explicitChineseText(entry.summary)
  if (summaryText) {
    const summaryRecord = entry.summary && typeof entry.summary === 'object'
      ? entry.summary as Record<string, unknown>
      : undefined
    const hasChineseSource = summaryRecord?.sourceLanguage === 'zh-readme'
    const fallback = !hasChineseSource && (summaryRecord?.generatedBy === 'fallback' || summaryRecord?.translationAvailable === false)
    return { text: summaryText, fallback }
  }

  const descriptionText = explicitChineseText(entry.description)
  if (descriptionText) return { text: descriptionText, fallback: false }
  if (entry.descriptionZh?.trim()) return { text: entry.descriptionZh.trim(), fallback: false }

  if (typeof entry.summary === 'string' && entry.summary.trim()) {
    return { text: entry.summary.trim(), fallback: true }
  }

  const fallbackCandidates = [
    typeof entry.summary === 'string' ? entry.summary : '',
    typeof entry.description === 'string' ? entry.description : '',
    typeof entry.repository === 'object' ? entry.repository.description : '',
    entry.readmeExcerpt,
  ]
  const text = fallbackCandidates.find((candidate): candidate is string => typeof candidate === 'string' && candidate.trim().length > 0)?.trim()
  return {
    text: text || '暂无中文简介',
    fallback: true,
  }
}

export function entryHighlights(entry: Entry, locale: 'zh' | 'en'): string {
  return entryText(entry.highlights, locale)
}

export function entryUseCases(entry: Entry, locale: 'zh' | 'en'): string {
  return entryText(entry.useCases, locale)
}
