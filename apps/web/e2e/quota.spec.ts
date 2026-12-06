import { expect, test } from "@playwright/test";

test("free quota is visible on learn, tutor, voice, and pricing pages", async ({ page }) => {
  for (const path of ["/learn", "/tutor", "/voice", "/pricing"]) {
    await page.goto(path);
    const meter = page.getByTestId("quota-meter");
    await expect(meter).toBeVisible();
    await expect(meter).toContainText("今日课程 0/1");
    await expect(meter).toContainText("AI 剩余 180 秒");
  }
});
