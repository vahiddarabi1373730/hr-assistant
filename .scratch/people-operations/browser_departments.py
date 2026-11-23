"""Department CRUD in a real browser against the isolated hr_test database."""

from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8192"
ROOT = Path(__file__).parent

with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    response = page.request.post(f"{BASE}/auth/signup", data={
        "email": f"departments-{uuid4().hex[:8]}@example.com", "password": "BrowserPass2026!",
        "org_name": "سازمان آزمایشی واحدها"})
    assert response.ok, response.text()
    page.goto(f"{BASE}/people/workflows")
    page.wait_for_load_state("networkidle")
    page.get_by_role("link", name="واحدهای سازمانی", exact=True).click()
    expect(page.get_by_role("heading", name="واحدهای سازمانی", exact=True)).to_be_visible()
    page.get_by_role("button", name="واحد جدید", exact=True).click()
    page.get_by_label("نام واحد سازمانی", exact=True).fill("پژوهش و توسعه")
    page.get_by_role("button", name="ایجاد واحد", exact=True).click()
    expect(page.get_by_role("dialog")).not_to_be_visible()
    page.get_by_role("button", name="ویرایش پژوهش و توسعه", exact=True).click()
    page.get_by_label("نام واحد سازمانی", exact=True).fill("تحقیق و توسعه")
    page.get_by_role("button", name="ذخیرهٔ تغییرات", exact=True).click()
    expect(page.get_by_role("dialog")).not_to_be_visible()
    expect(page.get_by_role("cell", name="تحقیق و توسعه", exact=True)).to_be_visible()
    # Renaming an occupied unit must update its employee references.
    response = page.request.post(f"{BASE}/api/people/employees", data={
        "full_name": "سارا احمدی", "department": "IT"})
    assert response.ok, response.text()
    employee_id = response.json()["id"]
    page.get_by_role("button", name="تازه‌سازی", exact=True).click()
    page.get_by_role("button", name="ویرایش IT", exact=True).click()
    page.get_by_label("نام واحد سازمانی", exact=True).fill("فناوری اطلاعات")
    page.get_by_role("button", name="ذخیرهٔ تغییرات", exact=True).click()
    expect(page.get_by_role("dialog")).not_to_be_visible()
    employees = page.request.get(f"{BASE}/api/people/employees").json()["items"]
    assert employees[0]["department"] == "فناوری اطلاعات"
    page.get_by_role("button", name="حذف فناوری اطلاعات", exact=True).click()
    expect(page.get_by_role("button", name="حذف واحد", exact=True)).to_be_disabled()
    expect(page.get_by_text("ابتدا واحد سازمانی آن‌ها را تغییر دهید.", exact=False)).to_be_visible()
    page.get_by_role("button", name="انصراف", exact=True).click()
    page.screenshot(path=str(ROOT / "departments-desktop.png"), full_page=True)
    page.set_viewport_size({"width": 390, "height": 844})
    page.screenshot(path=str(ROOT / "departments-mobile.png"), full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="حذف تحقیق و توسعه", exact=True).click()
    page.get_by_role("button", name="حذف واحد", exact=True).click()
    expect(page.get_by_role("dialog")).not_to_be_visible()
    expect(page.get_by_role("cell", name="تحقیق و توسعه", exact=True)).not_to_be_visible()
    assert not errors, errors
    browser.close()
    print("Department browser CRUD passed: menu, create, rename, employee cascade, occupied-unit refusal, delete; desktop/mobile.")
