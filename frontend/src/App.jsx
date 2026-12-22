import { useRef, useState } from 'react'
import './App.css'
import { createAnalysisWorkflowRunner, getCheckpointCounts, getCheckpointStatusBaseline, getManualStatusAdjustedKeys, getProviderLabel, updateCheckpointStatus } from './analysisWorkflow.js'
import { getProjectChecklistData, toggleCompletionTask } from './projectChecklists.js'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')

const EXAMPLE_REQUEST = 'We are a small travel journal called Fieldnotes. We need a new website that feels thoughtful, warm and easy to explore. Our readers are curious people who care about the details. We would love to launch before our autumn issue in September. We have a few stories and photos ready, and want a newsletter sign-up too.'
const EXAMPLES = [
  { name: 'Fieldnotes · Editorial site', text: EXAMPLE_REQUEST },
  { name: 'Northline · Brand identity', text: 'We are opening a neighbourhood bakery called Northline this winter. We need a warm identity, packaging and a simple one-page site. Our customers are local families and people walking to work. We like natural materials and honest, unfussy design. We have not set the budget yet.' },
  { name: 'Morrow · Product launch', text: 'Morrow is a small skincare range made for sensitive skin. We need an ecommerce launch page and product photography direction for a spring release. The first products are a cleanser and moisturiser. We have formulas and packaging samples, but need help defining the story and launch timing.' },
]

const CHECKPOINT_ICON_BY_KEY = {
  overview: 'globe',
  audience: 'users',
  scope: 'check_square',
  timeline: 'calendar',
  budget: 'dollar_sign',
}

const CHECKPOINT_ICON_SHAPES = {
  globe: <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18" /></>,
  users: <><path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM20 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" /></>,
  check_square: <><rect x="3" y="3" width="18" height="18" rx="2" /><path d="m8 12 3 3 5-6" /></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 11h18" /></>,
  dollar_sign: <><path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6" /></>,
}

function CheckpointIcon({ name, checkpointKey }) {
  const iconName = String(name || '').toLowerCase().replaceAll('-', '_')
  const shape = CHECKPOINT_ICON_SHAPES[iconName] || CHECKPOINT_ICON_SHAPES[CHECKPOINT_ICON_BY_KEY[checkpointKey]]
  return <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{shape}</svg>
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true } catch {
    try {
      const field = document.createElement('textarea')
      field.value = text
      field.style.position = 'fixed'; field.style.opacity = '0'
      document.body.appendChild(field); field.select()
      const copied = document.execCommand('copy')
      field.remove()
      return copied
    } catch { return false }
  }
}

function Navbar({ provider, isMocked }) {
  return <header className="navbar"><a className="brand" href="#top" aria-label="BriefReady home"><span className="brand-mark">b.</span><span>brief<span className="brand-light">ready</span></span></a><nav aria-label="Main navigation"><a href="#workspace">Workspace</a><a href="#how-it-works">How it works</a></nav><div className="nav-right"><span className="demo-pill"><i /> {provider ? getProviderLabel(provider, isMocked) : 'LOCAL ANALYSIS'}</span><span className="avatar" role="img" aria-label="Profile"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="3.5" /><path d="M5.5 20a6.5 6.5 0 0 1 13 0" /></svg></span></div></header>
}

function Hero() {
  return <section className="hero" id="top"><div className="eyebrow"><span>YOUR CREATIVE WORKFLOW, CLARIFIED</span><span className="eyebrow-line" /></div><h1>Good work starts<br />with <em>good briefs.</em></h1><p>Turn scattered client notes into a clear, considered project brief.<br className="desktop-break" /> Start with the request, leave with a plan everyone can trust.</p><div className="hero-note"><span className="sparkle">✳</span> A calmer start for your next great project</div><a className="scroll-cue" href="#workspace">SCROLL TO EXPLORE <span>↓</span></a></section>
}

