import "@fontsource-variable/estedad"
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react"
import { Check, Download, ExternalLink, ImagePlus, LayoutTemplate, Plus, Sparkles, Trash2, X } from "lucide-react"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { hasResumeDetails, ResumePreview, splitSkills, type EducationItem, type ResumeData, type WorkItem } from "@/components/resume-document"
import { ResumePreviewViewport } from "@/components/resume-preview-viewport"
import { getResumeTemplate, getStoredResumePalette, resumePalettes, resumeTemplates, type ResumePalette, type ResumeTemplate } from "@/lib/resume-templates"
import "./resume-templates.css"

const emptyResume: ResumeData = {
  fullName: "", headline: "", email: "", phone: "", location: "", website: "", photo: "",
  summary: "", skills: "",
  work: [{ title: "", company: "", start: "", end: "", current: false, description: "" }],
  education: [{ degree: "", field: "", institution: "", year: "" }],
}

const sampleResume: ResumeData = {
  fullName: "آوا رضایی", headline: "طراح ارشد محصول", email: "ava@example.com", phone: "۰۹۱۲ ۰۰۰ ۰۰۰۰",
  location: "تهران، ایران", website: "ava.example.com", photo: "",
  summary: "با تیم‌های محصول و مهندسی، خدمات دیجیتال پیچیده را به تجربه‌های ساده و قابل دسترس تبدیل می‌کنم. تمرکز من بر پژوهش کاربر، طراحی تعامل و توسعهٔ سیستم طراحی است.",
  skills: "پژوهش کاربر، طراحی تعامل، نمونه‌سازی، سیستم طراحی، آزمون کاربردپذیری، Figma",
  work: [
    { title: "طراح ارشد محصول", company: "استودیو روشن", start: "۱۴۰۲", end: "", current: true, description: "• بازطراحی مسیر ثبت‌نام بر اساس مصاحبه و آزمون کاربری.\n• توسعهٔ کتابخانهٔ مشترک اجزا برای سه تیم محصول." },
    { title: "طراح محصول", company: "گروه مسیر", start: "۱۳۹۹", end: "۱۴۰۲", current: false, description: "• طراحی داشبورد فروش و بهبود تجربهٔ جست‌وجو در نسخهٔ موبایل." },
    { title: "طراح رابط کاربری", company: "استودیو آبان", start: "۱۳۹۷", end: "۱۳۹۹", current: false, description: "• طراحی نمونه‌های تعاملی برای وب‌سایت‌ها و خدمات آموزشی." },
  ],
  education: [
    { degree: "کارشناسی", field: "طراحی صنعتی", institution: "دانشگاه هنر", year: "۱۳۹۷" },
    { degree: "دورهٔ تخصصی", field: "پژوهش تجربهٔ کاربر", institution: "مدرسهٔ طراحی", year: "۱۴۰۱" },
  ],
}

const formatCount = new Intl.NumberFormat("fa-IR")

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <section className="rounded-xl border bg-card p-4 sm:p-5"><h2 className="mb-4 text-base font-bold">{title}</h2>{children}</section>
}

function TemplateGallery({ selected, selectedPalette, onSelect, disabled }: {
  selected: ResumeTemplate
  selectedPalette: ResumePalette
  onSelect: (template: ResumeTemplate) => void
  disabled: boolean
}) {
  const [open, setOpen] = useState(false)
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <strong className="text-sm">{selected.name}</strong>
          <p className="text-xs text-muted-foreground">{selected.description}</p>
        </div>
        <DialogTrigger render={<Button type="button" variant="outline" disabled={disabled} />}>
          <LayoutTemplate data-icon="inline-start" />مشاهدهٔ {formatCount.format(resumeTemplates.length)} قالب
        </DialogTrigger>
      </div>
      <DialogContent dir="rtl" className="resume-gallery max-h-[90dvh] grid-rows-[auto_minmax(0,1fr)] overflow-hidden sm:max-w-5xl sm:p-6">
        <DialogHeader className="pe-8">
          <DialogTitle>انتخاب قالب رزومه</DialogTitle>
          <DialogDescription>
            هر قالب چیدمان متفاوتی دارد. با انتخاب، پیش‌نمایش زنده و PDF به‌روز می‌شوند.
          </DialogDescription>
        </DialogHeader>
        <div className="resume-gallery-scroll min-h-0 overflow-y-auto p-1">
          <ul className="resume-gallery-grid">
            {resumeTemplates.map((item) => {
              const isSelected = selected.id === item.id
              return (
                <li key={item.id} className="resume-gallery-card" data-selected={isSelected}>
                  <div className="resume-gallery-paper" aria-hidden="true"><ResumePreview data={sampleResume} template={item} palette={selectedPalette} thumbnail /></div>
                  <button type="button" aria-pressed={isSelected}
                    className="resume-gallery-select"
                    onClick={() => { onSelect(item); setOpen(false) }}>
                    <span>{item.name}</span>
                    {isSelected && <Check className="size-4 shrink-0" aria-hidden="true" />}
                  </button>
                  <p className="resume-gallery-description">{item.description}</p>
                  {item.sourceUrl && <a className="resume-canva-source" href={item.sourceUrl} target="_blank" rel="noreferrer">
                    نمونهٔ مرجع <ExternalLink className="size-3.5" aria-hidden="true" />
                  </a>}
                </li>
              )
            })}
          </ul>
        </div>
      </DialogContent>
    </Dialog>
  )
}

