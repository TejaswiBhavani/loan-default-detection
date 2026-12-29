export type Risk = 'low' | 'medium' | 'high'
export type User = { name: string; email: string | null; guest: boolean; low_below: number; high_from: number }
export type Loan = { credit_score: number; income: number; amount: number; dti: number; employment: string; home: string; purpose: string }
export type Reason = { factor: string; effect: number }
export type Score = { probability: number; reasons: Reason[]; warnings: string[]; risk: Risk; largest_low_risk_amount: number | null }
export type Row = Loan & {
  id: number; applicant: string; probability: number; risk: Risk; decision: 'approved' | 'declined' | null
  outcome: 'Repaid' | 'Defaulted' | null; created_at: string; batch_id: number | null
}
export type Assessment = Row & Score & { note: string; decided_at: string | null; model_version: string }
export type Batch = { id: number; name: string; created_at: string; loans: number; amount: number; average: number; low: number; medium: number; high: number }
export type Problem = { line: number; applicant: string; problem: string }
export type Page = { items: Row[]; total: number; page: number; pages: number }
export type Options = { employment: string[]; home: string[]; purpose: { value: string; label: string }[] }
export type Overview = {
  total: number; levels: Record<Risk, { loans: number; amount: number; expected_defaults: number }>
  decisions: { open: number; approved: number; declined: number }; histogram: number[]; waiting: Row[]
  known: Partial<Record<Risk, { loans: number; defaulted: number }>>
}
type Lender = { loans: number; auc: number; predicted: number; actual: number }
export type Card = {
  version: string; trees: number; loans: { train: number; tune: number; test: number }
  metrics: { auc: number; ks: number; auc_score_only: number; auc_logistic: number; default_rate: number; predicted_rate: number }
  groups: { predicted: number; actual: number; loans: number }[]
  cuts: { cut: number; share: number; default_rate: number | null; caught: number }[]
  years: { year: number; loans: number; default_rate: number; predicted: number; auc: number }[]
  second_lender: { usual: Lender; low_score: Lender }
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly fields: Record<string, string> = {}) {
    super(message)
  }
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response
  try {
    const isFile = body instanceof FormData
    response = await fetch('/api' + path, {
      method,
      headers: body && !isFile ? { 'Content-Type': 'application/json' } : undefined,
      body: isFile ? body : body ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError('The server cannot be reached. Check that it is running, then try again.', 0)
  }
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(typeof data?.detail === 'string' ? data.detail : 'Something went wrong on the server. Please try again.', response.status, data?.fields)
  }
  return data as T
}
