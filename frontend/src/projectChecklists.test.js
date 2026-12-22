import test from 'node:test'
import assert from 'node:assert/strict'
import {
  getCompletionTasks,
  getProjectChecklistData,
  getRequirementCategories,
  toggleCompletionTask,
} from './projectChecklists.js'

const details = [
  {
    key: 'scope',
    label: 'Scope & deliverables',
    status: 'Unclear',
    confirmed: ['website', 'product photography', 'photos ready'],
    unresolved: ['database choice'],
  },
  { key: 'budget', label: 'Budget', status: 'Missing', confirmed: [], unresolved: [] },
  { key: 'audience', label: 'Audience', status: 'Missing', confirmed: [], unresolved: [] },
  { key: 'timeline', label: 'Timeline', status: 'Confirmed', confirmed: ['in two months'], unresolved: [] },
]

const baseline = {
  scope: 'Unclear',
  budget: 'Missing',
  audience: 'Missing',
  timeline: 'Confirmed',
}

test('categorizes confirmed, unresolved, and originally missing data', () => {
  const result = getRequirementCategories(details, baseline)

  assert.deepEqual(result.confirmed.map((item) => item.text), [
    'website',
    'product photography',
    'photos ready',
    'in two months',
  ])
  assert.deepEqual(result.unclear.map((item) => item.text), ['database choice'])
  assert.deepEqual(result.unconfirmed.map((item) => item.text), [
    'Budget information not provided.',
    'Audience information not provided.',
  ])
})

test('empty categories remain empty and no unsupported requirements are added', () => {
  const result = getRequirementCategories(
    [{ key: 'scope', label: 'Scope', confirmed: [], unresolved: [] }],
    { scope: 'Confirmed' },
  )

  assert.deepEqual(result, { confirmed: [], unclear: [], unconfirmed: [] })
})

test('tasks are limited to actionable scope, unresolved decisions, and missing checkpoints; duplicates removed', () => {
  const source = [...details, { ...details[0], confirmed: ['website'] }]
  const tasks = getCompletionTasks(source, baseline)

  assert.deepEqual(tasks.map((task) => task.text), [
    'Implement: website',
    'Implement: product photography',
    'Clarify: database choice',
    'Request budget details from client',
    'Request audience details from client',
  ])
  assert.equal(new Set(tasks.map((task) => task.id)).size, tasks.length)
})

test('pre-existing product photographs are not implementation tasks', () => {
  const source = [{
    key: 'scope',
    label: 'Scope & deliverables',
    confirmed: ['We already have product photographs'],
    unresolved: [],
  }]

  assert.deepEqual(getCompletionTasks(source), [])
})

test('having a newsletter sign-up does not suppress its implementation task', () => {
  const source = [{
    key: 'scope',
    label: 'Scope & deliverables',
    confirmed: ['We have a newsletter sign-up'],
    unresolved: [],
  }]

  assert.deepEqual(
    getCompletionTasks(source).map((task) => task.text),
    ['Implement: We have a newsletter sign-up'],
  )
})

test('checklist selector uses original analysis when display statuses are manually overridden', () => {
  const analysis = {
    details: details.map((detail) => ({
      ...detail,
      confirmed: [...detail.confirmed],
      unresolved: [...detail.unresolved],
    })),
  }
  const displayDetails = analysis.details.map((detail) => ({ ...detail }))

  // Simulate status dropdown changes in the separate editable display state.
  displayDetails.find((detail) => detail.key === 'scope').status = 'Confirmed'
  displayDetails.find((detail) => detail.key === 'budget').status = 'Unclear'
  displayDetails.find((detail) => detail.key === 'audience').status = 'Confirmed'

  assert.equal(displayDetails.find((detail) => detail.key === 'scope').status, 'Confirmed')
  assert.equal(analysis.details.find((detail) => detail.key === 'scope').status, 'Unclear')
  assert.equal(displayDetails.find((detail) => detail.key === 'budget').status, 'Unclear')
  assert.equal(analysis.details.find((detail) => detail.key === 'budget').status, 'Missing')

  // This is the same analysis-only selector App.jsx uses for both checklist sections.
  const checklist = getProjectChecklistData(analysis, baseline)

  assert.deepEqual(checklist.categories.confirmed.map((item) => item.text), [
    'website',
    'product photography',
    'photos ready',
    'in two months',
  ])
  assert.deepEqual(checklist.categories.unclear.map((item) => item.text), ['database choice'])
  assert.deepEqual(checklist.categories.unconfirmed.map((item) => item.text), [
    'Budget information not provided.',
    'Audience information not provided.',
  ])
  assert.deepEqual(checklist.tasks.map((task) => task.text), [
    'Implement: website',
    'Implement: product photography',
    'Clarify: database choice',
    'Request budget details from client',
    'Request audience details from client',
  ])
})

test('completion task toggles add and remove independently', () => {
  const one = toggleCompletionTask(new Set(), 'scope:implement:website')
  assert.equal(one.has('scope:implement:website'), true)
  assert.equal(toggleCompletionTask(one, 'scope:implement:website').size, 0)
})
