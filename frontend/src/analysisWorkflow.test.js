import assert from 'node:assert/strict'
import test from 'node:test'
import { createAnalysisWorkflowRunner, getCheckpointCounts, getCheckpointStatusBaseline, getManualStatusAdjustedKeys, getProviderLabel, runAnalysisWorkflow, updateCheckpointStatus } from './analysisWorkflow.js'

const REQUESTS = {
  ecommerce: 'Online store for handmade jewellery with product listings, images, shopping cart and contact options. Payment method and delivery partner are undecided. Budget is not decided. Launch before the festival season.',
  students: 'A college needs a system for student records, attendance and examination results. Teachers update attendance, administrators manage accounts and students view results. Delivery is required in two months. Database and parent login access are undecided.',
  vague: 'I need a modern website for my business as soon as possible. It should be attractive and easy to use. Budget and exact features are not decided.',
}

const CHECKPOINTS = [
  ['overview', 'Project overview'],
  ['audience', 'Audience'],
  ['scope', 'Scope & deliverables'],
  ['timeline', 'Timeline'],
  ['budget', 'Budget'],
]

test('jewellery business summary follows the five visible checkpoint statuses', () => {
  const response = {
    confirmedCount: 2,
    details: [
    { key: 'overview', status: 'Confirmed' },
    { key: 'audience', status: 'Confirmed' },
    { key: 'scope', status: 'Confirmed' },
    { key: 'timeline', status: 'Confirmed' },
    { key: 'budget', status: 'Missing' },
    ],
  }

  const counts = getCheckpointCounts(response.details)
  assert.deepEqual(counts, { confirmed: 4, unclear: 0, missing: 1 })
  assert.equal(counts.confirmed + counts.unclear + counts.missing, 5)
})

test('checkpoint counts stay exhaustive for mixed unclear and missing statuses', () => {
  const combinations = [
    ['Confirmed', 'Unclear', 'Missing', 'Confirmed', 'Unclear'],
    ['Missing', 'Missing', 'Missing', 'Missing', 'Missing'],
    ['Confirmed', 'Confirmed', 'Confirmed', 'Confirmed', 'Confirmed'],
    ['Unclear', 'Unclear', 'Unclear', 'Unclear', 'Unclear'],
  ]

  for (const statuses of combinations) {
    const counts = getCheckpointCounts(statuses.map((status) => ({ status })))
    assert.equal(counts.confirmed + counts.unclear + counts.missing, 5)
    assert.deepEqual(counts, {
      confirmed: statuses.filter((status) => status === 'Confirmed').length,
      unclear: statuses.filter((status) => status === 'Unclear').length,
      missing: statuses.filter((status) => status === 'Missing').length,
    })
  }
})

test('manual checkpoint status changes are marked and restoring the original clears the mark', () => {
  const details = CASES[0].analysis.details
  const originalStatuses = getCheckpointStatusBaseline(details)
  const adjustedDetails = updateCheckpointStatus(details, 2, 'Confirmed')

  assert.deepEqual([...getManualStatusAdjustedKeys(adjustedDetails, originalStatuses)], ['scope'])
  assert.equal(getCheckpointCounts(adjustedDetails).confirmed, getCheckpointCounts(details).confirmed + 1)

  const restoredDetails = updateCheckpointStatus(adjustedDetails, 2, originalStatuses.scope)
  assert.deepEqual([...getManualStatusAdjustedKeys(restoredDetails, originalStatuses)], [])
  assert.deepEqual(getCheckpointCounts(restoredDetails), getCheckpointCounts(details))
})

test('a successful new analysis becomes the status baseline', () => {
  const firstBaseline = getCheckpointStatusBaseline(CASES[0].analysis.details)
  const adjustedDetails = updateCheckpointStatus(CASES[0].analysis.details, 2, 'Confirmed')
  assert.deepEqual([...getManualStatusAdjustedKeys(adjustedDetails, firstBaseline)], ['scope'])

  const nextAnalysisDetails = CASES[1].analysis.details
  const nextBaseline = getCheckpointStatusBaseline(nextAnalysisDetails)
  assert.deepEqual([...getManualStatusAdjustedKeys(nextAnalysisDetails, nextBaseline)], [])
  assert.deepEqual(nextBaseline, Object.fromEntries(nextAnalysisDetails.map(({ key, status }) => [key, status])))
})

