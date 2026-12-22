const ACTIONABLE_SCOPE = /\b(?:website|web app|mobile app|app|platform|system|dashboard|portal|page|site|brand identity|packaging|product photography|newsletter sign[ -]?up|contact form|booking system|shopping cart|checkout|product listings?|product catalog(?:ue)?|inventory management|attendance|student records?|exam(?:ination)? results?|grade reports?|story template|destination index)\b/i
const PREEXISTING_ASSET = /\b(?:already\s+have|have\s+already|already\s+(?:taken|prepared|created|made|written|designed)|(?:existing|pre[- ]existing)\s+(?:product\s+)?(?:photographs?|photos?|images?|menus?|stories|content|assets?|materials?|formulas?|samples?)|(?:product\s+)?(?:photographs?|photos?|images?|menus?|stories|content|assets?|materials?|formulas?|samples?)\s+(?:are\s+)?(?:already\s+available|already\s+prepared|ready|on hand))\b/i

export function getRequirementCategories(details = [], originalStatuses = {}) {
  const categories = { confirmed: [], unclear: [], unconfirmed: [] }

  for (const detail of details) {
    for (const [index, text] of (detail.confirmed || []).entries()) {
      categories.confirmed.push({
        id: `${detail.key}:confirmed:${text.trim().toLowerCase()}`,
        checkpoint: detail.label,
        text,
        index,
      })
    }

    for (const [index, text] of (detail.unresolved || []).entries()) {
      categories.unclear.push({
        id: `${detail.key}:unresolved:${text.trim().toLowerCase()}`,
        checkpoint: detail.label,
        text,
        index,
      })
    }

    if (originalStatuses[detail.key] === 'Missing' && !(detail.confirmed || []).length && !(detail.unresolved || []).length) {
      categories.unconfirmed.push({
        id: `${detail.key}:missing`,
        checkpoint: detail.label,
        text: `${detail.label} information not provided.`,
      })
    }
  }

  return categories
}

export function getCompletionTasks(details = [], originalStatuses = {}) {
  const tasks = new Map()

  for (const detail of details) {
    if (detail.key === 'scope') {
      for (const text of detail.confirmed || []) {
        if (!ACTIONABLE_SCOPE.test(text) || PREEXISTING_ASSET.test(text)) continue
        const id = `scope:implement:${text.trim().toLowerCase()}`
        tasks.set(id, { id, text: `Implement: ${text}`, checkpoint: detail.label })
      }
    }

    for (const text of detail.unresolved || []) {
      const id = `${detail.key}:clarify:${text.trim().toLowerCase()}`
      tasks.set(id, { id, text: `Clarify: ${text}`, checkpoint: detail.label })
    }

    if (originalStatuses[detail.key] === 'Missing' && !(detail.confirmed || []).length && !(detail.unresolved || []).length) {
      const id = `${detail.key}:request-details`
      tasks.set(id, {
        id,
        text: `Request ${detail.label.toLowerCase()} details from client`,
        checkpoint: detail.label,
      })
    }
  }

  return [...tasks.values()]
}

// App uses this selector with the immutable successful analysis response,
// never the separately editable checkpoint display state.
export function getProjectChecklistData(analysis, originalStatuses = {}) {
  const sourceDetails = Array.isArray(analysis?.details) ? analysis.details : []

  return {
    categories: getRequirementCategories(sourceDetails, originalStatuses),
    tasks: getCompletionTasks(sourceDetails, originalStatuses),
  }
}

export function toggleCompletionTask(current, id) {
  const next = new Set(current)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  return next
}
