import { getAnalysisErrorMessage } from './analysisErrors.js'

const MOCK_PROVIDER_HEADER = 'x-briefready-test-provider'
const CHECKPOINT_COUNT = 5

export function getCheckpointStatusBaseline(details = []) {
  return Object.fromEntries(details.map(({ key, status }) => [key, status]))
}

export function updateCheckpointStatus(details, index, status) {
  return details.map((item, itemIndex) => itemIndex === index ? { ...item, status } : item)
}

export function getManualStatusAdjustedKeys(details = [], originalStatuses = {}) {
  return new Set(details
    .filter((detail) => Object.hasOwn(originalStatuses, detail.key) && detail.status !== originalStatuses[detail.key])
    .map((detail) => detail.key))
}

export function createAnalysisWorkflowRunner(workflow = runAnalysisWorkflow) {
  let inFlight = false
  return async (options) => {
    if (inFlight) return null
    inFlight = true
    try {
      return await workflow(options)
    } finally {
      inFlight = false
    }
  }
}

export function getCheckpointCounts(details = []) {
  const counts = { confirmed: 0, unclear: 0, missing: 0 }
  for (const detail of details.slice(0, CHECKPOINT_COUNT)) {
    const status = detail.status?.toLowerCase()
    if (status === 'confirmed') counts.confirmed += 1
    else if (status === 'unclear') counts.unclear += 1
    else counts.missing += 1
  }
  counts.missing += CHECKPOINT_COUNT - Math.min(details.length, CHECKPOINT_COUNT)
  return counts
}

export function getProviderLabel(provider, isMocked = false) {
  if (provider === 'gemini') return isMocked ? 'MOCKED GEMINI TEST' : 'GEMINI AI ANALYSIS'
  if (provider === 'rule_based') return 'LOCAL RULE-BASED'
  return 'UNKNOWN ANALYSIS PROVIDER'
}

export async function runAnalysisWorkflow({
  request,
  apiBaseUrl = '',
  fetchImpl = globalThis.fetch,
  onState = () => {},
  onError = () => {},
  onAnalysis = () => {},
}) {
  const submittedText = request.trim()
  if (!submittedText) {
    const message = 'Enter a request or choose an example before analyzing.'
    onError(message)
    onState('error')
    return null
  }

  onError('')
  onState('loading')
  try {
    let response
    try {
      response = await fetchImpl(`${apiBaseUrl}/api/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ request: submittedText }),
      })
    } catch (error) {
      if (error instanceof TypeError) {
        throw new Error('Could not reach the BriefReady API. Check your connection and try again.')
      }
      throw error
    }
    let result
    try {
      result = await response.json()
    } catch {
      throw new Error('The backend returned an invalid response. Check the backend URL and try again.')
    }

    if (!response.ok) throw new Error(getAnalysisErrorMessage(result))
    if (!result || !['gemini', 'rule_based'].includes(result.provider)) {
      throw new Error('The backend returned an unknown analysis provider. Restart the backend and try again.')
    }

    const analysis = {
      ...result,
      isMocked: response.headers?.get(MOCK_PROVIDER_HEADER) === 'true',
    }
    onAnalysis(analysis)
    onState('ready')
    return analysis
  } catch (error) {
    const message = error.message || 'The request could not be reviewed. Please try again.'
    onError(message)
    onState('error')
    return null
  }
}
