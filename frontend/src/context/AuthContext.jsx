import { createContext, useContext, useState } from 'react'
import { post } from '../api/client'

export const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try { return JSON.parse(localStorage.getItem('habit_pet_user')) } catch { return null }
  })

  const login = (tokenResponse) => {
    // The JWT arrives as an httpOnly cookie set by the backend — no localStorage storage.
    // We only persist the public user profile for UI use.
    localStorage.setItem('habit_pet_user', JSON.stringify(tokenResponse.user))
    setUser(tokenResponse.user)
  }

  const logout = async () => {
    try {
      // Ask backend to blacklist the token and clear the httpOnly cookie.
      await post('/auth/logout/')
    } catch {
      // Best-effort: clear client state regardless of network errors.
    }
    localStorage.removeItem('habit_pet_user')
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
