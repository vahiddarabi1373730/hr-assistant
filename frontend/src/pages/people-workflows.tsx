import { usePeopleData } from "@/lib/people-hooks"
import { useCallback, useState, type FormEvent } from "react"
import { Link, useNavigate, useParams } from "react-router"
import { ArrowRight, Check, ClipboardList, Plus, Pencil, Trash2 } from "lucide-react"
import { useAuth } from "@/auth"
import { HR_Filters } from "@/components/hr-filters"
import { HR_Select } from "@/components/hr-select"
import { PeopleDateInput, LoadingPeople, PeopleEmpty, PeopleError, PeopleField, RetryPeople } from "@/components/people-shared"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { FieldDescription, FieldGroup } from "@/components/ui/field"
import { HR_Input } from "@/components/hr-input"
import { fetchPipelineOwners, type PipelineOwner } from "@/lib/api"
import { formatJalali } from "@/lib/jalali"
import { historyLabels, kindLabels, options, peopleError, peopleRequest, workflowLabels, type Department, type Employee, type EmploymentTask, type Workflow, type WorkflowDetail, type WorkflowKind } from "@/lib/people"

function WorkflowEditor({ onClose, onSaved }: { onClose: () => void; onSaved: (id: string) => void }) {
  const fetcher = useCallback(async (signal: AbortSignal) => {
    const [employees, departments] = await Promise.all([
      peopleRequest<{ items: Employee[] }>("employees", "GET", undefined, signal),
      peopleRequest<{ items: Department[] }>("departments", "GET", undefined, signal),
    ])
    return { items: employees.items, departments: departments.items }
  }, [])
  const { data, setData, error: loadError, reload } = usePeopleData(fetcher, "employees")
  const [employeeId, setEmployeeId] = useState("new")
  const [kind, setKind] = useState<WorkflowKind>("onboarding")
  const [name, setName] = useState("")
  const [department, setDepartment] = useState("")
  const [jobTitle, setJobTitle] = useState("")
  const [targetDate, setTargetDate] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(null)
    try {
      const target = targetDate
      let id = employeeId
      if (id === "new") {
        const employee = await peopleRequest<Employee>("employees", "POST", { full_name: name, department, job_title: jobTitle })
        id = employee.id; setEmployeeId(id)
        setData(old => old ? { ...old, items: [...old.items, employee] } : old)
      }
      const result = await peopleRequest<WorkflowDetail>("workflows", "POST", { employee_id: id, kind, target_date: target, use_template: true })
      onSaved(result.id)
    } catch (cause) { setError(peopleError(cause)) } finally { setBusy(false) }
  }
  return <Dialog open onOpenChange={open => { if (!open && !busy) onClose() }}><DialogContent className="max-h-[90svh] overflow-y-auto"><DialogHeader><DialogTitle>فرایند جدید ورود یا خروج</DialogTitle><DialogDescription>چک‌لیست آماده ساخته می‌شود؛ سپس مسئول و مهلت هر کار را مشخص کنید.</DialogDescription></DialogHeader>
    <form onSubmit={event => void submit(event)} className="flex flex-col gap-5"><PeopleError error={error ?? loadError} />{loadError && <RetryPeople reload={reload} />}<fieldset disabled={busy || !data}><FieldGroup>
      <PeopleField id="workflow-employee" label="کارمند"><HR_Select id="workflow-employee" placeholder="کارمند" value={employeeId} onValueChange={setEmployeeId} options={[{ value: "new", label: "ثبت کارمند جدید" }, ...(data?.items.map(e => ({ value: e.id, label: `${e.full_name}${e.department ? ` / ${e.department}` : ""}` })) ?? [])]} /></PeopleField>
      {employeeId === "new" && <><PeopleField id="employee-name" label="نام و نام خانوادگی"><HR_Input id="employee-name" required maxLength={160} value={name} onChange={e => setName(e.target.value)} /></PeopleField><PeopleField id="employee-department" label="واحد سازمانی"><HR_Select id="employee-department" placeholder="واحد سازمانی" value={department || "none"} onValueChange={value => setDepartment(value === "none" ? "" : value)} options={[{ value: "none", label: "واحد انتخاب نشده" }, ...(data?.departments.map(d => ({ value: d.name, label: d.name })) ?? [])]} /></PeopleField><PeopleField id="employee-title" label="عنوان شغلی"><HR_Input id="employee-title" maxLength={160} value={jobTitle} onChange={e => setJobTitle(e.target.value)} /></PeopleField></>}
      <PeopleField id="workflow-kind" label="نوع فرایند"><HR_Select id="workflow-kind" placeholder="نوع فرایند" value={kind} onValueChange={v => setKind(v as WorkflowKind)} options={options(kindLabels)} /></PeopleField>
      <PeopleField id="workflow-date" label={kind === "onboarding" ? "تاریخ شروع همکاری" : "تاریخ پایان همکاری"}><PeopleDateInput id="workflow-date" required value={targetDate} onChange={setTargetDate} /></PeopleField>
    </FieldGroup></fieldset><div className="flex justify-end gap-2"><Button variant="outline" type="button" disabled={busy} onClick={onClose}>انصراف</Button><Button type="submit" disabled={busy || !data}>{busy ? "در حال ثبت…" : "ساخت فرایند و چک‌لیست"}</Button></div></form>
  </DialogContent></Dialog>
}

