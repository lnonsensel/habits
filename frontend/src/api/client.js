const TOKEN_KEY = 'habit_pet_token'

export function saveToken(token) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

function authHeader() {
  const token = localStorage.getItem(TOKEN_KEY)
  return token ? { Authorization: `Bearer ${token}` } : {}
}

async function request(path, options = {}) {
  const res = await fetch(path, {
    headers: {
      'Content-Type': 'application/json',
      ...authHeader(),
      ...options.headers,
    },
    ...options,
  })

  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw { status: res.status, detail: body.detail ?? 'Ошибка запроса' }
  }

  if (res.status === 204) return null
  return res.json()
}

export const get  = (path)        => request(path)
export const post = (path, data)  => request(path, { method: 'POST',   body: JSON.stringify(data) })
export const put  = (path, data)  => request(path, { method: 'PUT',    body: JSON.stringify(data) })
export const del  = (path)        => request(path, { method: 'DELETE' })
