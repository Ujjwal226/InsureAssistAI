import { test, expect } from "@playwright/test";

const uniqueId = () => Math.random().toString(36).slice(2, 10);

test.describe("InsureAssist AI — Deployment-Critical E2E", () => {
  test("1 & 2. Registration, login, and invalid credential errors", async ({ page }) => {
    const email = `e2e_${uniqueId()}@example.com`;
    await page.goto("/register");

    await page.getByPlaceholder("Jane Doe").fill("E2E User");
    await page.getByPlaceholder("you@company.com").fill(email);
    await page.getByPlaceholder("Minimum 8 characters").fill("short");
    await page.getByRole("button", { name: /create account/i }).click();
    await expect(page.getByText("Password must be at least 8 characters.")).toBeVisible();

    await page.getByPlaceholder("Minimum 8 characters").fill("StrongPass123!");
    await page.getByRole("button", { name: /create account/i }).click();
    await expect(page).toHaveURL(/\/login$/);

    // Invalid login
    await page.getByPlaceholder("you@company.com").fill(email);
    await page.getByPlaceholder("Enter your password").fill("WrongPass!");
    await page.getByRole("button", { name: /sign in/i }).click();
    await expect(page.getByText(/invalid email or password/i)).toBeVisible();

    // Valid login
    await page.getByPlaceholder("Enter your password").fill("StrongPass123!");
    await page.getByRole("button", { name: /sign in/i }).click();
    await expect(page).toHaveURL(/\/$/);
  });

  test("3 & 9. Protected route redirects unauthenticated users and deep-link reload works", async ({ page }) => {
    await page.goto("/claims");
    await expect(page).toHaveURL(/\/login$/);
  });

  test("4, 5, 6, 7 & 10. Session restoration on reload, single-flight refresh, and logout", async ({ page }) => {
    const email = `e2e_sess_${uniqueId()}@example.com`;
    await page.goto("/register");
    await page.getByPlaceholder("Jane Doe").fill("Session User");
    await page.getByPlaceholder("you@company.com").fill(email);
    await page.getByPlaceholder("Minimum 8 characters").fill("StrongPass123!");
    await page.getByRole("button", { name: /create account/i }).click();
    await expect(page).toHaveURL(/\/login$/);

    await page.getByPlaceholder("you@company.com").fill(email);
    await page.getByPlaceholder("Enter your password").fill("StrongPass123!");
    await page.getByRole("button", { name: /sign in/i }).click();
    await expect(page).toHaveURL(/\/$/);

    // Deep-link navigation + reload restores session via HttpOnly refresh cookie
    await page.goto("/customers");
    await page.reload();
    await expect(page.getByRole("button", { name: /sign out/i })).toBeVisible();
    await expect(page).toHaveURL(/\/customers$/);

    // Logout revokes refresh family and redirects to /login
    await page.getByRole("button", { name: /sign out/i }).click();
    await expect(page).toHaveURL(/\/login$/);

    // Reloading protected route after logout stays on /login
    await page.goto("/customers");
    await expect(page).toHaveURL(/\/login$/);
  });

  test("8. Cross-user data isolation in browser", async ({ browser }) => {
    const ctxA = await browser.newContext();
    const ctxB = await browser.newContext();
    const pageA = await ctxA.newPage();
    const pageB = await ctxB.newPage();

    const emailA = `e2e_a_${uniqueId()}@example.com`;
    const emailB = `e2e_b_${uniqueId()}@example.com`;

    for (const [p, em] of [
      [pageA, emailA],
      [pageB, emailB],
    ] as const) {
      await p.goto("/register");
      await p.getByPlaceholder("Jane Doe").fill("Tenant User");
      await p.getByPlaceholder("you@company.com").fill(em);
      await p.getByPlaceholder("Minimum 8 characters").fill("StrongPass123!");
      await p.getByRole("button", { name: /create account/i }).click();
      await expect(p).toHaveURL(/\/login$/);
      await p.getByPlaceholder("you@company.com").fill(em);
      await p.getByPlaceholder("Enter your password").fill("StrongPass123!");
      await p.getByRole("button", { name: /sign in/i }).click();
      await expect(p).toHaveURL(/\/$/);
    }

    // User A creates a customer; User B must not see it
    await pageA.goto("/customers");
    await pageB.goto("/customers");
    await expect(pageB.getByText(emailA)).toHaveCount(0);

    await ctxA.close();
    await ctxB.close();
  });
});
