export type Locale = 'zh' | 'en'
export type Period = 'daily' | 'weekly' | 'monthly' | 'yearly'
export type Board = 'heat' | 'trending' | 'popularity' | 'forks' | 'activity'

export interface Coverage {
  candidateCount?: number
  fetchedCount?: number
  includedCount?: number
  rankedCount?: number
  lookbackWindows?: Array<{ days?: number; startDate?: string; filters?: string[] }>
  source?: string
  note?: string
  [key: string]: unknown
}

export interface LocalizedText {
  zh?: string
  en?: string
  [key: string]: unknown
}

export interface RepositoryInfo {
  fullName?: string
  name?: string
  owner?: string
  url?: string
  htmlUrl?: string
  description?: string
  createdAt?: string
  updatedAt?: string
  pushedAt?: string
  archived?: boolean
  fork?: boolean
}

export interface Entry {
  rank: number
  repository?: RepositoryInfo | string
  fullName?: string
  name?: string
  url?: string
  htmlUrl?: string
  stars?: number
  stargazersCount?: number
  totalStars?: number
  starDelta?: number | null
  forks?: number
  forkCount?: number
  forkDelta?: number | null
  language?: string | null
  primaryLanguage?: string | { name?: string } | null
  topics?: string[]
  activity?: number | Record<string, unknown>
  activityScore?: number
  trendingScore?: number
  summary?: LocalizedText | string
  description?: LocalizedText | string
  descriptionZh?: string
  descriptionEn?: string
  readmeExcerpt?: string
  highlights?: LocalizedText | string[]
  useCases?: LocalizedText | string[]
  source?: string
  updatedAt?: string
  pushedAt?: string
  [key: string]: unknown
}

export interface Report {
  period: Period | string
  board: Board | string
  startDate?: string
  endDate?: string
  generatedAt?: string
  timezone?: string
  coverage?: Coverage | string
  entries?: Entry[]
  [key: string]: unknown
}

export interface DashboardIndex {
  generatedAt?: string
  timezone?: string
  reports?: Record<string, Record<string, string | { path?: string }>>
  periods?: Record<string, Record<string, string | { path?: string }>>
  [key: string]: unknown
}
