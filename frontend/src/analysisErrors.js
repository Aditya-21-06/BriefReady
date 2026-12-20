const GENERIC_ANALYSIS_ERROR = 'The backend could not analyze this request. Please try again.'

export function getAnalysisErrorMessage(payload) {
  const detail = payload?.detail

  if (Array.isArray(detail)) {
    return detail.map((item) => item.msg).filter(Boolean).join('; ') || GENERIC_ANALYSIS_ERROR
  }

  if (detail && typeof detail === 'object') {
    return detail.provider === 'gemini' && typeof detail.message === 'string'
      ? detail.message
      : GENERIC_ANALYSIS_ERROR
  }

  if (typeof detail !== 'string' || !detail) return GENERIC_ANALYSIS_ERROR
  if (/\bgemini\b/i.test(detail)) return GENERIC_ANALYSIS_ERROR
  return detail
}
