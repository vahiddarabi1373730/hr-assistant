import { ApiError, persianError } from "@/lib/api"

export type WorkflowKind = "onboarding" | "offboarding"
export type WorkflowStatus = "active" | "completed" | "cancelled"
export type RequestStatus = "pending" | "in_progress" | "approved" | "rejected" | "completed" | "cancelled"
export const kindLabels = { onboarding: "ورود به سازمان", offboarding: "خروج از سازمان" }
export const workflowLabels = { active: "در حال انجام", completed: "تکمیل‌شده", cancelled: "لغوشده" }
export const requestLabels: Record<RequestStatus, string> = { pending: "منتظر بررسی", in_progress: "در حال بررسی", approved: "تأییدشده", rejected: "ردشده", completed: "انجام‌شده", cancelled: "لغوشده" }
export const categoryLabels = { employment_certificate: "گواهی اشتغال", information_change: "اصلاح اطلاعات", introduction: "معرفی‌نامه", other: "سایر درخواست‌ها" }
export const entryLabels: Record<string, string> = { created: "ثبت درخواست", assigned: "تغییر مسئول رسیدگی", status_changed: "تغییر وضعیت", comment: "پیام" }
export const historyLabels: Record<string, string> = { workflow_created: "فرایند ایجاد شد", workflow_completed: "فرایند تکمیل شد", workflow_cancelled: "فرایند لغو شد", workflow_task_saved: "کار ثبت یا ویرایش شد", workflow_task_removed: "کار حذف شد", workflow_task_completed: "انجام کار ثبت شد", workflow_task_reopened: "کار دوباره باز شد" }
export interface Department { name: string }
export interface Employee { id: string; full_name: string; department: string; job_title: string }
export interface EmploymentTask { id: string; title: string; assignee_id: string | null; due_date: string | null; done: boolean; completed_at: string | null; can_complete: boolean; overdue: boolean }
export interface Workflow { id: string; kind: WorkflowKind; target_date: string; status: WorkflowStatus; revision: number; employee: Employee; task_count: number; done_count: number; overdue_count: number }
export interface WorkflowDetail extends Omit<Workflow, "task_count" | "done_count" | "overdue_count"> { can_manage: boolean; tasks: EmploymentTask[]; history: { id: string; event_type: string; created_at: string; actor_user_id: string }[] }
export interface ServiceRequest { id: string; category: keyof typeof categoryLabels; subject: string; description: string; status: RequestStatus; revision: number; requester_id: string; assignee_id: string | null; created_at: string; can_handle: boolean; can_assign: boolean; is_requester: boolean }
export interface RequestDetail extends ServiceRequest { entries: { id: string; author_id: string; action: string; body: string; status: RequestStatus; created_at: string }[] }

export async function peopleRequest<T>(path: string, method = "GET", body?: unknown, signal?: AbortSignal): Promise<T> {
  const headers = new Headers()
  const org = window.localStorage.getItem("active-organization-id")
  if (org) headers.set("X-Organization-ID", org)
  if (body !== undefined) headers.set("Content-Type", "application/json")
  let response: Response
  try { response = await fetch(`/api/people/${path}`, { method, headers, credentials: "same-origin", signal, ...(body === undefined ? {} : { body: JSON.stringify(body) }) }) }
  catch (error) { if (signal?.aborted) throw error; throw new ApiError(0, "NETWORK") }
  if (!response.ok) {
    const data = await response.json().catch(() => ({})) as { detail?: unknown }
    throw new ApiError(response.status, typeof data.detail === "string" ? data.detail : response.status === 422 ? "PEOPLE_INVALID_INPUT" : "UNKNOWN")
  }
  return response.json() as Promise<T>
}
const errors: Record<string, string> = {
  PEOPLE_DEPARTMENT_EXISTS: "واحدی با این نام قبلاً ثبت شده است.",
  PEOPLE_DEPARTMENT_IN_USE: "این واحد کارمند دارد. ابتدا واحد سازمانی کارکنان آن را تغییر دهید.",
  PEOPLE_DEPARTMENT_INVALID: "واحد انتخاب‌شده در این سازمان ثبت نشده است. فهرست واحدها را تازه‌سازی کنید.",
  PEOPLE_ADMIN_REQUIRED: "این کار به دسترسی مدیر سازمان نیاز دارد.", PEOPLE_NOT_FOUND: "این مورد پیدا نشد یا به آن دسترسی ندارید.",
  PEOPLE_STALE: "اطلاعات تغییر کرده است. صفحه را تازه‌سازی کنید و دوباره تلاش کنید.", PEOPLE_WORKFLOW_CLOSED: "این فرایند بسته شده و قابل تغییر نیست.",
  PEOPLE_WORKFLOW_EXISTS: "این کارمند یک فرایند باز دارد. ابتدا آن را تکمیل یا لغو کنید.", PEOPLE_TASKS_REMAIN: "برای تکمیل فرایند، حداقل یک کار ثبت کنید و همهٔ کارها را انجام دهید.",
  PEOPLE_ASSIGNEE_REQUIRED: "این اقدام برای شما مجاز نیست؛ تأیید درخواست خودتان هم مجاز نیست.", PEOPLE_INVALID_TRANSITION: "این تغییر وضعیت مجاز نیست. اطلاعات صفحه را تازه‌سازی کنید.",
  PEOPLE_REQUEST_CLOSED: "این درخواست بسته شده است.", PEOPLE_REASON_REQUIRED: "دلیل رد درخواست را بنویسید.", PEOPLE_TASK_LIMIT: "حداکثر ۱۰۰ کار برای هر فرایند قابل ثبت است.",
  PEOPLE_INVALID_INPUT: "فیلدهای اجباری و تاریخ‌ها را بررسی کنید.",
}
export const peopleError = (error: unknown) => error instanceof ApiError && errors[error.code] ? errors[error.code]! : persianError(error)
export const options = (labels: Record<string, string>) => Object.entries(labels).map(([value, label]) => ({ value, label }))