function PalettePicker({ selected, onSelect }: { selected: ResumePalette; onSelect: (palette: ResumePalette) => void }) {
  function updateColor(key: "primary" | "secondary", value: string) {
    onSelect({
      id: "custom",
      name: "سفارشی",
      primary: key === "primary" ? value : selected.primary,
      secondary: key === "secondary" ? value : selected.secondary,
    })
  }

  return (
    <div className="space-y-2">
      <FieldLabel>پالت رنگی</FieldLabel>
      <div className="resume-palette-list" role="group" aria-label="انتخاب پالت رنگی رزومه">
        {resumePalettes.map((palette) => (
          <button key={palette.id} type="button" className="resume-palette-option"
            aria-pressed={selected.id === palette.id} title={palette.name}
            onClick={() => onSelect(palette)}>
            <span className="resume-palette-swatch" aria-hidden="true">
              <span style={{ backgroundColor: palette.primary }} />
              <span style={{ backgroundColor: palette.secondary }} />
            </span>
            <span>{palette.name}</span>
          </button>
        ))}
      </div>
      <div className="resume-custom-colors">
        <label className="resume-color-control" htmlFor="resume-primary-color">
          <span>رنگ اصلی</span>
          <input id="resume-primary-color" type="color" value={selected.primary} onChange={(event) => updateColor("primary", event.target.value)} />
        </label>
        <label className="resume-color-control" htmlFor="resume-secondary-color">
          <span>رنگ تأکیدی</span>
          <input id="resume-secondary-color" type="color" value={selected.secondary} onChange={(event) => updateColor("secondary", event.target.value)} />
        </label>
      </div>
    </div>
  )
}

function readResumeData(): ResumeData {
  try {
    const stored: Partial<ResumeData> = JSON.parse(localStorage.getItem("resume-builder-data") || "{}")
    return {
      ...emptyResume,
      ...stored,
      work: Array.isArray(stored.work) && stored.work.length ? stored.work : emptyResume.work,
      education: Array.isArray(stored.education) && stored.education.length ? stored.education : emptyResume.education,
    }
  } catch {
    return emptyResume
  }
}

