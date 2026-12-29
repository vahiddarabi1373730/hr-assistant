import { lazy, Suspense } from "react"
import { Navigate, Outlet, Route, Routes, useLocation } from "react-router"
import { Box, CircularProgress } from "@/components/ui-compat"
import { useAuth } from "@/auth"
import { AppShell } from "@/components/shell"
import { LoginPage } from "@/pages/login"
import { SignupPage } from "@/pages/signup"
const ResumesPage = lazy(() =>
  import("@/pages/resumes").then((module) => ({ default: module.ResumesPage })),
)
const UploadPage = lazy(() =>
  import("@/pages/upload").then((module) => ({ default: module.UploadPage })),
)
const CandidateBankPage = lazy(() =>
  import("@/pages/candidates").then((module) => ({
    default: module.CandidateBankPage,
  })),
)
const CandidatePage = lazy(() =>
  import("@/pages/candidate-profile").then((module) => ({
    default: module.CandidatePage,
  })),
)
const ReviewPage = lazy(() => import("@/pages/review").then(module => ({ default: module.ReviewPage })))
const IngestionSettingsPage = lazy(() => import("@/pages/ingestion-settings").then(module => ({ default: module.IngestionSettingsPage })))
const PipelinePage = lazy(() => import("@/pages/pipeline").then(module => ({ default: module.PipelinePage })))
// const RolesPage = lazy(() => import("@/pages/roles").then(module => ({ default: module.RolesPage })))
const MarketJobsPage = lazy(() => import("@/pages/market-jobs").then(module => ({ default: module.MarketJobsPage })))
const MarketJobReferencesPage = lazy(() => import("@/pages/market-job-references").then(module => ({ default: module.MarketJobReferencesPage })))
const EmployerJobsPage = lazy(() => import("@/pages/employer-jobs").then(module => ({ default: module.EmployerJobsPage })))
const RoleRankingsPage = lazy(() => import("@/pages/role-rankings").then(module => ({ default: module.RoleRankingsPage })))
const SearchPage = lazy(() => import("@/pages/search").then(module => ({ default: module.SearchPage })))
const BookingPage = lazy(() => import("@/pages/booking").then(module => ({ default: module.BookingPage })))
const EventsPage = lazy(() => import("@/pages/events").then(module => ({ default: module.EventsPage })))
const EventDetailPage = lazy(() => import("@/pages/event-detail").then(module => ({ default: module.EventDetailPage })))
const EventRSVPPage = lazy(() => import("@/pages/event-rsvp").then(module => ({ default: module.EventRSVPPage })))
const UserAdminPage = lazy(() => import("@/pages/user-admin").then(module => ({ default: module.UserAdminPage })))
const PeopleWorkflowsPage = lazy(() => import("@/pages/people-workflows").then(module => ({ default: module.PeopleWorkflowsPage })))
const PeopleWorkflowDetailPage = lazy(() => import("@/pages/people-workflows").then(module => ({ default: module.PeopleWorkflowDetailPage })))
const PeopleRequestsPage = lazy(() => import("@/pages/people-requests").then(module => ({ default: module.PeopleRequestsPage })))
const DepartmentsPage = lazy(() => import("@/pages/departments").then(module => ({ default: module.DepartmentsPage })))
const PeopleRequestDetailPage = lazy(() => import("@/pages/people-requests").then(module => ({ default: module.PeopleRequestDetailPage })))
const AccountActionsPage = lazy(() => import("@/pages/account-actions").then(module => ({ default: module.AccountActionsPage })))
const JobSeekerPage = lazy(() => import("@/pages/job-seeker").then(module => ({ default: module.JobSeekerPage })))
const ResumeBuilderPage = lazy(() => import("@/pages/resume-builder").then(module => ({ default: module.ResumeBuilderPage })))

function Protected({ children }: { children: React.ReactNode }) {
  const { me, loading } = useAuth()
  const location = useLocation()
  if (loading)
    return (
      <Box sx={{ display: "grid", placeItems: "center", minHeight: "100svh" }}>
        <CircularProgress aria-label="در حال بارگذاری" />
      </Box>
    )
  if (!me) {
    const from = `${location.pathname}${location.search}${location.hash}`
    return <Navigate to="/login" state={{ from }} replace />
  }
  return children
}

