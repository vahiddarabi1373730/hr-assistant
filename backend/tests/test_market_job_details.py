"""Preserve source-provided job details through parsing and storage."""

import json

from app.job_crawler import JOBINJA_DETAILS_VERSION, parse_job

from .test_ingest_api import signup
from .test_market_jobs import save_public_ads


def test_jobinja_preserves_source_headings_lists_and_fields():
    details = {
        "@type": "JobPosting",
        "title": "Engineer",
        "description": (
            "<div><strong>درباره ما<br></strong></div>"
            "<p>شرکت نرم‌افزاری هستیم.</p>"
            "<h3>Tech Stack</h3><ul><li>Python</li><li>Angular</li></ul>"
        ),
    }
    markup = f'<script type="application/ld+json">{json.dumps(details)}</script>'
    markup += """
        <ul class="c-infoBox">
          <li><span class="c-infoBox__itemTitle">نوع همکاری</span>
              <span class="tags"><span>تمام وقت</span></span></li>
          <li><span class="c-infoBox__itemTitle">مهارت‌های مورد نیاز</span>
              <span class="tags"><span>Python</span><span>Angular</span></span></li>
          <li><span class="c-infoBox__itemTitle">حداقل مدرک تحصیلی</span>
              <span class="tags"><span>کارشناسی</span></span></li>
        </ul>
    """
    ad = parse_job(markup.encode(), "jobinja", "https://jobinja.ir/companies/example/jobs/abc")
    assert ad
    assert {
        "## درباره ما",
        "شرکت نرم‌افزاری هستیم.",
        "## Tech Stack",
        "- Python",
        "- Angular",
    } <= set(ad["description"].splitlines())
    assert ad["details"] == {
        "position": [{"label": "نوع همکاری", "values": ["تمام وقت"]}],
        "highlights": [{"label": "مهارت‌های مورد نیاز", "values": ["Python", "Angular"]}],
        "qualifications": [{"label": "حداقل مدرک تحصیلی", "values": ["کارشناسی"]}],
        "version": JOBINJA_DETAILS_VERSION,
    }


def test_jobinja_reads_visible_description_and_company_profile():
    markup = """
        <script type="application/ld+json">
          {"@type":"JobPosting", "title":"Engineer", "description":"Short search summary"}
        </script>
        <section class="c-jobView">
          <h4 class="o-box__title">شرح موقعیت شغلی</h4>
          <div class="o-box__text s-jobDesc">
            <strong>شرایط احراز:</strong><br>
            -تسلط به Angular<br>
            · آشنایی با Redis
            <div><a class="no-desc-display">ثبت آگهی استخدام در جابینجا</a></div>
          </div>
          <h4 class="o-box__title">معرفی شرکت</h4>
          <div class="o-box__text">فعالیت در حوزهٔ تحلیل داده</div>
          <ul class="c-infoBox">
            <li><h4 class="c-infoBox__itemTitle">حداقل سابقه کار</h4>
                <div class="tags"><span>سه تا شش سال</span></div></li>
          </ul>
        </section>
        <ul class="c-infoBox">
          <li><h4 class="c-infoBox__itemTitle">حداقل سابقه کار</h4>
              <div class="tags"><span>مرتبط با آگهی دیگر</span></div></li>
        </ul>
    """
    ad = parse_job(markup.encode(), "jobinja", "https://jobinja.ir/companies/example/jobs/abc")
    assert ad
    assert list(filter(None, ad["description"].splitlines())) == [
        "## شرایط احراز:",
        "- تسلط به Angular",
        "- آشنایی با Redis",
        "## معرفی شرکت",
        "فعالیت در حوزهٔ تحلیل داده",
    ]
    assert ad["details"]["highlights"] == [
        {"label": "حداقل سابقه کار", "values": ["سه تا شش سال"]},
    ]


async def test_jobvision_qualifications_are_saved_and_returned(api_client, app_session_factory):
    detail = {
        "title": "Full Stack Developer",
        "description": (
            "<p>About the Role</p><p>Build meaningful products.</p>"
            "<p><strong>Must-Haves:</strong></p><ol><li>Angular</li><li>Laravel</li></ol>"
        ),
        "requiredRelatedExperienceYears": 3,
        "requiredAgeMin": 20,
        "gender": {"titleFa": "تفاوتی ندارد"},
        "languageRequirements": [
            {"language": {"titleFa": "انگلیسی"}, "skill": {"titleFa": "پیشرفته ۹۰٪"}}
        ],
        "softwareRequirements": [
            {"software": {"titleEn": "Angular"}, "skill": {"titleFa": "متوسط"}}
        ],
    }
    state = json.dumps({"/JobPost/Detail?id=456": {"b": detail}})
    markup = f"""<script id="ng-state" type="application/json">{state}</script>
        <script type="application/ld+json">
          {{"@type":"JobPosting", "title":"Full Stack Developer",
            "description":"Short search summary"}}
        </script>"""
    ad = parse_job(markup.encode(), "jobvision", "https://jobvision.ir/jobs/456")
    assert ad
    await signup(api_client, "details@example.com", "Job details")
    path = "/api/market-jobs"
    await save_public_ads(api_client, app_session_factory, [ad])
    item = (await api_client.get(path, params={"search": "Angular"})).json()["items"][0]
    assert "Short search summary" not in item["description"]
    assert item["details"]["qualifications"] == [
        {"label": "سن", "values": ["از 20 سال"]},
        {"label": "جنسیت", "values": ["تفاوتی ندارد"]},
        {"label": "زبان", "values": ["انگلیسی · پیشرفته ۹۰٪"]},
        {"label": "نرم‌افزارها", "values": ["Angular · متوسط"]},
    ]
    assert item["details"]["highlights"] == [{"label": "سابقهٔ کار مرتبط", "values": ["3 سال"]}]
    assert {"1. Angular", "2. Laravel"} <= set(item["description"].splitlines())
