import { expect, test } from "@playwright/test";
import { openConsole } from "./helpers";

test("3-pane layout, theme toggle, and outcome filters", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await openConsole(page);
  await expect(page.getByRole("heading", { name: "Trace stream" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Waterfall" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "AI copilot" })).toBeVisible();

  await page.getByRole("button", { name: "Light theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.getByRole("button", { name: "Dark theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");

  const allCount = await page.locator(".trace-row").count();
  expect(allCount).toBeGreaterThan(0);

  for (const filter of ["PASSED", "RECOVERED", "FAILED"] as const) {
    await page.getByRole("button", { name: filter, exact: true }).click();
    const rows = page.locator(".trace-row");
    const count = await rows.count();
    if (count === 0) {
      await expect(page.getByText(/No matching runs|No traces yet/)).toBeVisible();
      continue;
    }
    for (let index = 0; index < Math.min(count, 5); index += 1) {
      await expect(rows.nth(index).locator(".pill")).toHaveText(filter);
    }
  }

  await page.getByRole("button", { name: "ALL", exact: true }).click();
  await expect(page.locator(".trace-row")).toHaveCount(allCount);
});
