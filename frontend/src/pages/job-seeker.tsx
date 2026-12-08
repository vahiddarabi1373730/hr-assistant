import { useMemo, useRef, useState, type FormEvent } from "react"
import { ArrowUpLeft, BriefcaseBusiness, ChevronDown, Download, FileText, Sparkles } from "lucide-react"
import { HR_Input } from "@/components/hr-input"
import { JobMatchFilterBar } from "@/components/job-match-filters"
import { TablePagination } from "@/components/table-pagination"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button, buttonVariants } from "@/components/ui/button"
import { Card, CardHeader } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Empty, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Spinner } from "@/components/ui/spinner"
import { ResumePreview, type ResumeData } from "@/components/resume-document"
import { ResumePreviewViewport } from "@/components/resume-preview-viewport"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import {
  findJobMatches, improveResume, persianError, type JobMatch, type JobMatches, type ResumeEnhancement, type ResumeSectionScore,
  type ResumeStrength, type ResumeWeakness,
} from "@/lib/api"
import { emptyJobMatchFilters, filterJobMatches, jobMatchLabels, type JobMatchFilters } from "@/lib/job-match-filters"
import { getResumeTemplate, getStoredResumePalette } from "@/lib/resume-templates"
import { useTablePage } from "@/lib/table-pagination"
import { cn } from "@/lib/utils"
import "./resume-templates.css"

const number = new Intl.NumberFormat("fa-IR")
const percent = new Intl.NumberFormat("fa-IR", { style: "percent" })
const maxFileSize = 10 * 1024 * 1024
const matchesPerPage = 10
const closeMatchThreshold = 80
const sectionScoreColors = {
  strong: "var(--success)",
  needs_work: "var(--warning)",
  missing: "var(--destructive)",
} satisfies Record<ResumeSectionScore["status"], string>

function ResumeFeedback({ details, fallback, emptyText }: {
  details?: (ResumeStrength | ResumeWeakness)[]
  fallback: string[]
  emptyText: string
}) {
  if (!details?.length) {
    return fallback.length ? (
      <ul className="mx-auto flex max-w-5xl list-disc flex-col gap-2 px-5 text-sm leading-6">
        {fallback.map(item => <li key={item}>{item}</li>)}
      </ul>
    ) : <p className="text-sm text-muted-foreground">{emptyText}</p>
  }

  return (
    <ul className="mx-auto max-w-5xl divide-y divide-border">
      {details.map(item => {
        const isStrength = "evidence" in item
        return (
          <li key={`${item.section_index}:${item.title}`} className="grid gap-2.5 py-4 first:pt-0 @2xl:grid-cols-[minmax(8rem,0.8fr)_minmax(0,2.4fr)] @2xl:gap-6">
            <h3 className="text-sm leading-6 font-bold wrap-anywhere" dir="auto">{item.title}</h3>
            <dl className="grid gap-x-6 gap-y-2.5 text-sm leading-6 wrap-anywhere @xl:grid-cols-2">
              <div>
                <dt className="text-xs font-semibold text-muted-foreground">{isStrength ? "شاهد در رزومه" : "مسئله"}</dt>
                <dd>{isStrength ? item.evidence : item.issue}</dd>
              </div>
              <div>
                <dt className={cn("text-xs font-semibold", isStrength ? "text-success" : "text-warning")}>
                  {isStrength ? "ارزش آن" : "اقدام پیشنهادی"}
                </dt>
                <dd>{isStrength ? item.value : item.action}</dd>
              </div>
            </dl>
          </li>
        )
      })}
    </ul>
  )
}

function ScoreRing({ score, color = "var(--primary-light)", showScale = false, className }: {
  score: number
  color?: string
  showScale?: boolean
  className: string
}) {
  return (
    <span className={cn("relative grid shrink-0 place-content-center text-center tabular-nums", className)}>
      <span
        aria-hidden="true"
        className="absolute inset-0 rounded-full"
        style={{
          backgroundImage: `conic-gradient(${color} ${score}%, var(--border) 0)`,
          maskImage: "radial-gradient(farthest-side, transparent calc(100% - var(--ring-width)), black calc(100% - var(--ring-width) + 1px))",
        }}
      />
      <strong className="leading-none">{number.format(score)}</strong>
      <span className={showScale ? "mt-1 text-xs text-muted-foreground" : "sr-only"}> از {number.format(100)}</span>
    </span>
  )
}

