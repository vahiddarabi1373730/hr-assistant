import { useEffect, useState, type FormEvent } from "react"
import { Play } from "lucide-react"
import { useAuth } from "@/auth"
import { HR_Filters } from "@/components/hr-filters"
import type { PaginatedSelectOption } from "@/components/hr-paginated-select"
import { HR_Select } from "@/components/hr-select"
import { MarketJobDetails } from "@/components/market-job-details"
import { TablePagination } from "@/components/table-pagination"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import {
  ApiError, fetchMarketJobAds, fetchMarketJobCategoryCrawl, fetchMarketJobReferencePage, fetchMarketJobReferences, startMarketJobCategoryCrawl,
  type MarketJobAd, type MarketJobCategoryCrawl, type MarketJobReferenceKind, type MarketJobReferences,
} from "@/lib/api"
import { formatJalali } from "@/lib/jalali"
import { tablePageSize } from "@/lib/table-pagination"
const sourceLabel = { jobinja: "جابینجا", jobvision: "جاب‌ویژن" }
const catalogKinds = ["categories", "sources"] as const
const initialFilters = { category: "", source: "", city: "", search: "" }
const initialDraft = { ...initialFilters, city: null as PaginatedSelectOption | null }
const countFormat = new Intl.NumberFormat("fa-IR")

const filterSelectContent = {
  alignItemWithTrigger: false,
  className: "w-max min-w-[max(9rem,var(--anchor-width))] max-w-[calc(100vw-2rem)]",
}

function crawlRunning(status: MarketJobCategoryCrawl | null) {
  return status?.state === "discovering" || status?.state === "fetching"
}

function referenceOptions(reference?: MarketJobReferences) {
  return reference?.items.map(({ value, name }) => ({ value, label: name })) ?? []
}

async function loadCityOptions({ search, limit, offset }: { search: string; limit: number; offset: number }, signal: AbortSignal) {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  if (search) query.set("search", search)

  const { items, total } = await fetchMarketJobReferencePage("cities", query, signal)
  return {
    items: items.map(({ value, name, areas }) => ({ value, label: name, description: areas?.join(" / ") })),
    total,
  }
}

function CategoryProgress({ status, categoryName }: { status: MarketJobCategoryCrawl; categoryName: string }) {
  const { state, expected, pages, found, saved, gone, failed, error } = status
  const discovering = state === "discovering"
  const processed = status.processed ?? saved + gone + failed
  const pending = status.pending ?? Math.max(0, found - processed)
  const maximum = discovering ? Math.max(expected ?? 0, found) : processed + pending
  const metrics = [
    { label: "اعلام‌شده در جابینجا", value: expected },
    { label: "آگهی یکتا", value: found },
    { label: "ذخیره‌شده", value: saved },
    { label: "در صف دریافت", value: pending },
    { label: "حذف‌شده از منبع", value: gone },
    { label: "دریافت ناموفق", value: failed },
  ]
  let heading = "خواندن لینک آگهی‌ها"
  if (state === "fetching") heading = "خواندن و ذخیرهٔ جزئیات آگهی‌ها"
  if (state === "paused") heading = "جمع‌آوری متوقف شده و قابل ادامه است"
  if (state === "finished") heading = error || failed ? "جمع‌آوری با اختلاف یا خطا پایان یافت" : "جمع‌آوری پایان یافت"
  return <section aria-label="وضعیت جمع‌آوری" className="flex flex-col gap-3 rounded-lg border bg-muted/25 p-4">
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <div>
        <p role="status" className="text-sm font-semibold">{heading}</p>
        <p className="mt-1 text-xs text-muted-foreground">{categoryName}</p>
      </div>
      <p className="text-xs text-muted-foreground tabular-nums">{countFormat.format(pages)} صفحه خوانده‌شده</p>
    </div>
    {crawlRunning(status) && <progress
      aria-label={heading} max={maximum || undefined} value={maximum ? (discovering ? found : processed) : undefined}
      className="h-2 w-full overflow-hidden rounded-full accent-primary" /> }
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3 lg:grid-cols-6">
      {metrics.map(({ label, value }) => <div key={label}>
        <dt className="text-xs text-muted-foreground">{label}</dt>
        <dd className="mt-1 text-base font-semibold tabular-nums">{value === null ? "—" : countFormat.format(value)}</dd>
      </div>)}
    </dl>
    {state === "finished" && error === "listing_count_changed" &&
      <p className="text-xs text-muted-foreground">تعداد لینک‌های یکتا با تعداد اعلام‌شده از سوی جابینجا فرق دارد.</p>}
    {state === "paused" && <p className="text-xs text-muted-foreground">
      {error === "browser_check"
        ? "جابینجا بررسی امنیتی مرورگر را نمایش داد. پیشرفت ذخیره شده است."
        : error === "interrupted" ? "آخرین نقطهٔ پیشرفت ذخیره شده است." : "دریافت صفحه از جابینجا ممکن نشد. پیشرفت ذخیره شده است."}
    </p>}
  </section>
}

