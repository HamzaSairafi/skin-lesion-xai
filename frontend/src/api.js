export async function apiJson(path, { form, signal } = {}) {
  let response
  try {
    response = await fetch(path, form
      ? { method: 'POST', body: form, signal }
      : { signal })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error('Cannot reach the LesionCAM backend.', { cause: error })
  }

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const error = new Error(data?.error?.message ?? `Backend request failed (${response.status}).`)
    error.status = response.status
    error.code = data?.error?.code
    throw error
  }
  if (data === null) throw new Error('The backend returned an invalid JSON response.')
  return data
}

export async function canAnalyze(signal) {
  try {
    const response = await fetch('/api/analyze', { method: 'OPTIONS', signal })
    return response.ok && response.headers.get('Allow')?.split(',').some(method => method.trim() === 'POST')
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error('Cannot reach the LesionCAM backend.', { cause: error })
  }
}
