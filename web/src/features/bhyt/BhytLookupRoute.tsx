import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '@/features/auth/useAuth'

/** Tra cứu dành cho mọi người dùng đăng nhập; không mở quyền xem hồ sơ ca. */
export function BhytLookupRoute() {
  const { isAuthenticated, isDemoMode, isLoading, session, signOutReason } = useAuth()
  const location = useLocation()
  if (isLoading) return <div role="status" aria-live="polite" className="p-4 text-sm text-fg-muted">Đang kiểm tra phiên làm việc…</div>
  if (!isAuthenticated && !isDemoMode) {
    return <Navigate to="/dang-nhap" replace state={{ from: `${location.pathname}${location.search}`, ...(signOutReason ? { reason: signOutReason } : {}) }} />
  }
  return <Outlet key={session ? `${session.user.id}:${session.phienId}` : 'demo'} />
}
