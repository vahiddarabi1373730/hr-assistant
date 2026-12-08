import { useEffect, useState, type FormEvent } from "react"
import { Pencil, Plus, Trash2 } from "lucide-react"
import { useAuth } from "@/auth"
import { HR_Input } from "@/components/hr-input"
import { TablePagination } from "@/components/table-pagination"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Empty, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Spinner } from "@/components/ui/spinner"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import {
  ApiError, createMarketJobReference, deleteMarketJobReference, fetchMarketJobReferences,
  updateMarketJobReference, type MarketJobReference, type MarketJobReferenceKind,
} from "@/lib/api"
import { tablePageSize } from "@/lib/table-pagination"

const labels = {
  categories: {
    title: "دسته‌های شغلی",
    singular: "دستهٔ شغلی",
    value: "عنوان دسته در منبع",
    help: "اگر نام نمایشی متفاوت است، عنوان ثبت‌شده در منبع را وارد کنید.",
  },
  sources: {
    title: "منابع آگهی",
    singular: "منبع",
    value: "کد منبع",
    help: "کد را با حروف کوچک انگلیسی، عدد، خط تیره یا زیرخط وارد کنید.",
  },
  cities: {
    title: "شهرها",
    singular: "شهر",
    value: "شهر درج‌شده در آگهی",
    help: "اگر نام نمایشی متفاوت است، نام شهر را همان‌طور که در آگهی آمده وارد کنید.",
  },
} satisfies Record<MarketJobReferenceKind, { title: string; singular: string; value: string; help: string }>

type Editor = { mode: "save"; item?: MarketJobReference; name: string; value: string }
type DialogState = Editor | { mode: "delete"; item: MarketJobReference }
const countFormat = new Intl.NumberFormat("fa-IR")

