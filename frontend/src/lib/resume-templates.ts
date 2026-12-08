export const resumeTemplates = [
  {
    id: "modern",
    name: "زمردی دوستونه",
    description: "ستون مهارت‌ها و تحصیلات در کنار سوابق کاری",
    sourceUrl: "https://www.canva.com/templates/EAHGcX9MJ58-white-and-brown-modern-professional-cv-resume/",
  },
  {
    id: "minimal",
    name: "خط زمانی مینیمال",
    description: "نام وسط‌چین و سوابق کاری به شکل خط زمانی",
    sourceUrl: "https://www.canva.com/templates/EAFqM-si0PA-black-and-white-simple-minimalist-real-estate-resume/",
  },
  {
    id: "creative",
    name: "خلاقانه نامتقارن",
    description: "خلاصه در بالا و ستون‌های نامتقارن برای سوابق و مهارت‌ها",
    sourceUrl: "https://www.canva.com/templates/EAFGTvvkUdo-grey-white-modern-graphic-designer-resume/",
  },
  {
    id: "blue",
    name: "مدیرانه با ستون کناری",
    description: "سربرگ پررنگ و ستون کناری در سمت مقابل سوابق",
    sourceUrl: "https://www.canva.com/templates/EAFzfwx_Qik-blue-simple-professional-cv-resume/",
  },
  {
    id: "sunset",
    name: "مرکزی دو‌بخشی",
    description: "سربرگ مرکزی با تحصیلات و مهارت‌ها در دو ستون پایین صفحه",
    sourceUrl: "https://www.canva.com/templates/EAGf_YyG7Ow-red-black-bold-graphic-designer-resume/",
  },
  {
    id: "botanical",
    name: "نوار پایینی",
    description: "مهارت‌ها و تحصیلات در نوار پهن پایین رزومه",
    sourceUrl: "https://www.canva.com/templates/EAFKBC6OMtE-green-grey-color-blocks-copy-editor-cv/",
  },
  {
    id: "editorial",
    name: "سربرگ تحریریه‌ای",
    description: "نام و اطلاعات تماس کنار هم با ستون مشخصات مستقل",
    sourceUrl: "https://www.canva.com/templates/EAE55pQxDl8-white-gold-elegant-minimalist-data-analyst-resume-cv-a4-printable/",
  },
  {
    id: "compact",
    name: "شبکهٔ فشرده",
    description: "چیدمان متراکم دو ستونه برای رزومه‌های پرمحتوا",
    sourceUrl: "https://www.canva.com/templates/EAFn042c6Vk-black-and-white-corporate-resume/",
  },
  {
    id: "portfolio",
    name: "نمونه‌کار تصویری",
    description: "سربرگ تصویری و کارت‌های جدا برای سوابق و تحصیلات",
    sourceUrl: "https://www.canva.com/templates/EAFR7mKO3IU-black-and-white-simple-visual-artist-resume/",
  },
  {
    id: "classic",
    name: "کلاسیک رسمی",
    description: "تک‌ستونهٔ رسمی با تاریخ‌های هم‌تراز و تیترهای خط‌دار",
    sourceUrl: "https://www.canva.com/templates/EAG7KFyifQk-simple-professional-accounting-executive-cv-resume/",
  },
] as const

export type ResumeTemplate = (typeof resumeTemplates)[number]

export function getResumeTemplate(id: string | null): ResumeTemplate {
  return resumeTemplates.find((template) => template.id === id) ?? resumeTemplates[0]
}

export type ResumePalette = { id: string; name: string; primary: string; secondary: string }

export const resumePalettes: ResumePalette[] = [
  { id: "lagoon", name: "تالابی", primary: "#087d82", secondary: "#e1844f" },
  { id: "cobalt", name: "آبی و کهربایی", primary: "#2867a6", secondary: "#efbd4f" },
  { id: "coral", name: "مرجانی", primary: "#bd514a", secondary: "#e7a14b" },
  { id: "botanical", name: "گیاهی", primary: "#557c38", secondary: "#d5b94d" },
  { id: "graphite", name: "زغالی و طلایی", primary: "#44505a", secondary: "#d0a44c" },
  { id: "berry", name: "زرشکی و فیروزه‌ای", primary: "#a6425c", secondary: "#15807a" },
]

export function getResumePalette(id: string | null): ResumePalette {
  return resumePalettes.find((palette) => palette.id === id) ?? resumePalettes[0]
}

export function getStoredResumePalette(saved: string | null): ResumePalette {
  if (!saved) return getResumePalette(null)
  try {
    const stored: unknown = JSON.parse(saved)
    if (typeof stored === "string") return getResumePalette(stored)
    if (stored && typeof stored === "object") {
      const palette = stored as Partial<ResumePalette>
      if (palette.id === "custom" && /^#[\da-f]{6}$/i.test(palette.primary || "") && /^#[\da-f]{6}$/i.test(palette.secondary || "")) {
        return { id: "custom", name: "سفارشی", primary: palette.primary!, secondary: palette.secondary! }
      }
      if (typeof palette.id === "string") return getResumePalette(palette.id)
    }
  } catch {
    return getResumePalette(saved)
  }
  return getResumePalette(null)
}
