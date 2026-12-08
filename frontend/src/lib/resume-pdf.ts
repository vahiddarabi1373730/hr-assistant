import { toSvg } from "html-to-image"
import { jsPDF } from "jspdf"
import { measureResumePages } from "./resume-page-geometry"

const captureScale = 2

export async function saveResumePdf(resume: HTMLElement, filename: string): Promise<void> {
  resume.removeAttribute("id")
  const stage = document.createElement("div")
  stage.className = "resume-pdf-stage"
  stage.inert = true
  stage.append(resume)
  document.body.append(stage)

  try {
    // Let the browser lay out the unscaled document before taking measurements.
    resume.getBoundingClientRect()
    await Promise.all([
      document.fonts.ready,
      ...Array.from(resume.querySelectorAll("img"), (photo) => photo.decode().catch(() => photo.remove())),
    ])
    const geometry = measureResumePages(resume)
    if (!geometry?.pages.length) throw new Error("Resume PDF snapshot is empty")
    const { width, fullHeight, pages, paperColor } = geometry
    const pdf = new jsPDF({ format: "a4", unit: "mm", compress: true })
    const paperWidth = pdf.internal.pageSize.getWidth()
    const paperHeight = pdf.internal.pageSize.getHeight()
    const millimetersPerPixel = paperWidth / width
    // A foreignObject uses browser text layout for mixed Persian and Latin.
    // Set its full height once, then change only the SVG viewport for each page.
    const url = await toSvg(resume, { width, height: fullHeight })
    const xml = decodeURIComponent(url.slice(url.indexOf(",") + 1))
    const svg = new DOMParser().parseFromString(xml, "image/svg+xml").documentElement
    const content = svg.querySelector("foreignObject")
    if (!content) throw new Error("Resume PDF snapshot is empty")
    content.setAttribute("width", String(width))
    content.setAttribute("height", String(fullHeight))
    svg.setAttribute("preserveAspectRatio", "none")

    const canvas = document.createElement("canvas")
    canvas.width = width * captureScale
    canvas.height = Math.round(paperHeight / millimetersPerPixel * captureScale)
    const context = canvas.getContext("2d", { alpha: false })
    if (!context) throw new Error("Cannot render resume page")

    const serializer = new XMLSerializer()
    for (const [index, { start, end, topInset }] of pages.entries()) {
      const sliceHeight = end - start
      svg.setAttribute("height", String(sliceHeight))
      svg.setAttribute("viewBox", `0 ${start} ${width} ${sliceHeight}`)
      const image = new Image()
      image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(serializer.serializeToString(svg))}`
      await image.decode()
      context.fillStyle = paperColor
      context.fillRect(0, 0, canvas.width, canvas.height)
      context.drawImage(image, 0, topInset * captureScale, canvas.width, sliceHeight * captureScale)

      if (index > 0) pdf.addPage()
      pdf.addImage(canvas, "PNG", 0, 0, paperWidth, paperHeight, undefined, "FAST")
    }

    pdf.save(filename)
  } finally {
    stage.remove()
  }
}
