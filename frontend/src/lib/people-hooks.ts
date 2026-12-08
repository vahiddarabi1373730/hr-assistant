import { useCallback, useEffect, useState } from "react"
import { useAuth } from "@/auth"
import { peopleError } from "@/lib/people"

export function usePeopleData<T>(fetcher: (signal: AbortSignal) => Promise<T>, key: string) {
  const { me } = useAuth()
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [generation, setGeneration] = useState(0)
  const reload = useCallback(() => setGeneration(g => g + 1), [])
  useEffect(() => {
    const controller = new AbortController()
    void Promise.resolve().then(async () => {
      if (controller.signal.aborted) return
      setData(null); setError(null)
      try { const value = await fetcher(controller.signal); if (!controller.signal.aborted) setData(value) }
      catch (cause) { if (!controller.signal.aborted) setError(peopleError(cause)) }
    })
    return () => controller.abort()
  }, [fetcher, key, me?.org?.id, generation])
  return { data, setData, error, setError, reload }
}
