import { cn } from "cn"
import { ChevronFirst, ChevronLast, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from "lucide-react"
import { Button } from "@/components/ui/button"

const numberFormat = new Intl.NumberFormat("fa-IR")
const jump = 5

export function TablePagination({ label, page, pageCount, summary, onPageChange, compactOnMobile = false }: {
  label: string
  page: number
  pageCount: number
  summary?: string
  onPageChange: (page: number) => void
  compactOnMobile?: boolean
}) {
  const summaryText = summary && <span role="status" className="text-xs text-muted-foreground tabular-nums">{summary}</span>
  if (pageCount <= 1) {
    return summaryText ? <div className="shrink-0 border-t px-3 py-2">{summaryText}</div> : null
  }

  const last = pageCount - 1
  const current = Math.min(page, last)
  const actions = [
    { label: "صفحهٔ اول", target: 0, icon: ChevronFirst },
    { label: "پرش به ۵ صفحه قبل", target: Math.max(0, current - jump), icon: ChevronsLeft, jump: true },
    { label: "صفحهٔ قبل", target: Math.max(0, current - 1), icon: ChevronLeft, step: true },
    { label: "صفحهٔ بعد", target: Math.min(last, current + 1), icon: ChevronRight, step: true },
    { label: "پرش به ۵ صفحه بعد", target: Math.min(last, current + jump), icon: ChevronsRight, jump: true },
    { label: "صفحهٔ آخر", target: last, icon: ChevronLast },
  ]

  return <nav dir="rtl" aria-label={label} className="flex shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t px-3 py-2">
    <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
      {summaryText}
      <span role="status" className="whitespace-nowrap text-sm text-muted-foreground tabular-nums">
        صفحهٔ <strong className="font-semibold text-foreground">{numberFormat.format(current + 1)}</strong> از {numberFormat.format(pageCount)}
      </span>
    </div>
    <div className="flex flex-wrap items-center gap-1">
      {actions.map(({ label, target, icon: Icon, jump: isJump, step }) =>
        <Button
          key={label}
          type="button"
          variant="outline"
          size={isJump ? "sm" : "icon-lg"}
          className={cn(
            "aria-disabled:pointer-events-none aria-disabled:opacity-50",
            isJump && "gap-0.5 px-1.5",
            compactOnMobile && !step && "max-sm:hidden",
          )}
          aria-label={label}
          title={label}
          disabled={target === current}
          focusableWhenDisabled
          onClick={() => onPageChange(target)}
        >
          <Icon aria-hidden="true" data-icon="inline-start" className="rtl:rotate-180" />
          {isJump && <span aria-hidden="true">۵</span>}
        </Button>,
      )}
    </div>
  </nav>
}
