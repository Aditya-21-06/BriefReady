import assert from 'node:assert/strict'
import test from 'node:test'
import { getAnalysisErrorMessage } from './analysisErrors.js'

test('shows Gemini provider errors when the backend identifies Gemini as selected', () => {
  assert.equal(
    getAnalysisErrorMessage({ detail: { provider: 'gemini', message: 'Gemini is temporarily unavailable. Please try again.' } }),
    'Gemini is temporarily unavailable. Please try again.',
  )
})

test('does not show Gemini errors without explicit Gemini provider identity', () => {
  assert.equal(
    getAnalysisErrorMessage({ detail: 'Gemini is temporarily unavailable. Please try again.' }),
    'The backend could not analyze this request. Please try again.',
  )
  assert.equal(
    getAnalysisErrorMessage({ detail: { provider: 'rule_based', message: 'Gemini is unavailable' } }),
    'The backend could not analyze this request. Please try again.',
  )
})

test('preserves ordinary backend validation messages', () => {
  assert.equal(getAnalysisErrorMessage({ detail: 'Request body is invalid.' }), 'Request body is invalid.')
  assert.equal(getAnalysisErrorMessage({ detail: [{ msg: 'Field required' }] }), 'Field required')
})