function ResumeScores({ report }: { report: JobMatches["report"] }) {
  return (
    <div className="mx-auto grid max-w-5xl items-start gap-4 @xl:grid-cols-[minmax(10rem,0.8fr)_minmax(0,2fr)] @xl:gap-6">
      <div className="flex min-w-0 items-center gap-3 border-b border-border pb-4 @xl:flex-col @xl:border-e @xl:border-b-0 @xl:pe-6 @xl:pb-0 @xl:text-center">
        <ScoreRing score={report.overall_score} showScale className="size-26 text-4xl [--ring-width:8px] @xl:size-38 @xl:text-5xl @xl:[--ring-width:10px] @4xl:size-44" />
        <div>
          <h3 className="text-sm font-bold">امتیاز کلی رزومه</h3>
          <p className="mt-1 max-w-64 text-xs leading-6 text-muted-foreground">امتیازها بر پایهٔ ساختار رزومه‌اند. پیشنهادها را هوش مصنوعی از متن رزومه تهیه می‌کند.</p>
        </div>
      </div>
      <ul aria-label="نمودار امتیاز بخش‌های رزومه" className="grid min-w-0 items-start gap-x-4 @xs:grid-cols-2 @xl:gap-x-6">
        {report.sections.map(section => (
          <li key={section.name} className="min-w-0 border-b border-border">
            <details className="group/score">
              <summary className="flex min-h-13 cursor-pointer list-none items-center gap-2 rounded-md px-1 py-1.5 hover:bg-muted/60 focus-visible:outline-offset-0 @xl:gap-3 [&::-webkit-details-marker]:hidden">
                <span className="min-w-0 flex-1 text-xs leading-5 font-medium wrap-anywhere @xl:text-sm">{section.name}</span>
                <ScoreRing score={section.score} color={sectionScoreColors[section.status]} className="order-first size-9 text-xs [--ring-width:3px] @xl:size-11 @xl:text-sm @xl:[--ring-width:4px]" />
                <ChevronDown aria-hidden="true" className="size-3.5 shrink-0 text-muted-foreground group-open/score:rotate-180" />
              </summary>
              <p className="px-1 pt-1 pb-3 text-sm leading-6 text-muted-foreground">{section.feedback}</p>
            </details>
          </li>
        ))}
      </ul>
    </div>
  )
}

function CloseJobMatchesDialog({ items, catalogEmpty }: { items: JobMatch[]; catalogEmpty: boolean }) {
  const closest = useMemo(() => items.filter(item => item.score > closeMatchThreshold && !item.related_fields?.length), [items])

  return (
    <Dialog>
      <DialogTrigger render={<Button variant="outline" size="sm" />}>
        <BriefcaseBusiness data-icon="inline-start" aria-hidden="true" />
        آگهی‌های نزدیک <Badge variant="secondary" className="tabular-nums">{number.format(closest.length)}</Badge>
      </DialogTrigger>
      <DialogContent dir="rtl" className="flex h-[min(42rem,calc(100dvh_-_2rem))] w-[calc(100%_-_2rem)] max-w-5xl min-w-0 flex-col gap-3 overflow-hidden text-start sm:max-w-5xl motion-reduce:animate-none">
        <DialogHeader className="shrink-0 pe-9">
          <DialogTitle>نزدیک‌ترین آگهی‌های شغلی</DialogTitle>
          <DialogDescription>بیش از {percent.format(closeMatchThreshold / 100)} تطابق مستقیم با رزومه</DialogDescription>
        </DialogHeader>
        <MatchTable items={closest} closeMatches catalogEmpty={catalogEmpty} />
      </DialogContent>
    </Dialog>
  )
}