function RequestInput({ request, setRequest, onAnalyze, loading, error, onClear, onExample, provider, isMocked }) {
  const wordCount = request.trim() ? request.trim().split(/\s+/).length : 0
  return <section className="panel request-panel" id="workspace"><div className="section-heading"><div><span className="step">01 / START HERE</span><h2>Bring the rough notes.</h2><p>Paste an email, call notes or the first version of the idea.</p></div><span className="demo-label">{provider ? getProviderLabel(provider, isMocked) : 'LOCAL RULE-BASED ANALYSIS'}</span></div><div className="example-actions"><span className="example-caption">TRY AN EXAMPLE</span>{EXAMPLES.map((example) => <button type="button" key={example.name} onClick={() => onExample(example.text)} disabled={loading}>{example.name}</button>)}</div><label className="sr-only" htmlFor="request">Client request</label><textarea id="request" value={request} onChange={(event) => setRequest(event.target.value)} disabled={loading} aria-invalid={Boolean(error)} aria-describedby={error ? 'request-error' : undefined} placeholder="Paste the client's request or notes here..." />{error && <p className="form-error" id="request-error" role="alert">{error}</p>}{loading && <p className="loading-message">Analyzing your request. Temporary AI service delays may take up to a minute.</p>}<div className="request-footer"><span className="input-meta"><span className="paperclip">↗</span> Current request · {wordCount} words</span><div className="request-buttons"><button className="clear-button" type="button" onClick={onClear} disabled={loading || (!request && !error)}>Clear</button><button className="primary-button" type="button" onClick={onAnalyze} disabled={loading}>{loading ? <><span className="spinner" /> Analyzing request...</> : <>{error && request.trim() ? 'Retry analysis' : 'Analyze this request'} <span>↗</span></>}</button></div></div><span className="sr-only" role="status" aria-live="polite">{loading ? 'Analyzing your request. Temporary AI service delays may take up to a minute.' : ''}</span></section>
}

function StatusCards({ analysis, details }) {
  const ready = Boolean(analysis)
  const isGemini = analysis?.provider === 'gemini'
  const providerLabel = analysis ? getProviderLabel(analysis.provider, analysis.isMocked) : 'LOCAL RULE-BASED'
  const { confirmed: count } = getCheckpointCounts(details)
  const timeline = details.find((item) => item.key === 'timeline')
  const timeText = timeline?.status === 'Confirmed' ? timeline.evidence[0] : timeline?.status === 'Unclear' ? 'Needs clarification' : 'Not provided'
  return <section className="status-grid" aria-label="Brief overview"><article className="status-card status-overview"><span className="status-icon">✳</span><span className="card-label">REQUEST COVERAGE</span><strong>{ready ? `${count} confirmed` : 'Waiting for request'}<span>.</span></strong><p>{ready ? (analysis.isMocked ? 'Mocked Gemini test findings from your submitted text.' : isGemini ? 'Gemini findings from your submitted text. Review the quoted evidence.' : 'Rule-based findings from your submitted text. Review the quoted evidence.') : 'Enter a request and run the analysis to see extracted details.'}</p><div className="progress"><i style={{ width: `${ready ? count * 20 : 0}%` }} /></div><small>{ready ? `${count} OF 5 CHECKPOINTS CONFIRMED` : 'NO ANALYSIS YET'}</small></article><article className="status-card"><span className="card-label">PROJECT OVERVIEW</span><div className="type-value"><span className="type-icon">◈</span><strong>{ready ? details.find((item) => item.key === 'overview')?.status ?? 'Missing' : 'Not analysed'}</strong></div><p>{ready ? 'See extracted text and source evidence below' : 'Results are based on your request text'}</p><span className="card-foot">{providerLabel} <span>↗</span></span></article><article className="status-card"><span className="card-label">TIMELINE</span><div className="type-value"><span className="type-icon terracotta">◷</span><strong>{ready ? timeText : 'Not analysed'}</strong></div><p>{ready ? 'Quoted request text; confirm any unclear dates' : 'No dates inferred before submission'}</p><span className="card-foot">VERIFY WITH CLIENT <span>↗</span></span></article></section>
}

function RequirementList({ details, setDetails, originalStatuses, provider, isMocked }) {
  const manuallyAdjustedKeys = getManualStatusAdjustedKeys(details, originalStatuses)
  function setStatus(index, status) { setDetails((previous) => updateCheckpointStatus(previous, index, status)) }
  return <section className="panel requirements-panel"><div className="panel-topline"><div><span className="step">02 / THE SHAPE OF IT</span><h2>What we know so far.</h2></div><span className="quiet-count">{getProviderLabel(provider, isMocked)} · {details.length} CHECKPOINTS</span></div><p className="evidence-note">{isMocked ? 'Mocked Gemini test findings with source evidence retained below each detail.' : provider === 'gemini' ? 'Gemini findings with source evidence retained below each detail.' : 'A lightweight keyword-and-phrase review of the submitted text. Confirmed means matching text was found, not independently verified.'}</p><div className="requirement-list">{details.map((item, index) => <article className="requirement" key={item.key}><span className={`req-icon ${item.status === 'Missing' ? 'req-missing' : ''}`}><CheckpointIcon name={item.icon} checkpointKey={item.key} /></span><div className="req-copy"><strong>{item.label}{manuallyAdjustedKeys.has(item.key) && <small className="manual-adjustment">Manually adjusted</small>}</strong><span>{item.detail}</span>{item.evidence.map((evidence, evidenceIndex) => <small key={`${item.key}-${evidenceIndex}`}>Evidence: “{evidence}”</small>)}</div><label className="sr-only" htmlFor={`status-${index}`}>{item.label} status</label><select id={`status-${index}`} className={`status-select status-${item.status.toLowerCase()}`} value={item.status} onChange={(event) => setStatus(index, event.target.value)}><option>Confirmed</option><option>Unclear</option><option>Missing</option></select><span className="req-number">0{index + 1}</span></article>)}</div><p className="list-hint"><span>✳</span> Evidence comes from the submitted request. Checkpoint statuses can be adjusted manually; these changes do not regenerate the working brief or follow-up questions.</p></section>
}