test('manual status updates leave the generated brief and questions unchanged', () => {
  const analysis = CASES[0].analysis
  const originalBrief = analysis.brief
  const originalQuestions = analysis.questions

  const adjustedDetails = updateCheckpointStatus(analysis.details, 2, 'Confirmed')

  assert.equal(adjustedDetails[2].status, 'Confirmed')
  assert.equal(analysis.brief, originalBrief)
  assert.equal(analysis.questions, originalQuestions)
})

function makeAnalysis(checkpoints, questions) {
  const details = CHECKPOINTS.map(([key, label]) => {
    const values = checkpoints[key] ?? { confirmed: [], unresolved: [], evidence: [] }
    const status = values.unresolved.length ? 'Unclear' : values.confirmed.length ? 'Confirmed' : 'Missing'
    return {
      key, label, icon: '*', question: 'Model question is ignored.',
      ...values, status, detail: status,
    }
  })
  const brief = details.map((detail) => {
    const lines = [detail.label]
    if (detail.confirmed.length) lines.push('Confirmed requirements:', ...detail.confirmed.map((item) => `- ${item}`))
    if (detail.unresolved.length) lines.push('Unresolved decisions:', ...detail.unresolved.map((item) => `- ${item}`))
    if (!detail.confirmed.length && !detail.unresolved.length) lines.push('No details identified.')
    return lines.join('\n')
  }).join('\n\n')
  return {
    details,
    brief,
    questions,
    confirmedCount: details.filter((detail) => detail.status === 'Confirmed').length,
    provider: 'gemini',
  }
}

const CASES = [
  {
    name: 'e-commerce', request: REQUESTS.ecommerce,
    analysis: makeAnalysis({
      overview: { confirmed: ['Online store for handmade jewellery'], unresolved: [], evidence: ['Online store for handmade jewellery'] },
      scope: { confirmed: ['product listings', 'images', 'shopping cart', 'contact options'], unresolved: ['Payment method', 'delivery partner'], evidence: ['product listings', 'images', 'shopping cart', 'contact options', 'Payment method', 'delivery partner'] },
      timeline: { confirmed: ['before the festival season'], unresolved: ['festival season'], evidence: ['before the festival season'] },
      budget: { confirmed: [], unresolved: ['Budget is not decided'], evidence: ['Budget is not decided'] },
    }, [
      { text: 'Which payment methods should be supported?', source: 'Scope & deliverables' },
      { text: 'Which delivery partner should be used?', source: 'Scope & deliverables' },
      { text: 'What date does the festival-season deadline refer to?', source: 'Timeline' },
      { text: 'What budget range or spending limit should we plan around?', source: 'Budget' },
      { text: 'Who are the primary users, and what roles do they have?', source: 'Audience' },
    ]),
  },
  {
    name: 'student management', request: REQUESTS.students,
    analysis: makeAnalysis({
      overview: { confirmed: ['a system for student records'], unresolved: [], evidence: ['a system for student records'] },
      audience: { confirmed: ['Teachers', 'administrators', 'students'], unresolved: [], evidence: ['Teachers', 'administrators', 'students'] },
      scope: { confirmed: ['student records', 'attendance', 'examination results', 'manage accounts', 'view results'], unresolved: ['Database', 'parent login access'], evidence: ['student records', 'attendance', 'examination results', 'manage accounts', 'view results', 'Database', 'parent login access'] },
      timeline: { confirmed: ['two months'], unresolved: [], evidence: ['two months'] },
    }, [
      { text: 'Which database should the project use?', source: 'Scope & deliverables' },
      { text: 'Should parents have login access?', source: 'Scope & deliverables' },
      { text: 'What budget range or spending limit should we plan around?', source: 'Budget' },
    ]),
  },
  {
    name: 'vague request', request: REQUESTS.vague,
    analysis: makeAnalysis({
      overview: { confirmed: ['modern website for my business'], unresolved: [], evidence: ['modern website for my business'] },
      scope: { confirmed: ['attractive', 'easy to use'], unresolved: ['exact features'], evidence: ['attractive', 'easy to use', 'exact features'] },
      timeline: { confirmed: [], unresolved: ['as soon as possible'], evidence: ['as soon as possible'] },
      budget: { confirmed: [], unresolved: ['Budget'], evidence: ['Budget'] },
    }, [
      { text: 'Could you clarify the unresolved decision about “exact features”?', source: 'Scope & deliverables' },
      { text: 'What exact date or milestone should we plan for regarding “as soon as possible”?', source: 'Timeline' },
      { text: 'What budget range or spending limit should we plan around?', source: 'Budget' },
      { text: 'Who are the primary users, and what roles do they have?', source: 'Audience' },
    ]),
  },
]