export function PeopleWorkflowsPage() {
  const { me } = useAuth()
  const navigate = useNavigate()
  const [page, setPage] = useState(0)
  const fetcher = useCallback((signal: AbortSignal) => peopleRequest<{ items: Workflow[] }>(`workflows?limit=50&offset=${page * 50}`, "GET", undefined, signal), [page])
  const { data, error, reload } = usePeopleData(fetcher, "workflows")
  const [creating, setCreating] = useState(false)
  const [query, setQuery] = useState("")
  const [status, setStatus] = useState("active")
  const visible = data?.items.filter(w => (status === "all" || w.status === status) && `${w.employee.full_name} ${w.employee.department}`.includes(query.trim()))
  return <div className="mx-auto flex max-w-5xl flex-col gap-6">
    <header className="flex flex-wrap items-start justify-between gap-4"><div><h1 className="text-2xl font-bold">ورود و خروج کارکنان</h1><p className="mt-2 text-muted-foreground">{me?.role === "admin" ? "مدارک، تجهیزات و دسترسی‌ها؛ هر کار با مسئول و مهلت مشخص." : "کارهای واگذارشده به شما در فرایند ورود و خروج همکاران."}</p></div>{me?.role === "admin" && <Button onClick={() => setCreating(true)}><Plus data-icon="inline-start" />فرایند جدید</Button>}</header>
    <HR_Filters className="sm:grid-cols-[1fr_200px_auto]" config={[
      {
        id: "query", type: "input", label: "جست‌وجوی کارمند", hideLabel: true,
        props: { value: query, onChange: event => setQuery(event.target.value), placeholder: "نام کارمند یا واحد سازمانی در این صفحه…" },
      },
      {
        id: "status", type: "select", label: "وضعیت فرایند", hideLabel: true,
        props: { value: status, onValueChange: setStatus, options: [{ value: "all", label: "همهٔ وضعیت‌ها" }, ...options(workflowLabels)] },
      },
    ]}>
      <RetryPeople reload={reload} />
    </HR_Filters>
    <PeopleError error={error} />{!data && !error && <LoadingPeople />}
    {visible?.length === 0 && <PeopleEmpty title="فرایندی در این صفحه پیدا نشد" description={me?.role === "admin" ? "برای شروع، یک فرایند بسازید یا فیلترها را تغییر دهید." : "کارهایی که مدیر سازمان به شما واگذار کند اینجا نمایش داده می‌شوند."} />}
    {!!visible?.length && <div className="overflow-hidden rounded-xl border bg-card">{visible.map(w => <article key={w.id} className="flex flex-wrap items-center justify-between gap-5 border-b p-5 last:border-b-0"><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-3"><Link className="font-semibold hover:underline" to={`/people/workflows/${w.id}`}>{w.employee.full_name}</Link><Badge variant="outline">{kindLabels[w.kind]}</Badge><Badge variant="secondary">{workflowLabels[w.status]}</Badge></div><p className="mt-2 text-sm text-muted-foreground">{w.employee.department || "واحد ثبت نشده"} / {formatJalali(w.target_date)}</p><div className="mt-3 flex flex-wrap items-center gap-3 text-sm"><span>{w.done_count.toLocaleString("fa-IR")} از {w.task_count.toLocaleString("fa-IR")} کار انجام شده</span>{w.overdue_count > 0 && w.status === "active" && <Badge variant="destructive">{w.overdue_count.toLocaleString("fa-IR")} کار عقب‌افتاده</Badge>}</div><progress className="mt-3 h-1.5 w-full max-w-72 accent-primary" value={w.done_count} max={w.task_count || 1} aria-label="پیشرفت انجام کارها" /></div><Button variant="outline" nativeButton={false} render={<Link to={`/people/workflows/${w.id}`} />}>مشاهدهٔ چک‌لیست<ClipboardList data-icon="inline-end" /></Button></article>)}</div>}
    <div className="flex items-center justify-between"><Button variant="outline" disabled={page === 0} onClick={() => setPage(p => p - 1)}>صفحهٔ قبل</Button><span className="text-sm text-muted-foreground">صفحهٔ {(page + 1).toLocaleString("fa-IR")}</span><Button variant="outline" disabled={!data || data.items.length < 50} onClick={() => setPage(p => p + 1)}>صفحهٔ بعد</Button></div>
    {creating && <WorkflowEditor onClose={() => setCreating(false)} onSaved={id => navigate(`/people/workflows/${id}`)} />}
  </div>
}

function TaskEditor({ workflow, task, owners, onClose, onSaved }: { workflow: WorkflowDetail; task: EmploymentTask | null; owners: PipelineOwner[]; onClose: () => void; onSaved: (w: WorkflowDetail) => void }) {
  const [title, setTitle] = useState(task?.title ?? "")
  const [assignee, setAssignee] = useState(task?.assignee_id ?? "none")
  const [due, setDue] = useState(task ? task.due_date ?? "" : workflow.target_date)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(null)
    try { const result = await peopleRequest<WorkflowDetail>(`workflows/${workflow.id}/tasks${task ? `/${task.id}` : ""}`, task ? "PUT" : "POST", { revision: workflow.revision, title, assignee_id: assignee === "none" ? null : assignee, due_date: due || null }); onSaved(result) }
    catch (cause) { setError(peopleError(cause)) } finally { setBusy(false) }
  }
  return <Dialog open onOpenChange={open => { if (!open && !busy) onClose() }}><DialogContent><DialogHeader><DialogTitle>{task ? "ویرایش کار" : "افزودن کار"}</DialogTitle><DialogDescription>کار را به عضو مسئول بسپارید و مهلت انجام را مشخص کنید.</DialogDescription></DialogHeader><form onSubmit={e => void submit(e)} className="flex flex-col gap-5"><PeopleError error={error} /><fieldset disabled={busy}><FieldGroup><PeopleField id="task-title" label="عنوان کار"><HR_Input id="task-title" required maxLength={300} value={title} onChange={e => setTitle(e.target.value)} /></PeopleField><PeopleField id="task-assignee" label="مسئول انجام"><HR_Select id="task-assignee" placeholder="مسئول انجام" value={assignee} onValueChange={setAssignee} options={[{ value: "none", label: "بدون مسئول" }, ...owners.map(o => ({ value: o.id, label: o.email }))]} /></PeopleField><PeopleField id="task-date" label="مهلت انجام"><PeopleDateInput id="task-date" value={due} onChange={setDue} /><FieldDescription id="task-date-hint">برای کار بدون مهلت، این فیلد را خالی بگذارید.</FieldDescription></PeopleField></FieldGroup></fieldset><div className="flex justify-end gap-2"><Button type="button" variant="outline" disabled={busy} onClick={onClose}>انصراف</Button><Button disabled={busy} type="submit">{busy ? "در حال ذخیره…" : "ذخیرهٔ کار"}</Button></div></form></DialogContent></Dialog>
}

function EmployeeEditor({ employee, onClose, onSaved }: { employee: Employee; onClose: () => void; onSaved: () => void }) {
  const fetcher = useCallback((signal: AbortSignal) => peopleRequest<{ items: Department[] }>("departments", "GET", undefined, signal), [])
  const { data, error: loadError, reload } = usePeopleData(fetcher, "departments")
  const [name, setName] = useState(employee.full_name)
  const [department, setDepartment] = useState(employee.department)
  const [title, setTitle] = useState(employee.job_title)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true)
    try { await peopleRequest(`employees/${employee.id}`, "PUT", { full_name: name, department, job_title: title }); onSaved() } catch (cause) { setError(peopleError(cause)) } finally { setBusy(false) }
  }
  return <Dialog open onOpenChange={open => { if (!open && !busy) onClose() }}><DialogContent><DialogHeader><DialogTitle>ویرایش اطلاعات کارمند</DialogTitle></DialogHeader><form className="flex flex-col gap-5" onSubmit={e => void submit(e)}><PeopleError error={error ?? loadError} />{loadError && <RetryPeople reload={reload} />}<fieldset disabled={busy || !data}><FieldGroup><PeopleField id="edit-name" label="نام و نام خانوادگی"><HR_Input id="edit-name" required maxLength={160} value={name} onChange={e => setName(e.target.value)} /></PeopleField><PeopleField id="edit-dept" label="واحد سازمانی"><HR_Select id="edit-dept" placeholder="واحد سازمانی" value={department || "none"} onValueChange={value => setDepartment(value === "none" ? "" : value)} options={[{ value: "none", label: "واحد انتخاب نشده" }, ...(data?.items.map(d => ({ value: d.name, label: d.name })) ?? [])]} /></PeopleField><PeopleField id="edit-title" label="عنوان شغلی"><HR_Input id="edit-title" maxLength={160} value={title} onChange={e => setTitle(e.target.value)} /></PeopleField></FieldGroup></fieldset><Button type="submit" disabled={busy || !data}>ذخیرهٔ اطلاعات</Button></form></DialogContent></Dialog>
}