function BriefEditor({ brief, setBrief, onCopy, copied }) {
  return <section className="panel editor-panel"><div className="editor-head"><div><span className="step">03 / THE WORKING BRIEF</span><h2>A first draft, with room to think.</h2><p>This draft reflects the original generated analysis. Manual checkpoint status changes do not update it.</p></div><div className="editor-actions"><span className="saved-state"><i /> LOCAL DRAFT</span><button className="copy-button" type="button" onClick={onCopy} disabled={!brief}>{copied || 'Copy brief ↗'}</button></div></div><div className="editor-wrap"><div className="editor-toolbar"><span>GENERATED FROM SUBMITTED REQUEST</span><span>EDITABLE DRAFT <i>✎</i></span></div><textarea className="brief-text" aria-label="Editable project brief" value={brief} onChange={(event) => setBrief(event.target.value)} placeholder="Run the local analysis to create a draft from confirmed details." spellCheck="false" /><div className="editor-bottom"><span>✳ &nbsp;No unsupported details intentionally added</span><span>{brief.length} CHARACTERS</span></div></div></section>
}

function ClientQuestions({ questions, checked, setChecked, onCopy, copied }) {
  function toggle(index) { setChecked((current) => current.includes(index) ? current.filter((item) => item !== index) : [...current, index]) }
  return <section className="panel questions-panel"><div className="questions-intro"><span className="step">04 / CLOSE THE GAPS</span><h2>A few good questions.</h2><p>These questions reflect the original generated analysis. Manual checkpoint status changes do not update them.</p><div className="question-count"><span>{String(questions.length - checked.length).padStart(2, '0')}</span> STILL TO ASK</div><button type="button" className="copy-button questions-copy" onClick={onCopy} disabled={!questions.length}>{copied || 'Copy all questions ↗'}</button></div><div className="questions-list">{questions.length ? questions.map((question, index) => <label className={`question-row ${checked.includes(index) ? 'is-checked' : ''}`} key={`${question.source}-${index}`}><input type="checkbox" checked={checked.includes(index)} onChange={() => toggle(index)} /><span className="custom-check">✓</span><span className="question-number">0{index + 1}</span><span>{question.text}</span></label>) : <p className="empty-questions">No follow-up questions were generated. All five checkpoints matched the local rules; review the evidence to confirm.</p>}</div></section>
}