function mockResponse(payload, { ok = true, testProvider = true, detail } = {}) {
  return {
    ok,
    headers: { get: (name) => name.toLowerCase() === 'x-briefready-test-provider' && testProvider ? 'true' : null },
    json: async () => ok ? payload : { detail },
  }
}

for (const scenario of CASES) {
  test(`submission workflow renders complete ${scenario.name} mock analysis`, async () => {
    const states = []
    let error = 'old error'
    let analysis
    const calls = []
    const fetchImpl = async (...args) => {
      calls.push(args)
      return mockResponse(scenario.analysis)
    }

    const result = await runAnalysisWorkflow({
      request: scenario.request,
      apiBaseUrl: 'https://briefready-backend.test',
      fetchImpl,
      onState: (state) => states.push(state),
      onError: (message) => { error = message },
      onAnalysis: (value) => { analysis = value },
    })

    assert.deepEqual(states, ['loading', 'ready'])
    assert.equal(error, '')
    assert.equal(calls.length, 1)
    assert.equal(calls[0][0], 'https://briefready-backend.test/api/analyze')
    assert.equal(calls[0][1].method, 'POST')
    assert.deepEqual(JSON.parse(calls[0][1].body), { request: scenario.request })
    assert.equal(result, analysis)
    assert.equal(result.provider, 'gemini')
    assert.equal(result.isMocked, true)
    assert.equal(getProviderLabel(result.provider, result.isMocked), 'MOCKED GEMINI TEST')
    assert.deepEqual(result.details.map(({ key, label }) => [key, label]), CHECKPOINTS)

    for (const detail of result.details) {
      const section = result.brief.split(`${detail.label}\n`, 2)[1].split('\n\n', 1)[0]
      const confirmedSection = section.split('Unresolved decisions:', 1)[0]
      for (const requirement of detail.confirmed) {
        assert.ok(confirmedSection.includes(`- ${requirement}`), `${requirement} omitted from ${detail.label}`)
        assert.ok(scenario.request.includes(requirement), `${requirement} has no matching source evidence`)
      }
      for (const decision of detail.unresolved) {
        assert.ok(scenario.request.includes(decision), `${decision} has no matching source evidence`)
        assert.ok(!confirmedSection.includes(`- ${decision}`), `${decision} was presented as confirmed`)
      }
      for (const evidence of detail.evidence) assert.ok(scenario.request.includes(evidence))
      if (detail.status !== 'Confirmed') {
        assert.ok(result.questions.some((question) => question.source === detail.label))
      }
    }

    assert.deepEqual(new Set(result.questions.map((question) => question.text)), new Set(scenario.analysis.questions.map((question) => question.text)))
    assert.equal(result.questions.length, new Set(result.questions.map((question) => question.text.toLowerCase())).size)
    assert.ok(result.questions.every((question) => question.text.trim().endsWith('?')))
    assert.ok(result.questions.every((question) => result.details.some((detail) => detail.label === question.source)))
  })
}

