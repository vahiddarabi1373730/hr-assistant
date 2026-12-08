import type { ReactNode } from "react"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Field, FieldLabel } from "@/components/ui/field"
import { HR_Input } from "@/components/hr-input"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty"
import { Spinner } from "@/components/ui/spinner"

export function PeopleField({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  return <Field><FieldLabel htmlFor={id}>{label}</FieldLabel>{children}</Field>
}
export function PeopleError({ error }: { error: string | null }) {
  return error ? <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert> : null
}
export function PeopleEmpty({ title, description }: { title: string; description: string }) {
  return <Empty className="border py-14"><EmptyHeader><EmptyTitle>{title}</EmptyTitle><EmptyDescription>{description}</EmptyDescription></EmptyHeader></Empty>
}
export function LoadingPeople() { return <Spinner aria-label="بارگذاری اطلاعات" /> }
export function RetryPeople({ reload }: { reload: () => void }) { return <Button variant="outline" onClick={reload}>تازه‌سازی</Button> }

export function PeopleDateInput({ id, value, onChange, required = false }: { id: string; value: string; onChange: (value: string) => void; required?: boolean }) {
  return <HR_Input id={id} type="date" dir="ltr" required={required} value={value} onChange={e => onChange(e.target.value)} />
}
