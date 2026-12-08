import { usePeopleData } from "@/lib/people-hooks"
import { useCallback, useState, type FormEvent } from "react"
import { Link, useNavigate, useParams } from "react-router"
import { ArrowRight, Plus, Send } from "lucide-react"
import { HR_Filters } from "@/components/hr-filters"
import { HR_Select } from "@/components/hr-select"
import { LoadingPeople, PeopleEmpty, PeopleError, PeopleField, RetryPeople } from "@/components/people-shared"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { FieldGroup } from "@/components/ui/field"
import { HR_Input } from "@/components/hr-input"
import { Textarea } from "@/components/ui/textarea"
import { fetchPipelineOwners } from "@/lib/api"
import { formatJalali } from "@/lib/jalali"
import { categoryLabels, entryLabels, options, peopleError, peopleRequest, requestLabels, type RequestDetail, type RequestStatus, type ServiceRequest } from "@/lib/people"

function RequestEditor({ onClose, onSaved }: { onClose: () => void; onSaved: (id: string) => void }) {
  const [category, setCategory] = useState("employment_certificate")
  const [subject, setSubject] = useState("")
  const [description, setDescription] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(null)
    try { const result = await peopleRequest<RequestDetail>("requests", "POST", { category, subject, description }); onSaved(result.id) }
    catch (cause) { setError(peopleError(cause)) } finally { setBusy(false) }
  }
  return <Dialog open onOpenChange={open => { if (!open && !busy) onClose() }}><DialogContent><DialogHeader><DialogTitle>ثبت درخواست جدید</DialogTitle><DialogDescription>درخواست شما برای مدیر سازمان ارسال می‌شود و وضعیت رسیدگی همین‌جا قابل پیگیری است.</DialogDescription></DialogHeader><form className="flex flex-col gap-5" onSubmit={e => void submit(e)}><PeopleError error={error} /><fieldset disabled={busy}><FieldGroup><PeopleField id="request-category" label="نوع درخواست"><HR_Select id="request-category" placeholder="نوع درخواست" value={category} onValueChange={setCategory} options={options(categoryLabels)} /></PeopleField><PeopleField id="request-subject" label="موضوع"><HR_Input id="request-subject" required maxLength={200} placeholder="مثلاً گواهی اشتغال برای ارائه به بانک" value={subject} onChange={e => setSubject(e.target.value)} /></PeopleField><PeopleField id="request-description" label="شرح درخواست"><Textarea id="request-description" maxLength={5000} rows={5} placeholder="اطلاعاتی که مسئول رسیدگی لازم دارد…" value={description} onChange={e => setDescription(e.target.value)} /></PeopleField></FieldGroup></fieldset><div className="flex justify-end gap-2"><Button type="button" variant="outline" disabled={busy} onClick={onClose}>انصراف</Button><Button disabled={busy} type="submit">{busy ? "در حال ثبت…" : "ثبت درخواست"}</Button></div></form></DialogContent></Dialog>
}

