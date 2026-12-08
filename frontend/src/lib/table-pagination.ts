import { useState } from "react"

export const tablePageSize = 20

export function useTablePage<T>(items: readonly T[] | null | undefined, pageSize = tablePageSize) {
  const [requestedPage, setPage] = useState(0)
  const pageCount = Math.ceil((items?.length ?? 0) / pageSize)
  const page = Math.min(requestedPage, Math.max(0, pageCount - 1))
  if (items && requestedPage !== page) setPage(page)

  const start = page * pageSize
  const rows = items?.slice(start, start + pageSize) ?? []
  return { rows, page, pageCount, setPage }
}
