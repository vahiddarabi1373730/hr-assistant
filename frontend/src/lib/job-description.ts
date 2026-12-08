export const descriptionHeading = "شرح شغل و وظایف"
export const highlightsHeading = "شاخص‌های کلیدی از نظر کارفرما"
export const qualificationsHeading = "شرایط احراز شغل"

const headings = [
  [descriptionHeading, "شرح شغل", "شرح موقعیت شغلی", "Job Description"],
  [highlightsHeading, "شاخص های کلیدی", "Key Employer Criteria"],
  [qualificationsHeading, "شرایط احراز", "Job Qualifications", "Qualifications"],
  ["درباره ما", "دربارهٔ ما", "معرفی شرکت", "About Us", "About the Company", "Who We Are"],
  ["نقش شما", "درباره نقش", "درباره این نقش", "Your Role", "About the Role", "The Role", "Role Overview"],
  ["الزامات فنی (Must-Haves)", "الزامات فنی", "شایستگی‌های فنی", "Must-Haves", "Must Have", "Must Haves", "Technical Requirements"],
  ["امتیازات قوی (Strong Pluses)", "امتیازات قوی", "Strong Pluses", "Nice-to-Have", "Nice to Have", "Preferred Qualifications", "Bonus Points"],
  ["وظایف شما", "وظایف", "شرح وظایف", "مسئولیت‌ها", "Key Responsibilities", "Responsibilities", "What You'll Do", "What You’ll Do"],
  ["Tech Stack", "Technology Stack", "پشته فناوری", "فناوری‌های مورد استفاده"],
  ["الزامات", "Requirements", "What We're Looking For", "What We’re Looking For"],
  ["مهارت‌ها", "مهارت های مورد نیاز", "Required Skills", "Skills"],
  ["تسهیلات و مزایا", "مزایا", "Benefits", "What We Offer"],
]

const normalizeHeading = (value: string) => value.trim().replace(/[:：]+$/, "").trim()
  .replace(/[\u200c\s]+/gu, " ").replace(/ي/g, "ی").replace(/ك/g, "ک").toLowerCase()
const headingNames = new Map(headings.flatMap(([title, ...aliases]) =>
  [title, ...aliases].map(alias => [normalizeHeading(alias), title] as const),
))
const inlineTitles = headings.flat().sort((a, b) => b.length - a.length).map(value => value
  .replace(/[.*+?^$${}()|[\]\\]/g, "\\$&").replace(/[\u200c\s]+/gu, "[\\s\\u200c]+"))
const inlineHeading = new RegExp(`(?<!\\S)(${inlineTitles.join("|")})\\s*[:：]\\s*`, "giu")
const leadingHeading = /^(About the Role|About Us|درباره\s+ما|شرایط\s+احراز(?:\s+شغل)?|نقش\s+شما|وظایف\s+شما)\s+/iu

type DescriptionBlock = { kind: "paragraph"; text: string } | { kind: "list"; ordered: boolean; items: string[] }
export interface DescriptionSection {
  title?: string
  blocks: DescriptionBlock[]
}

function paragraphs(text: string) {
  const result: string[] = []
  let paragraph = ""
  for (const sentence of text.split(/(?<=[.!؟!?])\s+/u)) {
    if (paragraph.length >= 240) {
      result.push(paragraph)
      paragraph = ""
    }
    paragraph = paragraph ? `${paragraph} ${sentence}` : sentence
  }
  if (paragraph) result.push(paragraph)
  return result
}

export function jobDescriptionSections(description: string): DescriptionSection[] {
  const sections: DescriptionSection[] = []
  let section: DescriptionSection = { blocks: [] }
  const lines = description.trim().split(/\r?\n/u)
  // Older records have a flattened description. Recover explicit labels and bullet marks.
  const formatted = lines.length === 1 && !/^(?:#{1,6}\s|\*\*)/u.test(lines[0])
    ? lines[0].replace(inlineHeading, "\n## $1\n").replace(leadingHeading, "## $1\n")
    : lines.join("\n")

  for (const line of formatted.replace(/\s*[•●▪]\s*/gu, "\n- ").split("\n")) {
    const text = line.trim()
    if (!text) continue
    const heading = text.match(/^(?:#{1,6}\s+(.+)|\*\*(.+?)\*\*\s*[:：]?)$/u)
    const sourceTitle = heading?.[1] ?? heading?.[2]
    const title = headingNames.get(normalizeHeading(sourceTitle ?? text)) ?? sourceTitle?.replace(/[:：]+$/u, "")
    if (title) {
      if (section.blocks.length) sections.push(section)
      section = { title, blocks: [] }
      continue
    }
    const bullet = text.match(/^([-*]|[0-9۰-۹٠-٩]+[.)])\s+(.+)$/u)
    if (bullet) {
      const ordered = bullet[1] !== "-" && bullet[1] !== "*"
      const previous = section.blocks.at(-1)
      if (previous?.kind === "list" && previous.ordered === ordered) previous.items.push(bullet[2])
      else section.blocks.push({ kind: "list", ordered, items: [bullet[2]] })
    } else {
      for (const paragraph of paragraphs(text)) {
        section.blocks.push({ kind: "paragraph", text: paragraph })
      }
    }
  }
  if (section.blocks.length) sections.push(section)
  return sections
}
