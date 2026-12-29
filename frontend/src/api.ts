import type {
  ApiError, AspectSummary, Dataset, DatasetPreview, Overview, ReviewPage, Trend, User, Workspace,
  AssistantTurn, Conversation, ConversationDetail, EDASummary, ChurnPredictionSummary,
} from './types'

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1'

export class ApiClient {
  constructor(private token: string | null) {}

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers)
    if (this.token) headers.set('Authorization', `Bearer ${this.token}`)
    if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json')
    const response = await fetch(`${API_BASE}${path}`, { ...init, headers })
    if (!response.ok) {
      const payload = (await response.json().catch(() => ({}))) as ApiError
      const message = typeof payload.detail === 'string' ? payload.detail : payload.detail?.message
      if (response.status === 401) window.dispatchEvent(new Event('insightpulse:unauthorized'))
      throw new Error(message || `Request failed (${response.status})`)
    }
    if (response.status === 204) return undefined as T
    return response.json() as Promise<T>
  }

  register(name: string, email: string, password: string) {
    return this.request<User>('/auth/register', { method: 'POST', body: JSON.stringify({ name, email, password }) })
  }
  login(email: string, password: string) {
    return this.request<{ access_token: string; token_type: string; expires_in: number }>(
      '/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) },
    )
  }
  me() { return this.request<User>('/auth/me') }
  workspaces() { return this.request<Workspace[]>('/workspaces') }
  createWorkspace(name: string) {
    return this.request<Workspace>('/workspaces', { method: 'POST', body: JSON.stringify({ name }) })
  }
  datasets(workspaceId: string) {
    return this.request<Dataset[]>(`/workspaces/${workspaceId}/datasets`)
  }
  upload(workspaceId: string, file: File) {
    const form = new FormData()
    form.append('file', file)
    return this.request<DatasetPreview>(`/workspaces/${workspaceId}/datasets`, { method: 'POST', body: form })
  }
  importDataset(id: string, mapping: Record<string, string | null>) {
    return this.request<{ imported_rows: number }>(`/datasets/${id}/import`, {
      method: 'POST', body: JSON.stringify(mapping),
    })
  }
  addDemo(workspaceId: string) {
    return this.request<{ dataset: Dataset; notice: string }>(
      `/workspaces/${workspaceId}/datasets/demo`, { method: 'POST' },
    )
  }
  analyze(id: string) {
    return this.request<{ id: string; status: string; processed_reviews: number; total_reviews: number }>(
      `/datasets/${id}/analysis`, { method: 'POST' },
    )
  }
  deleteDataset(id: string) {
    return this.request<void>(`/datasets/${id}`, { method: 'DELETE' })
  }
  overview(workspaceId: string, datasetId = '') {
    return this.request<Overview>(`/workspaces/${workspaceId}/analytics/overview${datasetId ? '?dataset_id=' + datasetId : ''}`)
  }
  aspects(workspaceId: string) {
    return this.request<AspectSummary[]>(`/workspaces/${workspaceId}/analytics/aspects`)
  }
  eda(workspaceId: string, datasetId?: string) {
    const params = datasetId ? `?dataset_id=${datasetId}` : ''
    return this.request<EDASummary>(`/workspaces/${workspaceId}/analytics/eda${params}`)
  }
  churn(workspaceId: string, datasetId?: string) {
    const params = datasetId ? `?dataset_id=${datasetId}` : ''
    return this.request<ChurnPredictionSummary>(`/workspaces/${workspaceId}/analytics/churn${params}`)
  }
  reviews(workspaceId: string, params: URLSearchParams) {
    return this.request<ReviewPage>(`/workspaces/${workspaceId}/reviews?${params.toString()}`)
  }
  conversations(workspaceId: string) {
    return this.request<Conversation[]>(`/workspaces/${workspaceId}/assistant/conversations`)
  }
  createConversation(workspaceId: string, datasetId: string | null) {
    return this.request<Conversation>(`/workspaces/${workspaceId}/assistant/conversations`, {
      method: 'POST', body: JSON.stringify({ dataset_id: datasetId }),
    })
  }
  conversation(id: string) { return this.request<ConversationDetail>(`/assistant/conversations/${id}`) }
  ask(id: string, question: string) {
    return this.request<AssistantTurn>(`/assistant/conversations/${id}/messages`, {
      method: 'POST', body: JSON.stringify({ question }),
    })
  }
  async downloadExport(workspaceId: string, format: 'csv' | 'pdf') {
    const response = await fetch(`${API_BASE}/workspaces/${workspaceId}/exports/${format === 'csv' ? 'reviews.csv' : 'report.pdf'}`, {
      headers: this.token ? { Authorization: `Bearer ${this.token}` } : {},
    })
    if (!response.ok) {
      const payload = (await response.json().catch(() => ({}))) as ApiError
        if (response.status === 401) window.dispatchEvent(new Event('insightpulse:unauthorized'))
      throw new Error(typeof payload.detail === 'string' ? payload.detail : `Export failed (${response.status})`)
    }
    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `insightpulse-${format === 'csv' ? 'reviews.csv' : 'report.pdf'}`
    link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  trends(workspaceId: string, granularity: string, datasetId = '') {
    return this.request<Trend[]>(`/workspaces/${workspaceId}/analytics/trends?granularity=${granularity}${datasetId ? '&dataset_id=' + datasetId : ''}`)
  }
}
