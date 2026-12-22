import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { LoadingState } from './components/ui/feedback'
import { useAuth } from './contexts/AuthContext'
import { AppLayout } from './layouts/AppLayout'
import { PublicLayout } from './layouts/PublicLayout'
import { appBasePath } from './services/api'

const Home = lazy(() => import('./pages/home'))
const Guides = lazy(() => import('./pages/guides'))
const GuideDetail = lazy(() => import('./pages/guide-detail'))
const Emergency = lazy(() => import('./pages/emergency'))
const SignIn = lazy(() => import('./pages/signin'))
const SignUp = lazy(() => import('./pages/signup'))
const ForgotPassword = lazy(() => import('./pages/forgot-password'))
const ResetPassword = lazy(() => import('./pages/reset-password'))
const Dashboard = lazy(() => import('./pages/dashboard'))
const Records = lazy(() => import('./pages/records'))
const RecordDetail = lazy(() => import('./pages/record-detail'))
const Recovery = lazy(() => import('./pages/recovery'))
const Timeline = lazy(() => import('./pages/timeline'))
const Assistant = lazy(() => import('./pages/assistant'))
const Medications = lazy(() => import('./pages/medications'))
const Scan = lazy(() => import('./pages/scan'))
const FollowUps = lazy(() => import('./pages/followups'))
const Tasks = lazy(() => import('./pages/tasks'))
const Warnings = lazy(() => import('./pages/warnings'))
const Notifications = lazy(() => import('./pages/notifications'))
const Analytics = lazy(() => import('./pages/analytics'))
const Caregivers = lazy(() => import('./pages/caregivers'))
const Profile = lazy(() => import('./pages/profile'))
const Admin = lazy(() => import('./pages/admin'))
const EmergencyCardPage = lazy(() => import('./pages/emergency-card'))
const EmergencyCardPublic = lazy(() => import('./pages/emergency-card-public'))
const NotFound = lazy(() => import('./pages/not-found'))

/** Blocks protected routes until the session is known. */
function AuthGate() {
  const { user, ready } = useAuth()
  const location = useLocation()
  if (!ready) return <LoadingState />
  if (!user) return <Navigate to="/signin" replace state={{ from: location.pathname }} />
  return <Outlet />
}

/** Signed-in users skip the auth pages. */
function GuestGate() {
  const { user, ready } = useAuth()
  if (ready && user) return <Navigate to="/app" replace />
  return <Outlet />
}

export default function App() {
  return (
    <BrowserRouter basename={appBasePath || undefined}>
      <Suspense fallback={<LoadingState />}>
        <Routes>
          <Route element={<PublicLayout />}>
            <Route path="/" element={<Home />} />
            <Route path="/guides" element={<Guides />} />
            <Route path="/guides/:slug" element={<GuideDetail />} />
            <Route path="/emergency" element={<Emergency />} />
            <Route path="*" element={<NotFound />} />
          </Route>

          {/* Public emergency card view - no sign-in required (token in the URL). */}
          <Route path="/emergency-card/:token" element={<EmergencyCardPublic />} />

          <Route element={<GuestGate />}>
            <Route path="/signin" element={<SignIn />} />
            <Route path="/signup" element={<SignUp />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/reset-password" element={<ResetPassword />} />
          </Route>

          <Route element={<AuthGate />}>
            <Route path="/app" element={<AppLayout />}>
              <Route index element={<Dashboard />} />
              <Route path="records" element={<Records />} />
              <Route path="records/:id" element={<RecordDetail />} />
              <Route path="recovery" element={<Recovery />} />
              <Route path="timeline" element={<Timeline />} />
              <Route path="assistant" element={<Assistant />} />
              <Route path="medications" element={<Medications />} />
              <Route path="scan" element={<Scan />} />
              <Route path="followups" element={<FollowUps />} />
              <Route path="tasks" element={<Tasks />} />
              <Route path="warnings" element={<Warnings />} />
              <Route path="notifications" element={<Notifications />} />
              <Route path="analytics" element={<Analytics />} />
              <Route path="caregivers" element={<Caregivers />} />
              <Route path="emergency-card" element={<EmergencyCardPage />} />
              <Route path="profile" element={<Profile />} />
              <Route path="admin" element={<Admin />} />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Route>
        </Routes>
      </Suspense>
    </BrowserRouter>
  )
}
