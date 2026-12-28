import { expect, test } from "@playwright/test";

test("trace list to waterfall to span detail", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "See why the agent got it wrong" })).toBeVisible();
  const firstTrace = page.locator(".trace-row").first();
  await expect(firstTrace).toBeVisible();
  await firstTrace.click();
  await expect(page.getByRole("heading", { name: "Waterfall" })).toBeVisible();
  const span = page.locator(".wf-row").nth(1);
  await span.click();
  await expect(page.getByRole("heading", { name: "Span detail" })).toBeVisible();
  await expect(page.locator(".detail")).toContainText("Kind");
});