export function PeopleWorkflowDetailPage() {
  const { workflowId = "" } = useParams()
  const fetcher = useCallback(async (signal: AbortSignal) => {
    const [workflow, owners] = await Promise.all([peopleRequest<WorkflowDetail>(`workflows/${workflowId}`, "GET", undefined, signal), fetchPipelineOwners(signal)])
    return { workflow, owners: owners.items }
  }, [workflowId])
  const { data, setData, error, setError, reload } = usePeopleData(fetcher, workflowId)
  const [busy, setBusy] = useState(false)
  const [editor, setEditor] = useState<EmploymentTask | "new" | null>(null)
  const [employeeEditor, setEmployeeEditor] = useState(false)
  const [confirmation, setConfirmation] = useState<{ title: string; path: string; method: string; body: object } | null>(null)
  const w = data?.workflow
  function saved(workflow: WorkflowDetail) { setData(old => old ? { ...old, workflow } : old); setEditor(null); setConfirmation(null) }
  async function mutate(path: string, method: string, body: object) {
    setBusy(true); setError(null)
    try { saved(await peopleRequest<WorkflowDetail>(path, method, body)) } catch (cause) { setError(peopleError(cause)) } finally { setBusy(false) }
  }
  const ownerName = (id: string | null) => data?.owners.find(o => o.id === id)?.email ?? (id ? "عضو غیرفعال" : "بدون مسئول")
  const done = w?.tasks.filter(t => t.done).length ?? 0
  return <div className="mx-auto flex max-w-5xl flex-col gap-6"><div className="flex items-center justify-between"><Button variant="ghost" nativeButton={false} render={<Link to="/people/workflows" />}><ArrowRight data-icon="inline-start" />ورود و خروج کارکنان</Button><RetryPeople reload={reload} /></div><PeopleError error={error} />{!data && !error && <LoadingPeople />}
    {w && <><header className="flex flex-wrap items-start justify-between gap-4"><div><div className="flex flex-wrap items-center gap-3"><h1 className="text-2xl font-bold">{w.employee.full_name}</h1><Badge variant="secondary">{workflowLabels[w.status]}</Badge></div><p className="mt-2 text-muted-foreground">{kindLabels[w.kind]} / {formatJalali(w.target_date)}</p><p className="text-sm text-muted-foreground">{[w.employee.department, w.employee.job_title].filter(Boolean).join(" / ")}</p></div>{w.can_manage && <Button variant="outline" onClick={() => setEmployeeEditor(true)}><Pencil data-icon="inline-start" />اطلاعات کارمند</Button>}</header>
      <section className="overflow-hidden rounded-xl border bg-card"><div className="flex flex-wrap items-center justify-between gap-4 border-b p-5"><div><h2 className="font-semibold">{w.can_manage ? "چک‌لیست فرایند" : "کارهای من"}</h2><p className="text-sm text-muted-foreground">{done.toLocaleString("fa-IR")} از {w.tasks.length.toLocaleString("fa-IR")} کار انجام شده</p></div>{w.can_manage && w.status === "active" && <Button variant="outline" onClick={() => setEditor("new")}><Plus data-icon="inline-start" />افزودن کار</Button>}</div>
        {!w.tasks.length && <PeopleEmpty title="کاری ثبت نشده" description="برای پیگیری این فرایند، یک کار به چک‌لیست اضافه کنید." />}
        {w.tasks.map(task => <article key={task.id} className="flex flex-wrap items-center gap-4 border-b p-5 last:border-b-0"><Button variant={task.done ? "secondary" : "outline"} size="icon" aria-label={`${task.done ? "بازکردن" : "انجام"} ${task.title}`} aria-pressed={task.done} disabled={busy || !task.can_complete || w.status !== "active"} onClick={() => void mutate(`workflows/${w.id}/tasks/${task.id}/done`, "PATCH", { revision: w.revision, done: !task.done })}>{task.done ? <Check /> : <ClipboardList />}</Button><div className="min-w-0 flex-1"><p className={task.done ? "text-muted-foreground line-through" : "font-medium"}>{task.title}</p><p className="mt-1 break-all text-xs text-muted-foreground">{ownerName(task.assignee_id)}</p><p className="mt-1 text-xs text-muted-foreground">{task.due_date ? `مهلت: ${formatJalali(task.due_date)}` : "بدون مهلت"}{task.completed_at && ` / انجام: ${formatJalali(task.completed_at)}`}</p></div>{task.overdue && w.status === "active" && <Badge variant="destructive">عقب‌افتاده</Badge>}{w.can_manage && w.status === "active" && <div className="flex gap-1"><Button variant="ghost" size="icon" disabled={busy} aria-label={`ویرایش ${task.title}`} onClick={() => setEditor(task)}><Pencil /></Button><Button variant="ghost" size="icon" disabled={busy} aria-label={`حذف ${task.title}`} onClick={() => setConfirmation({ title: `حذف «${task.title}» از چک‌لیست؟`, path: `workflows/${w.id}/tasks/${task.id}`, method: "DELETE", body: { revision: w.revision } })}><Trash2 /></Button></div>}</article>)}
      </section>
      {w.can_manage && w.status === "active" && <div className="flex flex-wrap justify-end gap-3"><Button variant="outline" disabled={busy} onClick={() => setConfirmation({ title: "این فرایند لغو شود؟", path: `workflows/${w.id}/status`, method: "POST", body: { revision: w.revision, status: "cancelled" } })}>لغو فرایند</Button><Button disabled={busy || !w.tasks.length || done !== w.tasks.length} onClick={() => setConfirmation({ title: "انجام همهٔ کارها و تکمیل فرایند تأیید می‌شود؟", path: `workflows/${w.id}/status`, method: "POST", body: { revision: w.revision, status: "completed" } })}>تکمیل فرایند</Button></div>}
      {!!w.history.length && <section className="flex flex-col gap-3"><h2 className="font-semibold">سابقهٔ پیگیری</h2>{w.history.map(h => <div key={h.id} className="border-s-2 ps-4 text-sm"><p>{historyLabels[h.event_type] ?? h.event_type}</p><p className="text-xs text-muted-foreground">{formatJalali(h.created_at)} / {ownerName(h.actor_user_id)}</p></div>)}</section>}
      {editor && <TaskEditor workflow={w} task={editor === "new" ? null : editor} owners={data.owners} onClose={() => setEditor(null)} onSaved={saved} />}
      {employeeEditor && <EmployeeEditor employee={w.employee} onClose={() => setEmployeeEditor(false)} onSaved={() => { setEmployeeEditor(false); reload() }} />}
    </>}
    {confirmation && <Dialog open onOpenChange={open => { if (!open && !busy) setConfirmation(null) }}><DialogContent><DialogHeader><DialogTitle>{confirmation.title}</DialogTitle><DialogDescription>این اقدام در سابقهٔ فرایند ثبت می‌شود.</DialogDescription></DialogHeader><PeopleError error={error} /><div className="flex justify-end gap-2"><Button variant="outline" disabled={busy} onClick={() => setConfirmation(null)}>بازگشت</Button><Button disabled={busy} onClick={() => void mutate(confirmation.path, confirmation.method, confirmation.body)}>{busy ? "در حال ثبت…" : "تأیید"}</Button></div></DialogContent></Dialog>}
  </div>
}
