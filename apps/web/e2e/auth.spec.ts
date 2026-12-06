import { expect, test } from "@playwright/test";

test("register, log out, log back in, then open the account page", async ({ page }) => {
  const email = `e2e-${Date.now()}-${Math.random().toString(16).slice(2)}@yiyayo.app`;
  const password = "password123";
  const name = "E2E 用户";

  await page.goto("/login");

  // The login page starts in guest mode when there is no token. Leave guest
  // mode first so the register form is available.
  await expect(page.getByTestId("auth-logout")).toBeVisible();
  await page.getByTestId("auth-logout").click();
  await expect(page.getByTestId("auth-submit")).toBeVisible();

  await page.getByTestId("auth-name").fill(name);
  await page.getByTestId("auth-email").fill(email);
  await page.getByTestId("auth-password").fill(password);
  await page.getByTestId("auth-submit").click();
  await expect(page.getByTestId("auth-current-user")).toHaveText(name);

  await page.getByTestId("auth-logout").click();
  await expect(page.getByTestId("auth-submit")).toBeVisible();

  await page.getByTestId("auth-tab-login").click();
  await page.getByTestId("auth-email").fill(email);
  await page.getByTestId("auth-password").fill(password);
  await page.getByTestId("auth-submit").click();
  await expect(page.getByTestId("auth-current-user")).toHaveText(name);

  await page.goto("/account");
  await expect(page.getByTestId("account-page")).toBeVisible();
  await expect(page.getByTestId("account-email")).toHaveText(email);
});
