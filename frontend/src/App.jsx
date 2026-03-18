import React from 'react'
import { BrowserRouter, Routes, Route, Link } from 'react-router-dom'
import ChatPage from './pages/ChatPage.jsx'
import AdminPage from './pages/AdminPage.jsx'

export default function App() {
  return (
    <BrowserRouter>
      <div className="min-h-screen bg-gray-50 flex flex-col">
        <nav className="bg-white border-b border-gray-200 px-6 py-3 flex items-center gap-6">
          <span className="font-semibold text-gray-800 text-lg">Product Copilot</span>
          <Link
            to="/"
            className="text-blue-600 hover:text-blue-800 font-medium"
            data-testid="app-nav-copilot-link"
          >
            Copilot
          </Link>
          <Link
            to="/admin"
            className="text-blue-600 hover:text-blue-800 font-medium"
            data-testid="app-nav-admin-link"
          >
            Admin
          </Link>
        </nav>
        <main className="flex-1">
          <Routes>
            <Route path="/" element={<ChatPage />} />
            <Route path="/admin" element={<AdminPage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
