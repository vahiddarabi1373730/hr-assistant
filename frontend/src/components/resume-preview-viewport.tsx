import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react"
import { ChevronLeft, ChevronRight } from "lucide-react"
import { Button } from "@/components/ui/button"
import { measureResumePages, resumePaperHeight, resumePaperWidth, type ResumePageGeometry } from "@/lib/resume-page-geometry"

const pageNumber = new Intl.NumberFormat("fa-IR")
const initialPage = { start: 0, end: Math.floor(resumePaperHeight(resumePaperWidth)), topInset: 0 }

export function ResumePreviewViewport({ children }: { children: ReactNode }) {
  const slice = useRef<HTMLDivElement>(null)
  const [viewport, setViewport] = useState<{ geometry: ResumePageGeometry | null; pageIndex: number }>({
    geometry: null,
    pageIndex: 0,
  })

  useEffect(() => {
    const resume = slice.current?.querySelector<HTMLElement>(".resume-preview")
    if (!resume) return

    let frame: number | undefined
    const scheduleMeasurement = () => {
      if (frame !== undefined) return
      frame = requestAnimationFrame(() => {
        frame = undefined
        const geometry = measureResumePages(resume)
        if (!geometry?.pages.length) return
        setViewport(({ pageIndex }) => ({ geometry, pageIndex: Math.min(pageIndex, geometry.pages.length - 1) }))
      })
    }

    const resizeObserver = new ResizeObserver(scheduleMeasurement)
    resizeObserver.observe(resume)
    const mutationObserver = new MutationObserver(scheduleMeasurement)
    mutationObserver.observe(resume, { subtree: true, childList: true, characterData: true, attributes: true })
    document.fonts.addEventListener("loadingdone", scheduleMeasurement)
    scheduleMeasurement()

    return () => {
      resizeObserver.disconnect()
      mutationObserver.disconnect()
      document.fonts.removeEventListener("loadingdone", scheduleMeasurement)
      if (frame !== undefined) cancelAnimationFrame(frame)
    }
  }, [])

  const { geometry, pageIndex } = viewport
  const page = geometry?.pages[pageIndex] ?? initialPage
  const width = geometry?.width ?? resumePaperWidth
  const style = {
    "--resume-paper-width": `${width}px`,
    "--resume-paper-height": `${resumePaperHeight(width)}px`,
    "--resume-slice-start": `${page.start}px`,
    "--resume-slice-height": `${page.end - page.start}px`,
    "--resume-slice-inset": `${page.topInset}px`,
    backgroundColor: geometry?.paperColor,
  } as CSSProperties
  const pageCount = geometry?.pages.length ?? 1

  function turnPage(direction: -1 | 1) {
    setViewport((current) => ({
      ...current,
      pageIndex: Math.max(0, Math.min(current.pageIndex + direction, (current.geometry?.pages.length ?? 1) - 1)),
    }))
  }

  return (
    <div className="resume-preview-shell">
      <div className="resume-preview-scale">
        <div className="resume-preview-window" style={style}>
          <div className="resume-preview-slice" ref={slice}>{children}</div>
        </div>
      </div>
      {pageCount > 1 && (
        <div className="resume-preview-controls" role="group" aria-label="صفحه‌های پیش‌نمایش">
          <Button type="button" size="sm" variant="outline" aria-label="صفحهٔ قبلی" disabled={pageIndex === 0} onClick={() => turnPage(-1)}>
            <ChevronRight data-icon="inline-start" />قبلی
          </Button>
          <span role="status">صفحهٔ {pageNumber.format(pageIndex + 1)} از {pageNumber.format(pageCount)}</span>
          <Button type="button" size="sm" variant="outline" aria-label="صفحهٔ بعدی" disabled={pageIndex === pageCount - 1} onClick={() => turnPage(1)}>
            بعدی<ChevronLeft data-icon="inline-end" />
          </Button>
        </div>
      )}
    </div>
  )
}
