import type { ComponentProps } from "react"
import { Input } from "@/components/ui/input"
import { InputGroupInput } from "@/components/ui/input-group"

type HR_InputProps = ComponentProps<"input"> & { grouped?: boolean }

export function HR_Input({ grouped, ...props }: HR_InputProps) {
  return grouped ? <InputGroupInput {...props} /> : <Input {...props} />
}
