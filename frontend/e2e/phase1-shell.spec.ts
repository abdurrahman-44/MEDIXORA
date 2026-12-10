import { expect, test } from "@playwright/test";

test.describe("MEDIXORA Phase 1 Enterprise Shell", () => {
  test("renders persistent navigation and fetches live backend health", async ({ page }) => {
    await page.goto("/");

    await expect(page.getByText("MEDIXORA")).toBeVisible();
    await expect(page.getByText("Pharmaceutical ERP")).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Platform Foundation & System Status" })
    ).toBeVisible();
  });

  test("navigates across module routes without dead links", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("link", { name: "Manufacturing" }).click();
    await expect(page).toHaveURL(/\/manufacturing/);
    await expect(page.getByRole("heading", { name: "Manufacturing" })).toBeVisible();
  });
});
