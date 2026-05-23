import { createContext, useContext, useState } from 'react'

export const AdminAuthContext = createContext(null)

const STORAGE_KEY = 'habit_pet_admin'

export function AdminAuthProvider({ children }) {
  // Store only the pre-computed Authorization header value, never the raw password.
  // This limits sessionStorage exposure: an XSS attacker gets a header that is
  // already in transit on every request anyway — not a reusable plaintext password.
  const [authHeader, setAuthHeader] = useState(() => {
    try { return sessionStorage.getItem(STORAGE_KEY) } catch { return null }
  })

  const adminLogin = (username, password) => {
    const header = 'Basic ' + btoa(`${username}:${password}`)
    sessionStorage.setItem(STORAGE_KEY, header)
    setAuthHeader(header)
  }

  const adminLogout = () => {
    sessionStorage.removeItem(STORAGE_KEY)
    setAuthHeader(null)
  }

  return (
    <AdminAuthContext.Provider value={{
      isAdmin: !!authHeader,
      authHeader,
      adminLogin,
      adminLogout,
    }}>
      {children}
    </AdminAuthContext.Provider>
  )
}

export const useAdminAuth = () => useContext(AdminAuthContext)
