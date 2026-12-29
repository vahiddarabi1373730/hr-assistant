import { useEffect, useState, type FormEvent, type ReactNode } from "react"
import { Link, useLocation, useNavigate } from "react-router"
import { ArrowLeft, BriefcaseBusiness, Building2, CalendarDays, ChevronLeft, ClipboardList, Columns3, FileText, FolderOpen, Inbox, Leaf, Link2, LogOut, MapPin, Menu, MessagesSquare, Newspaper, Sparkles, Star, Tags, Users, type LucideIcon } from "lucide-react"
import { useAuth } from "@/auth"
import { NotificationBell } from "@/components/notification-bell"
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { HR_Input } from "@/components/hr-input"
import { HR_Select } from "@/components/hr-select"
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet"
import { createOrganization, fetchIngestionSettings, logout, persianError } from "@/lib/api"

export function Wordmark({ jobSeeker = false }: { jobSeeker?: boolean }) {
  const Icon = jobSeeker ? BriefcaseBusiness : Leaf
  return <div className="wordmark">
    <span className="wordmark-symbol"><Icon size={24} strokeWidth={1.7} aria-hidden="true" /></span>
    {jobSeeker ? <strong>فضای کارجو</strong> : <div><strong>دستیار منابع انسانی</strong><small>همراه تیم، از جذب تا استخدام</small></div>}
  </div>
}

type NavigationLink = { path: string; title: string; icon: LucideIcon; adminOnly?: boolean }
type NavigationGroup = { label: string; links: NavigationLink[] }

const jobSeekerGroup: NavigationGroup = {
  label: "کارجو",
  links: [
    { path: "/job-matches", title: "پیشنهادهای شغلی", icon: BriefcaseBusiness },
    { path: "/resume-analysis", title: "تحلیل رزومه", icon: Sparkles },
    { path: "/resume-builder", title: "رزومه‌ساز هوشمند", icon: FileText },
  ],
}

const hrNavigationGroups: NavigationGroup[] = [
  { label: "استخدام و جذب", links: [
    { path: "/board", title: "برد جذب", icon: Columns3 },
//     { path: "/roles", title: "فرصت‌های شغلی", icon: BriefcaseBusiness },
    { path: "/employer-jobs", title: "آگهی‌های من", icon: FolderOpen },
    { path: "/selected-jobs", title: "افراد منتخب", icon: Star },
    { path: "/market-jobs", title: "جمع‌آوری آگهی", icon: Newspaper },
    { path: "/rankings", title: "تطابق کاندیداها", icon: Sparkles },
  ] },
  { label: "مدیریت کاندیداها", links: [
    { path: "/candidates", title: "بانک کاندیداها", icon: Users },
    { path: "/resumes", title: "رزومه‌های دریافت‌شده", icon: FileText },
    { path: "/review", title: "صف بازبینی", icon: Inbox },
  ] },
  { label: "فضای کار", links: [
    { path: "/events", title: "رویدادهای سازمانی", icon: CalendarDays },
    { path: "/people/workflows", title: "ورود و خروج کارکنان", icon: ClipboardList },
    { path: "/people/requests", title: "درخواست‌های کارکنان", icon: MessagesSquare },
    { path: "/people/departments", title: "واحدهای سازمانی", icon: Building2, adminOnly: true },
    { path: "/settings/users", title: "کاربران و دسترسی‌ها", icon: Users, adminOnly: true },
  ] },
  { label: "تنظیمات آگهی‌ها", links: [
    { path: "/market-job-categories", title: "دسته‌های شغلی", icon: Tags },
    { path: "/market-job-sources", title: "منابع", icon: Link2 },
    { path: "/market-job-cities", title: "شهرها", icon: MapPin },
  ] },
  jobSeekerGroup,
]