function ResumeReportPanel({ report, analysisMode }: { report: JobMatches["report"]; analysisMode: boolean }) {
  const panelClass = cn(
    "@container relative min-w-0 px-3 py-4 focus-visible:-outline-offset-2 sm:px-5",
    analysisMode && "min-h-0 overflow-y-auto overscroll-contain",
  )
  const tabClass = "text-xs after:inset-x-0 after:-bottom-1 after:h-0.5 after:bg-primary-light data-active:font-bold data-active:after:opacity-100 sm:px-3 sm:text-sm"

  return (
    <section aria-labelledby="resume-report-title" className={cn("flex min-w-0 flex-col", analysisMode ? "min-h-0 flex-1" : "shrink-0")}>
      <Card size="sm" className="min-h-0 flex-1 gap-0 py-0">
        <h2 id="resume-report-title" className="sr-only">گزارش تحلیل رزومه</h2>
        <Tabs defaultValue="scores" className="min-h-0 flex-1 flex-col gap-0">
          <CardHeader className="shrink-0 border-b-1 border-border px-2.5 sm:px-5">
            <TabsList aria-label="بخش‌های گزارش رزومه" variant="line" className="grid h-11 w-full grid-cols-3 gap-1 sm:flex sm:w-fit sm:gap-4">
              <TabsTrigger value="scores" className={tabClass}>امتیازها</TabsTrigger>
              <TabsTrigger value="strengths" className={tabClass}>نقاط قوت</TabsTrigger>
              <TabsTrigger value="weaknesses" className={tabClass}>موارد قابل بهبود</TabsTrigger>
            </TabsList>
          </CardHeader>
          <TabsContent value="scores" className={panelClass}>
            <ResumeScores report={report} />
          </TabsContent>
          <TabsContent value="strengths" className={panelClass}>
            <ResumeFeedback details={report.strength_details} fallback={report.strengths} emptyText="هنوز نقطهٔ قوت مشخصی استخراج نشده است." />
          </TabsContent>
          <TabsContent value="weaknesses" className={panelClass}>
            <ResumeFeedback details={report.weakness_details} fallback={report.weaknesses} emptyText="مورد مشخصی برای بهبود گزارش نشد." />
          </TabsContent>
        </Tabs>
      </Card>
    </section>
  )
}

function enhancedResumeData(resume: ResumeEnhancement): ResumeData {
  return {
    fullName: resume.full_name,
    headline: resume.headline,
    email: resume.email,
    phone: resume.phone,
    location: resume.location,
    website: resume.website,
    photo: "",
    summary: resume.summary,
    skills: resume.skills.join(resume.language === "fa" ? "، " : ", "),
    work: resume.work,
    education: resume.education,
  }
}

