import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

for (const width of [320, 375, 390, 768, 1024, 1440, 1920]) {
  test("Демо " + width, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.setViewportSize({ width, height: 960 });
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "Заявка №853933" }),
    ).toBeVisible();
    await expect(page.getByRole("progressbar")).toHaveAttribute(
      "aria-valuenow",
      "9",
    );
    await expect(page.locator(".amount")).toHaveText("131 786 ₽");
    await expect(page.locator("tbody tr")).toHaveCount(10);
    await expect(page.getByText("Цена уточняется")).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    if (process.env.SHOTS)
      await page.screenshot({
        path: process.env.SHOTS + "/" + width + ".png",
        fullPage: true,
      });
    await page.getByText("Реквизиты", { exact: true }).click();
    await expect(page.getByRole("dialog")).toContainText("0000000000");
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "История" }).click();
    await expect(page.getByRole("dialog")).toContainText("Подбираем товары");
    await page.keyboard.press("Escape");
    if ([390, 1440].includes(width)) {
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(
        violations.map((v) => [v.id, v.nodes.map((n) => n.target)]),
      ).toEqual([]);
    }
    expect(errors).toEqual([]);
  });
}
test("Поиск, фильтрация, экспорт, оплата и счёт", async ({ page }) => {
  await page.goto("/");
  const search = page.getByRole("textbox", { name: /Поиск/ });
  await search.fill("demo-008");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await search.fill("неттакоготовара");
  await expect(page.getByText("Позиции не найдены")).toBeVisible();
  await page.getByText("Сбросить фильтры").click();
  await page.getByRole("button", { name: /Ожидает подбора/ }).click();
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await expect(page.locator(".amount")).toHaveText("131 786 ₽");
  await page.getByText("Сбросить фильтры").click();
  await page.getByLabel("Сортировка").selectOption("lineTotalKopecks");
  await expect(page.locator("tbody tr").first()).toContainText("DEMO-008");
  for (const pdf of [true, false]) {
    const wait = page.waitForEvent("download");
    await page
      .getByRole("button", { name: pdf ? "Скачать счёт PDF" : "Экспорт CSV" })
      .click();
    const bytes = readFileSync(await (await wait).path());
    if (pdf)
      expect(createHash("sha256").update(bytes).digest("hex")).toBe(
        "2ef1a0789df8505bd1e3615409a79b0af3f1978f07ba7931021730a383d8c7fd",
      );
    else expect(bytes.toString()).toContain("DEMO-009");
  }
  await page.getByLabel("Сценарий демо").selectOption("received");
  await expect(page.getByText("Счёт не выставлен")).toBeVisible();
  await page.getByLabel("Сценарий демо").selectOption("paid");
  await expect(page.locator(".payment")).toHaveText("Оплачен");
  await expect(page.getByRole("progressbar")).toHaveAttribute(
    "aria-valuenow",
    "9",
  );
});
test("Отказ API и повтор", async ({ page }) => {
  await page.route(
    "**/api/v1/demo/order",
    (r) => r.fulfill({ status: 503, body: "temporarily unavailable" }),
    { times: 1 },
  );
  await page.goto("/");
  await page.getByText("Повторить").click();
  await expect(page.locator("tbody tr")).toHaveCount(10);
});