function ProtectedShell() {
  return <Protected><Workspace /></Protected>
}

function Workspace() {
  const { me } = useAuth()
  const { pathname } = useLocation()
  if (me?.user_type === "job_seeker" && !["/job-matches", "/resume-analysis", "/resume-builder"].includes(pathname)) {
    return <Navigate to="/job-matches" replace />
  }
  return <AppShell><Outlet /></AppShell>
}

function JobSeekerRoute({ mode }: { mode: "matches" | "analysis" }) {
  const { me } = useAuth()
  return <JobSeekerPage key={`${me?.id}:${mode}`} mode={mode} />
}

export default function App() {
  return (
    <Suspense
      fallback={
        <Box
          sx={{ display: "grid", placeItems: "center", minHeight: "100svh" }}
        >
          <CircularProgress aria-label="در حال بارگذاری صفحه" />
        </Box>
      }
    >
      <Routes>
        <Route path="/book/:token" element={<BookingPage />} />
        <Route path="/event-rsvp/:token" element={<EventRSVPPage />} />
        <Route path="/accept-invite" element={<AccountActionsPage mode="accept-invite" />} />
        <Route path="/forgot-password" element={<AccountActionsPage mode="forgot-password" />} />
        <Route path="/reset-password" element={<AccountActionsPage mode="reset-password" />} />
        <Route path="/verify-email" element={<AccountActionsPage mode="verify-email" />} />
        <Route element={<ProtectedShell />}>
          <Route path="/job-matches" element={<JobSeekerRoute mode="matches" />} />
          <Route path="/resume-analysis" element={<JobSeekerRoute mode="analysis" />} />
          <Route path="/resume-builder" element={<ResumeBuilderPage />} />
          <Route path="/people/workflows" element={<PeopleWorkflowsPage />} />
          <Route path="/people/workflows/:workflowId" element={<PeopleWorkflowDetailPage />} />
          <Route path="/people/requests" element={<PeopleRequestsPage />} />
          <Route path="/people/departments" element={<DepartmentsPage />} />
          <Route path="/people/requests/:requestId" element={<PeopleRequestDetailPage />} />
          <Route path="/events" element={<EventsPage />} />
          <Route path="/events/:eventId" element={<EventDetailPage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/board" element={<PipelinePage />} />
          {/* <Route path="/roles" element={<RolesPage />} /> */}
          {/* <Route path="/roles/:roleId" element={<PipelinePage />} /> */}
          <Route path="/market-jobs" element={<MarketJobsPage />} />
          <Route path="/market-job-categories" element={<MarketJobReferencesPage kind="categories" />} />
          <Route path="/market-job-sources" element={<MarketJobReferencesPage kind="sources" />} />
          <Route path="/market-job-cities" element={<MarketJobReferencesPage kind="cities" />} />
          <Route path="/employer-jobs" element={<EmployerJobsPage />} />
          <Route path="/employer-jobs/:source/:jobId" element={<EmployerJobsPage />} />
          <Route path="/selected-jobs" element={<EmployerJobsPage selectedOnly />} />
          <Route path="/selected-jobs/:source/:jobId" element={<EmployerJobsPage selectedOnly />} />
          <Route path="/rankings" element={<RoleRankingsPage />} />
          <Route path="/review" element={<ReviewPage />} />
          <Route path="/settings/ingestion" element={<IngestionSettingsPage />} />
          <Route path="/settings/users" element={<UserAdminPage />} />
          <Route path="/candidates" element={<CandidateBankPage />} />
          <Route path="/candidates/:id" element={<CandidatePage />} />
          <Route path="/resumes" element={<ResumesPage />} />
          <Route path="/upload" element={<UploadPage />} />
        </Route>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route path="*" element={<Navigate to="/search" replace />} />
      </Routes>
    </Suspense>
  )
}
