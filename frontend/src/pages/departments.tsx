import { useCallback, useState, type FormEvent } from "react"
import { Building2, Pencil, Plus, Trash2 } from "lucide-react"
import { useAuth } from "@/auth"
import { HR_Filters } from "@/components/hr-filters"
import { TablePagination } from "@/components/table-pagination"
import { useTablePage } from "@/lib/table-pagination"
import { LoadingPeople, PeopleEmpty, PeopleError, PeopleField, RetryPeople } from "@/components/people-shared"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { FieldGroup } from "@/components/ui/field"
import { HR_Input } from "@/components/hr-input"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { usePeopleData } from "@/lib/people-hooks"
import { peopleError, peopleRequest, type Department } from "@/lib/people"

interface DepartmentRow extends Department { employee_count: number }

function DepartmentEditor({ department, onClose, onSaved }: {
  department: DepartmentRow | null; onClose: () => void; onSaved: () => void
}) {
  const [name, setName] = useState(department?.name ?? "")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(null)
    try {
      await peopleRequest(department ? `departments/${encodeURIComponent(department.name)}` : "departments", department ? "PATCH" : "POST", { name: name.trim() })
      onSaved()
    } catch (cause) { setError(peopleError(cause)) } finally { setBusy(false) }
  }
  return <Dialog open onOpenChange={open => { if (!open && !busy) onClose() }}>
    <DialogContent showCloseButton={!busy}>
      <DialogHeader>
        <DialogTitle>{department ? "ویرایش واحد سازمانی" : "واحد سازمانی جدید"}</DialogTitle>
        <DialogDescription>{department ? "نام جدید برای کارکنان این واحد هم به‌روزرسانی می‌شود." : "این واحد در فهرست انتخاب واحد سازمانی کارکنان نمایش داده می‌شود."}</DialogDescription>
      </DialogHeader>
      <form className="flex flex-col gap-5" onSubmit={event => void submit(event)}>
        <PeopleError error={error} />
        <fieldset disabled={busy}><FieldGroup>
          <PeopleField id="department-name" label="نام واحد سازمانی"><HR_Input id="department-name" autoFocus required maxLength={160} value={name} onChange={event => setName(event.target.value)} placeholder="مثلاً تحقیق و توسعه" /></PeopleField>
        </FieldGroup></fieldset>
        <DialogFooter><Button type="button" variant="outline" disabled={busy} onClick={onClose}>انصراف</Button><Button type="submit" disabled={busy || !name.trim()}>{busy ? "در حال ذخیره…" : department ? "ذخیرهٔ تغییرات" : "ایجاد واحد"}</Button></DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
}

