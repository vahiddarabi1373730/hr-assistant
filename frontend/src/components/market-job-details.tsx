import { ExternalLink } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { buttonVariants } from "@/components/ui/button"
import { DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import type { JobDetailField, MarketJobAd } from "@/lib/api"
import { formatJalali } from "@/lib/jalali"
import {
  descriptionHeading, highlightsHeading, jobDescriptionSections, qualificationsHeading,
  type DescriptionSection,
} from "@/lib/job-description"

function FieldRows({ fields }: { fields: JobDetailField[] }) {
  return <dl className="divide-y overflow-hidden rounded-lg border bg-muted/20">
    {fields.map(({ label, values }) => <div key={label}
      className="grid grid-cols-[minmax(4.75rem,1fr)_minmax(0,2fr)] items-start gap-3 px-3 py-2.5 sm:grid-cols-[10rem_minmax(0,1fr)] sm:px-4">
      <dt className="text-xs leading-6 text-muted-foreground">{label}</dt>
      <dd className="min-w-0 text-sm leading-6">
        {values.length > 1 || label === "نرم‌افزارها" || label === "زبان"
          ? <div className="flex flex-wrap gap-1.5">
              {values.map(value => <Badge key={value} variant="secondary"
                className="h-auto max-w-full whitespace-normal [overflow-wrap:anywhere]">
                <bdi>{value}</bdi>
              </Badge>)}
            </div>
          : <bdi className="[overflow-wrap:anywhere]">{values[0]}</bdi>}
      </dd>
    </div>)}
  </dl>
}

function DescriptionContent({ sections }: { sections: DescriptionSection[] }) {
  return <div className="space-y-5">
    {sections.map(({ title, blocks }, index) => <div key={index} className="space-y-2">
      {title && <h4 className="text-sm font-semibold"><bdi>{title}</bdi></h4>}
      {blocks.map((block, blockIndex) => {
        if (block.kind === "paragraph") {
          return <p key={blockIndex} dir="auto" className="text-start text-sm leading-7 [overflow-wrap:anywhere]">{block.text}</p>
        }
        const List = block.ordered ? "ol" : "ul"
        return <List key={blockIndex} dir="auto"
          className={`${block.ordered ? "list-decimal" : "list-disc"} space-y-1 ps-5 text-start text-sm leading-7 marker:text-muted-foreground`}>
          {block.items.map((item, itemIndex) => <li key={itemIndex} className="[overflow-wrap:anywhere]">{item}</li>)}
        </List>
      })}
    </div>)}
  </div>
}

export function MarketJobDetails({ ad, sourceName }: { ad: MarketJobAd; sourceName: string }) {
  const position: JobDetailField[] = [
    { label: "موقعیت مکانی", values: ad.location ? [ad.location] : [] },
    { label: "حقوق", values: ad.salary ? [ad.salary] : [] },
    { label: "تاریخ انتشار", values: ad.published_on ? [formatJalali(ad.published_on)] : [] },
    ...(ad.details?.position ?? []),
  ]
  if (ad.categories?.length && !position.some(field => field.label === "دسته‌بندی شغلی")) {
    position.push({ label: "دسته‌بندی شغلی", values: ad.categories })
  }
  const positions = position.filter(field => field.values.length)
  const highlights = ad.details?.highlights ?? []
  const qualifications = ad.details?.qualifications ?? []
  const skills = ad.skills.trim()
  const fallbackHighlights = !highlights.length && !qualifications.length && skills
    ? [{ label: "مهارت‌های مورد نیاز", values: [...new Set(skills.split(/\s*[،,]\s*/u).filter(Boolean))] }]
    : []

  const sections = jobDescriptionSections(ad.description)
  const body = sections
    .filter(section => section.title !== highlightsHeading && section.title !== qualificationsHeading)
    .map(section => section.title === descriptionHeading ? { blocks: section.blocks } : section)
  const highlightText = sections.filter(section => section.title === highlightsHeading)
    .map(section => ({ blocks: section.blocks }))
  const qualificationText = sections.filter(section => section.title === qualificationsHeading)
    .map(section => ({ blocks: section.blocks }))

  return <DialogContent className="flex max-h-[88dvh] w-[calc(100%-2rem)] min-w-0 flex-col gap-0 overflow-hidden p-0 sm:max-w-3xl">
    <DialogHeader className="shrink-0 gap-1.5 border-b px-5 py-4 pe-13 sm:px-6 sm:pe-13">
      <DialogTitle className="text-lg leading-snug [overflow-wrap:anywhere]"><bdi>{ad.title}</bdi></DialogTitle>
      <DialogDescription><bdi>{ad.company || sourceName}</bdi></DialogDescription>
    </DialogHeader>

    <div className="min-h-0 min-w-0 space-y-6 overflow-y-auto overscroll-contain px-5 py-5 sm:px-6"
      role="region" aria-label="جزئیات آگهی" tabIndex={0}>
      {positions.length > 0 && <section className="space-y-3">
        <h3 className="text-base font-semibold">مشخصات موقعیت شغلی</h3>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 rounded-lg border bg-muted/25 p-3 sm:grid-cols-3 sm:p-4">
          {positions.map(({ label, values }) => <div key={label} className="min-w-0">
            <dt className="mb-1 text-xs text-muted-foreground">{label}</dt>
            <dd className="text-sm font-medium leading-6 [overflow-wrap:anywhere]"><bdi>{values.join("، ")}</bdi></dd>
          </div>)}
        </dl>
      </section>}

      {(highlights.length > 0 || fallbackHighlights.length > 0 || highlightText.length > 0) &&
        <section className="space-y-3">
          <h3 className="text-base font-semibold">{highlightsHeading}</h3>
          {(highlights.length > 0 || fallbackHighlights.length > 0) && <FieldRows fields={[...highlights, ...fallbackHighlights]} />}
          {highlightText.length > 0 && <DescriptionContent sections={highlightText} />}
        </section>}

      {(body.length > 0 || sections.length === 0) && <section className="space-y-3 border-t pt-5">
        <h3 className="text-base font-semibold">{descriptionHeading}</h3>
        {body.length > 0
          ? <DescriptionContent sections={body} />
          : <p className="text-sm text-muted-foreground">شرح آگهی در دسترس نیست.</p>}
      </section>}

      {(qualifications.length > 0 || qualificationText.length > 0) && <section className="space-y-3 border-t pt-5">
        <h3 className="text-base font-semibold">{qualificationsHeading}</h3>
        {qualifications.length > 0 && <FieldRows fields={qualifications} />}
        {qualificationText.length > 0 && <DescriptionContent sections={qualificationText} />}
      </section>}
    </div>

    <div className="flex shrink-0 items-center border-t px-5 py-3 sm:px-6">
      <a className={buttonVariants({ variant: "outline", size: "sm" })}
        href={ad.url} target="_blank" rel="noopener noreferrer">
        <ExternalLink data-icon="inline-start" />مشاهده در {sourceName}
      </a>
    </div>
  </DialogContent>
}
