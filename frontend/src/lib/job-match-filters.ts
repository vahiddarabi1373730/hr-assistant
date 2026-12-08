import type { JobMatch } from "@/lib/api"

export const emptyJobMatchFilters = {
  title: "",
  company: "",
  location: "",
  source: "",
  minScore: "",
  reason: "",
  minSalary: "",
  maxSalary: "",
}

export type JobMatchFilters = typeof emptyJobMatchFilters

export const jobMatchLabels = {
  jobinja: "جابینجا",
  jobvision: "جاب‌ویژن",
  matchedTitle: "عنوان مرتبط",
  relatedField: "هم‌حوزه",
}

const numericAmount = String.raw`(?:\d{1,3}(?:[,،٬ ]\d{3})+|\d+)(?:[.٫]\d+)?`
const numberPattern = new RegExp(`^${numericAmount}$`)
const salaryAmount = `(${numericAmount}) *(میلیون|هزار)?`
const salaryPattern = new RegExp(
  `^(?:(?:از|تا) +)?${salaryAmount}(?: *(?:تا|[-–—]) *${salaryAmount})? *(تومان|تومن|ریال|IRT|IRR)(?: +(?:در ماه|ماهانه))?$`,
  "i",
)

function normalized(value: string) {
  return value.normalize("NFKC")
    .replace(/[۰-۹]/g, digit => String(digit.charCodeAt(0) - 0x06f0))
    .replace(/[٠-٩]/g, digit => String(digit.charCodeAt(0) - 0x0660))
    .replace(/[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, "")
    .replace(/[يى]/g, "ی")
    .replace(/ك/g, "ک")
    .replace(/[\s\u200c]+/g, " ")
    .trim()
    .toLowerCase()
}

const searchKey = (value: string) => normalized(value).replace(/[-\s_–—]+/g, "")
const numberValue = (value: string) => Number(value.replace(/[,،٬ ]/g, "").replace("٫", "."))
const salaryScales = new Map([["میلیون", 1_000_000], ["هزار", 1_000]])

export function filterNumber(value: string) {
  const text = normalized(value)
  if (!text) return null
  return numberPattern.test(text) ? numberValue(text) : Number.NaN
}

function advertisedSalary(value: string) {
  const match = salaryPattern.exec(normalized(value))
  if (!match) return null
  const [, first, firstScale, last, lastScale, currency] = match
  const divisor = currency === "ریال" || currency === "irr" ? 10 : 1
  const min = numberValue(first) * (salaryScales.get(firstScale ?? lastScale) ?? 1) / divisor
  const max = last ? numberValue(last) * (salaryScales.get(lastScale) ?? 1) / divisor : min
  return Number.isFinite(min) && Number.isFinite(max) && min <= max ? { min, max } : null
}

export function filterJobMatches(items: JobMatch[], filters: JobMatchFilters) {
  const title = searchKey(filters.title)
  const company = searchKey(filters.company)
  const location = searchKey(filters.location)
  const reason = searchKey(filters.reason)
  const minScore = filterNumber(filters.minScore)
  const minSalary = filterNumber(filters.minSalary)
  const maxSalary = filterNumber(filters.maxSalary)

  return items.filter(item => {
    if (filters.source && item.source !== filters.source) return false
    if (title && !searchKey(item.title).includes(title)) return false
    if (company && !searchKey(item.company).includes(company)) return false
    if (location && !searchKey(item.location).includes(location)) return false
    if (minScore !== null && (item.related_fields?.length || !(item.score >= minScore))) return false
    if (reason) {
      const reasons = [...item.matched_skills, ...(item.related_fields ?? [])]
      if (item.title_matched) reasons.push(jobMatchLabels.matchedTitle)
      if (item.related_fields?.length) reasons.push(jobMatchLabels.relatedField)
      if (!reasons.some(label => searchKey(label).includes(reason))) return false
    }
    if (minSalary === null && maxSalary === null) return true
    const salary = advertisedSalary(item.salary)
    return salary !== null
      && (minSalary === null || salary.max >= minSalary)
      && (maxSalary === null || salary.min <= maxSalary)
  })
}