export function PeopleRequestsPage() {
  const navigate = useNavigate()
  const [view, setView] = useState("all")
  const [page, setPage] = useState(0)
  const [status, setStatus] = useState("all")
  const [query, setQuery] = useState("")
  const [creating, setCreating] = useState(false)
  const fetcher = useCallback(async (signal: AbortSignal) => {
    const [requests, owners] = await Promise.all([peopleRequest<{ items: ServiceRequest[] }>(`requests?view=${view}&limit=50&offset=${page * 50}`, "GET", undefined, signal), fetchPipelineOwners(signal)])
    return { items: requests.items, owners: owners.items }
  }, [view, page])
  const { data, error, reload } = usePeopleData(fetcher, "requests")
  const visible = data?.items.filter(r => (status === "all" || r.status === status) && r.subject.includes(query.trim()))
  return <div className="mx-auto flex max-w-5xl flex-col gap-6"><header className="flex flex-wrap items-start justify-between gap-4"><div><h1 className="text-2xl font-bold">درخواست‌های کارکنان</h1><p className="mt-2 text-muted-foreground">ثبت درخواست، گفت‌وگو با مسئول رسیدگی و پیگیری نتیجه در یک جا.</p></div><Button onClick={() => setCreating(true)}><Plus data-icon="inline-start" />درخواست جدید</Button></header>
    <HR_Filters className="sm:grid-cols-2 lg:grid-cols-[1fr_180px_180px_auto]" config={[
      {
        id: "query", type: "input", label: "جست‌وجوی درخواست", hideLabel: true,
        props: { value: query, onChange: event => setQuery(event.target.value), placeholder: "جست‌وجوی موضوع در این صفحه…" },
      },
      {
        id: "view", type: "select", label: "نمایش درخواست‌ها", hideLabel: true,
        props: {
          value: view, onValueChange: value => { setView(value); setPage(0) },
          options: [{ value: "all", label: "همهٔ درخواست‌های مجاز" }, { value: "mine", label: "درخواست‌های من" }, { value: "assigned", label: "واگذارشده به من" }],
        },
      },
      {
        id: "status", type: "select", label: "وضعیت درخواست", hideLabel: true,
        props: { value: status, onValueChange: setStatus, options: [{ value: "all", label: "همهٔ وضعیت‌ها" }, ...options(requestLabels)] },
      },
    ]}>
      <RetryPeople reload={reload} />
    </HR_Filters>
    <PeopleError error={error} />{!data && !error && <LoadingPeople />}{visible?.length === 0 && <PeopleEmpty title="درخواستی در این صفحه پیدا نشد" description="درخواست جدید ثبت کنید یا فیلترها را تغییر دهید." />}
    {!!visible?.length && <div className="overflow-hidden rounded-xl border bg-card">{visible.map(r => <article key={r.id} className="grid gap-4 border-b p-5 last:border-b-0 sm:grid-cols-[1fr_auto]"><div><div className="flex flex-wrap items-center gap-3"><Link className="font-semibold hover:underline" to={`/people/requests/${r.id}`}>{r.subject}</Link><Badge variant={r.status === "rejected" ? "destructive" : "secondary"}>{requestLabels[r.status]}</Badge></div><p className="mt-2 text-sm text-muted-foreground">{categoryLabels[r.category]} / {formatJalali(r.created_at)}</p><p className="mt-1 break-all text-xs text-muted-foreground">درخواست‌کننده: {data?.owners.find(o => o.id === r.requester_id)?.email ?? "عضو غیرفعال"}</p></div><Button variant="outline" nativeButton={false} render={<Link to={`/people/requests/${r.id}`} />}>مشاهده و پیگیری</Button></article>)}</div>}
    <div className="flex items-center justify-between"><Button variant="outline" disabled={page === 0} onClick={() => setPage(p => p - 1)}>صفحهٔ قبل</Button><span className="text-sm text-muted-foreground">صفحهٔ {(page + 1).toLocaleString("fa-IR")}</span><Button variant="outline" disabled={!data || data.items.length < 50} onClick={() => setPage(p => p + 1)}>صفحهٔ بعد</Button></div>
    {creating && <RequestEditor onClose={() => setCreating(false)} onSaved={id => navigate(`/people/requests/${id}`)} />}
  </div>
}

