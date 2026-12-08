import { describe, expect, it } from "vitest"
import { resumePdfPages } from "./resume-pdf-pages"

describe("resumePdfPages", () => {
  it("uses the full sheet when the resume fits on one page", () => {
    expect(resumePdfPages(1122.5, 1122.5, [], [])).toEqual([
      { start: 0, end: 1122.5, topInset: 0 },
    ])
  })

  it("moves an entry crossing the break to a later page with an inset", () => {
    expect(resumePdfPages(1700, 1000, [{ top: 850, bottom: 1050 }], [])).toEqual([
      { start: 0, end: 850, topInset: 0 },
      { start: 850, end: 1700, topInset: 28 },
    ])
  })

  it("splits a long entry between lines without leaving most of a page blank", () => {
    const lines = [{ top: 957.5, bottom: 976 }, { top: 966, bottom: 989 }]
    expect(resumePdfPages(1700, 1000, [{ top: 250, bottom: 1600 }], lines)).toEqual([
      { start: 0, end: 957.5, topInset: 0 },
      { start: 957.5, end: 1700, topInset: 28 },
    ])
  })

  it("keeps all source ranges contiguous when the resume spans several pages", () => {
    expect(resumePdfPages(2450, 1000, [], [])).toEqual([
      { start: 0, end: 972, topInset: 0 },
      { start: 972, end: 1916, topInset: 28 },
      { start: 1916, end: 2450, topInset: 28 },
    ])
  })
})
