import { describe, expect, it } from "vitest"
import { jobDescriptionSections, qualificationsHeading } from "./job-description"

describe("job description sections", () => {
  it("keeps paragraphs, headings and lists from the source", () => {
    expect(jobDescriptionSections(
      "About the Role\nBuild our analytics product.\n\n## Must-Haves\n- Python\n- SQL\n\n## Tech Stack\n1. PostgreSQL\n2. Redis",
    )).toEqual([
      { title: "نقش شما", blocks: [{ kind: "paragraph", text: "Build our analytics product." }] },
      { title: "الزامات فنی (Must-Haves)", blocks: [{ kind: "list", ordered: false, items: ["Python", "SQL"] }] },
      { title: "Tech Stack", blocks: [{ kind: "list", ordered: true, items: ["PostgreSQL", "Redis"] }] },
    ])
  })

  it("recovers explicit labels and bullets in descriptions saved as one line", () => {
    expect(jobDescriptionSections(
      "درباره ما: شرکت نرم‌افزاری هستیم. Strong Pluses: • Angular • Redis شرایط احراز: حداقل مدرک کارشناسی.",
    )).toEqual([
      { title: "درباره ما", blocks: [{ kind: "paragraph", text: "شرکت نرم‌افزاری هستیم." }] },
      { title: "امتیازات قوی (Strong Pluses)", blocks: [{ kind: "list", ordered: false, items: ["Angular", "Redis"] }] },
      { title: qualificationsHeading, blocks: [{ kind: "paragraph", text: "حداقل مدرک کارشناسی." }] },
    ])
  })

  it("keeps unlabelled text verbatim without assigning it a heading", () => {
    const text = "Our tech stack uses TypeScript. Team members can suggest improvements."
    expect(jobDescriptionSections(text)).toEqual([{ blocks: [{ kind: "paragraph", text }] }])
    expect(jobDescriptionSections(" \n ")).toEqual([])
  })

  it("separates known headings from an older single-line ad", () => {
    const sections = jobDescriptionSections("About the Role Build products. شرح وظایف: توسعه نرم‌افزار. شایستگی‌های فنی: Angular")
    expect(sections.map(section => section.title)).toEqual(["نقش شما", "وظایف شما", "الزامات فنی (Must-Haves)"])
  })
})