function ProjectRequirementsChecklist({ categories }) {
  return <section className="panel project-checklist-panel"><div className="panel-topline"><div><span className="step">05 / REQUIREMENTS</span><h2>Project Requirements Checklist</h2></div></div><p className="evidence-note">Requirements are drawn from the original analysis of the submitted request.</p><div className="requirement-categories">{[["confirmed", "Confirmed"], ["unclear", "Unclear"], ["unconfirmed", "Unconfirmed"]].map(([key, title]) => <section className={`requirement-category category-${key}`} key={key}><h3>{title}</h3>{categories[key].length ? <ul>{categories[key].map((item) => <li key={item.id}><strong>{item.checkpoint}</strong><span>{item.text}</span></li>)}</ul> : <p className="empty-category">No items identified.</p>}</section>)}</div></section>
}
function ProjectCompletionChecklist({ tasks, completed, onToggle }) {
  return <section className="panel project-checklist-panel completion-panel"><div className="panel-topline"><div><span className="step">06 / NEXT ACTIONS</span><h2>Project Completion Checklist</h2></div></div><p className="evidence-note">Progress is temporary and resets when a new analysis is generated or this page is refreshed.</p><div className="completion-list">{tasks.length ? tasks.map((task) => <label className={`question-row completion-row ${completed.has(task.id) ? "is-checked" : ""}`} key={task.id}><input type="checkbox" checked={completed.has(task.id)} onChange={() => onToggle(task.id)} /><span className="custom-check">✓</span><span className="question-number">{task.checkpoint}</span><span>{task.text}</span></label>) : <p className="empty-category">No items identified.</p>}</div></section>
}
function App() {
  const analysisRunner = useRef(null)
  if (!analysisRunner.current) analysisRunner.current = createAnalysisWorkflowRunner()
  const [request, setRequest] = useState(EXAMPLE_REQUEST)
  const [sourceRequest, setSourceRequest] = useState('')
  const [analysisState, setAnalysisState] = useState('idle')
  const [analysis, setAnalysis] = useState(null)
  const [error, setError] = useState('')
  const [details, setDetails] = useState([])
  const [originalStatuses, setOriginalStatuses] = useState({})
  const [brief, setBrief] = useState('')
  const [questions, setQuestions] = useState([])
  const [checked, setChecked] = useState([])
  const [completedTasks, setCompletedTasks] = useState(() => new Set())
  const [copiedBrief, setCopiedBrief] = useState('')
  const [copiedQuestions, setCopiedQuestions] = useState('')
  const loading = analysisState === 'loading'
  const checklistData = analysis ? getProjectChecklistData(analysis, originalStatuses) : null

  function chooseExample(text) { setRequest(text); setError(''); setAnalysisState('idle') }
  function clearRequest() { setRequest(''); setError(''); setAnalysisState('idle') }
  async function analyze() {
    if (!request.trim()) { setError('Enter a request or choose an example before analyzing.'); document.getElementById('request')?.focus(); return }
    const submittedText = request.trim()
    await analysisRunner.current({
      request: submittedText,
      apiBaseUrl: API_BASE_URL,
      onState: setAnalysisState,
      onError: setError,
      onAnalysis: (result) => {
        setSourceRequest(submittedText)
        setAnalysis(result)
        setDetails(result.details)
        setOriginalStatuses(getCheckpointStatusBaseline(result.details))
        setBrief(result.brief)
        setQuestions(result.questions)
        setChecked([])
        setCompletedTasks(new Set())
        document.getElementById('brief-editor')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      },
    })
  }
  async function copyBrief() { const success = await copyText(brief); setCopiedBrief(success ? 'Copied ✓' : 'Copy failed'); window.setTimeout(() => setCopiedBrief(''), 1800) }
  async function copyQuestions() { const success = await copyText(questions.map((question, index) => `${index + 1}. ${question.text}`).join('\n')); setCopiedQuestions(success ? 'Questions copied ✓' : 'Copy failed'); window.setTimeout(() => setCopiedQuestions(''), 1800) }

  return <><Navbar provider={analysis?.provider} isMocked={analysis?.isMocked} /><main><Hero /><div className="workspace"><div className="workspace-kicker" id="how-it-works"><span>FROM FIRST THOUGHT TO SHARED UNDERSTANDING</span><span>THE BRIEFREADY METHOD <b>01 — 04</b></span></div><RequestInput request={request} setRequest={(value) => { setRequest(value); setError('') }} onAnalyze={analyze} loading={loading} error={error} onClear={clearRequest} onExample={chooseExample} provider={analysis?.provider} isMocked={analysis?.isMocked} /><p className="source-preserved"><strong>Submitted source preserved:</strong> {sourceRequest || 'The original request will appear here after analysis.'}</p><StatusCards analysis={analysis} details={details} /><div id="brief-editor">{analysis && <RequirementList details={details} setDetails={setDetails} originalStatuses={originalStatuses} provider={analysis.provider} isMocked={analysis.isMocked} />}<BriefEditor brief={brief} setBrief={setBrief} onCopy={copyBrief} copied={copiedBrief} /></div>{analysis && <><ClientQuestions questions={questions} checked={checked} setChecked={setChecked} onCopy={copyQuestions} copied={copiedQuestions} /><ProjectRequirementsChecklist categories={checklistData.categories} /><ProjectCompletionChecklist tasks={checklistData.tasks} completed={completedTasks} onToggle={(id) => setCompletedTasks((current) => toggleCompletionTask(current, id))} /></>}</div></main><footer className="footer"><a className="brand footer-brand" href="#top"><span className="brand-mark">b.</span><span>brief<span className="brand-light">ready</span></span></a><span>Thoughtful projects begin with thoughtful conversations.</span><span>{analysis ? getProviderLabel(analysis.provider, analysis.isMocked) : 'LOCAL RULE-BASED REVIEW'}</span></footer></>
}

export default App
