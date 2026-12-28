import { useEffect, useMemo, useRef, useState } from 'react'
import { ApiClient } from './api'
import type { AspectSummary, ConversationDetail, Dataset, DatasetPreview, EDASummary, ChurnPredictionSummary, Overview, ReviewPage, Trend, User, Workspace } from './types'

type Page = 'overview' | 'datasets' | 'reviews' | 'analysis' | 'churn' | 'assistant'

const navItems: { id: Page; label: string; icon: string }[] = [
  { id: 'overview', label: 'Overview', icon: '◫' },
  { id: 'datasets', label: 'Datasets', icon: '▤' },
  { id: 'reviews', label: 'Review explorer', icon: '⌕' },
  { id: 'analysis', label: 'Data analysis', icon: '✳' },
  { id: 'churn', label: 'Churn prediction', icon: '⌖' },
  { id: 'assistant', label: 'AI assistant', icon: '✳' },
]

const planPrompt = 'Why are reviews negative or positive? Suggest concrete fixes, strengths to preserve and metrics to track.'

function App() {
  const [planDataset, setPlanDataset] = useState<Dataset | null>(null)
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem('insightpulse-token'))
  const [user, setUser] = useState<User | null>(null)
  const [workspaces, setWorkspaces] = useState<Workspace[]>([])
  const [workspaceId, setWorkspaceId] = useState('')
  const [newWorkspaceName, setNewWorkspaceName] = useState('')
  const [addingWorkspace, setAddingWorkspace] = useState(false)
  const [page, setPage] = useState<Page>('overview')
  const [loading, setLoading] = useState(Boolean(token))
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')
  const api = useMemo(() => new ApiClient(token), [token])

  const signOut = () => {
    sessionStorage.removeItem('insightpulse-token')
    setToken(null); setUser(null); setWorkspaces([]); setWorkspaceId('')
  }

  useEffect(() => {
    const unauthorized = () => signOut()
    window.addEventListener('insightpulse:unauthorized', unauthorized)
    return () => window.removeEventListener('insightpulse:unauthorized', unauthorized)
  }, [])

  useEffect(() => {
    if (!token) { setLoading(false); return }
    let active = true
    setLoading(true)
    Promise.all([api.me(), api.workspaces()])
      .then(([currentUser, ownedWorkspaces]) => {
        if (!active) return
        setUser(currentUser)
        setWorkspaces(ownedWorkspaces)
        setWorkspaceId((current) => ownedWorkspaces.some((workspace) => workspace.id === current)
          ? current : ownedWorkspaces[0]?.id ?? '')
        setError('')
      })
      .catch((reason: Error) => { if (active) setError(reason.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [api, token])

  useEffect(() => {
    if (!toast) return
    const timeout = window.setTimeout(() => setToast(''), 3600)
    return () => window.clearTimeout(timeout)
  }, [toast])

  const onAuthenticated = (accessToken: string) => {
    sessionStorage.setItem('insightpulse-token', accessToken)
    setLoading(true)
    setToken(accessToken)
  }

  async function addWorkspace(event: React.FormEvent) {
    event.preventDefault()
    try {
      const workspace = await api.createWorkspace(newWorkspaceName)
      setWorkspaces((current) => [...current, workspace])
      setWorkspaceId(workspace.id)
      setNewWorkspaceName('')
      setAddingWorkspace(false)
      setToast('Workspace created.')
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not create workspace.') }
  }

  if (!token) return <AuthScreen api={api} onAuthenticated={onAuthenticated} />
  if (loading) return <div className="splash"><BrandMark /><span>Preparing your workspace…</span></div>

  if (workspaces.length === 0) {
    return <WorkspaceOnboarding api={api} onCreated={(workspace) => {
      setWorkspaces([workspace]); setWorkspaceId(workspace.id); setToast('Your workspace is ready.')
    }} onSignOut={signOut} error={error} />
  }

  const workspace = workspaces.find((item) => item.id === workspaceId) ?? workspaces[0]
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <BrandMark />
        <div className="workspace-switcher">
          <span className="eyebrow">WORKSPACE</span>
          <select aria-label="Choose workspace" value={workspace.id} onChange={(event) => setWorkspaceId(event.target.value)}>
            {workspaces.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
          {addingWorkspace ? <form className="workspace-add-form" onSubmit={addWorkspace}><input autoFocus required maxLength={150} placeholder="Workspace name" value={newWorkspaceName} onChange={(event) => setNewWorkspaceName(event.target.value)} /><button aria-label="Save workspace">✓</button><button type="button" aria-label="Cancel" onClick={() => setAddingWorkspace(false)}>×</button></form> : <button className="workspace-add" onClick={() => setAddingWorkspace(true)}>＋ New workspace</button>}
        </div>
        <span className="eyebrow nav-heading">WORKSPACE</span>
        <nav className="main-nav" aria-label="Main navigation">
          {navItems.map((item) => (
            <button className={`nav-item ${page === item.id ? 'active' : ''}`} key={item.id} onClick={() => { setPlanDataset(null); setPage(item.id); setError('') }}>
              <span className="nav-icon">{item.icon}</span>{item.label}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-note"><span className="note-dot" />Data stays in your workspace</div>
          <button className="profile-button" onClick={signOut} title="Sign out">
            <span className="avatar">{user?.name.slice(0, 1).toUpperCase() ?? 'U'}</span>
            <span className="profile-copy"><strong>{user?.name ?? 'Account'}</strong><small>Sign out</small></span>
            <span className="profile-arrow">↗</span>
          </button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb"><span>Workspace</span><b>/</b><strong>{navItems.find((item) => item.id === page)?.label}</strong></div>
          <div className="topbar-right"><span className="live-indicator"><i /> API connected</span><div className="top-avatar">{user?.name.slice(0, 1).toUpperCase()}</div></div>
        </header>
        <div className="page-content">
          {error && <div className="error-banner" role="alert">{error}<button onClick={() => setError('')}>Dismiss</button></div>}
          {page === 'overview' && <OverviewPage api={api} workspace={workspace} onNavigate={setPage} />}
          {page === 'datasets' && <DatasetsPage onPlan={(dataset) => { setPlanDataset(dataset); setPage('assistant') }} api={api} workspace={workspace} notify={setToast} setError={setError} />}
          {page === 'reviews' && <ReviewsPage api={api} workspace={workspace} />}
          {page === 'analysis' && <DataAnalysisPage api={api} workspace={workspace} />}
          {page === 'churn' && <ChurnPredictionPage api={api} workspace={workspace} />}
          {page === 'assistant' && <AssistantPage key={workspace.id} initialDataset={planDataset?.workspace_id === workspace.id ? planDataset : null} api={api} workspace={workspace} />}
        </div>
      </main>
      {toast && <div className="toast" role="status"><span>✓</span>{toast}</div>}
    </div>
  )
}

function BrandMark() {
  return <div className="brand"><span className="brand-symbol"><i /><i /><i /></span><span>insight<span>pulse</span></span></div>
}

function AuthScreen({ api, onAuthenticated }: { api: ApiClient; onAuthenticated: (token: string) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: React.FormEvent) {
    event.preventDefault(); setError(''); setBusy(true)
    try {
      if (mode === 'register') await api.register(name, email, password)
      const result = await api.login(email, password)
      onAuthenticated(result.access_token)
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Unable to sign in.') }
    finally { setBusy(false) }
  }

  return <div className="auth-layout">
    <section className="auth-story">
      <BrandMark />
      <div className="story-content">
        <div className="story-pill"><span /> CUSTOMER VOICE, MADE CLEAR</div>
        <h1>Every review has<br />something to <em>tell you.</em></h1>
        <p>Bring customer feedback together, uncover what matters, and make your next decision with confidence.</p>
        <div className="story-metrics"><div><strong>01</strong><span>Gather feedback</span></div><div><strong>02</strong><span>Find the signal</span></div><div><strong>03</strong><span>Take action</span></div></div>
      </div>
      <div className="story-footer">INSIGHTPULSE · FEEDBACK INTELLIGENCE</div>
      <div className="decor-orb orb-one" /><div className="decor-orb orb-two" />
    </section>
    <section className="auth-panel">
      <div className="auth-mobile-brand"><BrandMark /></div>
      <div className="auth-card">
        <span className="eyebrow">YOUR FEEDBACK WORKSPACE</span>
        <h2>{mode === 'login' ? 'Welcome back' : 'Create your account'}</h2>
        <p className="muted">{mode === 'login' ? 'Sign in to see what your customers are saying.' : 'Start turning customer feedback into clarity.'}</p>
        <div className="auth-tabs"><button className={mode === 'login' ? 'selected' : ''} onClick={() => { setMode('login'); setError('') }}>Sign in</button><button className={mode === 'register' ? 'selected' : ''} onClick={() => { setMode('register'); setError('') }}>Create account</button></div>
        <form onSubmit={submit} className="form-stack">
          {mode === 'register' && <label>Your name<input autoComplete="name" required value={name} onChange={(event) => setName(event.target.value)} placeholder="Alex Morgan" /></label>}
          <label>Email address<input type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" /></label>
          <label>Password<input type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} minLength={mode === 'register' ? 12 : 1} required value={password} onChange={(event) => setPassword(event.target.value)} placeholder={mode === 'register' ? 'At least 12 characters' : 'Enter your password'} /></label>
          {error && <div className="form-error" role="alert">{error}</div>}
          <button className="primary-button full-button" disabled={busy}>{busy ? 'Please wait…' : mode === 'login' ? 'Sign in to InsightPulse' : 'Create account'}<span>→</span></button>
        </form>
        <div className="auth-footnote"><span className="lock-icon">▣</span> Your workspace and customer data are private to you.</div>
      </div>
      <div className="auth-copyright">© 2026 InsightPulse <span>·</span> Built around your customers</div>
    </section>
  </div>
}

function WorkspaceOnboarding({ api, onCreated, onSignOut, error }: { api: ApiClient; onCreated: (workspace: Workspace) => void; onSignOut: () => void; error: string }) {
  const [name, setName] = useState('My feedback workspace')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState(error)
  async function create(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setMessage('')
    try { onCreated(await api.createWorkspace(name)) }
    catch (reason) { setMessage(reason instanceof Error ? reason.message : 'Could not create workspace.') }
    finally { setBusy(false) }
  }
  return <div className="onboarding"><header><BrandMark /><button className="quiet-button" onClick={onSignOut}>Sign out</button></header><div className="onboarding-card"><div className="onboarding-icon">✳</div><span className="eyebrow">FIRST, YOUR WORKSPACE</span><h1>Give your customer voice<br />a place to live.</h1><p>Create a workspace for your team’s datasets, analysis, and feedback.</p><form onSubmit={create}><label>Workspace name<input required maxLength={150} value={name} onChange={(event) => setName(event.target.value)} /></label>{message && <div className="form-error">{message}</div>}<button disabled={busy} className="primary-button full-button">{busy ? 'Creating…' : 'Create workspace'}<span>→</span></button></form></div></div>
}

function OverviewPage({ api, workspace, onNavigate }: { api: ApiClient; workspace: Workspace; onNavigate: (page: Page) => void }) {
  const [overview, setOverview] = useState<Overview | null>(null)
  const [aspects, setAspects] = useState<AspectSummary[]>([])
  const [trends, setTrends] = useState<Trend[]>([])
  const [granularity, setGranularity] = useState('week')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    let active = true; setLoading(true); setError('')
    Promise.all([api.overview(workspace.id), api.aspects(workspace.id), api.trends(workspace.id, granularity)])
      .then(([stats, aspectRows, trendRows]) => { if (active) { setOverview(stats); setAspects(aspectRows); setTrends(trendRows) } })
      .catch((reason: Error) => { if (active) setError(reason.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [api, workspace.id, granularity])

  return <>
    <div className="page-heading"><div><span className="eyebrow">YOUR CUSTOMER SIGNAL</span><h1>Good morning{workspace.name ? ',' : ''}.</h1><p>Here’s what’s happening across <strong>{workspace.name}</strong>.</p></div><button className="primary-button" onClick={() => onNavigate('datasets')}>＋ Add dataset</button></div>
    {error && <div className="error-banner">{error}</div>}
    {loading ? <Skeleton /> : overview && <>
      {overview.total_reviews === 0 ? <div className="welcome-card"><div className="welcome-copy"><span className="eyebrow">YOUR FIRST INSIGHT STARTS HERE</span><h2>Bring your reviews into focus.</h2><p>Upload a CSV/XLSX or load the synthetic demo dataset to explore the workflow.</p><button className="primary-button" onClick={() => onNavigate('datasets')}>Explore datasets <span>→</span></button></div><div className="welcome-art"><span className="art-ring ring-a"/><span className="art-ring ring-b"/><span className="art-orb">✳</span></div></div> : <>
        <div className="stat-grid">
          <StatCard label="REVIEWS IN WORKSPACE" value={overview.total_reviews.toLocaleString()} foot={`${overview.dataset_count} dataset${overview.dataset_count === 1 ? '' : 's'} collected`} icon="▤" tone="blue" />
          <StatCard label="ANALYZED REVIEWS" value={overview.analyzed_reviews.toLocaleString()} foot={overview.unanalyzed_reviews ? `${overview.unanalyzed_reviews} still waiting for analysis` : 'All reviews analyzed'} icon="◉" tone="mint" />
          <StatCard label="POSITIVE SENTIMENT" value={`${overview.sentiments.find((row) => row.sentiment === 'positive')?.percentage ?? 0}%`} foot="Share of analyzed reviews" icon="↗" tone="purple" />
          <StatCard label="AVERAGE RATING" value={overview.average_rating === null ? '—' : overview.average_rating.toFixed(1)} foot="Out of 5 stars" icon="☆" tone="amber" />
        </div>
        <div className="dashboard-grid">
          <section className="panel sentiment-panel"><div className="panel-heading"><div><h2>Sentiment overview</h2><p>How customers feel across your reviews</p></div><span className="panel-menu">•••</span></div><SentimentChart rows={overview.sentiments} /></section>
          <section className="panel trend-panel"><div className="panel-heading"><div><h2>Review activity</h2><p>Customer feedback over time</p></div><select className="small-select" value={granularity} onChange={(event) => setGranularity(event.target.value)}><option value="week">Weekly</option><option value="day">Daily</option><option value="month">Monthly</option></select></div><TrendChart rows={trends} /></section>
          <section className="panel aspect-panel"><div className="panel-heading"><div><h2>What customers mention</h2><p>Most discussed parts of the experience</p></div><button className="text-button" onClick={() => onNavigate('reviews')}>Explore reviews →</button></div><AspectBars aspects={aspects} /></section>
          <section className="insight-card"><div className="insight-mark">✳</div><span className="eyebrow">A NOTE ON YOUR DATA</span><h2>Clear signals,<br />grounded in real feedback.</h2><p>Every count comes from your imported reviews and saved analysis. No guessed metrics.</p><button onClick={() => onNavigate('reviews')}>Browse your reviews <span>→</span></button></section>
        </div>
      </>}
    </>}
  </>
}

function StatCard({ label, value, foot, icon, tone }: { label: string; value: string; foot: string; icon: string; tone: string }) {
  return <div className="stat-card"><div className={`stat-icon ${tone}`}>{icon}</div><span className="stat-label">{label}</span><strong className="stat-value">{value}</strong><span className="stat-foot">{foot}</span></div>
}

const sentimentColors: Record<string, string> = { positive: '#2cb88a', negative: '#ef7181', neutral: '#f0b754', unknown: '#99a5b8' }
function SentimentChart({ rows }: { rows: Overview['sentiments'] }) {
  const analyzed = rows.reduce((sum, item) => sum + item.count, 0)
  return <div className="sentiment-chart">
    <div className="donut-wrap"><div className="donut" style={{ background: donutGradient(rows) }}><div className="donut-inner"><strong>{analyzed.toLocaleString()}</strong><span>analyzed</span></div></div></div>
    <div className="sentiment-legend">{rows.map((row) => <div className="legend-row" key={row.sentiment}><span className="legend-label"><i style={{ background: sentimentColors[row.sentiment] }} />{capitalize(row.sentiment)}</span><strong>{row.count.toLocaleString()}</strong><span>{row.percentage}%</span></div>)}</div>
  </div>
}
function donutGradient(rows: Overview['sentiments']) {
  const visible = rows.filter((row) => row.count > 0)
  if (!visible.length) return '#e8edf4'
  let cursor = 0
  const segments = visible.map((row) => { const start = cursor; cursor += row.percentage; return `${sentimentColors[row.sentiment]} ${start}% ${cursor}%` })
  return `conic-gradient(${segments.join(', ')})`
}

function TrendChart({ rows }: { rows: Trend[] }) {
  if (!rows.length) return <EmptyInline title="No dated reviews yet" body="Add dates when mapping your review columns to see trends." />
  const visibleRows = rows.slice(-12)
  const max = Math.max(...visibleRows.map((row) => row.total_reviews), 1)
  const width = 520; const height = 172; const padX = 18; const padY = 16
  const points = visibleRows.map((row, index) => {
    const x = visibleRows.length === 1 ? width / 2 : padX + index * (width - 2 * padX) / (visibleRows.length - 1)
    const y = height - padY - (row.total_reviews / max) * (height - 2 * padY)
    return `${x},${y}`
  }).join(' ')
  return <div className="trend-chart"><svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Review trend line"><defs><linearGradient id="trendFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#6b73df" stopOpacity=".20"/><stop offset="100%" stopColor="#6b73df" stopOpacity="0"/></linearGradient></defs><path d={`M ${points} L ${width - padX},${height} L ${padX},${height} Z`} fill="url(#trendFill)"/><polyline points={points} fill="none" stroke="#7078df" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>{visibleRows.map((row, index) => { const x = visibleRows.length === 1 ? width / 2 : padX + index * (width - 2 * padX) / (visibleRows.length - 1); const y = height - padY - (row.total_reviews / max) * (height - 2 * padY); return <circle key={row.bucket_start} cx={x} cy={y} r="4" fill="white" stroke="#7078df" strokeWidth="2.5"><title>{row.bucket_start}: {row.total_reviews} reviews</title></circle> })}</svg><div className="trend-labels">{visibleRows.map((row) => <span key={row.bucket_start}>{formatDate(row.bucket_start)}</span>)}</div></div>
}

function AspectBars({ aspects }: { aspects: AspectSummary[] }) {
  if (!aspects.length) return <EmptyInline title="No analyzed aspects yet" body="Run analysis on an imported dataset to see what customers mention." />
  const rows = [...aspects].sort((a, b) => b.mention_count - a.mention_count).slice(0, 5)
  const max = Math.max(...rows.map((row) => row.mention_count), 1)
  return <div className="aspect-bars">{rows.map((aspect) => { const negative = aspect.sentiments.find((item) => item.sentiment === 'negative')?.count ?? 0; const positive = aspect.sentiments.find((item) => item.sentiment === 'positive')?.count ?? 0; return <div className="aspect-row" key={aspect.aspect_name}><div className="aspect-label"><span>{capitalize(aspect.aspect_name)}</span><strong>{aspect.mention_count}</strong></div><div className="aspect-track"><span style={{ width: `${Math.max(8, aspect.mention_count / max * 100)}%` }} /></div><small><i className="positive-dot" />{positive} positive <i className="negative-dot" />{negative} negative</small></div> })}</div>
}

function DatasetsPage({ api, workspace, notify, setError, onPlan }: { onPlan: (dataset: Dataset) => void; api: ApiClient; workspace: Workspace; notify: (message: string) => void; setError: (message: string) => void }) {
  const [datasets, setDatasets] = useState<Dataset[]>([])
  const [preview, setPreview] = useState<DatasetPreview | null>(null)
  const [mapping, setMapping] = useState<Record<string, string | null>>({})
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [workingId, setWorkingId] = useState('')
  const [loading, setLoading] = useState(true)
  const [message, setMessage] = useState('')
  const refresh = () => api.datasets(workspace.id).then(setDatasets).catch((reason: Error) => setError(reason.message)).finally(() => setLoading(false))
  useEffect(() => { setLoading(true); setPreview(null); void refresh() }, [api, workspace.id])

  async function upload(event: React.FormEvent) {
    event.preventDefault(); if (!file) return
    setBusy(true); setMessage('')
    try { const result = await api.upload(workspace.id, file); setPreview(result); setMapping(result.suggested_mapping); setMessage('File looks readable. Confirm the column mapping to import it.') }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Upload failed.') }
    finally { setBusy(false) }
  }
  async function importRows() {
    if (!preview || !mapping.review_text) { setMessage('Choose the column that contains review text.'); return }
    setBusy(true); setMessage('')
    try { const result = await api.importDataset(preview.dataset.id, mapping); setMessage(`${result.imported_rows} reviews imported. You can run analysis from the dataset list.`); setPreview(null); setFile(null); await refresh(); notify(`${result.imported_rows} reviews imported successfully.`) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Import failed.') }
    finally { setBusy(false) }
  }
  async function addDemo() {
    setWorkingId('demo'); setError('')
    try { const result = await api.addDemo(workspace.id); await refresh(); notify(result.notice) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not add demo data.') }
    finally { setWorkingId('') }
  }
  async function analyze(dataset: Dataset) {
    setWorkingId(dataset.id); setError('')
    try { const result = await api.analyze(dataset.id); await refresh(); notify(`Analysis ${result.status}: ${result.processed_reviews} of ${result.total_reviews} reviews processed.`) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Analysis failed.') }
    finally { setWorkingId('') }
  }
  async function deleteDataset(dataset: Dataset) {
    if (!window.confirm(`Delete ${dataset.name} and all of its reviews? This cannot be undone.`)) return
    setWorkingId(dataset.id); setError(''); setMessage('')
    try {
      await api.deleteDataset(dataset.id)
      await refresh()
      notify('Dataset deleted.')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not delete dataset.')
    } finally {
      setWorkingId('')
    }
  }

  return <>
    <div className="page-heading"><div><span className="eyebrow">FEEDBACK LIBRARY</span><h1>Your datasets</h1><p>Bring review files in, check the columns, then prepare them for analysis.</p></div><button className="outline-button" onClick={addDemo} disabled={workingId === 'demo'}>✳ {workingId === 'demo' ? 'Adding demo…' : 'Load demo data'}</button></div>
    {message && <div className="notice-banner"><span>✓</span>{message}<button onClick={() => setMessage('')}>×</button></div>}
    <div className="dataset-layout">
      <section className="panel upload-panel"><div className="panel-heading"><div><span className="eyebrow">STEP 1 · ADD SOURCE</span><h2>Upload review file</h2><p>CSV or XLSX · up to 10 MB</p></div><span className="step-count">01</span></div>
        <form onSubmit={upload} className="upload-form"><label className="drop-zone" onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); setFile(event.dataTransfer.files[0] ?? null) }}><span className="upload-icon">↑</span><strong>{file ? file.name : 'Choose a review file'}</strong><small>{file ? `${(file.size / 1024).toFixed(1)} KB · ready to upload` : 'or drag and drop it here'}</small><input type="file" accept=".csv,.xlsx" onChange={(event) => setFile(event.target.files?.[0] ?? null)} /></label><button disabled={!file || busy} className="primary-button full-button">{busy ? 'Reading file…' : 'Upload and preview'}<span>→</span></button></form>
        <div className="privacy-hint"><span>▣</span> Files are stored privately inside this project.</div>
        <div className="mapping-help"><strong>What columns work best?</strong><p>Review text is required. Rating, date, product, and language add useful context but are optional.</p></div>
      </section>
      <section className="panel dataset-list-panel"><div className="panel-heading"><div><span className="eyebrow">YOUR SOURCES</span><h2>Workspace datasets</h2><p>{datasets.length} dataset{datasets.length === 1 ? '' : 's'} in {workspace.name}</p></div><span className="dataset-count">{datasets.length.toString().padStart(2, '0')}</span></div>
        {loading ? <Skeleton compact /> : datasets.length ? <div className="dataset-list">{datasets.map((dataset) => <div className="dataset-row" key={dataset.id}><span className="file-icon">{dataset.filename.toLowerCase().endsWith('.xlsx') ? 'X' : 'C'}</span><div className="dataset-copy"><strong>{dataset.name}</strong><small>{dataset.filename} · {dataset.row_count.toLocaleString()} reviews</small></div><span className={`status-pill status-${dataset.status}`}>{dataset.status === 'complete' ? 'Analyzed' : dataset.row_count ? 'Ready' : 'Needs mapping'}</span><div className="dataset-actions">
          {dataset.status === 'complete' && <button className="mini-action" disabled={!!workingId} onClick={() => onPlan(dataset)}>Action plan →</button>}
          {dataset.row_count > 0 && <button className="mini-action" disabled={!!workingId} onClick={() => analyze(dataset)}>{workingId === dataset.id ? 'Working…' : dataset.status === 'complete' ? 'Re-analyze' : 'Analyze →'}</button>}<button className="danger-action" disabled={!!workingId} onClick={() => void deleteDataset(dataset)} aria-label={`Delete ${dataset.name}`}>{workingId === dataset.id ? 'Deleting…' : 'Delete'}</button></div></div>)}</div> : <div className="list-empty"><div className="empty-symbol">▤</div><strong>No datasets yet</strong><span>Upload a file or start with synthetic demo reviews.</span></div>}
      </section>
    </div>
    {preview && <section className="panel preview-panel"><div className="panel-heading"><div><span className="eyebrow">STEP 2 · CHECK THE SHAPE</span><h2>Preview and map columns</h2><p>{preview.dataset.filename} · {preview.columns.length} columns · sample of {preview.preview_rows.length} rows</p></div><button className="icon-button" onClick={() => setPreview(null)} aria-label="Close preview">×</button></div>
      <div className="mapping-grid">{mappingFields.map((field) => <label key={field.key}>{field.label}{field.required && <em>Required</em>}<select value={mapping[field.key] ?? ''} onChange={(event) => setMapping((current) => ({ ...current, [field.key]: event.target.value || null }))}><option value="">{field.required ? 'Select a column' : 'Not mapped'}</option>{preview.columns.map((column) => <option value={column} key={column}>{column}</option>)}</select></label>)}</div>
      <div className="table-scroll"><table><thead><tr>{preview.columns.map((column) => <th key={column}>{column}</th>)}</tr></thead><tbody>{preview.preview_rows.map((row, index) => <tr key={index}>{row.map((cell, cellIndex) => <td key={cellIndex}>{cell === null ? '—' : String(cell)}</td>)}</tr>)}</tbody></table></div>
      <div className="preview-footer"><span>All rows are checked before any are imported.</span><button className="primary-button" onClick={importRows} disabled={busy}>{busy ? 'Validating and importing…' : 'Validate and import'}<span>→</span></button></div>
    </section>}
  </>
}

const mappingFields = [
  { key: 'review_text', label: 'Review text', required: true },
  { key: 'rating', label: 'Rating', required: false },
  { key: 'review_date', label: 'Review date', required: false },
  { key: 'product_identifier', label: 'Product', required: false },
  { key: 'language', label: 'Language', required: false },
]

function ReviewsPage({ api, workspace }: { api: ApiClient; workspace: Workspace }) {
  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState({ q: '', sentiment: '', aspect: '', language: '', rating_min: '', rating_max: '', date_from: '', date_to: '' })
  const [page, setPage] = useState(1)
  const [data, setData] = useState<ReviewPage | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [sort, setSort] = useState('newest')
  const [exporting, setExporting] = useState('')
  useEffect(() => {
    let active = true; setLoading(true); setError('')
    const params = new URLSearchParams({ page: String(page), page_size: '12', sort_by: sort })
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value) })
    api.reviews(workspace.id, params).then((result) => { if (active) setData(result) })
      .catch((reason: Error) => { if (active) setError(reason.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [api, workspace.id, filters, page, sort])
  function applyFilters(event: React.FormEvent) { event.preventDefault(); setFilters((current) => ({ ...current, q: search })); setPage(1) }
  async function exportWorkspace(format: 'csv' | 'pdf') {
    setExporting(format); setError('')
    try { await api.downloadExport(workspace.id, format) }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Export failed.') }
    finally { setExporting('') }
  }

  return <>
    <div className="page-heading"><div><span className="eyebrow">VOICE OF CUSTOMER</span><h1>Review explorer</h1><p>Find the individual feedback behind your workspace’s signals.</p></div><span className="result-count">{data?.total ?? 0} reviews</span></div>
    <section className="panel review-filters"><form onSubmit={applyFilters}><label className="search-field"><span>⌕</span><input placeholder="Search review text…" value={search} onChange={(event) => setSearch(event.target.value)} /></label><select aria-label="Filter by sentiment" value={filters.sentiment} onChange={(event) => { setFilters((current) => ({ ...current, sentiment: event.target.value })); setPage(1) }}><option value="">All sentiments</option><option value="positive">Positive</option><option value="negative">Negative</option><option value="neutral">Neutral</option><option value="unknown">Unknown</option></select><button className="primary-button">Search <span>→</span></button></form>
      <details className="advanced-filters"><summary>More filters <span>＋</span></summary><div className="advanced-grid"><label>Aspect<input placeholder="e.g. delivery" value={filters.aspect} onChange={(event) => setFilters((current) => ({ ...current, aspect: event.target.value }))} /></label><label>Language<input placeholder="en" value={filters.language} onChange={(event) => setFilters((current) => ({ ...current, language: event.target.value }))} /></label><label>Min rating<input type="number" min="0" max="5" step="0.1" value={filters.rating_min} onChange={(event) => setFilters((current) => ({ ...current, rating_min: event.target.value }))} /></label><label>Max rating<input type="number" min="0" max="5" step="0.1" value={filters.rating_max} onChange={(event) => setFilters((current) => ({ ...current, rating_max: event.target.value }))} /></label><label>From<input type="date" value={filters.date_from} onChange={(event) => setFilters((current) => ({ ...current, date_from: event.target.value }))} /></label><label>To<input type="date" value={filters.date_to} onChange={(event) => setFilters((current) => ({ ...current, date_to: event.target.value }))} /></label></div><button className="text-button filter-apply" onClick={() => { setFilters((current) => ({ ...current, q: search })); setPage(1) }}>Apply filters →</button></details>
    </section>
    {error && <div className="error-banner">{error}</div>}
    <section className="panel review-list-panel"><div className="review-list-toolbar"><div><strong>{data?.total ?? 0} customer reviews</strong><span> · Across your workspace datasets</span></div><div className="export-actions"><button className="export-button" disabled={!!exporting} onClick={() => void exportWorkspace('csv')}>{exporting === 'csv' ? 'Preparing…' : '↓ CSV'}</button><button className="export-button" disabled={!!exporting} onClick={() => void exportWorkspace('pdf')}>{exporting === 'pdf' ? 'Preparing…' : '↓ PDF'}</button></div><select className="small-select" value={sort} onChange={(event) => setSort(event.target.value)}><option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="rating_high">Highest rating</option><option value="rating_low">Lowest rating</option></select></div>
      {loading ? <Skeleton compact /> : data?.items.length ? <div className="review-list">{data.items.map((review) => <article className="review-card" key={review.id}><div className="review-card-top"><span className="review-source">{review.dataset_name}</span><span className={`sentiment-pill ${review.sentiment ?? 'pending'}`}><i />{review.sentiment ? capitalize(review.sentiment) : 'Not analyzed'}</span></div><p>“{review.text}”</p><div className="review-meta"><span>{review.rating === null ? 'No rating' : `${'★'.repeat(Math.round(review.rating))}${'☆'.repeat(5 - Math.round(review.rating))} ${review.rating.toFixed(1)}`}</span>{review.review_date && <span>{formatDate(review.review_date)}</span>}{review.language && <span>{review.language.toUpperCase()}</span>}{review.product_identifier && <span>{review.product_identifier}</span>}</div></article>)}</div> : <EmptyInline title="No matching reviews" body="Try changing your search or filters, or import a dataset first." />}
      {data && data.pages > 1 && <div className="pagination"><span>Page {data.page} of {data.pages}</span><div><button disabled={page <= 1} onClick={() => setPage((current) => current - 1)}>← Previous</button><button disabled={page >= data.pages} onClick={() => setPage((current) => current + 1)}>Next →</button></div></div>}
    </section>
  </>
}

function AssistantPage({ api, workspace, initialDataset }: { initialDataset: Dataset | null; api: ApiClient; workspace: Workspace }) {
  const [conversations, setConversations] = useState<{ id: string; updated_at: string; dataset_id: string | null }[]>([])
  const [datasets, setDatasets] = useState<Dataset[]>([])
  const [conversation, setConversation] = useState<ConversationDetail | null>(null)
  const [datasetId, setDatasetId] = useState(initialDataset?.id ?? '')
  const [question, setQuestion] = useState('')
  const [historyQuery, setHistoryQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const [historyLoading, setHistoryLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null)
  const questionInput = useRef<HTMLTextAreaElement>(null)
  const messageEnd = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let active = true
    setHistoryLoading(true)
    setConversation(null)
    setQuestion(initialDataset ? planPrompt : '')
    setNotice('')
    setError('')
    Promise.all([api.conversations(workspace.id), api.datasets(workspace.id)])
      .then(([threads, sources]) => {
        if (active) {
          setConversations(threads)
          setDatasets(sources)
        }
      })
      .catch((reason: Error) => { if (active) setError(reason.message) })
      .finally(() => { if (active) setHistoryLoading(false) })
    return () => { active = false }
  }, [api, workspace.id, initialDataset])

  useEffect(() => {
    messageEnd.current?.scrollIntoView({ block: 'end', behavior: 'auto' })
  }, [conversation?.messages.length, busy])

  async function openConversation(id: string) {
    setBusy(true)
    setError('')
    try {
      const opened = await api.conversation(id)
      setConversation(opened)
      setDatasetId(opened.dataset_id ?? '')
      const last = opened.messages[opened.messages.length - 1]
      setNotice(String(last?.metadata_json?.provenance ?? ''))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not open conversation.')
    } finally {
      setBusy(false)
    }
  }

  function startConversation() {
    setConversation(null)
    setQuestion('')
    setError('')
    setNotice('')
    questionInput.current?.focus()
  }

  function choosePrompt(prompt: string) {
    setQuestion(prompt)
    questionInput.current?.focus()
  }

  async function copyText(id: string, text: string, label: string) {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedMessageId(id)
      window.setTimeout(() => setCopiedMessageId((current) => current === id ? null : current), 1600)
    } catch {
      setError('Could not copy the ' + label + '. Check browser clipboard permissions.')
    }
  }

  async function submitQuestion(prompt = question) {
    if (busy || prompt.trim().length < 3) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      let activeConversation = conversation
      if (!activeConversation) {
        const created = await api.createConversation(workspace.id, datasetId || null)
        activeConversation = { ...created, messages: [] }
      }
      const turn = await api.ask(activeConversation.id, prompt.trim())
      const updated: ConversationDetail = {
        ...activeConversation,
        updated_at: new Date().toISOString(),
        messages: [...activeConversation.messages, turn.user_message, turn.assistant_message],
      }
      setConversation(updated)
      setQuestion('')
      setConversations((current) => [
        { id: updated.id, updated_at: updated.updated_at, dataset_id: updated.dataset_id },
        ...current.filter((item) => item.id !== updated.id),
      ])
      setNotice(turn.provenance)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Assistant request failed.')
    } finally {
      setBusy(false)
    }
  }

  async function send(event: React.FormEvent) {
    event.preventDefault()
    await submitQuestion()
  }

  const visibleConversations = conversations.filter((item) => {
    const datasetName = datasets.find((dataset) => dataset.id === item.dataset_id)?.name ?? ''
    const label = item.dataset_id ? datasetName + ' dataset conversation' : 'workspace conversation'
    return (label + ' ' + formatDate(item.updated_at.slice(0, 10))).toLowerCase().includes(historyQuery.trim().toLowerCase())
  })
  const reviewCount = datasets.reduce((total, dataset) => total + dataset.row_count, 0)
  const activeDataset = datasets.find((dataset) => dataset.id === (conversation?.dataset_id ?? datasetId))

  return <>
    <div className="page-heading assistant-page-heading">
      <div>
        <span className="eyebrow">INSIGHTPULSE ASSISTANT</span>
        <h1>Ask your feedback</h1>
        <p>Explore customer themes with answers grounded in your reviews.</p>
      </div>
      <span className="provider-badge"><i /> Review-backed answers</span>
    </div>
    {error && <div className="error-banner" role="alert">{error}<button onClick={() => setError('')}>Dismiss</button></div>}
    <section className="assistant-workspace panel">
      <aside className="assistant-history">
        <div className="history-heading">
          <div><span className="eyebrow">YOUR SPACE</span><strong>Conversations</strong></div>
          <button className="new-chat-button" disabled={busy} onClick={startConversation} aria-label="Start a new conversation">+ New</button>
        </div>
        <label className="history-search">
          <span className="sr-only">Search conversations</span>
          <span className="search-mark" aria-hidden="true" />
          <input value={historyQuery} onChange={(event) => setHistoryQuery(event.target.value)} placeholder="Find a conversation" />
        </label>
        <button className={'history-item ' + (!conversation ? 'selected' : '')} disabled={busy} onClick={startConversation}>
          <span className="history-bubble">+</span>
          <span><strong>New conversation</strong><small>Start with a question</small></span>
        </button>
        <div className="history-list-label"><span>RECENT</span><span>{conversations.length}</span></div>
        <div className="history-list">
          {historyLoading && <p className="history-empty">Loading conversations...</p>}
          {!historyLoading && visibleConversations.map((item) => (
            <button key={item.id} className={'history-item ' + (conversation?.id === item.id ? 'selected' : '')} disabled={busy} onClick={() => void openConversation(item.id)}>
              <span className="history-bubble">&gt;</span>
              <span>
                <strong>{item.dataset_id ? datasets.find((dataset) => dataset.id === item.dataset_id)?.name ?? 'Dataset conversation' : 'Workspace conversation'}</strong>
                <small>{formatDate(item.updated_at.slice(0, 10))}</small>
              </span>
            </button>
          ))}
          {!historyLoading && visibleConversations.length === 0 && (
            <p className="history-empty">{historyQuery ? 'No conversations match that search.' : 'Your questions will appear here.'}</p>
          )}
        </div>
        <div className="history-footer">
          <span className="history-footer-mark">IP</span>
          <span><strong>{workspace.name}</strong><small>{datasets.length} datasets - {reviewCount} reviews</small></span>
        </div>
      </aside>

      <div className="assistant-session">
        <div className="session-top">
          <div className="assistant-mini">IP</div>
          <div className="session-title"><strong>{conversation ? 'Conversation' : 'New conversation'}</strong><small>{activeDataset ? 'Scoped to ' + activeDataset.name : 'Searching all workspace reviews'}</small></div>
          <button className="plan-button" disabled={busy || historyLoading || !(activeDataset?.row_count ?? reviewCount)}
            onClick={() => void submitQuestion(planPrompt)}>Generate action plan</button>
        </div>
        <div className={'message-scroll ' + (conversation?.messages.length ? 'has-messages' : 'is-empty')}>
          {!conversation?.messages.length && (
            <div className="assistant-welcome">
              <div className="assistant-intro">
                <span className="assistant-kicker">CUSTOMER VOICE, MADE CLEAR</span>
                <h2>What would you like<br />to understand?</h2>
                <p>Pick a prompt to get started, or ask your own question. Every answer can point you back to the reviews behind it.</p>
              </div>
              <div className="assistant-stats">
                <div><strong>{datasets.length}</strong><span>datasets</span></div>
                <div><strong>{activeDataset?.row_count ?? reviewCount}</strong><span>reviews in scope</span></div>
                <div><strong>{conversations.length}</strong><span>conversations</span></div>
              </div>
              <div className="prompt-section-heading"><strong>Explore a topic</strong><span>Choose a question to fill the composer</span></div>
              <div className="assistant-prompt-grid">
                <button className="assistant-prompt" onClick={() => choosePrompt('What do customers mention most?')}>
                  <span className="prompt-number">01</span><strong>Find common themes</strong><small>What do customers mention most?</small><span className="prompt-arrow">&gt;</span>
                </button>
                <button className="assistant-prompt" onClick={() => choosePrompt('How many reviews are positive or negative?')}>
                  <span className="prompt-number">02</span><strong>Check customer mood</strong><small>How are customers feeling?</small><span className="prompt-arrow">&gt;</span>
                </button>
                <button className="assistant-prompt" onClick={() => choosePrompt('What feedback is there about delivery?')}>
                  <span className="prompt-number">03</span><strong>Explore an aspect</strong><small>What are customers saying about delivery?</small><span className="prompt-arrow">&gt;</span>
                </button>
              </div>
              {!reviewCount && <div className="assistant-empty-note">Add or import a dataset first to give the assistant customer feedback to work with.</div>}
            </div>
          )}

          {conversation?.messages.map((message) => message.role === 'user'
            ? <div className="chat-turn user-turn" key={message.id}><div className="user-bubble">{message.content}</div></div>
            : <div className="chat-turn assistant-turn" key={message.id}>
              <div className="assistant-mini">IP</div>
              <div className="assistant-message">
                <div className="assistant-message-tools">
                  <span>{message.metadata_json?.provider === 'ollama' ? 'Ollama · ' + String(message.metadata_json.model) : 'Review analysis'}</span>
                  <button onClick={() => void copyText(message.id, [message.content, ...(Array.isArray(message.metadata_json?.recommendations) ? message.metadata_json.recommendations.map((step, i) => (i + 1) + '. ' + String(step)) : [])].join('\n'), 'answer')} aria-label="Copy answer">
                    {copiedMessageId === message.id ? 'Copied' : 'Copy answer'}
                  </button>
                </div>
                <p>{message.content}</p>
                {Array.isArray(message.metadata_json?.recommendations) && message.metadata_json.recommendations.length > 0 && (
                  <div className="recommendation-block"><strong>Suggested next steps</strong><ul>{message.metadata_json.recommendations.map((item) => <li key={String(item)}>{String(item)}</li>)}</ul></div>
                )}
                {Array.isArray(message.metadata_json?.citations) && message.metadata_json.citations.length > 0 && (
                  <div className="citation-list">
                    <strong>Review evidence <span>{message.metadata_json.citations.length} sources</span></strong>
                    {message.metadata_json.citations.map((raw) => {
                      const citation = raw as { review_id?: string; dataset_name?: string; quote?: string; sentiment?: string | null; aspects?: string[] }
                      const id = citation.review_id ?? message.id
                      return <article className="citation-card" key={id}>
                        <div><span>{citation.dataset_name}</span><span className={'sentiment-pill ' + (citation.sentiment ?? 'pending')}><i />{citation.sentiment ? capitalize(citation.sentiment) : 'Not analyzed'}</span></div>
                        <p>"{citation.quote}"</p>
                        <footer><small>Review {citation.review_id?.slice(0, 8)}{citation.aspects?.length ? ' - ' + citation.aspects.join(', ') : ''}</small>
                          <button onClick={() => void copyText('quote-' + id, citation.quote ?? '', 'quote')}>{copiedMessageId === 'quote-' + id ? 'Copied' : 'Copy quote'}</button>
                        </footer>
                      </article>
                    })}
                  </div>
                )}
                <small className="message-provenance">{String(message.metadata_json?.provenance ?? 'Evidence retrieved from this workspace.')}</small>
              </div>
            </div>)}
          {busy && <div className="assistant-thinking"><span className="thinking-mark">IP</span><span>Finding relevant reviews and preparing an answer...</span></div>}
          <div ref={messageEnd} />
        </div>
        {notice && <div className="assistant-notice"><span>Evidence used</span>{notice}</div>}
        <form className="assistant-composer" onSubmit={send}>
          {!conversation && <label className="context-select"><span>Search in</span><select disabled={busy} value={datasetId} onChange={(event) => setDatasetId(event.target.value)}><option value="">All workspace reviews</option>{datasets.map((dataset) => <option key={dataset.id} value={dataset.id}>{dataset.name} - {dataset.row_count} reviews</option>)}</select></label>}
          <div className="composer-input">
            <textarea disabled={busy} ref={questionInput} rows={2} maxLength={1200} value={question} onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); void submitQuestion() } }}
              placeholder="Ask a question about your customer feedback..." aria-label="Your question" />
            <button aria-label="Send question" disabled={busy || question.trim().length < 3}>{busy ? '...' : '>'}</button>
          </div>
          <div className="composer-foot"><span>Enter to send - Shift + Enter for a new line. Answers cite review evidence.</span><small>{question.length}/1200</small></div>
          <div className="assistant-privacy-note">Analysis runs locally. Copy answer includes the suggested next steps.</div>
        </form>
      </div>
    </section>
  </>
}

function DistributionBars({ title, subtitle, rows }: { title: string; subtitle: string; rows: { label: string; count: number; percentage: number }[] }) {
  const max = Math.max(...rows.map((row) => row.count), 1)
  return <section className="panel distribution-panel"><div className="panel-heading"><div><h2>{title}</h2><p>{subtitle}</p></div></div>{rows.length ? <div className="distribution-bars">{rows.map((row) => <div className="distribution-row" key={row.label}><div><span>{row.label}</span><strong>{row.count}</strong></div><div className="distribution-track"><span style={{ width: `${Math.max(3, row.count / max * 100)}%` }} /></div><small>{row.percentage}%</small></div>)}</div> : <EmptyInline title="No data available" body="Import and analyze a dataset to populate this chart." />}</section>
}

function DataAnalysisPage({ api, workspace }: { api: ApiClient; workspace: Workspace }) {
  const [eda, setEda] = useState<EDASummary | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    let active = true
    setLoading(true)
    api.eda(workspace.id).then((result) => { if (active) setEda(result) }).catch((reason: Error) => { if (active) setError(reason.message) }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [api, workspace.id])
  return <><div className="page-heading"><div><span className="eyebrow">EXPLORATORY DATA ANALYSIS</span><h1>Understand your dataset</h1><p>Data quality, distributions, and text patterns across uploaded reviews.</p></div></div>{error && <div className="error-banner">{error}</div>}<div className="eda-layout">{loading ? <Skeleton /> : eda && <><div className="stat-grid"><StatCard label="TOTAL REVIEWS" value={eda.total_reviews.toLocaleString()} foot="Imported customer records" icon="▤" tone="blue" /><StatCard label="ANALYZED REVIEWS" value={eda.analyzed_reviews.toLocaleString()} foot={`${eda.total_reviews - eda.analyzed_reviews} waiting for analysis`} icon="◉" tone="mint" /><StatCard label="AVERAGE TEXT LENGTH" value={`${eda.average_text_length}`} foot="Characters per review" icon="≈" tone="purple" /><StatCard label="MISSING RATINGS" value={eda.missing_ratings.toLocaleString()} foot={`${eda.missing_dates} missing dates · ${eda.missing_products} missing products`} icon="!" tone="amber" /></div><div className="eda-grid"><DistributionBars title="Rating distribution" subtitle="Customer ratings from the mapped rating column" rows={eda.rating_distribution} /><DistributionBars title="Language distribution" subtitle="Declared or detected source languages" rows={eda.language_distribution} /><DistributionBars title="Review length" subtitle="Character-length buckets" rows={eda.text_length_buckets} /><DistributionBars title="Top products or items" subtitle="Most frequently represented products" rows={eda.product_distribution} /></div></>}</div></>
}

function ChurnPredictionPage({ api, workspace }: { api: ApiClient; workspace: Workspace }) {
  const [result, setResult] = useState<ChurnPredictionSummary | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    let active = true
    setLoading(true)
    api.churn(workspace.id).then((summary) => { if (active) setResult(summary) }).catch((reason: Error) => { if (active) setError(reason.message) }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [api, workspace.id])
  return <><div className="page-heading"><div><span className="eyebrow">CUSTOMER RETENTION SIGNALS</span><h1>Churn risk prediction</h1><p>Explainable risk scores based on ratings, sentiment, and negative feedback themes.</p></div></div>{error && <div className="error-banner">{error}</div>}<div className="churn-layout">{loading ? <Skeleton /> : result && <><div className="stat-grid"><StatCard label="CUSTOMERS SCORED" value={result.total_scored.toLocaleString()} foot="Available review records" icon="◉" tone="blue" /><StatCard label="HIGH RISK" value={result.high_risk.toLocaleString()} foot="Immediate follow-up recommended" icon="!" tone="amber" /><StatCard label="MEDIUM RISK" value={result.medium_risk.toLocaleString()} foot="Monitor and engage" icon="≈" tone="purple" /><StatCard label="LOW RISK" value={result.low_risk.toLocaleString()} foot="No strong warning signals" icon="✓" tone="mint" /></div><section className="panel churn-panel"><div className="panel-heading"><div><h2>Highest-risk customer feedback</h2><p>{result.model_name}</p></div><span className="method-tag">Explainable baseline</span></div><p className="model-method">{result.method}</p>{result.predictions.length ? <div className="risk-list">{result.predictions.map((prediction) => <article className={`risk-card risk-${prediction.risk_level}`} key={prediction.review_id}><div className="risk-card-top"><span className="risk-badge">{prediction.risk_level.toUpperCase()} · {Math.round(prediction.risk_probability * 100)}%</span><small>Review {prediction.review_id.slice(0, 8)}</small></div><p>“{prediction.text}”</p><div className="risk-reasons">{prediction.reasons.map((reason) => <span key={reason}>{reason}</span>)}</div></article>)}</div> : <EmptyInline title="No review records to score" body="Import and analyze reviews before running churn prediction." />}</section></>}</div></>
}
function EmptyInline({ title, body }: { title: string; body: string }) { return <div className="empty-inline"><span>⌁</span><strong>{title}</strong><p>{body}</p></div> }
function Skeleton({ compact = false }: { compact?: boolean }) { return <div className={`skeleton ${compact ? 'compact' : ''}`}><i /><i /><i /></div> }
function capitalize(value: string) { return value.charAt(0).toUpperCase() + value.slice(1) }
function formatDate(value: string) { return new Date(`${value}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) }

export default App
