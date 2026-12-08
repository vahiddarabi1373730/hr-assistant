import type { ComponentProps } from "react"
import { HR_PaginatedSelect, type PaginatedSelectProps } from "@/components/hr-paginated-select"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { cn } from "@/lib/utils"

type SelectOption<Value extends string> = { value: Value; label: string; disabled?: boolean }

type NativeSelectProps = ComponentProps<"select"> & {
  native: true
  remote?: false
  options?: readonly SelectOption<string>[]
}

type StyledSelectProps<Value extends string> = {
  native?: false
  remote?: false
  id?: string
  value: Value | null
  onValueChange: (value: Value) => void
  options: readonly SelectOption<Value>[]
  placeholder?: string
  disabled?: boolean
  "aria-describedby"?: string
  triggerProps?: Omit<ComponentProps<typeof SelectTrigger>, "id" | "children">
  contentProps?: Omit<ComponentProps<typeof SelectContent>, "children">
}

type RemoteSelectProps<Value extends string> = PaginatedSelectProps<Value> & {
  native?: false
  remote: true
}

export function HR_Select<Value extends string>(props: NativeSelectProps | StyledSelectProps<Value> | RemoteSelectProps<Value>) {
  if (props.remote) {
    return <HR_PaginatedSelect {...props} />
  }

  if (props.native) {
    const { native: _native, remote: _remote, options, className, children, ...selectProps } = props
    return (
      <select className={cn("legacy-select", className)} {...selectProps}>
        {options?.map(({ value, label, disabled }) => (
          <option key={value} value={value} disabled={disabled}>{label}</option>
        ))}
        {children}
      </select>
    )
  }

  const { id, value, onValueChange, options, placeholder, disabled, triggerProps, contentProps, "aria-describedby": description } = props
  const selected = options.find(option => option.value === value)

  return (
    <Select value={value} items={options} disabled={disabled} onValueChange={next => {
      if (next !== null) onValueChange(next)
    }}>
      <SelectTrigger className="w-full" aria-describedby={description} {...triggerProps} id={id}>
        <SelectValue className="min-w-0" placeholder={placeholder}>
          <span className="truncate" title={selected?.label}>{selected?.label ?? placeholder}</span>
        </SelectValue>
      </SelectTrigger>
      <SelectContent {...contentProps}>
        <SelectGroup>
          {options.map(option => (
            <SelectItem key={option.value} value={option.value} disabled={option.disabled}>
              <span className="whitespace-normal">{option.label}</span>
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  )
}
