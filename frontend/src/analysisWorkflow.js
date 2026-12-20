import { getAnalysisErrorMessage } from './analysisErrors.js'

const MOCK_PROVIDER_HEADER = 'x-briefready-test-provider'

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
    const response = await fetchImpl(`${apiBaseUrl}/api/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ request: submittedText }),
    })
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
    const message = error instanceof TypeError
      ? 'Could not connect to the local backend. Start or restart the FastAPI server and try again.'
      : error.message || 'The request could not be reviewed. Please try again.'
    onError(message)
    onState('error')
    return null
  }
}
