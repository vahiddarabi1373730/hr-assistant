import { useId, useState, type FormEvent } from "react"
import { SlidersHorizontal } from "lucide-react"
import { HR_Filters, type FilterField } from "@/components/hr-filters"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { FieldDescription, FieldError, FieldLegend, FieldSet } from "@/components/ui/field"
import { emptyJobMatchFilters, filterNumber, jobMatchLabels, type JobMatchFilters } from "@/lib/job-match-filters"

const number = new Intl.NumberFormat("fa-IR")
const sourceOptions = [
  { value: "all", label: "همهٔ منابع" },
  { value: "jobinja", label: jobMatchLabels.jobinja },
  { value: "jobvision", label: jobMatchLabels.jobvision },
]

type FilterError = {
  fields: (keyof JobMatchFilters)[]
  message: string
}

export function JobMatchFilterBar({ filters, onApply }: {
  filters: JobMatchFilters
  onApply: (filters: JobMatchFilters) => void
}) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState(filters)
  const [error, setError] = useState<FilterError | null>(null)
  const errorId = useId()
  const count = Object.values(filters).filter(value => value.trim()).length

  function change(field: keyof JobMatchFilters, value: string) {
    setDraft(previous => ({ ...previous, [field]: value }))
    setError(null)
  }

  function input(id: keyof JobMatchFilters, label: string, inputMode?: "numeric") {
    const invalid = error?.fields.includes(id)
    return {
      id,
      type: "input",
      label,
      props: {
        value: draft[id],
        inputMode,
        autoComplete: "off",
        "aria-invalid": invalid || undefined,
        "aria-describedby": invalid ? errorId : undefined,
        onChange: event => change(id, event.target.value),
      },
    } satisfies FilterField
  }

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const minScore = filterNumber(draft.minScore)
    const minSalary = filterNumber(draft.minSalary)
    const maxSalary = filterNumber(draft.maxSalary)
    if (minScore !== null && (!Number.isInteger(minScore) || minScore > 100)) {
      setError({ fields: ["minScore"], message: "امتیاز را به‌صورت عدد صحیح بین ۰ و ۱۰۰ وارد کنید." })
      return
    }
    if ((minSalary !== null && !Number.isSafeInteger(minSalary)) || (maxSalary !== null && !Number.isSafeInteger(maxSalary))) {
      setError({ fields: ["minSalary", "maxSalary"], message: "حقوق را به‌صورت عدد صحیح به تومان وارد کنید." })
      return
    }
    if (minSalary !== null && maxSalary !== null && minSalary > maxSalary) {
      setError({ fields: ["minSalary", "maxSalary"], message: "حداکثر حقوق باید برابر یا بیشتر از حداقل حقوق باشد." })
      return
    }
    onApply(draft)
    setOpen(false)
  }

  return (
    <div className="flex shrink-0 items-center gap-2 border-b px-3 py-2">
      <Dialog open={open} onOpenChange={next => {
        if (next) {
          setDraft(filters)
          setError(null)
        }
        setOpen(next)
      }}>
        <DialogTrigger render={<Button variant="outline" size="sm" />}>
          <SlidersHorizontal data-icon="inline-start" />
          فیلتر آگهی‌ها
          {count > 0 && <Badge variant="secondary">{number.format(count)}</Badge>}
        </DialogTrigger>
        <DialogContent dir="rtl" className="flex max-h-[calc(100dvh-2rem)] flex-col overflow-hidden text-start sm:max-w-lg">
          <DialogHeader className="shrink-0">
            <DialogTitle>فیلتر آگهی‌ها</DialogTitle>
          </DialogHeader>
          <form onSubmit={apply} className="flex min-h-0 flex-col gap-4">
            <div className="-m-1 min-h-0 overflow-y-auto overscroll-contain p-1">
              <HR_Filters
                className="min-[370px]:grid-cols-2"
                config={[
                  input("title", "عنوان شغلی"),
                  input("company", "نام شرکت"),
                  input("location", "موقعیت"),
                  {
                    id: "source",
                    type: "select",
                    label: "منبع آگهی",
                    props: {
                      value: draft.source || "all",
                      options: sourceOptions,
                      triggerProps: { className: "w-full px-3 text-base data-[size=default]:h-[42px] md:text-sm" },
                      onValueChange: value => change("source", value === "all" ? "" : value),
                    },
                  },
                  input("minScore", "حداقل امتیاز تطابق", "numeric"),
                  input("reason", "دلیل پیشنهاد"),
                ]}
              >
                <FieldSet className="col-span-full min-w-0 gap-2 border-t pt-2">
                  <FieldLegend variant="label">بازهٔ حقوق (تومان)</FieldLegend>
                  <HR_Filters
                    className="grid-cols-2"
                    config={[input("minSalary", "حداقل حقوق", "numeric"), input("maxSalary", "حداکثر حقوق", "numeric")]}
                  />
                  <FieldDescription>بازه روی مبلغ اعلام‌شدهٔ آگهی اعمال می‌شود.</FieldDescription>
                </FieldSet>
                {error && <FieldError id={errorId} className="col-span-full">{error.message}</FieldError>}
              </HR_Filters>
            </div>
            <DialogFooter className="shrink-0 flex-row justify-end">
              <Button type="button" variant="ghost" onClick={() => {
                setDraft(emptyJobMatchFilters)
                setError(null)
              }}>پاک کردن مقادیر</Button>
              <Button type="submit">اعمال فیلترها</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
      {count > 0 && (
        <Button type="button" variant="ghost" size="sm" onClick={() => onApply(emptyJobMatchFilters)}>
          پاک کردن فیلترها
        </Button>
      )}
    </div>
  )
}
