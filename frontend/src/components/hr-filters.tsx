import { useId, type ComponentProps, type FormEventHandler, type ReactNode } from "react"
import { HR_Input } from "@/components/hr-input"
import { HR_Select } from "@/components/hr-select"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { cn } from "@/lib/utils"

export type FilterField = {
  id: string
  label: string
  hideLabel?: boolean
  description?: string
  className?: string
} & (
  | { type: "input"; props: Omit<ComponentProps<typeof HR_Input>, "id"> }
  | { type: "select"; props: ComponentProps<typeof HR_Select<string>> }
)

type HR_FiltersProps = {
  config: readonly FilterField[]
  label?: string
  className?: string
  onSubmit?: FormEventHandler<HTMLFormElement>
  children?: ReactNode
}

export function HR_Filters({ config, label, className, onSubmit, children }: HR_FiltersProps) {
  const groupId = useId()
  const fields = (
    <FieldGroup className={cn("grid gap-3", className)} role={label && !onSubmit ? "group" : undefined} aria-label={onSubmit ? undefined : label}>
      {config.map(filter => {
        const id = `${groupId}-${filter.id}`
        const descriptionId = filter.description ? `${id}-description` : undefined
        const describedBy = descriptionId ?? filter.props["aria-describedby"]

        return (
          <Field key={filter.id} className={cn("min-w-0", filter.className)} data-disabled={filter.props.disabled || undefined}>
            <FieldLabel htmlFor={id} className={filter.hideLabel ? "sr-only" : undefined}>{filter.label}</FieldLabel>
            {filter.type === "input"
              ? <HR_Input {...filter.props} id={id} aria-describedby={describedBy} />
              : <HR_Select {...filter.props} id={id} aria-describedby={describedBy} />}
            {filter.description && <FieldDescription id={descriptionId}>{filter.description}</FieldDescription>}
          </Field>
        )
      })}
      {children}
    </FieldGroup>
  )

  return onSubmit ? <form aria-label={label} onSubmit={onSubmit}>{fields}</form> : fields
}
