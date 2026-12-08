import { describe, expect, it } from "vitest"
import type { JobMatch } from "@/lib/api"
import { emptyJobMatchFilters, filterJobMatches, filterNumber } from "./job-match-filters"

function match(source_id: string, details: Partial<JobMatch> = {}): JobMatch {
  return {
    source_id,
    source: "jobinja",
    title: "برنامه‌نویس Front-End",
    company: "موبیکار | Mobicar",
    location: "تهران، تهران",
    salary: "از ۳۰,۰۰۰,۰۰۰ تومان",
    score: 67,
    matched_skills: ["Angular"],
    title_matched: true,
    published_on: null,
    url: "https://jobinja.ir",
    ...details,
  }
}

describe("job match filters", () => {
  it("combines every column filter and handles Persian spelling variants", () => {
    const filters = {
      ...emptyJobMatchFilters,
      title: "front end",
      company: "موبيكار",
      location: "تهران",
      source: "jobinja",
      minScore: "۶۵",
      reason: "angular",
      minSalary: "۳۰٬۰۰۰٬۰۰۰",
      maxSalary: "٣٥٠٠٠٠٠٠",
    }
    const all = [
      match("1"),
      match("2", { title: "Backend" }),
      match("3", { company: "شرکت دیگر" }),
      match("4", { location: "شیراز" }),
      match("5", { source: "jobvision" }),
      match("6", { score: 50 }),
      match("7", { matched_skills: ["React"] }),
      match("8", { salary: "از ۴۰,۰۰۰,۰۰۰ تومان" }),
    ]
    expect(filterJobMatches(all, filters).map(item => item.source_id)).toEqual(["1"])
  })

  it("uses the advertised amounts and includes overlapping ranges and exact bounds", () => {
    const all = [
      match("1", { salary: "از ۴۰ میلیون تومان" }),
      match("2", { salary: "۳۰ تا ۵۰ میلیون تومان" }),
      match("3", { salary: "450000000 IRR" }),
      match("4", { salary: "۴۰٬۰۰۰٬۰۰۰ تا ۷۰٬۰۰۰٬۰۰۰ تومان" }),
      match("5", { salary: "توافقی" }),
      match("6", { salary: "40,000,000 USD" }),
      match("7", { salary: "از ۳۰۰۰۰۰۰۰ تومان" }),
      match("8", { salary: "حقوق پایه (وزارت کار)" }),
    ]
    const filters = { ...emptyJobMatchFilters, minSalary: "۴۰،۰۰۰،۰۰۰", maxSalary: "۴۵۰۰۰۰۰۰" }
    expect(filterJobMatches(all, filters).map(item => item.source_id)).toEqual(["1", "2", "3", "4"])
    expect(filterJobMatches(all, emptyJobMatchFilters)).toEqual(all)
  })

  it("searches the displayed suggestion reasons and filters scores shown as numbers", () => {
    const direct = match("1")
    const related = match("2", { related_fields: ["فرانت‌اند"], title_matched: false, matched_skills: [], score: 1 })
    expect(filterJobMatches([direct, related], { ...emptyJobMatchFilters, reason: "هم حوزه" })).toEqual([related])
    expect(filterJobMatches([direct, related], { ...emptyJobMatchFilters, reason: "عنوان مرتبط" })).toEqual([direct])
    expect(filterJobMatches([direct, related], { ...emptyJobMatchFilters, minScore: "۰" })).toEqual([direct])
  })

  it("distinguishes blank amounts, zero, and invalid input", () => {
    expect(filterNumber(" ")).toBeNull()
    expect(filterNumber("۰")).toBe(0)
    expect(filterNumber("x")).toBeNaN()
    expect(filterNumber("۳۰,۰۰")).toBeNaN()
  })
})
