import { expect, test } from "@playwright/test";
import { openConsole } from "./helpers";

test("instant root-cause card, waterfall, and inspector tabs", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await openConsole(page);
  await page.getByRole("button", { name: "FAILED", exact: true }).click();
  await page.locator(".trace-row").first().click();

  const card = page.getByTestId("root-cause-card");
  await expect(card).toBeVisible();
  const measured = await page.evaluate(() => {
    const started = performance.now();
    const node = document.querySelector("[data-testid=root-cause-card]");
    const elapsed = performance.now() - started;
    return { present: Boolean(node), elapsed };
  });
  expect(measured.present).toBe(true);
  const triageText = await card.innerText();
  const match = triageText.match(/Triage\s+([0-9.]+)\s+ms/);
  expect(match).toBeTruthy();
  expect(Number(match?.[1])).toBeLessThan(5);
  expect(measured.elapsed).toBeLessThan(5);

  await expect(page.locator(".wf-row").first()).toBeVisible();
  await page.locator(".wf-row").nth(1).click();
  const inspector = page.getByTestId("span-inspector");
  await expect(inspector).toBeVisible();
  const box = await inspector.boundingBox();
  expect(box).toBeTruthy();
  expect((box?.y ?? 9999) + 24).toBeLessThan(1080);

  await page.getByRole("tab", { name: "output" }).click();
  await expect(page.getByRole("tab", { name: "output" })).toHaveAttribute("aria-selected", "true");
  await page.getByRole("tab", { name: "attributes" }).click();
  await expect(page.getByRole("tab", { name: "attributes" })).toHaveAttribute("aria-selected", "true");
  await page.getByRole("tab", { name: "input" }).click();
  await expect(inspector.locator("pre")).toBeVisible();
});
