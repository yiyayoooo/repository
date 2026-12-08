import { expect, test } from "@playwright/test";

test("mock checkout activates a subscription and account can cancel it", async ({ page }) => {
  const email = `billing-${Date.now()}-${Math.random().toString(16).slice(2)}@yiyayo.app`;
  const password = "password123";

  await page.goto("/login");
  await expect(page.getByTestId("auth-logout")).toBeVisible();
  await page.getByTestId("auth-logout").click();
  await page.getByTestId("auth-name").fill("订阅用户");
  await page.getByTestId("auth-email").fill(email);
  await page.getByTestId("auth-password").fill(password);
  await page.getByTestId("auth-submit").click();
  await expect(page.getByTestId("auth-current-user")).toHaveText("订阅用户");

  await page.goto("/pricing");
  await page.getByRole("button", { name: "选择 Plus" }).click();
  await expect(page).toHaveURL(/\/billing\/checkout\/cs_/);
  await page.getByRole("button", { name: "确认开通（演示环境）" }).click();
  await expect(page.getByText("订阅已开通")).toBeVisible();

  await page.getByRole("link", { name: "查看订阅" }).click();
  const panel = page.getByTestId("billing-panel");
  await expect(panel).toBeVisible();
  await expect(panel).toContainText("进阶");
  await expect(panel).toContainText("生效中");

  await panel.getByRole("button", { name: "取消续订" }).click();
  await expect(panel).toContainText("已取消续订");
  await panel.getByRole("button", { name: "恢复续订" }).click();
  await expect(panel).toContainText("已恢复续订");
});