export function AppShell({ children }: { children: ReactNode }) {
  const { me, refresh, selectOrganization } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const isJobSeeker = me?.user_type === "job_seeker"
  const navigationGroups = isJobSeeker ? [jobSeekerGroup] : hrNavigationGroups
  const homePath = isJobSeeker ? "/job-matches" : "/board"
  const workspaceName = isJobSeeker ? "فضای کارجو" : me?.org?.name ?? "فضای کار"
  const [open, setOpen] = useState(false)
  const [leaving, setLeaving] = useState(false)
  const [creatingOrg, setCreatingOrg] = useState(false)
  const [createOrgOpen, setCreateOrgOpen] = useState(false)
  const [orgName, setOrgName] = useState("")
  const [createOrgError, setCreateOrgError] = useState<string | null>(null)
  const [logoutError, setLogoutError] = useState(false)
  const [reviewCount, setReviewCount] = useState<number | null>(null)
  useEffect(() => {
    if (isJobSeeker) return
    let active = true
    const load = () => {
      fetchIngestionSettings().then(data => { if (active) setReviewCount(data.review_count) })
        .catch(() => { if (active) setReviewCount(null) })
    }
    load()
    window.addEventListener("ingestion-changed", load)
    window.addEventListener("focus", load)
    return () => {
      active = false
      window.removeEventListener("ingestion-changed", load)
      window.removeEventListener("focus", load)
    }
  }, [isJobSeeker])
  async function signOut() {
    setLeaving(true)
    try { await logout(); await refresh(); navigate("/login") }
    catch { setLogoutError(true) }
    finally { setLeaving(false) }
  }

  async function createWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = orgName.trim()
    if (!trimmed) {
      setCreateOrgError("نام فضای کاری را وارد کنید.")
      return
    }
    setCreatingOrg(true)
    setCreateOrgError(null)
    try {
      const org = await createOrganization(trimmed)
      window.localStorage.setItem("active-organization-id", org.id)
      await refresh()
      setCreateOrgOpen(false)
      setOrgName("")
    } catch (error) {
      setCreateOrgError(persianError(error))
    } finally {
      setCreatingOrg(false)
    }
  }

  const current = navigationGroups.flatMap(group => group.links).find(item => pathname === item.path || pathname.startsWith(item.path + "/"))
  const currentGroup = navigationGroups.find(group => group.links.some(link => link.path === current?.path))
  const pageTitle = pathname === "/upload" ? "بارگذاری رزومه" : current?.title ?? "فضای کار استخدام"
  const menu = <nav className="workspace-nav" aria-label="منوی اصلی">
    <Accordion defaultValue={currentGroup ? [currentGroup.label] : []}>
      {navigationGroups.map(({ label, links }) => <AccordionItem key={label} value={label}>
        <AccordionTrigger className="nav-group-trigger" data-current={links.some(link => link.path === current?.path) || undefined}>
          {label}
        </AccordionTrigger>
        <AccordionContent>
          {links.filter(link => !link.adminOnly || me?.role === "admin").map(({ path, title, icon: Icon }) =>
            <Link key={path} className="nav-link" to={path} onClick={() => setOpen(false)} aria-current={current?.path === path ? "page" : undefined}>
              <Icon aria-hidden="true" /><span>{title}</span>
              {path === "/review" && reviewCount !== null && reviewCount > 0 && <span className="nav-count">{reviewCount.toLocaleString("fa-IR")}</span>}
            </Link>
          )}
        </AccordionContent>
      </AccordionItem>)}
    </Accordion>
  </nav>
  const account = <div className="sidebar-user">
    <span className="sidebar-avatar"><Users size={18} aria-hidden="true" /></span>
    <div className="min-w-0 flex-1">{me?.org && me.organizations.length > 1
      ? <HR_Select value={me.org.id} onValueChange={value => void selectOrganization(value)}
        triggerProps={{ size: "sm", className: "w-full border-0 px-0", "aria-label": "فضای کاری" }}
        options={me.organizations.map(org => ({ value: org.id, label: org.name }))} />
      : <strong>{me?.org?.name}</strong>}
      <small dir="ltr">{me?.email}</small></div>
    <Button variant="ghost" size="icon-sm" disabled={leaving} onClick={() => void signOut()} aria-label={logoutError ? "تلاش دوباره برای خروج" : "خروج از حساب"} title={logoutError ? "خروج ناموفق بود؛ دوباره تلاش کنید" : "خروج از حساب"}><LogOut /></Button>
  </div>
  return <div className="app-layout">
    <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:start-2 focus:z-50 focus:bg-card focus:p-3">رفتن به محتوای اصلی</a>
    <aside className="workspace-sidebar">
      <Link to={homePath} aria-label="صفحه اصلی"><Wordmark jobSeeker={isJobSeeker} /></Link>
      {menu}
      <div className="sidebar-bottom">
        {account}
        {!isJobSeeker && <Button variant="secondary" size="sm" className="mt-2 w-full" onClick={() => setCreateOrgOpen(true)}>
          ایجاد فضای کاری جدید
        </Button>}
      </div>
    </aside>
    <div className="workspace-body">
      <header className="workspace-header">
        <div className="workspace-breadcrumb"><Button variant="ghost" size="icon" className="mobile-menu-button" onClick={() => setOpen(true)} aria-label="باز کردن منو"><Menu /></Button><span>{workspaceName}</span><ChevronLeft size={14} className="hidden sm:block" aria-hidden="true" /><strong>{pageTitle}</strong></div>
        {!isJobSeeker && <div className="header-actions">
          <Button variant="ghost" size="sm" render={<Link to="/review" />} nativeButton={false} className="header-review"><Inbox data-icon="inline-start" />بازبینی {reviewCount === null ? "" : reviewCount.toLocaleString("fa-IR")}</Button>
          <NotificationBell />
        </div>}
      </header>
      <main id="main-content" className="workspace-main">{children}</main>
    </div>
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetContent side="right" className="w-[min(300px,90vw)] p-0" aria-describedby={undefined}>
        <div className="mobile-navigation">
          <SheetTitle className="sr-only">{isJobSeeker ? "منوی فضای کارجو" : "منوی فضای کار استخدام"}</SheetTitle>
          <Wordmark jobSeeker={isJobSeeker} />
          {menu}
          <div className="mt-auto shrink-0">
            {account}
            {!isJobSeeker && <>
              <Button variant="secondary" size="sm" className="mt-2 w-full" onClick={() => setCreateOrgOpen(true)}>ایجاد فضای کاری جدید</Button>
              <Button variant="secondary" render={<Link to="/upload" onClick={() => setOpen(false)} />} nativeButton={false} className="mt-5 w-full">بارگذاری رزومه<ArrowLeft data-icon="inline-end" /></Button>
            </>}
          </div>
        </div>
      </SheetContent>
    </Sheet>
    {!isJobSeeker && <Dialog
      open={createOrgOpen}
      onOpenChange={nextOpen => {
        if (!creatingOrg) {
          setCreateOrgOpen(nextOpen)
          if (!nextOpen) {
            setCreateOrgError(null)
            setOrgName("")
          }
        }
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>ایجاد فضای کاری جدید</DialogTitle>
          <DialogDescription>برای حساب شما یک فضای کاری مستقل ایجاد می‌شود و شما مدیر آن خواهید بود.</DialogDescription>
        </DialogHeader>
        <form onSubmit={event => void createWorkspace(event)}>
          <FieldGroup>
            {createOrgError && <Alert variant="destructive"><AlertDescription>{createOrgError}</AlertDescription></Alert>}
            <Field data-invalid={createOrgError !== null}>
              <FieldLabel htmlFor="new-workspace-name">نام فضای کاری</FieldLabel>
              <HR_Input
                id="new-workspace-name"
                autoFocus
                autoComplete="organization"
                value={orgName}
                onChange={event => {
                  setOrgName(event.target.value)
                  if (createOrgError) setCreateOrgError(null)
                }}
                aria-invalid={createOrgError !== null}
                required
              />
            </Field>
          </FieldGroup>
          <DialogFooter className="mt-4">
            <Button type="button" variant="outline" disabled={creatingOrg} onClick={() => setCreateOrgOpen(false)}>انصراف</Button>
            <Button type="submit" disabled={creatingOrg}>{creatingOrg ? "در حال ایجاد…" : "ایجاد فضای کاری"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>}
  </div>
}