export function DepartmentsPage() {
  const { me } = useAuth()
  const fetcher = useCallback((signal: AbortSignal) => me?.role === "admin"
    ? peopleRequest<{ items: DepartmentRow[] }>("departments", "GET", undefined, signal)
    : Promise.resolve({ items: [] as DepartmentRow[] }), [me?.role])
  const { data, error, reload } = usePeopleData(fetcher, "departments")
  const [query, setQuery] = useState("")
  const [editor, setEditor] = useState<DepartmentRow | "new" | null>(null)
  const [removing, setRemoving] = useState<DepartmentRow | null>(null)
  const [busy, setBusy] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const visible = data?.items.filter(item => item.name.toLocaleLowerCase("fa").includes(query.trim().toLocaleLowerCase("fa")))
  const { rows, page, pageCount, setPage } = useTablePage(visible)
  async function remove() {
    if (!removing) return
    setBusy(true); setDeleteError(null)
    try { await peopleRequest(`departments/${encodeURIComponent(removing.name)}`, "DELETE"); setRemoving(null); reload() }
    catch (cause) { setDeleteError(peopleError(cause)) } finally { setBusy(false) }
  }
  if (me?.role !== "admin") return <PeopleEmpty title="دسترسی مدیر سازمان لازم است" description="مدیریت واحدهای سازمانی در اختیار مدیر سازمان است." />
  return <div className="mx-auto flex max-w-4xl flex-col gap-6">
    <header className="flex flex-wrap items-start justify-between gap-4"><div><h1 className="text-2xl font-bold">واحدهای سازمانی</h1><p className="mt-2 text-muted-foreground">فهرست واحدها برای ثبت و دسته‌بندی کارکنان سازمان.</p></div><Button onClick={() => setEditor("new")}><Plus data-icon="inline-start" />واحد جدید</Button></header>
    <HR_Filters className="grid-cols-[minmax(0,1fr)_auto] items-center" config={[
      {
        id: "query", type: "input", label: "جست‌وجوی واحد سازمانی", hideLabel: true,
        props: {
          value: query, placeholder: "جست‌وجوی نام واحد…",
          onChange: event => { setQuery(event.target.value); setPage(0) },
        },
      },
    ]}>
      <RetryPeople reload={reload} />
    </HR_Filters>
    <PeopleError error={error} />{!data && !error && <LoadingPeople />}
    {visible?.length === 0 && <PeopleEmpty title={data?.items.length ? "واحدی با این نام پیدا نشد" : "واحدی ثبت نشده است"} description={data?.items.length ? "عبارت جست‌وجو را تغییر دهید." : "برای شروع، یک واحد سازمانی ایجاد کنید."} />}
    {!!visible?.length && <section className="overflow-hidden rounded-xl border bg-card" aria-label="فهرست واحدهای سازمانی">
      <Table><TableHeader><TableRow><TableHead>نام واحد</TableHead><TableHead>کارکنان</TableHead><TableHead className="text-end">عملیات</TableHead></TableRow></TableHeader><TableBody>
        {rows.map(item => <TableRow key={item.name}><TableCell className="max-w-48 whitespace-normal break-words"><span className="inline-flex items-center gap-2"><Building2 className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />{item.name}</span></TableCell><TableCell>{item.employee_count.toLocaleString("fa-IR")} نفر</TableCell><TableCell><div className="flex justify-end gap-1"><Button variant="ghost" size="icon" aria-label={`ویرایش ${item.name}`} onClick={() => setEditor(item)}><Pencil /></Button><Button variant="ghost" size="icon" aria-label={`حذف ${item.name}`} onClick={() => { setDeleteError(null); setRemoving(item) }}><Trash2 /></Button></div></TableCell></TableRow>)}
      </TableBody></Table>
      <TablePagination label="صفحه‌بندی واحدهای سازمانی" page={page} pageCount={pageCount} onPageChange={setPage} />
    </section>}
    {editor && <DepartmentEditor department={editor === "new" ? null : editor} onClose={() => setEditor(null)} onSaved={() => { setEditor(null); reload() }} />}
    {removing && <Dialog open onOpenChange={open => { if (!open && !busy) setRemoving(null) }}><DialogContent showCloseButton={!busy}><DialogHeader><DialogTitle>حذف واحد سازمانی</DialogTitle><DialogDescription>واحد «{removing.name}» حذف شود؟ این واحد از فهرست انتخاب کارکنان برداشته می‌شود.</DialogDescription></DialogHeader>
      <PeopleError error={deleteError} />
      {removing.employee_count > 0 && <p className="text-sm text-muted-foreground">این واحد {removing.employee_count.toLocaleString("fa-IR")} کارمند دارد. ابتدا واحد سازمانی آن‌ها را تغییر دهید.</p>}
      <DialogFooter><Button variant="outline" disabled={busy} onClick={() => setRemoving(null)}>انصراف</Button><Button variant="destructive" disabled={busy || removing.employee_count > 0} onClick={() => void remove()}>{busy ? "در حال حذف…" : "حذف واحد"}</Button></DialogFooter>
    </DialogContent></Dialog>}
  </div>
}
