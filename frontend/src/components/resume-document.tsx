import { Globe, Mail, MapPin, Phone } from "lucide-react"
import type { ReactNode } from "react"
import type { ResumePalette, ResumeTemplate } from "@/lib/resume-templates"

export type WorkItem = { title: string; company: string; start: string; end: string; current: boolean; description: string }
export type EducationItem = { degree: string; field: string; institution: string; year: string }
export type ResumeData = {
  fullName: string
  headline: string
  email: string
  phone: string
  location: string
  website: string
  photo: string
  summary: string
  skills: string
  work: WorkItem[]
  education: EducationItem[]
}

type ResumeSection = "contact" | "summary" | "work" | "education" | "skills"

function formatResumeParagraphs(value: string) {
  return value.trim().replace(/\r\n?/g, "\n").replace(/\n(?:[ \t]*\n)+/g, "\n\n")
}

function hasWorkDetails(item: WorkItem) {
  return Boolean(item.title || item.company || item.description || item.start || item.end || item.current)
}

function hasEducationDetails(item: EducationItem) {
  return Boolean(item.degree || item.field || item.institution || item.year)
}

export function splitSkills(value: string) {
  return value.split(/[,،]/).map((item) => item.trim()).filter(Boolean)
}

export function hasResumeDetails(data: ResumeData) {
  return [data.fullName, data.headline, data.email, data.phone, data.location, data.website, data.photo, data.summary].some(Boolean)
    || splitSkills(data.skills).length > 0
    || data.work.some(hasWorkDetails)
    || data.education.some(hasEducationDetails)
}

function PreviewSection({ section, title, children }: { section: ResumeSection; title: string; children: ReactNode }) {
  return (
    <section className="resume-section" data-section={section}>
      <h2>{title}</h2>
      <div className="resume-section-body">{children}</div>
    </section>
  )
}

export function ResumePreview({ data, template, palette, thumbnail = false, id, language = "fa" }: {
  data: ResumeData
  template: ResumeTemplate
  palette: ResumePalette
  thumbnail?: boolean
  id?: string
  language?: "fa" | "en"
}) {
  const skills = splitSkills(data.skills)
  const work = data.work.filter(hasWorkDetails)
  const education = data.education.filter(hasEducationDetails)
  const hasSidebar = ["modern", "blue", "botanical", "editorial"].includes(template.id)
    && (data.summary.trim().length > 0 || work.length > 0)
    && (skills.length > 0 || education.length > 0)
  const labels = language === "en"
    ? { contact: "Contact", summary: "Professional Summary", work: "Experience", education: "Education", skills: "Skills", present: "Present", dateSeparator: "to", name: "Full name", job: "Job title" }
    : { contact: "اطلاعات تماس", summary: "خلاصه حرفه‌ای", work: "سوابق کاری", education: "تحصیلات", skills: "مهارت‌ها", present: "تا کنون", dateSeparator: "تا", name: "نام و نام خانوادگی", job: "عنوان شغل" }
  const contacts = [
    { key: "email", value: data.email, Icon: Mail },
    { key: "phone", value: data.phone, Icon: Phone },
    { key: "location", value: data.location, Icon: MapPin },
    { key: "website", value: data.website, Icon: Globe },
  ].filter((item) => item.value)

  const sections: Record<ResumeSection, ReactNode> = {
    contact: contacts.length > 0 && (
      <PreviewSection section="contact" title={labels.contact}>
        <ul className="resume-contact-list">
          {contacts.map(({ key, value, Icon }) => (
            <li key={key}>
              <Icon className="resume-contact-mark" aria-hidden="true" />
              <bdi dir={key === "phone" ? "ltr" : "auto"}>{value}</bdi>
            </li>
          ))}
        </ul>
      </PreviewSection>
    ),
    summary: data.summary && (
      <PreviewSection section="summary" title={labels.summary}>
        <p className="resume-summary" dir="auto">{formatResumeParagraphs(data.summary)}</p>
      </PreviewSection>
    ),
    work: work.length > 0 && (
      <PreviewSection section="work" title={labels.work}>
        {work.map((item, index) => {
          const dates = item.current
            ? [item.start, labels.present].filter(Boolean).join(" ")
            : [item.start, item.end].filter(Boolean).join(` ${labels.dateSeparator} `)
          return (
            <div key={index} className="resume-work-item" data-dated={dates ? "" : undefined}>
              <div className="resume-work-heading">
                <h3 dir="auto">{item.title || labels.job}</h3>
                {item.company && <p dir="auto">{item.company}</p>}
              </div>
              {dates && <span className="resume-work-dates"><bdi>{dates}</bdi></span>}
              {item.description && <p className="resume-work-description" dir="auto">{formatResumeParagraphs(item.description)}</p>}
            </div>
          )
        })}
      </PreviewSection>
    ),
    education: education.length > 0 && (
      <PreviewSection section="education" title={labels.education}>
        {education.map((item, index) => (
          <div key={index} className="resume-education-item">
            {(item.degree || item.field) && <strong dir="auto">{[item.degree, item.field].filter(Boolean).join(" · ")}</strong>}
            {item.institution && <span dir="auto">{item.institution}</span>}
            {item.year && <small><bdi>{item.year}</bdi></small>}
          </div>
        ))}
      </PreviewSection>
    ),
    skills: skills.length > 0 && (
      <PreviewSection section="skills" title={labels.skills}>
        <ul className="resume-skills-list">
          {skills.map((skill, index) => <li key={index}><bdi>{skill}</bdi></li>)}
        </ul>
      </PreviewSection>
    ),
  }

  return (
    <article
      id={thumbnail ? undefined : id ?? "resume-print-area"}
      className="resume-preview"
      dir={language === "en" ? "ltr" : "rtl"}
      lang={language}
      data-template={template.id}
      data-palette={palette.id}
      data-sidebar={hasSidebar || undefined}
      style={{ "--resume-accent": palette.primary, "--resume-secondary": palette.secondary } as React.CSSProperties}
    >
      <header className="resume-header">
        <div className="resume-identity">
          {data.photo && <img className="resume-photo" src={data.photo} alt="" />}
          <div className="resume-identity-copy">
            <h1><bdi>{data.fullName || labels.name}</bdi></h1>
            {data.headline && <p className="resume-headline"><bdi>{data.headline}</bdi></p>}
          </div>
        </div>
        {sections.contact}
      </header>
      <div className="resume-main">
        {sections.summary}
        {sections.work}
        {!hasSidebar && sections.education}
        {!hasSidebar && sections.skills}
      </div>
      {hasSidebar && (
        <aside className="resume-rail">
          {sections.skills}
          {sections.education}
        </aside>
      )}
    </article>
  )
}