import { expect, test } from "@playwright/test";
import { openConsole } from "./helpers";

test("counterfactual replay shows a before and after diff", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await openConsole(page);
  await page.getByRole("button", { name: "FAILED", exact: true }).click();
  await page.locator(".trace-row").first().click();
  await page.getByRole("button", { name: "Apply Suggested Fix & Replay" }).click();
  const diff = page.getByTestId("replay-diff");
  await expect(diff).toBeVisible({ timeout: 20000 });
  await expect(diff).toContainText("Before");
  await expect(diff).toContainText("After");
  await expect(diff).toContainText("does not rewind");

  const scroll = page.getByTestId("copilot-scroll");
  await scroll.evaluate((node) => {
    node.scrollTop = node.scrollHeight;
  });
  const clipped = await diff.evaluate((node) => {
    const region = document.querySelector("[data-testid=copilot-scroll]");
    if (!region) return true;
    const box = node.getBoundingClientRect();
    const parent = region.getBoundingClientRect();
    return box.bottom > parent.bottom + 1 && region.scrollHeight <= region.clientHeight;
  });
  expect(clipped).toBe(false);
});
