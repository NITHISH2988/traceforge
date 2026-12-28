import { expect, type Page } from "@playwright/test";

export async function openConsole(page: Page): Promise<void> {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Observability console" })).toBeVisible();
  await expect(page.locator(".trace-row").first()).toBeVisible();
}

export async function watchCsp(page: Page): Promise<{ violations: string[]; consoleErrors: string[] }> {
  const violations: string[] = [];
  const consoleErrors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (event) => {
      const bucket = ((window as unknown as { __csp?: string[] }).__csp ??= []);
      bucket.push(`${event.violatedDirective} ${event.blockedURI}`);
    });
  });
  return { violations, consoleErrors };
}
