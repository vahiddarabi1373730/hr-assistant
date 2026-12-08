import { resumePdfPages, type ResumePdfPage, type ResumeVerticalRange } from "./resume-pdf-pages"

const keepTogetherSelector = ".resume-header, .resume-work-item, .resume-education-item, .resume-contact-list li, .resume-skills-list li"
const resumeContentSelector = ".resume-header, .resume-section"

export const resumePaperWidth = 794

export function resumePaperHeight(width: number) {
  return width * 297 / 210
}

export type ResumePageGeometry = {
  width: number
  fullHeight: number
  pages: ResumePdfPage[]
  paperColor: string
}

export function measureResumePages(resume: HTMLElement): ResumePageGeometry | null {
  const bounds = resume.getBoundingClientRect()
  const width = resume.offsetWidth
  if (!width || !bounds.width) return null

  // Layout boxes in the preview are scaled as a unit. The PDF uses unscaled CSS pixels.
  const scale = bounds.width / width
  const fullHeight = Math.ceil(bounds.height / scale)
  const pageHeight = Math.floor(resumePaperHeight(width))
  const relativeY = (y: number) => (y - bounds.top) / scale
  const verticalRange = (rect: DOMRect): ResumeVerticalRange => ({
    top: relativeY(rect.top),
    bottom: relativeY(rect.bottom),
  })

  // Layout padding at the bottom of the source must not create another page.
  let height = Math.min(fullHeight, pageHeight)
  if (fullHeight > pageHeight) {
    for (const section of resume.querySelectorAll(resumeContentSelector)) {
      height = Math.max(height, Math.ceil(relativeY(section.getBoundingClientRect().bottom)))
    }
    height = Math.min(fullHeight, height)
  }

  const blocks: ResumeVerticalRange[] = []
  const lines: ResumeVerticalRange[] = []
  if (height > pageHeight) {
    for (const element of resume.querySelectorAll(keepTogetherSelector)) {
      blocks.push(verticalRange(element.getBoundingClientRect()))
    }
    for (const section of resume.querySelectorAll(".resume-section")) {
      const heading = section.querySelector("h2")?.getBoundingClientRect()
      const firstItem = section.querySelector(".resume-section-body > :first-child")?.getBoundingClientRect()
      if (heading?.height && firstItem?.height) {
        blocks.push({ top: relativeY(heading.top), bottom: relativeY(firstItem.bottom) })
      }
    }

    const walker = document.createTreeWalker(resume, NodeFilter.SHOW_TEXT)
    const range = document.createRange()
    for (let text = walker.nextNode(); text; text = walker.nextNode()) {
      if (!text.textContent?.trim()) continue
      range.selectNodeContents(text)
      for (const line of range.getClientRects()) {
        if (line.width && line.height) lines.push(verticalRange(line))
      }
    }
  }

  const paperColor = getComputedStyle(resume).backgroundColor
  return { width, fullHeight, pages: resumePdfPages(height, pageHeight, blocks, lines), paperColor }
}
