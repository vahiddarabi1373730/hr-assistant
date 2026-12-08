import { useEffect, useId, useRef, useState } from "react"
import { Combobox } from "@base-ui/react/combobox"
import { Check, ChevronDown, ChevronLeft, ChevronRight, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group"

export type PaginatedSelectOption<Value extends string = string> = {
  value: Value
  label: string
  description?: string
}

type OptionsPage<Value extends string> = {
  items: PaginatedSelectOption<Value>[]
  total: number
}

export type PaginatedSelectProps<Value extends string> = {
  id?: string
  loadOptions: (query: { search: string; limit: number; offset: number }, signal: AbortSignal) => Promise<OptionsPage<Value>>
  value: PaginatedSelectOption<Value> | null
  onValueChange: (value: PaginatedSelectOption<Value> | null) => void
  placeholder?: string
  emptyMessage?: string
  disabled?: boolean
  maxLength?: number
  "aria-describedby"?: string
}

const pageSize = 10
const debounceMs = 300
const numberFormat = new Intl.NumberFormat("fa-IR")
const initialRequest = { search: "", page: 0, debounce: false }
const noOptions: [] = []

export function HR_PaginatedSelect<Value extends string>({
  id, loadOptions, value, onValueChange, placeholder, emptyMessage = "گزینه‌ای پیدا نشد.",
  disabled, maxLength, "aria-describedby": description,
}: PaginatedSelectProps<Value>) {
  const generatedId = useId()
  const [open, setOpen] = useState(false)
  const [request, setRequest] = useState(initialRequest)
  const [response, setResponse] = useState<{
    request: typeof initialRequest
    loadOptions: PaginatedSelectProps<Value>["loadOptions"]
    result: OptionsPage<Value> | null
  } | null>(null)
  const listRef = useRef<HTMLDivElement>(null)
  const { page, search } = request
  const latest = response?.loadOptions === loadOptions ? response : null
  const current = latest?.request === request ? latest : null
  const pageOptions = current?.result?.items ?? noOptions
  const total = latest?.request.search === search ? latest.result?.total ?? 0 : 0
  const pageCount = Math.ceil(total / pageSize)
  const canPage = open && pageCount > 1
  const pagingHelpId = `${id ?? generatedId}-paging-help`

  useEffect(() => {
    if (!open || disabled) return

    const { search, page, debounce } = request
    const controller = new AbortController()
    async function loadPage() {
      try {
        const result = await loadOptions({ search, limit: pageSize, offset: page * pageSize }, controller.signal)
        if (controller.signal.aborted) return
        const lastPage = Math.max(0, Math.ceil(result.total / pageSize) - 1)
        if (page > lastPage) {
          setRequest(previous => previous === request ? { search, page: lastPage, debounce: false } : previous)
          return
        }
        setResponse({ request, loadOptions, result })
      } catch {
        if (!controller.signal.aborted) setResponse({ request, loadOptions, result: null })
      }
    }

    const timer = debounce ? setTimeout(() => void loadPage(), debounceMs) : undefined
    if (timer === undefined) void loadPage()
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [disabled, loadOptions, open, request])

  function showPage(next: number) {
    setRequest({ search, page: next, debounce: false })
    listRef.current?.scrollTo({ top: 0 })
  }

  return (
    <Combobox.Root
      items={pageOptions}
      filter={null}
      value={value}
      itemToStringLabel={option => option.label}
      itemToStringValue={option => option.value}
      isItemEqualToValue={(option, selected) => option.value === selected.value}
      onValueChange={onValueChange}
      onInputValueChange={(text, { reason }) => {
        if (reason === "input-change" || reason === "clear-press") {
          const next = text.trim()
          setRequest(previous => previous.search === next && reason !== "clear-press"
            ? previous
            : { search: next, page: 0, debounce: true })
        }
      }}
      open={open}
      onOpenChange={next => {
        setOpen(next)
        if (!next) setRequest({ ...initialRequest })
      }}
      disabled={disabled}
      autoHighlight
      openOnInputClick
    >
      <InputGroup>
        <Combobox.Input
          id={id ?? generatedId}
          maxLength={maxLength}
          placeholder={placeholder}
          aria-describedby={canPage ? [description, pagingHelpId].filter(Boolean).join(" ") : description}
          aria-keyshortcuts={canPage ? "PageUp PageDown" : undefined}
          onKeyDown={event => {
            if (event.key === "Enter" && open && pageOptions.length === 0) event.preventDefault()
            if (!canPage || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
            if (event.key === "PageUp" || event.key === "PageDown") {
              event.preventDefault()
              const next = page + (event.key === "PageUp" ? -1 : 1)
              if (next >= 0 && next < pageCount) showPage(next)
            }
          }}
          render={<InputGroupInput />}
        />
        <InputGroupAddon align="inline-end">
          <Combobox.Clear aria-label="پاک کردن انتخاب" render={<InputGroupButton size="icon-xs" />}>
            <X />
          </Combobox.Clear>
          <Combobox.Trigger aria-label="نمایش گزینه‌ها" render={<InputGroupButton size="icon-xs" />}>
            <ChevronDown />
          </Combobox.Trigger>
        </InputGroupAddon>
        {canPage && <span id={pagingHelpId} className="sr-only">با کلیدهای Page Up و Page Down بین صفحه‌ها جابه‌جا شوید.</span>}
      </InputGroup>
      <Combobox.Portal>
        <Combobox.Positioner sideOffset={4} align="start" className="isolate z-50">
          <Combobox.Popup className="flex max-h-(--available-height) w-[max(14rem,var(--anchor-width))] max-w-(--available-width) flex-col overflow-hidden rounded-lg bg-popover text-popover-foreground shadow-md ring-1 ring-foreground/10">
            <Combobox.Empty className="px-3 py-2 text-sm text-muted-foreground empty:hidden">
              {!current ? "در حال دریافت گزینه‌ها…" : current.result ? emptyMessage : "دریافت گزینه‌ها ممکن نشد."}
            </Combobox.Empty>
            {current?.result === null && (
              <Button type="button" size="sm" variant="ghost" className="m-1 self-start" onClick={() => showPage(page)}>
                تلاش دوباره
              </Button>
            )}
            <Combobox.List ref={listRef} className="max-h-84 min-h-0 overflow-y-auto overscroll-contain p-1 data-empty:p-0">
              {(option: PaginatedSelectOption<Value>) => (
                <Combobox.Item key={option.value} value={option}
                  className="flex cursor-default items-center justify-between gap-2 rounded-md px-2 py-1.5 text-sm outline-none data-highlighted:bg-accent data-highlighted:text-accent-foreground">
                  <span className="min-w-0">
                    <span className="block">{option.label}</span>
                    {option.description && <span className="block text-xs text-muted-foreground">{option.description}</span>}
                  </span>
                  <Combobox.ItemIndicator className="shrink-0"><Check className="size-4" /></Combobox.ItemIndicator>
                </Combobox.Item>
              )}
            </Combobox.List>
            {pageCount > 1 && (
              <nav aria-label="صفحه‌بندی گزینه‌ها" className="flex shrink-0 items-center justify-between gap-2 border-t px-2 py-1.5">
                <Button type="button" size="icon-sm" variant="ghost" aria-label="صفحهٔ قبل" title="صفحهٔ قبل (Page Up)"
                  disabled={page === 0} onClick={() => showPage(page - 1)}>
                  <ChevronLeft aria-hidden="true" data-icon="inline-start" className="rtl:rotate-180" />
                </Button>
                <Combobox.Status className="whitespace-nowrap text-xs text-muted-foreground tabular-nums">
                  صفحهٔ {numberFormat.format(page + 1)} از {numberFormat.format(pageCount)}
                </Combobox.Status>
                <Button type="button" size="icon-sm" variant="ghost" aria-label="صفحهٔ بعد" title="صفحهٔ بعد (Page Down)"
                  disabled={page === pageCount - 1} onClick={() => showPage(page + 1)}>
                  <ChevronRight aria-hidden="true" data-icon="inline-start" className="rtl:rotate-180" />
                </Button>
              </nav>
            )}
          </Combobox.Popup>
        </Combobox.Positioner>
      </Combobox.Portal>
    </Combobox.Root>
  )
}
