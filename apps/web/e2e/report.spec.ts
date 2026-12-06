import { expect, test } from "@playwright/test";

test("weekly report renders an empty state and downloads a PNG share card", async ({ page }) => {
  await page.goto("/report");

  await expect(page.getByTestId("report-page")).toBeVisible();
  await expect(page.getByText("本周还没有学习记录")).toBeVisible();
  await expect(page.getByText("最近 7 天还没有学习记录")).toBeVisible();

  const canvas = page.getByTestId("report-share-card");
  await expect(canvas).toBeVisible();
  const size = await canvas.evaluate((element: HTMLCanvasElement) => ({
    width: element.width,
    height: element.height,
    png: element.toDataURL("image/png").startsWith("data:image/png"),
  }));
  expect(size).toEqual({ width: 1080, height: 1350, png: true });

  const downloadPromise = page.waitForEvent("download");
  await page.getByTestId("report-download").click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/^yiyayo-weekly-\d{4}-\d{2}-\d{2}\.png$/);
});