test('workflow enters a useful error state when the backend fails', async () => {
  const states = []
  let error = ''
  const result = await runAnalysisWorkflow({
    request: REQUESTS.ecommerce,
    apiBaseUrl: 'https://briefready-backend.test',
    fetchImpl: async () => mockResponse(null, { ok: false, detail: 'Backend test failure.' }),
    onState: (state) => states.push(state),
    onError: (message) => { error = message },
  })
  assert.equal(result, null)
  assert.deepEqual(states, ['loading', 'error'])
  assert.equal(error, 'Backend test failure.')
})

test('manual retry after a Gemini 503 resubmits the unchanged request and can succeed', async () => {
  const submittedBodies = []
  const states = []
  let error = ''
  let call = 0
  const fetchImpl = async (_url, options) => {
    submittedBodies.push(JSON.parse(options.body))
    call += 1
    return call === 1
      ? mockResponse(null, { ok: false, detail: { provider: 'gemini', message: 'Gemini is temporarily unavailable. Please try again.' } })
      : mockResponse(CASES[0].analysis)
  }
  const options = {
    request: REQUESTS.ecommerce,
    fetchImpl,
    onState: (state) => states.push(state),
    onError: (message) => { error = message },
  }

  assert.equal(await runAnalysisWorkflow(options), null)
  assert.equal(error, 'Gemini is temporarily unavailable. Please try again.')
  const result = await runAnalysisWorkflow(options)

  assert.equal(result.provider, 'gemini')
  assert.equal(result.details.length, 5)
  assert.deepEqual(submittedBodies, [
    { request: REQUESTS.ecommerce },
    { request: REQUESTS.ecommerce },
  ])
  assert.deepEqual(states, ['loading', 'error', 'loading', 'ready'])
  assert.equal(error, '')
})

test('analysis runner prevents duplicate submissions while one request is active', async () => {
  const releases = []
  const calls = []
  const workflow = (options) => {
    calls.push(options)
    return new Promise((resolve) => { releases.push(resolve) })
  }
  const run = createAnalysisWorkflowRunner(workflow)
  const first = run({ request: REQUESTS.ecommerce })
  const duplicate = await run({ request: REQUESTS.vague })

  assert.equal(duplicate, null)
  assert.equal(calls.length, 1)
  assert.equal(calls[0].request, REQUESTS.ecommerce)
  releases[0]('success')
  assert.equal(await first, 'success')
  const second = run({ request: REQUESTS.vague })
  releases[1]('next success')
  assert.equal(await second, 'next success')
  assert.equal(calls.length, 2)
})

test('a response without the test marker is labelled as live provider output', async () => {
  const result = await runAnalysisWorkflow({
    request: REQUESTS.ecommerce,
    apiBaseUrl: 'https://briefready-backend.test',
    fetchImpl: async () => mockResponse(CASES[0].analysis, { testProvider: false }),
  })
  assert.equal(result.isMocked, false)
  assert.equal(getProviderLabel(result.provider, result.isMocked), 'GEMINI AI ANALYSIS')
})

test('fetch network TypeErrors use provider-neutral wording', async () => {
  let error = ''
  await runAnalysisWorkflow({
    request: REQUESTS.ecommerce,
    fetchImpl: async () => { throw new TypeError('Failed to fetch') },
    onError: (message) => { error = message },
  })
  assert.equal(error, 'Could not reach the BriefReady API. Check your connection and try again.')
  assert.ok(!error.toLowerCase().includes('local backend'))
})

test('TypeErrors while handling a response are not mislabeled as network failures', async () => {
  let error = ''
  const response = mockResponse(CASES[0].analysis)
  response.headers.get = () => { throw new TypeError('header processing failed') }
  await runAnalysisWorkflow({ request: REQUESTS.ecommerce, fetchImpl: async () => response, onError: (message) => { error = message } })
  assert.equal(error, 'header processing failed')
})
