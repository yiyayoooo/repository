import { expect, test } from "@playwright/test";

test("voice page falls back to browser speech when server ASR is not configured", async ({ page }) => {
  // Headless Chromium has no Web Speech API. Stub the constructor so the UI
  // exercises its browser-recognition fallback without a real microphone.
  await page.addInitScript(() => {
    class FakeRecognition {
      lang = "";
      interimResults = false;
      maxAlternatives = 1;
      onresult = null;
      onend = null;
      onerror = null;

      start() {}
      stop() {
        this.onend?.();
      }
      abort() {}
    }

    Object.defineProperty(window, "SpeechRecognition", { value: FakeRecognition, configurable: true });
    Object.defineProperty(window, "webkitSpeechRecognition", { value: FakeRecognition, configurable: true });
  });

  await page.goto("/voice");

  await expect(page.getByTestId("voice-page")).toBeVisible();
  await expect(page.getByTestId("voice-asr-status")).toHaveText(/浏览器/);
  await expect(page.getByTestId("voice-tts-status")).toHaveText(/浏览器/);

  const recordButton = page.getByTestId("voice-record");
  await expect(recordButton).toBeDisabled();
  await expect(recordButton).toHaveAttribute("title", "服务端 ASR 未配置");

  const browserButton = page.getByTestId("voice-browser-asr");
  await expect(browserButton).toBeVisible();
  await browserButton.click();
  await expect(browserButton).toHaveText("■");

  await expect(page.getByTestId("voice-notice")).toHaveCount(0);

  // No LiveKit credentials in the E2E API, so the realtime token endpoint
  // returns 503 and the page must fall back to the recording upload flow.
  await page.getByTestId("voice-realtime-start").click();
  await expect(page.getByTestId("voice-realtime-status")).toHaveText("实时：已断开");
  await expect(page.getByTestId("voice-notice")).toContainText("已回到录音上传模式");
  await expect(page.getByTestId("voice-record")).toBeDisabled();
});
