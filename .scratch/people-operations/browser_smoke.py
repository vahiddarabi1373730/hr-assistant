"""Real API + isolated Postgres browser smoke; localhost, synthetic users only."""

from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

root = Path(__file__).parent
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1100})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    response = page.request.post("http://127.0.0.1:8192/auth/signup", data={
        "email": f"ui-people-{uuid4().hex[:8]}@example.com", "password": "BrowserStrongPass2026!",
        "org_name": "سازمان آزمایشی کارکنان"})
    assert response.ok, response.text()
    page.goto("http://127.0.0.1:8192/people/workflows")
    page.wait_for_load_state("networkidle")
    page.get_by_role("button", name="فرایند جدید", exact=True).click()
    page.get_by_label("نام و نام خانوادگی", exact=True).fill("سارا احمدی")
    page.get_by_label("واحد سازمانی", exact=True).click()
    page.get_by_role("option", name="فناوری", exact=True).click()
    page.get_by_label("عنوان شغلی", exact=True).fill("توسعه‌دهنده")
    page.get_by_label("تاریخ شروع همکاری", exact=True).fill("2026-11-22")
    assert page.get_by_label("تاریخ شروع همکاری", exact=True).get_attribute("type") == "date"
    page.screenshot(path=str(root / "workflow-form-native-date.png"), full_page=True)
    page.get_by_role("button", name="ساخت فرایند و چک‌لیست").click()
    expect(page.get_by_role("heading", name="سارا احمدی", exact=True)).to_be_visible()
    expect(page.get_by_text("۰ از ۵ کار انجام شده", exact=True)).to_be_visible()
    page.get_by_role("button", name="اطلاعات کارمند", exact=True).click()
    expect(page.get_by_label("واحد سازمانی", exact=True)).to_contain_text("فناوری")
    page.get_by_label("واحد سازمانی", exact=True).click()
    page.get_by_role("option", name="مالی", exact=True).click()
    page.get_by_role("button", name="ذخیرهٔ اطلاعات", exact=True).click()
    expect(page.get_by_role("dialog")).not_to_be_visible()
    expect(page.get_by_text("مالی / توسعه‌دهنده", exact=True)).to_be_visible()
    page.screenshot(path=str(root / "workflow-desktop.png"), full_page=True)
    task = "دریافت مدارک و امضای قرارداد"
    page.get_by_role("button", name=f"ویرایش {task}", exact=True).click()
    page.get_by_label("مسئول انجام", exact=True).click()
    page.get_by_role("option").last.click()
    page.get_by_role("button", name="ذخیرهٔ کار", exact=True).click()
    expect(page.get_by_role("dialog")).not_to_be_visible()
    page.get_by_role("button", name=f"انجام {task}", exact=True).click()
    expect(page.get_by_text("۱ از ۵ کار انجام شده", exact=True)).to_be_visible()
    page.get_by_role("button", name="افزودن کار", exact=True).click()
    page.get_by_label("عنوان کار", exact=True).fill("آموزش امنیت اطلاعات")
    page.get_by_label("مهلت انجام", exact=True).fill("2026-11-24")
    page.get_by_role("button", name="ذخیرهٔ کار", exact=True).click()
    expect(page.get_by_text("۱ از ۶ کار انجام شده", exact=True)).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    page.screenshot(path=str(root / "workflow-mobile.png"), full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Workflow overflows mobile"
    page.goto("http://127.0.0.1:8192/people/requests")
    page.get_by_role("button", name="درخواست جدید", exact=True).click()
    page.get_by_label("موضوع", exact=True).fill("گواهی اشتغال برای بانک")
    page.get_by_label("شرح درخواست", exact=True).fill("لطفاً عنوان شغلی و تاریخ شروع همکاری درج شود.")
    page.get_by_role("button", name="ثبت درخواست", exact=True).click()
    expect(page.get_by_role("heading", name="گواهی اشتغال برای بانک", exact=True)).to_be_visible()
    page.get_by_label("پیام برای پیگیری", exact=True).fill("نام شعبه: مرکزی")
    page.get_by_role("button", name="ارسال پیام", exact=True).click()
    expect(page.get_by_text("نام شعبه: مرکزی", exact=True)).to_be_visible()
    page.screenshot(path=str(root / "request-mobile.png"), full_page=True)
    overflow = page.evaluate("""() => [...document.querySelectorAll('body *')].map(e=>({tag:e.tagName, cls:e.className, x:e.getBoundingClientRect().x, right:e.getBoundingClientRect().right, width:e.getBoundingClientRect().width})).filter(e=>e.right>innerWidth+1 || (e.x < -1 && e.width>0))""")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), str(overflow)
    page.set_viewport_size({"width": 1440, "height": 1100})
    page.screenshot(path=str(root / "request-desktop.png"), full_page=True)
    page.get_by_role("button", name="لغو درخواست", exact=True).click()
    page.get_by_role("button", name="تأیید و ثبت", exact=True).click()
    expect(page.get_by_role("dialog")).not_to_be_visible()
    expect(page.get_by_text("لغوشده", exact=True).first).to_be_visible()
    page.get_by_role("button", name="اعلان‌ها؛", exact=False).click()
    page.get_by_role("button", name="مشاهدهٔ جزئیات", exact=True).first.click()
    expect(page.get_by_role("heading", name="سارا احمدی", exact=True)).to_be_visible()
    assert not errors, errors
    browser.close()
    print("Browser smoke passed: workflow create/edit/complete task/add task; request create/comment/cancel; 390px and 1440px, no page errors.")