function EnhancedResumeDialog({ resume, open, onOpenChange }: {
  resume: ResumeEnhancement | null
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState<string | null>(null)
  const [template] = useState(() => getResumeTemplate(localStorage.getItem("resume-template")))
  const [palette] = useState(() => getStoredResumePalette(localStorage.getItem("resume-palette")))
  if (!resume) return null

  async function downloadPdf() {
    const node = document.getElementById("improved-resume-print-area")
    if (!resume || !node || downloading) return
    setDownloading(true)
    setDownloadError(null)
    try {
      const { saveResumePdf } = await import("@/lib/resume-pdf")
      const snapshot = node.cloneNode(true) as HTMLElement
      const filename = `${(resume.full_name || "resume").replace(/[<>:"/\\|?*]/g, "-")}-improved.pdf`
      await saveResumePdf(snapshot, filename)
    } catch (cause) {
      console.error("Improved resume PDF export failed", cause)
      setDownloadError("ساخت PDF ناموفق بود. دوباره تلاش کنید.")
    } finally {
      setDownloading(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent dir="rtl" className="grid h-[min(90dvh,70rem)] max-h-[90dvh] w-[calc(100%_-_2rem)] grid-rows-[auto_minmax(0,1fr)_auto] gap-3 overflow-hidden sm:max-w-5xl">
        <DialogHeader className="pe-8">
          <DialogTitle>رزومهٔ بهبودیافته</DialogTitle>
          <DialogDescription>اطلاعات از فایل اصلی بازنویسی شده‌اند؛ موارد تأییدنشده به رزومه اضافه نشده‌اند. پیش از دانلود، خروجی را بررسی کنید.</DialogDescription>
        </DialogHeader>
        <div className="min-h-0 overflow-hidden">
          <ResumePreviewViewport>
            <ResumePreview
              id="improved-resume-print-area"
              data={enhancedResumeData(resume)}
              template={template}
              palette={palette}
              language={resume.language}
            />
          </ResumePreviewViewport>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          {downloadError
            ? <p role="alert" className="text-sm text-destructive">{downloadError}</p>
            : <span className="text-xs text-muted-foreground">قالب: {template.name} · رنگ: {palette.name}</span>}
          <Button type="button" onClick={() => void downloadPdf()} disabled={downloading}>
            <Download data-icon="inline-start" />{downloading ? "در حال ساخت PDF..." : "دانلود PDF رزومه"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

function MatchTable({ items, closeMatches = false, catalogEmpty = false }: {
  items: JobMatch[]
  closeMatches?: boolean
  catalogEmpty?: boolean
}) {
  const [filters, setFilters] = useState(emptyJobMatchFilters)
  const filtered = useMemo(() => closeMatches ? items : filterJobMatches(items, filters), [closeMatches, items, filters])
  const { rows, page, pageCount, setPage } = useTablePage(filtered, matchesPerPage)
  const tableLabel = closeMatches ? "جدول نزدیک‌ترین آگهی‌های شغلی" : "آگهی‌های پیشنهادی"

  function applyFilters(next: JobMatchFilters) {
    setFilters(next)
    setPage(0)
  }

  return (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-lg border bg-card">
      {!closeMatches && <JobMatchFilterBar filters={filters} onApply={applyFilters} />}
      <div className="min-h-0 flex-1">
        <Table key={page} scrollable aria-label={tableLabel} className="min-w-180 [@media(max-height:480px)]:[&_td]:align-top">
          <TableHeader className="sticky top-0 z-10 bg-muted">
            <TableRow>
              {["عنوان و شرکت", "امتیاز تطابق", "دلیل پیشنهاد", "موقعیت", "حقوق", "آگهی اصلی"].map(label => (
                <TableHead key={label} scope="col" className="px-3 text-start">{label}</TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {!rows.length && (
              <TableRow>
                <TableCell colSpan={6} className="px-3 py-6 text-start text-muted-foreground">
                  {closeMatches
                    ? catalogEmpty ? "هنوز آگهی‌ای جمع‌آوری نشده است." : "آگهی‌ای با این میزان تطابق پیدا نشد."
                    : "آگهی‌ای با این فیلترها پیدا نشد."}
                </TableCell>
              </TableRow>
            )}
            {rows.map(item => {
              const source = jobMatchLabels[item.source]
              return (
                <TableRow key={`${item.source}:${item.source_id}`}>
                  <TableCell className="min-w-48 px-3 py-3 wrap-anywhere whitespace-normal">
                    <bdi className="font-semibold">{item.title}</bdi>
                    {item.company && <p className="text-xs text-muted-foreground"><bdi>{item.company}</bdi></p>}
                  </TableCell>
                  <TableCell className="px-3 text-primary-light tabular-nums">
                    {item.related_fields?.length ? (
                      <span className="text-muted-foreground">{jobMatchLabels.relatedField}</span>
                    ) : (
                      closeMatches ? <strong>{percent.format(item.score / 100)}</strong> : <><strong>{number.format(item.score)}</strong> از {number.format(100)}</>
                    )}
                  </TableCell>
                  <TableCell className="min-w-36 max-w-72 px-3">
                    <div className="flex flex-wrap gap-1.5">
                      {item.title_matched && <Badge variant="secondary">{jobMatchLabels.matchedTitle}</Badge>}
                      {item.related_fields?.map(field => (
                        <Badge key={field} variant="secondary">{field}</Badge>
                      ))}
                      {item.matched_skills.map(skill => (
                        <Badge key={skill} variant="outline" className="h-auto max-w-full wrap-anywhere whitespace-normal">
                          <bdi>{skill}</bdi>
                        </Badge>
                      ))}
                    </div>
                  </TableCell>
                  <TableCell className="max-w-36 px-3 wrap-anywhere whitespace-normal"><bdi>{item.location || "—"}</bdi></TableCell>
                  <TableCell className="max-w-36 px-3 wrap-anywhere whitespace-normal"><bdi>{item.salary || "—"}</bdi></TableCell>
                  <TableCell className="px-3">
                    <a
                      data-slot="button"
                      className={buttonVariants({ variant: "ghost", size: "sm", className: "text-primary-light" })}
                      href={item.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={`مشاهدهٔ ${item.title} در ${source}`}
                    >
                      {source}<ArrowUpLeft data-icon="inline-end" />
                    </a>
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>
      <TablePagination
        label={closeMatches ? "صفحه‌بندی نزدیک‌ترین آگهی‌ها" : "صفحه‌بندی آگهی‌های پیشنهادی"}
        page={page}
        pageCount={pageCount}
        compactOnMobile={closeMatches}
        summary={filtered.length === items.length
          ? `${number.format(items.length)} آگهی`
          : `${number.format(filtered.length)} از ${number.format(items.length)} آگهی`}
        onPageChange={setPage}
      />
    </div>
  )
}

export function JobSeekerPage({ mode = "matches" }: { mode?: "matches" | "analysis" }) {
  const isAnalysis = mode === "analysis"
  const fileInput = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [results, setResults] = useState<JobMatches | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [improving, setImproving] = useState(false)
  const [improvementError, setImprovementError] = useState<string | null>(null)
  const [improvedResume, setImprovedResume] = useState<ResumeEnhancement | null>(null)
  const [enhancementOpen, setEnhancementOpen] = useState(false)
  const compactHeader = isAnalysis && results ? "[@media(max-height:600px)]:sr-only" : undefined

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file || busy) return
    setBusy(true)
    setError(null)
    setResults(null)
    setImprovedResume(null)
    setImprovementError(null)
    try {
      setResults(await findJobMatches(file))
    } catch (cause) {
      setError(persianError(cause))
    } finally {
      setBusy(false)
    }
  }

  async function createImprovedResume() {
    if (!file || !results || improving) return
    setImproving(true)
    setImprovementError(null)
    setImprovedResume(null)
    try {
      const resume = await improveResume(file, results.report.weakness_details ?? [])
      setImprovedResume(resume)
      setEnhancementOpen(true)
    } catch (cause) {
      setImprovementError(persianError(cause))
    } finally {
      setImproving(false)
    }
  }

  return (
    <div className="workspace-table-page flex h-full min-h-0 min-w-0 flex-col gap-3 sm:gap-4">
      <div className={cn("flex shrink-0 items-center justify-between gap-2", !(isAnalysis && results) && "[@media(max-height:360px)]:sr-only")}>
        <h1 className="text-xl font-bold sm:text-2xl">{isAnalysis ? "تحلیل رزومه" : "فرصت‌های شغلی متناسب با رزومه"}</h1>
        {isAnalysis && results && <CloseJobMatchesDialog items={results.items} catalogEmpty={results.catalog_empty} />}
      </div>
      <form onSubmit={(event) => void submit(event)} className="shrink-0 rounded-lg border bg-card p-3 sm:px-4 [@media(max-height:480px)]:py-2">
        <FieldGroup className="grid gap-2 min-[520px]:grid-cols-[minmax(0,1fr)_auto] min-[520px]:items-center">
          <Field className="min-w-0 gap-1.5" data-invalid={Boolean(error)}>
            <div className="flex items-center gap-2 sm:gap-3">
              <FieldLabel htmlFor="job-seeker-choose-file" className="shrink-0 font-bold">
                <FileText className="size-4 text-primary-light" aria-hidden="true" /> فایل رزومه
              </FieldLabel>
              <Button
                id="job-seeker-choose-file"
                type="button"
                variant="outline"
                size="sm"
                disabled={busy || improving}
                aria-describedby="job-seeker-formats"
                onClick={() => fileInput.current?.click()}
              >
                انتخاب فایل
              </Button>
              <p className="min-w-0 flex-1 truncate text-xs text-muted-foreground" aria-live="polite" title={file?.name}>
                {file ? <bdi>{file.name}</bdi> : "فایلی انتخاب نشده"}
              </p>
            </div>
            <HR_Input
              ref={fileInput}
              id="job-seeker-resume"
              type="file"
              accept=".pdf,.docx,.txt"
              className="hidden"
              disabled={busy || improving}
              onChange={(event) => {
                const selected = event.currentTarget.files?.[0] ?? null
                setResults(null)
                setError(null)
                setImprovedResume(null)
                setEnhancementOpen(false)
                setImprovementError(null)
                if (selected && (selected.size === 0 || selected.size > maxFileSize)) {
                  setFile(null)
                  event.currentTarget.value = ""
                  setError(selected.size === 0 ? "فایل خالی است." : "حجم فایل بیش از ۱۰ مگابایت است.")
                  return
                }
                setFile(selected)
              }}
            />
            <FieldDescription id="job-seeker-formats" className={compactHeader}>PDF متنی یا اسکن‌شده، DOCX یا TXT تا ۱۰ مگابایت</FieldDescription>
          </Field>
          <Button className="bg-primary-light text-primary-light-foreground hover:bg-primary-light/85" type="submit" disabled={!file || busy || improving}>
            {busy && <Spinner data-icon="inline-start" />}
            {busy
              ? isAnalysis ? "در حال تحلیل رزومه" : "در حال بررسی رزومه"
              : isAnalysis ? "تحلیل رزومه" : "پیدا کردن آگهی‌های مرتبط"}
          </Button>
        </FieldGroup>
        {error && <Alert variant="destructive" className="mt-2"><AlertDescription>{error}</AlertDescription></Alert>}
      </form>

      <div className={cn("flex min-h-0 min-w-0 flex-1 flex-col gap-3 p-px", !isAnalysis && "overflow-y-auto")}>
        {results && <ResumeReportPanel report={results.report} analysisMode={isAnalysis} />}
        {results && file && (
          <section className="flex shrink-0 flex-wrap items-center justify-between gap-3 rounded-lg border bg-card p-3 sm:p-4">
            <div className="min-w-0">
              <h2 className="text-sm font-bold">ساخت نسخهٔ بهبودیافته</h2>
              <p className="mt-1 text-xs text-muted-foreground">نقاط قابل بهبود روی متن رزومه اعمال می‌شوند؛ اطلاعات تازه‌ای حدس زده نمی‌شود.</p>
            </div>
            <Button type="button" onClick={() => void createImprovedResume()} disabled={busy || improving}>
              {improving ? <Spinner data-icon="inline-start" /> : <Sparkles data-icon="inline-start" />}
              {improving ? "در حال بازنویسی رزومه..." : "ساخت رزومه"}
            </Button>
            {improvementError && <Alert variant="destructive" className="w-full"><AlertDescription>{improvementError}</AlertDescription></Alert>}
          </section>
        )}
        {!isAnalysis && results?.items.length ? (
          <section aria-label="نتایج تطبیق" className="flex min-h-56 flex-1 flex-col">
            <MatchTable items={results.items} />
          </section>
        ) : null}
        {(!results || (!isAnalysis && !results.items.length)) && (
          <Empty role="status" className="min-h-32 flex-1 border bg-card/40 p-3">
            <EmptyHeader>
              <EmptyMedia variant="icon">{isAnalysis ? <FileText /> : <BriefcaseBusiness />}</EmptyMedia>
              <EmptyTitle>
                {isAnalysis
                  ? busy ? "در حال تحلیل رزومه" : "برای دریافت گزارش، رزومه‌تان را بارگذاری کنید"
                  : busy ? "در حال تحلیل رزومه و تطبیق"
                    : !results ? "رزومه‌تان را بارگذاری کنید"
                      : results.catalog_empty ? "هنوز آگهی‌ای جمع‌آوری نشده است" : "آگهی نزدیک با ۸۰٪ تطابق یا بیشتر پیدا نشد"}
              </EmptyTitle>
            </EmptyHeader>
          </Empty>
        )}
      </div>
      <EnhancedResumeDialog resume={improvedResume} open={enhancementOpen} onOpenChange={setEnhancementOpen} />
    </div>
  )
}
