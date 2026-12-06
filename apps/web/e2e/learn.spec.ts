import { expect, test } from "@playwright/test";

test("guest can open a lesson, answer every activity, and finish it", async ({ page }) => {
  await page.goto("/learn");

  const lessonCard = page.getByTestId("lesson-card-kaoyan-1");
  await expect(lessonCard).toBeVisible();
  await lessonCard.click();

  await expect(page).toHaveURL(/\/learn\/kaoyan-1$/);
  await expect(page.getByTestId("activity-prompt")).toBeVisible();

  // Activity 1: choice (kaoyan-1 answer index 0).
  await page.getByTestId("choice-option-0").click();
  await page.getByTestId("check-answer").click();
  await expect(page.getByTestId("answer-feedback")).toBeVisible();
  await page.getByTestId("next-activity").click();

  // Activity 2: order. The seed data lists the items in the correct order.
  const orderPool = page.getByTestId("order-pool");
  for (const item of [
    "The report",
    "shows",
    "a sharp decline",
    "that the committee released yesterday",
  ]) {
    await orderPool.getByRole("button", { name: item, exact: true }).click();
  }
  await page.getByTestId("check-answer").click();
  await expect(page.getByTestId("answer-feedback")).toBeVisible();
  await page.getByTestId("next-activity").click();

  // Activity 3: fill.
  await page.getByTestId("fill-input").fill("suggests");
  await page.getByTestId("check-answer").click();
  await expect(page.getByTestId("answer-feedback")).toBeVisible();
  await page.getByTestId("next-activity").click();

  await expect(page.getByTestId("lesson-complete")).toBeVisible();
  await expect(page.getByTestId("lesson-score")).toHaveText("100");
  await expect(page.getByTestId("xp-earned")).toContainText("XP");
  await expect(page.getByTestId("streak-earned")).toContainText("天");
});