function MarketJobs() {
  const [references, setReferences] = useState<Partial<Record<MarketJobReferenceKind, MarketJobReferences>>>({})
  const [referenceErrors, setReferenceErrors] = useState<Partial<Record<MarketJobReferenceKind, boolean>>>({})
  const [crawlCategory, setCrawlCategory] = useState("")
  const [status, setStatus] = useState<MarketJobCategoryCrawl | null>(null)
  const [starting, setStarting] = useState(false)
  const [crawlError, setCrawlError] = useState("")
  const [statusError, setStatusError] = useState(false)
  const [catalogVersion, setCatalogVersion] = useState(0)
  const [pollVersion, setPollVersion] = useState(0)
  const [listVersion, setListVersion] = useState(0)
  const [filters, setFilters] = useState(initialFilters)
  const [draft, setDraft] = useState(initialDraft)
  const [page, setPage] = useState(0)
  const [result, setResult] = useState<{ items: MarketJobAd[]; total: number; page: number } | null>(null)
  const [listError, setListError] = useState(false)
  const [selected, setSelected] = useState<MarketJobAd | null>(null)
  const list = result?.page === page ? result : null
  const pageCount = Math.ceil((result?.total ?? 0) / tablePageSize)
  const running = crawlRunning(status)
  const filtered = Object.values(filters).some(Boolean)
  const activeCategory = status?.category ?? ""
  const categories = references.categories
  const categoryOptions = referenceOptions(categories)
  const sourceOptions = referenceOptions(references.sources)
  const categoryName = categoryOptions.find(option => option.value === activeCategory)?.label ?? activeCategory
  const collectable = new Set(categories?.collectable)
  const crawlOptions = categoryOptions.filter(option => collectable.has(option.value))
  const canResume = status?.state === "paused" || (status?.state === "finished" && status.failed > 0)
  if (activeCategory && !collectable.has(activeCategory) && (running || (canResume && !categories?.provider_available))) {
    crawlOptions.push({ value: activeCategory, label: categoryName })
  }
  const preferredCategory = crawlCategory || activeCategory
  const selectedCategory = running ? activeCategory
    : crawlOptions.some(option => option.value === preferredCategory) ? preferredCategory : ""
  const resuming = selectedCategory === activeCategory && status?.state === "paused"
  const retrying = selectedCategory === activeCategory && status?.state === "finished" && status.failed > 0
  const catalogError = referenceErrors.categories || categories?.provider_available === false
  const filterError = Object.values(referenceErrors).some(Boolean)

  useEffect(() => {
    const controller = new AbortController()
    for (const kind of catalogKinds) {
      void fetchMarketJobReferences(kind, controller.signal).then(result => {
        if (controller.signal.aborted) return
        setReferences(previous => ({ ...previous, [kind]: result }))
        setReferenceErrors(previous => ({ ...previous, [kind]: false }))
      }).catch(() => {
        if (!controller.signal.aborted) setReferenceErrors(previous => ({ ...previous, [kind]: true }))
      })
    }
    return () => controller.abort()
  }, [catalogVersion])

  function nameOfSource(source: MarketJobAd["source"]) {
    return sourceOptions.find(option => option.value === source)?.label ?? sourceLabel[source]
  }

  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    let wasRunning = pollVersion > 0
    let savedBatch = 0
    async function check() {
      try {
        const next = await fetchMarketJobCategoryCrawl(controller.signal)
        if (controller.signal.aborted) return
        setStatus(next)
        setStatusError(false)
        const active = crawlRunning(next)
        const batch = Math.ceil(next.saved / tablePageSize)
        if ((next.state === "fetching" && batch !== savedBatch) || (wasRunning && !active)) {
          setListVersion(version => version + 1)
        }
        savedBatch = batch
        wasRunning = active
        timer = setTimeout(() => void check(), active ? 3000 : 15000)
      } catch {
        if (!controller.signal.aborted) {
          setStatusError(true)
          timer = setTimeout(() => void check(), 6000)
        }
      }
    }
    void check()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [pollVersion])

  useEffect(() => {
    const controller = new AbortController()
    const query = new URLSearchParams({ limit: String(tablePageSize), offset: String(page * tablePageSize) })
    for (const [key, value] of Object.entries(filters)) {
      if (value.trim()) query.set(key, value.trim())
    }
    void fetchMarketJobAds(query, controller.signal).then(result => {
      if (controller.signal.aborted) return
      setResult({ ...result, page })
      setListError(false)
      const last = Math.max(0, Math.ceil(result.total / tablePageSize) - 1)
      if (page > last) setPage(last)
    }).catch(() => {
      if (!controller.signal.aborted) setListError(true)
    })
    return () => controller.abort()
  }, [filters, page, listVersion])

  function applyFilters(value: typeof initialFilters) {
    setResult(null)
    setListError(false)
    setFilters({ ...value })
    setPage(0)
  }

  async function collect(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selectedCategory || running || starting) return
    setCrawlError("")
    setStarting(true)
    try {
      const next = await startMarketJobCategoryCrawl(selectedCategory)
      setStatus(next)
      const value = { ...initialFilters, category: selectedCategory }
      setDraft({ ...initialDraft, category: selectedCategory })
      applyFilters(value)
      setPollVersion(version => version + 1)
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setPollVersion(version => version + 1)
        setCrawlError("جمع‌آوری دیگری برای این سازمان در جریان است.")
      } else if (error instanceof ApiError && error.code === "MARKET_JOB_CATEGORY_INVALID") {
        setCrawlCategory("")
        setCatalogVersion(version => version + 1)
        setCrawlError("این دسته در فهرست فعلی جابینجا نیست. دستهٔ دیگری انتخاب کنید.")
      } else {
        setCrawlError("شروع جمع‌آوری ممکن نشد. دوباره تلاش کنید.")
      }
    } finally {
      setStarting(false)
    }
  }

  return <div className="workspace-table-page mx-auto flex h-full max-w-6xl flex-col gap-3 sm:gap-4 [@media(max-height:540px)]:overflow-y-auto">
    <header className="flex shrink-0 flex-wrap items-center justify-between gap-3">
      <h1 className="text-xl font-bold sm:text-2xl">جمع‌آوری آگهی‌های شغلی</h1>
      <Dialog>
        <DialogTrigger render={<Button size="sm" />}>
          {running || starting ? <Spinner data-icon="inline-start" aria-hidden="true" /> : <Play data-icon="inline-start" />}
          {running || starting ? "در حال جمع‌آوری…" : "جمع‌آوری آگهی"}
        </DialogTrigger>
        <DialogContent className="max-h-[85dvh] w-[calc(100%-2rem)] overflow-y-auto sm:max-w-3xl sm:p-6">
          <DialogHeader className="pe-8">
            <DialogTitle>جمع‌آوری آگهی</DialogTitle>
            <DialogDescription>آگهی‌های یک دستهٔ شغلی را همراه با جزئیات از جابینجا ذخیره کنید.</DialogDescription>
          </DialogHeader>
          <form onSubmit={event => void collect(event)}>
            <FieldGroup className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <Field className="min-w-0">
                <FieldLabel htmlFor="crawl-category">دستهٔ شغلی در جابینجا</FieldLabel>
                <HR_Select id="crawl-category" placeholder="انتخاب دسته" value={selectedCategory || null}
                  options={crawlOptions} disabled={running || starting || !crawlOptions.length}
                  onValueChange={setCrawlCategory} contentProps={filterSelectContent} />
              </Field>
              <Button type="submit" className="shrink-0" disabled={!selectedCategory || starting || running || status === null}>
                {running || starting ? <Spinner data-icon="inline-start" aria-hidden="true" /> : <Play data-icon="inline-start" />}
                {running || starting ? "در حال جمع‌آوری…" : resuming ? "ادامهٔ جمع‌آوری" : retrying ? "دریافت دوبارهٔ آگهی‌های ناموفق" : "شروع جمع‌آوری"}
              </Button>
            </FieldGroup>
          </form>
          {status && status.state !== "idle" && <CategoryProgress status={status} categoryName={categoryName} />}
          {!categories && !catalogError && <p role="status" className="text-xs text-muted-foreground">در حال دریافت دسته‌های جابینجا…</p>}
          {catalogError && <Alert variant="destructive"><AlertDescription>
            دریافت فهرست دسته‌ها ممکن نشد.<Button variant="ghost" onClick={() => setCatalogVersion(version => version + 1)}>تلاش دوباره</Button>
          </AlertDescription></Alert>}
          {categories?.provider_available && !crawlOptions.length && <p className="text-sm text-muted-foreground">
            دسته‌ای از جابینجا برای جمع‌آوری فعال نیست.
          </p>}
          {statusError && <p role="status" className="text-sm text-muted-foreground">ارتباط با سرور برای خواندن وضعیت قطع شد. دوباره بررسی می‌شود.</p>}
          {crawlError && <Alert variant="destructive"><AlertDescription>{crawlError}</AlertDescription></Alert>}
        </DialogContent>
      </Dialog>
    </header>

    <Card size="sm" className="min-h-0 flex-1 [@media(max-height:540px)]:min-h-[27rem]">
      <CardHeader className="shrink-0 gap-3">
        <CardTitle>آگهی‌های ذخیره‌شده</CardTitle>
        {filterError && <Alert variant="destructive"><AlertDescription>
          دریافت بعضی گزینه‌های فیلتر ممکن نشد.
          <Button size="sm" variant="ghost" onClick={() => setCatalogVersion(version => version + 1)}>تلاش دوباره</Button>
        </AlertDescription></Alert>}
        <HR_Filters label="فیلتر آگهی‌ها"
          className="grid grid-cols-2 items-end gap-x-3 gap-y-2 @min-[44rem]/card-header:grid-cols-[minmax(0,1.55fr)_minmax(0,1.45fr)_minmax(0,1fr)_minmax(0,1fr)_auto]"
          onSubmit={event => { event.preventDefault(); applyFilters({ ...draft, city: draft.city?.value ?? "" }) }}
          config={[
            {
              id: "search", type: "input", label: "جست‌وجو",
              props: {
                value: draft.search, type: "search", className: "h-8 py-0", placeholder: "عنوان، شرکت، متن", maxLength: 120,
                onChange: event => setDraft({ ...draft, search: event.target.value }),
              },
            },
            {
              id: "category", type: "select", label: "دستهٔ شغلی",
              props: {
                value: draft.category || null, placeholder: "همهٔ دسته‌ها", contentProps: filterSelectContent,
                options: [{ value: "", label: "همهٔ دسته‌ها" }, ...categoryOptions],
                onValueChange: category => setDraft({ ...draft, category }),
              },
            },
            {
              id: "source", type: "select", label: "منبع",
              props: {
                value: draft.source || null, placeholder: "همهٔ منابع", contentProps: filterSelectContent,
                options: [{ value: "", label: "همهٔ منابع" }, ...sourceOptions],
                onValueChange: source => setDraft({ ...draft, source }),
              },
            },
          ]}>
          <Field className="min-w-0">
            <FieldLabel htmlFor="market-job-city">شهر</FieldLabel>
            <HR_Select remote id="market-job-city" loadOptions={loadCityOptions} value={draft.city}
              placeholder="همهٔ شهرها" emptyMessage="شهری پیدا نشد." maxLength={160}
              onValueChange={city => setDraft(previous => ({ ...previous, city }))} />
          </Field>
          <div className="col-span-2 flex flex-wrap gap-2 @min-[44rem]/card-header:col-span-1">
            <Button type="submit" size="sm" className="h-8" variant="outline">اعمال فیلتر</Button>
            <Button type="button" size="sm" className="h-8" variant="ghost" onClick={() => {
              setDraft(initialDraft)
              applyFilters(initialFilters)
            }}>پاک کردن</Button>
          </div>
        </HR_Filters>
      </CardHeader>
      <CardContent className="flex min-h-0 flex-1 flex-col gap-3">
        {listError ? <Alert variant="destructive"><AlertDescription>
          خواندن آگهی‌ها ممکن نشد.<Button variant="ghost" onClick={() => setListVersion(version => version + 1)}>تلاش دوباره</Button>
        </AlertDescription></Alert> : !list ? (
          <div className="flex flex-1 items-center justify-center"><Spinner aria-label="بارگذاری آگهی‌ها" /></div>
        ) : !list.items.length ? (
          <p role="status" className="rounded-lg border px-4 py-7 text-sm text-muted-foreground">
            {filtered ? "آگهی‌ای با این فیلترها پیدا نشد." : "هنوز آگهی ذخیره نشده است. یک دستهٔ شغلی انتخاب کنید و جمع‌آوری را شروع کنید."}
          </p>
        ) : <div className="min-h-0 flex-1 overflow-hidden rounded-lg border">
          <Table scrollable aria-label="آگهی‌های شغلی" className="min-w-160">
            <TableHeader className="sticky top-0 z-10 bg-muted"><TableRow>
              {["عنوان و شرکت", "منبع", "موقعیت", "حقوق", "انتشار"].map(label =>
                <TableHead key={label} className="text-start">{label}</TableHead>)}
            </TableRow></TableHeader>
            <TableBody>{list.items.map(ad => <TableRow key={`${ad.source}:${ad.source_id}`}>
              <TableCell className="min-w-52 whitespace-normal">
                <button type="button" className="cursor-pointer text-start font-medium text-primary hover:underline focus-visible:underline"
                  onClick={() => setSelected(ad)}><bdi>{ad.title}</bdi></button>
                {ad.company && <p className="mt-1 text-xs text-muted-foreground"><bdi>{ad.company}</bdi></p>}
              </TableCell>
              <TableCell><Badge variant="secondary">{nameOfSource(ad.source)}</Badge></TableCell>
              <TableCell><bdi>{ad.location || "—"}</bdi></TableCell>
              <TableCell><bdi>{ad.salary || "—"}</bdi></TableCell>
              <TableCell>{ad.published_on ? formatJalali(ad.published_on) : "—"}</TableCell>
            </TableRow>)}</TableBody>
          </Table>
        </div>}
        <TablePagination label="صفحه‌بندی آگهی‌ها" page={page} pageCount={pageCount}
          summary={result && !listError ? `${countFormat.format(result.total)} آگهی` : undefined}
          onPageChange={next => {
            setListError(false)
            setPage(next)
          }} />
      </CardContent>
    </Card>

    <Dialog open={selected !== null} onOpenChange={open => { if (!open) setSelected(null) }}>
      {selected && <MarketJobDetails ad={selected} sourceName={nameOfSource(selected.source)} />}
    </Dialog>
  </div>
}

export function MarketJobsPage() {
  const { me } = useAuth()
  return <MarketJobs key={me?.org?.id} />
}