function ReferenceList({ kind }: { kind: MarketJobReferenceKind }) {
  const label = labels[kind]
  const [items, setItems] = useState<MarketJobReference[] | null>(null)
  const [loadError, setLoadError] = useState(false)
  const [providerError, setProviderError] = useState(false)
  const [version, setVersion] = useState(0)
  const [page, setPage] = useState(0)
  const [dialog, setDialog] = useState<DialogState | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState("")
  const editing = dialog?.mode === "save" ? dialog : null
  const pageCount = Math.ceil((items?.length ?? 0) / tablePageSize)
  const currentPage = Math.min(page, Math.max(0, pageCount - 1))
  const visible = items?.slice(currentPage * tablePageSize, (currentPage + 1) * tablePageSize) ?? []

  useEffect(() => {
    const controller = new AbortController()
    void fetchMarketJobReferences(kind, controller.signal).then(result => {
      if (controller.signal.aborted) return
      setItems(result.items)
      setProviderError(!result.provider_available)
      setLoadError(false)
    }).catch(() => {
      if (!controller.signal.aborted) setLoadError(true)
    })
    return () => controller.abort()
  }, [kind, version])

  function open(next: DialogState) {
    setError("")
    setDialog(next)
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!dialog || pending) return
    setPending(true)
    setError("")
    try {
      if (dialog.mode === "delete") {
        await deleteMarketJobReference(kind, dialog.item.value)
        setItems(rows => rows?.filter(row => row.value !== dialog.item.value) ?? null)
      } else {
        const name = dialog.name.trim()
        const saved = dialog.item
          ? await updateMarketJobReference(kind, dialog.item.value, name)
          : await createMarketJobReference(kind, name, dialog.value.trim() || undefined)
        setItems(rows => [
          ...(rows ?? []).filter(row => row.value !== saved.value), saved,
        ].sort((a, b) => a.name.localeCompare(b.name, "fa")))
      }
      setVersion(value => value + 1)
      setDialog(null)
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 409) {
        setError("این مقدار قبلاً ثبت شده است.")
      } else if (failure instanceof ApiError && failure.status === 404) {
        setError("این گزینه دیگر در فهرست موجود نیست.")
        setVersion(value => value + 1)
      } else if (failure instanceof ApiError && failure.status === 422) {
        setError("نام یا مقدار واردشده معتبر نیست.")
      } else {
        setError("انجام عملیات ممکن نشد. دوباره تلاش کنید.")
      }
    } finally {
      setPending(false)
    }
  }

  return <div className="workspace-table-page mx-auto flex h-full max-w-5xl flex-col gap-3 sm:gap-4">
    <header className="flex shrink-0 flex-wrap items-center justify-between gap-3">
      <h1 className="text-xl font-bold sm:text-2xl">{label.title}</h1>
      <Button size="sm" disabled={items === null} onClick={() => open({ mode: "save", name: "", value: "" })}>
        <Plus data-icon="inline-start" /> افزودن {label.singular}
      </Button>
    </header>

    {loadError ? <Alert variant="destructive">
      <AlertDescription className="flex flex-wrap items-center gap-2">
        دریافت فهرست ممکن نشد.
        <Button size="sm" variant="outline" onClick={() => setVersion(value => value + 1)}>تلاش دوباره</Button>
      </AlertDescription>
    </Alert> : providerError && <Alert>
      <AlertDescription className="flex flex-wrap items-center gap-2">
        فهرست جابینجا در دسترس نیست. دسته‌های ذخیره‌شده نمایش داده می‌شوند.
        <Button size="sm" variant="outline" onClick={() => setVersion(value => value + 1)}>تلاش دوباره</Button>
      </AlertDescription>
    </Alert>}

    {items === null ? (!loadError && <Spinner aria-label="بارگذاری فهرست" />)
      : items.length === 0 ? <Empty className="border bg-card">
        <EmptyHeader><EmptyTitle>هنوز {label.singular} ثبت نشده است</EmptyTitle></EmptyHeader>
      </Empty>
      : <>
        <div className="min-h-0 overflow-hidden rounded-lg border bg-card">
          <Table scrollable aria-label={label.title}>
            <TableHeader className="sticky top-0 z-10 bg-muted"><TableRow>
              <TableHead className="text-start">نام نمایشی</TableHead>
              <TableHead className="text-start">{label.value}</TableHead>
              <TableHead className="text-end">عملیات</TableHead>
            </TableRow></TableHeader>
            <TableBody>{visible.map(item => <TableRow key={item.value}>
              <TableCell className="break-words whitespace-normal font-medium"><bdi>{item.name}</bdi></TableCell>
              <TableCell className="break-words whitespace-normal text-muted-foreground"><bdi>{item.value}</bdi></TableCell>
              <TableCell className="w-24">
                <div className="flex justify-end gap-1">
                  <Button variant="ghost" size="icon-sm" aria-label={`ویرایش ${item.name}`}
                    onClick={() => open({ mode: "save", item, name: item.name, value: item.value })}><Pencil /></Button>
                  <Button variant="ghost" size="icon-sm" aria-label={`حذف ${item.name}`}
                    onClick={() => open({ mode: "delete", item })}><Trash2 /></Button>
                </div>
              </TableCell>
            </TableRow>)}</TableBody>
          </Table>
        </div>
        <TablePagination label={`صفحه‌بندی ${label.title}`} page={currentPage} pageCount={pageCount}
          summary={`${countFormat.format(items.length)} ${label.singular}`} onPageChange={setPage} />
      </>}

    <Dialog open={dialog !== null} onOpenChange={open => { if (!open && !pending) setDialog(null) }}>
      {dialog && <DialogContent showCloseButton={!pending}>
        <DialogHeader>
          <DialogTitle>{dialog.mode === "delete" ? "حذف" : dialog.item ? "ویرایش" : "افزودن"} {label.singular}</DialogTitle>
          <DialogDescription>
            {dialog.mode === "delete"
              ? <>«<bdi>{dialog.item.name}</bdi>» از گزینه‌های این فهرست حذف می‌شود. آگهی‌های مرتبط در آرشیو می‌مانند.</>
              : "این نام در گزینه‌های فیلتر آگهی نمایش داده می‌شود."}
          </DialogDescription>
        </DialogHeader>
        <form className="flex flex-col gap-4" onSubmit={event => void submit(event)}>
          {editing && <FieldGroup>
            <Field>
              <FieldLabel htmlFor="reference-name">نام نمایشی</FieldLabel>
              <HR_Input id="reference-name" dir="auto" value={editing.name} required maxLength={160} disabled={pending}
                onChange={event => setDialog({ ...editing, name: event.target.value })} />
            </Field>
            {!editing.item && <Field>
              <FieldLabel htmlFor="reference-value">{label.value}{kind !== "sources" && " (اختیاری)"}</FieldLabel>
              <HR_Input id="reference-value" dir={kind === "sources" ? "ltr" : "auto"} value={editing.value}
                maxLength={160} disabled={pending} required={kind === "sources"} aria-describedby="reference-value-help"
                onChange={event => setDialog({ ...editing, value: event.target.value })} />
              <FieldDescription id="reference-value-help">{label.help}</FieldDescription>
            </Field>}
          </FieldGroup>}
          {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={pending} onClick={() => setDialog(null)}>انصراف</Button>
            <Button type="submit" variant={editing ? "default" : "destructive"}
              disabled={pending || (editing !== null && !editing.name.trim())}>
              {pending && <Spinner data-icon="inline-start" />}
              {editing ? "ذخیره" : "حذف"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>}
    </Dialog>
  </div>
}

export function MarketJobReferencesPage({ kind }: { kind: MarketJobReferenceKind }) {
  const { me } = useAuth()
  return <ReferenceList key={`${me?.org?.id}:${kind}`} kind={kind} />
}
