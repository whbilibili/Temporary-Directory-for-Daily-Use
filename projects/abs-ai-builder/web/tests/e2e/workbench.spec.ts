import { expect, test, type Page } from "@playwright/test";

async function login(page: Page, path = "/") {
  await page.goto(path);
  const code = page.getByLabel("访问口令");
  await expect(code).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(code).toBeFocused();
  await code.fill("browser-fixture-access");
  await code.press("Enter");
  await expect(page.getByRole("heading", { name: "应用搭建工作台" })).toBeVisible();
}

test("creates and restores a real persisted local session at mobile width", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 850 });
  await login(page);
  await page.getByRole("button", { name: "新建对话" }).click();
  await expect(page.getByText("会话已创建，暂无消息。")).toBeVisible();
  await expect(page).toHaveURL(/session=[a-f0-9-]{36}/);
  await page.reload();
  await expect(page.getByText("会话已创建，暂无消息。")).toBeVisible();
  expect(await page.locator("html").evaluate((html) => html.scrollWidth)).toBe(375);
});

test("shows live database projections for versions and a paused run in offline mode", async ({ page }) => {
  await login(page, "/?session=8dd2dbb3-abc1-46c6-8320-033578d0cc7e");
  await page.getByText("与 V1 的差异").click();
  await expect(page.getByText(/新增\s*客户来源/)).toBeVisible();
  await expect(page.getByText("V2 · 已暂停")).toBeVisible();
  await page.reload();
  await expect(page.getByText(/^确认目标：浏览器测试 Base/)).toBeVisible();
  await expect(page.getByText(/HTTP 403.*browser-fixture-403/)).toBeVisible();
  await page.getByText("运行记录与已核验资源").click();
  await expect(page.getByText("m_browser_customer", { exact: true })).toBeVisible();
  await expect(page.getByText(/系统主键 · 不计入新建数量/)).toBeVisible();
  await expect(page.getByText(/已核验 1 张表、1 个字段、0 条关联/)).toBeVisible();
  await page.getByRole("button", { name: "继续搭建" }).click();
  await expect(page.getByText("V2 · 等待执行")).toBeVisible();
  await page.getByRole("combobox", { name: "方案版本" }).selectOption("1");
  await page.getByText("Markdown 预览").click();
  await expect(page.getByText(/方案版本 V1/)).toBeVisible();
  await expect(page.getByRole("button", { name: "确认搭建" })).toHaveCount(0);
  await page.getByRole("combobox", { name: "方案版本" }).selectOption("2");
  await page.getByRole("button", { name: "确认搭建" }).click();
  await expect(page.getByRole("dialog").getByText("当前没有已验证可读的 NocoDB 测试目标。")).toBeVisible();
  await expect(page.getByRole("button", { name: "确认并提交" })).toBeDisabled();
});

