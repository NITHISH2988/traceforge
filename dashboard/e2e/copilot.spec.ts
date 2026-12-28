import { expect, test } from "@playwright/test";
import { openConsole, watchCsp } from "./helpers";

test("runbook citation, copilot answer, scroll, and CSP", async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  const watch = await watchCsp(page);
  await openConsole(page);
  await page.locator(".trace-row").first().click();
  await page.getByRole("button", { name: "Ask copilot" }).click();
  await expect(page.locator(".assistant-body").last()).not.toHaveText("", { timeout: 15000 });
  await expect(page.locator(".citations")).toContainText("Order-status chaos service runbook", { timeout: 15000 });

  const scroll = page.getByTestId("copilot-scroll");
  const metrics = await scroll.evaluate((node) => ({
    scrollHeight: node.scrollHeight,
    clientHeight: node.clientHeight,
    overflowY: getComputedStyle(node).overflowY,
  }));
  expect(metrics.overflowY === "auto" || metrics.overflowY === "scroll").toBe(true);
  expect(metrics.scrollHeight).toBeGreaterThanOrEqual(metrics.clientHeight);
  await scroll.evaluate((node) => {
    node.scrollTop = node.scrollHeight;
  });
  await expect(page.locator(".citations")).toBeVisible();

  const csp = await page.evaluate(() => (window as unknown as { __csp?: string[] }).__csp ?? []);
  watch.violations.push(...csp);
  expect(watch.violations, watch.violations.join("\n")).toEqual([]);
  expect(watch.consoleErrors.filter((line) => /Content Security Policy|CSP|uncaught/i.test(line))).toEqual([]);
});