export function PeopleRequestDetailPage() {
  const { requestId = "" } = useParams()
  const fetcher = useCallback(async (signal: AbortSignal) => {
    const [request, owners] = await Promise.all([peopleRequest<RequestDetail>(`requests/${requestId}`, "GET", undefined, signal), fetchPipelineOwners(signal)])
    return { request, owners: owners.items }
  }, [requestId])
  const { data, setData, error, setError, reload } = usePeopleData(fetcher, requestId)
  const [comment, setComment] = useState("")
  const [busy, setBusy] = useState(false)
  const [transition, setTransition] = useState<RequestStatus | null>(null)
  const [reason, setReason] = useState("")
  const [assignment, setAssignment] = useState<string | null>(null)
  const r = data?.request
  const terminal = r && ["completed", "cancelled", "rejected"].includes(r.status)
  const ownerName = (id: string | null) => data?.owners.find(o => o.id === id)?.email ?? (id ? "عضو غیرفعال" : "بدون مسئول")
  async function mutate(path: string, method: string, body: object) {
    setBusy(true); setError(null)
    try { const request = await peopleRequest<RequestDetail>(path, method, body); setData(old => old ? { ...old, request } : old); setComment(""); setTransition(null); setReason(""); setAssignment(null) }
    catch (cause) { setError(peopleError(cause)) } finally { setBusy(false) }
  }
  const actions: RequestStatus[] = r?.can_handle ? r.status === "pending" ? ["in_progress", ...(r.is_requester ? [] : ["approved", "rejected"] as RequestStatus[])] : r.status === "in_progress" && !r.is_requester ? ["approved", "rejected"] : r.status === "approved" ? ["completed"] : [] : []
  const actionLabels: Partial<Record<RequestStatus, string>> = { in_progress: "شروع بررسی", approved: "تأیید درخواست", rejected: "رد درخواست", completed: "ثبت انجام درخواست", cancelled: "لغو درخواست" }
  return <div className="mx-auto flex max-w-5xl flex-col gap-6"><div className="flex items-center justify-between"><Button variant="ghost" nativeButton={false} render={<Link to="/people/requests" />}><ArrowRight data-icon="inline-start" />درخواست‌های کارکنان</Button><RetryPeople reload={reload} /></div><PeopleError error={error} />{!data && !error && <LoadingPeople />}
    {r && <><header><div className="flex flex-wrap items-center gap-3"><h1 className="text-2xl font-bold">{r.subject}</h1><Badge variant={r.status === "rejected" ? "destructive" : "secondary"}>{requestLabels[r.status]}</Badge></div><p className="mt-2 text-muted-foreground">{categoryLabels[r.category]} / ثبت در {formatJalali(r.created_at)}</p></header>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_280px]"><div className="flex min-w-0 flex-col gap-6"><section className="rounded-xl border bg-card p-5"><h2 className="font-semibold">شرح درخواست</h2><p className="mt-3 whitespace-pre-wrap break-words text-sm leading-8">{r.description || "توضیحی ثبت نشده است."}</p></section><section className="flex flex-col gap-4"><h2 className="font-semibold">پیام‌ها و سابقهٔ رسیدگی</h2>{r.entries.map(e => <article key={e.id} className="border-s-2 ps-4"><div className="flex flex-wrap items-center gap-2"><span className="text-sm font-medium">{entryLabels[e.action] ?? e.action}</span>{e.action !== "comment" && <Badge variant="outline">{requestLabels[e.status]}</Badge>}</div><p className="mt-1 break-all text-xs text-muted-foreground">{ownerName(e.author_id)} / {formatJalali(e.created_at)}</p>{e.body && <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-8">{e.body}</p>}</article>)}</section>
        {!terminal && <form className="flex flex-col gap-3" onSubmit={e => { e.preventDefault(); void mutate(`requests/${r.id}/comments`, "POST", { body: comment }) }}><FieldGroup><PeopleField id="request-comment" label="پیام برای پیگیری"><Textarea id="request-comment" rows={3} required maxLength={3000} disabled={busy} value={comment} onChange={e => setComment(e.target.value)} /></PeopleField></FieldGroup><Button className="self-end" type="submit" disabled={busy || !comment.trim()}><Send data-icon="inline-start" />ارسال پیام</Button></form>}
      </div><aside className="flex flex-col gap-5 rounded-xl border bg-card p-5"><div><h2 className="text-sm text-muted-foreground">درخواست‌کننده</h2><p className="mt-1 break-all text-sm">{ownerName(r.requester_id)}</p></div><div><h2 className="text-sm text-muted-foreground">مسئول رسیدگی</h2><p className="mt-1 break-all text-sm">{ownerName(r.assignee_id)}</p></div>{r.can_assign && !terminal && <Button variant="outline" disabled={busy} onClick={() => setAssignment(r.assignee_id ?? "none")}>ارجاع به مسئول دیگر</Button>}{!terminal && <div className="flex flex-col gap-2">{actions.map(status => <Button key={status} variant={status === "rejected" ? "outline" : "default"} disabled={busy} onClick={() => { setReason(""); setTransition(status) }}>{actionLabels[status]}</Button>)}{(r.is_requester || r.can_assign) && ["pending", "in_progress"].includes(r.status) && <Button variant="ghost" disabled={busy} onClick={() => { setReason(""); setTransition("cancelled") }}>لغو درخواست</Button>}</div>}{r.is_requester && !terminal && <p className="text-xs text-muted-foreground">تأیید یا رد درخواست باید توسط فرد دیگری انجام شود.</p>}</aside></div>
      {transition && <Dialog open onOpenChange={open => { if (!open && !busy) setTransition(null) }}><DialogContent><DialogHeader><DialogTitle>{actionLabels[transition]}</DialogTitle><DialogDescription>نتیجه و توضیح شما در سابقهٔ درخواست ثبت می‌شود.</DialogDescription></DialogHeader><form className="flex flex-col gap-4" onSubmit={e => { e.preventDefault(); void mutate(`requests/${r.id}/status`, "POST", { revision: r.revision, status: transition, body: reason }) }}><PeopleError error={error} /><FieldGroup><PeopleField id="transition-reason" label={transition === "rejected" ? "دلیل رد درخواست (اجباری)" : "توضیح یا نتیجهٔ انجام (اختیاری)"}><Textarea id="transition-reason" required={transition === "rejected"} maxLength={3000} disabled={busy} value={reason} onChange={e => setReason(e.target.value)} /></PeopleField></FieldGroup><div className="flex justify-end gap-2"><Button variant="outline" type="button" disabled={busy} onClick={() => setTransition(null)}>بازگشت</Button><Button type="submit" disabled={busy}>{busy ? "در حال ثبت…" : "تأیید و ثبت"}</Button></div></form></DialogContent></Dialog>}
      {assignment !== null && <Dialog open onOpenChange={open => { if (!open && !busy) setAssignment(null) }}><DialogContent><DialogHeader><DialogTitle>ارجاع درخواست</DialogTitle><DialogDescription>مسئول جدید به متن و سابقهٔ این درخواست دسترسی خواهد داشت.</DialogDescription></DialogHeader><PeopleError error={error} /><FieldGroup><PeopleField id="request-assignee" label="مسئول رسیدگی"><HR_Select id="request-assignee" placeholder="مسئول رسیدگی" disabled={busy} value={assignment} onValueChange={setAssignment} options={data.owners.map(o => ({ value: o.id, label: o.email }))} /></PeopleField></FieldGroup><div className="flex justify-end gap-2"><Button variant="outline" disabled={busy} onClick={() => setAssignment(null)}>انصراف</Button><Button disabled={busy || assignment === "none"} onClick={() => void mutate(`requests/${r.id}/assignee`, "PATCH", { revision: r.revision, assignee_id: assignment })}>ثبت ارجاع</Button></div></DialogContent></Dialog>}
    </>}
  </div>
}
