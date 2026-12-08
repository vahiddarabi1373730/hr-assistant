export type ResumeVerticalRange = { top: number; bottom: number }
export type ResumePdfPage = { start: number; end: number; topInset: number }

const pageInset = 28
const minimumBlockFill = 0.65
const minimumTextFill = 0.4

function mergeOverlappingLines(lines: readonly ResumeVerticalRange[]): ResumeVerticalRange[] {
  const sorted = lines.filter(({ top, bottom }) => bottom > top).sort((a, b) => a.top - b.top)
  const merged: ResumeVerticalRange[] = []
  for (const line of sorted) {
    const previous = merged.at(-1)
    if (previous && line.top < previous.bottom) {
      previous.bottom = Math.max(previous.bottom, line.bottom)
    } else {
      merged.push({ ...line })
    }
  }
  return merged
}

function breakBetweenLines(
  end: number,
  earliest: number,
  latest: number,
  lines: readonly ResumeVerticalRange[],
): number | undefined {
  const crossing = lines.find(({ top, bottom }) => top < end && end < bottom)
  if (!crossing) return end
  if (crossing.top >= earliest) return crossing.top
  if (crossing.bottom <= latest) return crossing.bottom
  return undefined
}

export function resumePdfPages(
  height: number,
  pageHeight: number,
  keepTogether: readonly ResumeVerticalRange[],
  textLines: readonly ResumeVerticalRange[],
): ResumePdfPage[] {
  if (!Number.isFinite(height) || !Number.isFinite(pageHeight) || height <= 0 || pageHeight <= 0) return []
  if (height <= pageHeight) return [{ start: 0, end: height, topInset: 0 }]

  const pages: ResumePdfPage[] = []
  const lines = mergeOverlappingLines(textLines)
  const inset = Math.min(pageInset, pageHeight * 0.05)
  let start = 0

  while (start < height) {
    const topInset = start === 0 ? 0 : inset
    const maxEnd = start + pageHeight - topInset
    if (height <= maxEnd) {
      pages.push({ start, end: height, topInset })
      break
    }

    const preferredEnd = maxEnd - inset
    const capacity = preferredEnd - start
    const blockLimit = start + capacity * minimumBlockFill
    const blockStart = keepTogether.reduce((end, { top, bottom }) => {
      return top >= blockLimit && top < end && bottom > preferredEnd ? top : end
    }, preferredEnd)

    // Keep an entry together when it fits without excessive whitespace. For long
    // entries or independently flowing columns, use a gap between text lines.
    const end = breakBetweenLines(blockStart, blockLimit, blockStart, lines)
      ?? breakBetweenLines(preferredEnd, start + capacity * minimumTextFill, maxEnd, lines)
      ?? preferredEnd
    if (end <= start) throw new RangeError("Resume PDF page has no content")
    pages.push({ start, end, topInset })
    start = end
  }

  return pages
}
