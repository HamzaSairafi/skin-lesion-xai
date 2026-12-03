async function request(path, { form, signal }) {
  let response
  try {
    response = await fetch(path, form
      ? { method: 'POST', body: form, signal }
      : { signal })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error('Cannot reach the LesionCAM backend.', { cause: error })
  }

  if (!response.ok) {
    const data = await response.json().catch(() => null)
    const error = new Error(data?.error?.message ?? `Backend request failed (${response.status}).`)
    error.status = response.status
    error.code = data?.error?.code
    throw error
  }
  return response
}

export async function apiJson(path, options = {}) {
  const response = await request(path, options)
  const data = await response.json().catch(() => null)
  if (data === null) throw new Error('The backend returned an invalid JSON response.')
  return data
}

export async function apiBlob(path, options = {}) {
  const response = await request(path, options)
  return response.blob()
}