export function ResumeBuilderPage() {
  const photoInput = useRef<HTMLInputElement>(null)
  const [template, setTemplate] = useState(() => getResumeTemplate(localStorage.getItem("resume-template")))
  const [palette, setPalette] = useState<ResumePalette>(() => getStoredResumePalette(localStorage.getItem("resume-palette")))
  const [data, setData] = useState<ResumeData>(readResumeData)
  const [skillDraft, setSkillDraft] = useState("")
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [view, setView] = useState<"form" | "preview">("form")
  const showSample = !hasResumeDetails(data)

  useEffect(() => {
    localStorage.setItem("resume-template", template.id)
  }, [template])

  useEffect(() => {
    localStorage.setItem("resume-palette", JSON.stringify(palette))
  }, [palette])

  useEffect(() => {
    try {
      localStorage.setItem("resume-builder-data", JSON.stringify(data))
    } catch (error) {
      console.error("Could not save resume data locally", error)
      setNotice("فضای ذخیره‌سازی مرورگر کافی نیست؛ حجم عکس را کاهش دهید یا آن را حذف کنید.")
    }
  }, [data])

  const completed = useMemo(
    () => [data.fullName, data.email, data.headline, data.summary].filter(Boolean).length,
    [data.email, data.fullName, data.headline, data.summary],
  )

  function updateText(key: keyof ResumeData, value: string) {
    setData((current) => ({ ...current, [key]: value }))
  }

  function addSkill() {
    const skill = skillDraft.trim()
    if (!skill) return
    const skills = splitSkills(data.skills)
    if (skills.some((item) => item.toLocaleLowerCase() === skill.toLocaleLowerCase())) {
      setSkillDraft("")
      return
    }
    updateText("skills", [...skills, skill].join("، "))
    setSkillDraft("")
  }

  function removeSkill(index: number) {
    updateText("skills", splitSkills(data.skills).filter((_, skillIndex) => skillIndex !== index).join("، "))
  }

  function updateWork(index: number, key: keyof WorkItem, value: string | boolean) {
    setData((current) => ({
      ...current,
      work: current.work.map((item, itemIndex) => itemIndex === index ? { ...item, [key]: value } : item),
    }))
  }

  function updateEducation(index: number, key: keyof EducationItem, value: string) {
    setData((current) => ({
      ...current,
      education: current.education.map((item, itemIndex) => itemIndex === index ? { ...item, [key]: value } : item),
    }))
  }

  function selectPhoto(file?: File) {
    if (!file) return
    if (!file.type.startsWith("image/")) {
      setNotice("لطفاً یک فایل تصویری انتخاب کنید.")
      return
    }
    if (file.size > 1024 * 1024) {
      setNotice("حجم عکس باید کمتر از ۱ مگابایت باشد.")
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result !== "string") {
        setNotice("خواندن فایل عکس ناموفق بود.")
        return
      }
      updateText("photo", reader.result)
      setNotice(null)
    }
    reader.onerror = () => setNotice("خواندن فایل عکس ناموفق بود.")
    reader.readAsDataURL(file)
  }

  function polishSummary() {
    if (!data.summary.trim()) {
      setNotice("ابتدا دربارهٔ خودتان یک متن اولیه بنویسید؛ سپس می‌توانید آن را اصلاح کنید.")
      return
    }
    const text = data.summary.trim().replace(/\s+/g, " ").replace(/[.،,]\s*$/, "")
    setData((current) => ({ ...current, summary: `${text}.` }))
    setNotice("متن مرتب شد؛ پیشنهاد خودکار اضافه نکردیم تا اطلاعاتی به رزومه نسبت داده نشود.")
  }

  async function downloadPdf() {
    const resume = document.getElementById("resume-print-area")
    if (!resume || busy || showSample) return
    setBusy(true)
    setNotice(null)
    const snapshot = resume.cloneNode(true) as HTMLElement
    try {
      const { saveResumePdf } = await import("@/lib/resume-pdf")
      const fileName = `${(data.fullName || "resume").replace(/[<>:"/\\|?*]/g, "-")}.pdf`
      await saveResumePdf(snapshot, fileName)
    } catch (error) {
      console.error("Resume PDF export failed", error)
      setNotice("ساخت فایل PDF ناموفق بود. دوباره تلاش کنید.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="resume-builder-page" data-view={view}>
      <div className="page-heading mb-0!">
        <div><h1>رزومه‌ساز هوشمند</h1><p>قالب دلخواه را انتخاب کنید و رزومهٔ حرفه‌ای خود را بسازید.</p></div>
        <div className="heading-actions">
          <Badge variant="secondary">تکمیل {completed} از 4 بخش اصلی</Badge>
          <Button type="button" onClick={() => void downloadPdf()} disabled={busy || showSample}>
            <Download data-icon="inline-start" />{busy ? "در حال ساخت PDF..." : "دانلود PDF"}
          </Button>
        </div>
      </div>
      {notice && <Alert variant={notice.includes("ناموفق") || notice.includes("باید") ? "destructive" : "default"}><AlertDescription>{notice}</AlertDescription></Alert>}

      <div className="resume-view-switch" role="group" aria-label="نمای رزومه‌ساز">
        <Button type="button" size="sm" variant={view === "form" ? "default" : "ghost"}
          aria-pressed={view === "form"} aria-controls="resume-form-pane" onClick={() => setView("form")}>ویرایش رزومه</Button>
        <Button type="button" size="sm" variant={view === "preview" ? "default" : "ghost"}
          aria-pressed={view === "preview"} aria-controls="resume-live-preview" onClick={() => setView("preview")}>پیش‌نمایش رزومه</Button>
      </div>

      <div className="resume-builder-grid">
        <div className="resume-form-pane space-y-4" id="resume-form-pane" role="region" aria-label="فرم رزومه" tabIndex={0}>
          <Section title="انتخاب قالب رزومه">
            <div className="space-y-4">
              <TemplateGallery selected={template} selectedPalette={palette} onSelect={setTemplate} disabled={busy} />
              <PalettePicker selected={palette} onSelect={setPalette} />
            </div>
          </Section>

          <Section title="اطلاعات تماس و عکس">
            <div className="mb-4 flex flex-wrap items-center gap-3">
              {data.photo
                ? <img src={data.photo} alt="پیش‌نمایش عکس رزومه" className="size-16 rounded-full object-cover ring-2 ring-border" />
                : <span className="grid size-16 place-items-center rounded-full border border-dashed text-muted-foreground"><ImagePlus className="size-5" /></span>}
              <div className="flex flex-wrap gap-2">
                <Button type="button" size="sm" variant="outline" onClick={() => photoInput.current?.click()}><ImagePlus data-icon="inline-start" />انتخاب عکس</Button>
                {data.photo && <Button type="button" size="sm" variant="ghost" onClick={() => updateText("photo", "")}>حذف عکس</Button>}
              </div>
              <input ref={photoInput} type="file" accept="image/*" className="sr-only" onChange={(event) => {
                selectPhoto(event.currentTarget.files?.[0])
                event.currentTarget.value = ""
              }} />
              <p className="w-full text-xs text-muted-foreground">اختیاری؛ تصویر واضح با حجم حداکثر ۱ مگابایت.</p>
            </div>
            <FieldGroup className="grid gap-3 sm:grid-cols-2">
              <Field><FieldLabel>نام و نام خانوادگی</FieldLabel><Input value={data.fullName} onChange={(event) => updateText("fullName", event.target.value)} placeholder="مثلاً مریم احمدی" /></Field>
              <Field><FieldLabel>عنوان حرفه‌ای</FieldLabel><Input value={data.headline} onChange={(event) => updateText("headline", event.target.value)} placeholder="مثلاً توسعه‌دهنده فرانت‌اند" /></Field>
              <Field><FieldLabel>ایمیل</FieldLabel><Input type="email" value={data.email} onChange={(event) => updateText("email", event.target.value)} placeholder="name@example.com" /></Field>
              <Field><FieldLabel>تلفن</FieldLabel><Input value={data.phone} onChange={(event) => updateText("phone", event.target.value)} placeholder="۰۹۱۲..." /></Field>
              <Field><FieldLabel>شهر یا محل زندگی</FieldLabel><Input value={data.location} onChange={(event) => updateText("location", event.target.value)} placeholder="تهران" /></Field>
              <Field><FieldLabel>وب‌سایت یا لینک حرفه‌ای</FieldLabel><Input value={data.website} onChange={(event) => updateText("website", event.target.value)} placeholder="linkedin.com/in/..." /></Field>
            </FieldGroup>
          </Section>

          <Section title="خلاصه حرفه‌ای">
            <Field>
              <div className="mb-2 flex items-center justify-between gap-3">
                <FieldLabel>خلاصه کوتاه رزومه</FieldLabel>
                <Button type="button" variant="outline" size="sm" onClick={polishSummary}><Sparkles data-icon="inline-start" />مرتب‌سازی متن</Button>
              </div>
              <Textarea value={data.summary} onChange={(event) => updateText("summary", event.target.value)} rows={5} placeholder="تجربه، تخصص و هدف حرفه‌ای خود را کوتاه بنویسید..." />
              <FieldDescription>فقط اطلاعات واقعی خودتان را بنویسید؛ این ابزار متن تازه‌ای از طرف شما نمی‌سازد.</FieldDescription>
            </Field>
          </Section>

          <Section title="سوابق کاری">
            <div className="space-y-4">
              {data.work.map((item, index) => (
                <Card key={index} size="sm" className="border-border">
                  <CardHeader><CardTitle>سابقه {index + 1}</CardTitle>{data.work.length > 1 && <Button type="button" variant="ghost" size="icon-sm" className="text-destructive" aria-label={`حذف سابقه ${index + 1}`} onClick={() => setData((current) => ({ ...current, work: current.work.filter((_, i) => i !== index) }))}><Trash2 /></Button>}</CardHeader>
                  <CardContent className="space-y-3">
                    <FieldGroup className="grid gap-3 sm:grid-cols-2">
                      <Field><FieldLabel>عنوان شغل</FieldLabel><Input value={item.title} onChange={(event) => updateWork(index, "title", event.target.value)} /></Field>
                      <Field><FieldLabel>نام شرکت</FieldLabel><Input value={item.company} onChange={(event) => updateWork(index, "company", event.target.value)} /></Field>
                      <Field><FieldLabel>از</FieldLabel><Input value={item.start} onChange={(event) => updateWork(index, "start", event.target.value)} placeholder="مثلاً ۱۴۰۱" /></Field>
                      <Field><FieldLabel>تا</FieldLabel><Input value={item.end} disabled={item.current} onChange={(event) => updateWork(index, "end", event.target.value)} placeholder="مثلاً ۱۴۰۳" /></Field>
                    </FieldGroup>
                    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={item.current} onChange={(event) => updateWork(index, "current", event.target.checked)} />همچنان در این شغل مشغول هستم</label>
                    <Field><FieldLabel>شرح دستاوردها و مسئولیت‌ها</FieldLabel><Textarea rows={4} value={item.description} onChange={(event) => updateWork(index, "description", event.target.value)} placeholder="هر مسئولیت را در یک سطر بنویسید..." /></Field>
                  </CardContent>
                </Card>
              ))}
              <Button type="button" variant="outline" onClick={() => setData((current) => ({ ...current, work: [...current.work, { title: "", company: "", start: "", end: "", current: false, description: "" }] }))}><Plus data-icon="inline-start" />افزودن سابقه کاری</Button>
            </div>
          </Section>

          <Section title="تحصیلات و مهارت‌ها">
            <div className="space-y-4">
              {data.education.map((item, index) => (
                <div key={index} className="relative rounded-lg border p-3">
                  {data.education.length > 1 && <Button type="button" variant="ghost" size="icon-sm" className="absolute left-2 top-2 text-destructive" aria-label={`حذف تحصیلات ${index + 1}`} onClick={() => setData((current) => ({ ...current, education: current.education.filter((_, i) => i !== index) }))}><Trash2 /></Button>}
                  <FieldGroup className="grid gap-3 sm:grid-cols-2">
                    <Field><FieldLabel>مقطع</FieldLabel><Input value={item.degree} onChange={(event) => updateEducation(index, "degree", event.target.value)} placeholder="کارشناسی" /></Field>
                    <Field><FieldLabel>رشته</FieldLabel><Input value={item.field} onChange={(event) => updateEducation(index, "field", event.target.value)} placeholder="مدیریت بازرگانی" /></Field>
                    <Field><FieldLabel>دانشگاه یا مؤسسه</FieldLabel><Input value={item.institution} onChange={(event) => updateEducation(index, "institution", event.target.value)} /></Field>
                    <Field><FieldLabel>سال فارغ‌التحصیلی</FieldLabel><Input value={item.year} onChange={(event) => updateEducation(index, "year", event.target.value)} placeholder="۱۴۰۲" /></Field>
                  </FieldGroup>
                </div>
              ))}
              <Button type="button" variant="outline" onClick={() => setData((current) => ({ ...current, education: [...current.education, { degree: "", field: "", institution: "", year: "" }] }))}><Plus data-icon="inline-start" />افزودن تحصیلات</Button>
              <Field>
                <FieldLabel htmlFor="resume-skill-input">مهارت‌ها</FieldLabel>
                <div className="flex flex-wrap gap-2">
                  <Input id="resume-skill-input" value={skillDraft} onChange={(event) => setSkillDraft(event.target.value)}
                    onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); addSkill() } }}
                    placeholder="مثلاً تحلیل داده" />
                  <Button type="button" variant="outline" onClick={addSkill} disabled={!skillDraft.trim()}>
                    <Plus data-icon="inline-start" />افزودن مهارت
                  </Button>
                </div>
                <FieldDescription>هر مهارت را جداگانه اضافه کنید؛ با × می‌توانید آن را حذف کنید.</FieldDescription>
                {splitSkills(data.skills).length > 0
                  ? <ul className="resume-skill-editor-list" aria-label="مهارت‌های افزوده‌شده">
                    {splitSkills(data.skills).map((skill, index) => (
                      <li key={`${skill}-${index}`} className="resume-skill-editor-item">
                        <span>{skill}</span>
                        <button type="button" aria-label={`حذف مهارت ${skill}`} onClick={() => removeSkill(index)}>
                          <X className="size-3.5" aria-hidden="true" />
                        </button>
                      </li>
                    ))}
                  </ul>
                  : <p className="text-xs text-muted-foreground">هنوز مهارتی اضافه نشده است.</p>}
              </Field>
            </div>
          </Section>
        </div>

        <aside id="resume-live-preview" className="resume-preview-pane">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold">{showSample ? "پیش‌نمایش با اطلاعات نمونه" : "پیش‌نمایش زنده"}</h2>
            <Badge variant="outline">{template.name}</Badge>
          </div>
          <ResumePreviewViewport key={template.id}>
            <ResumePreview data={showSample ? sampleResume : data} template={template} palette={palette} />
          </ResumePreviewViewport>
        </aside>
      </div>
    </div>
  )
}
