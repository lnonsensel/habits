// Auth is now cookie-based (httpOnly Set-Cookie from /auth/login/).
// The browser sends the cookie automatically on same-origin requests,
// so no token is stored in localStorage and no Authorization header is built here.

async function request(path, options = {}) {
  const res = await fetch(path, {
    credentials: 'include',   // send the httpOnly access_token cookie
    headers: {
      'Content-Type': 'application/json',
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
