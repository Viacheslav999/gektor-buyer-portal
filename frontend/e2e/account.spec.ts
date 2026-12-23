import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { join } from "node:path";

const mailbox = process.env.TEST_MAILBOX!;
const password = randomUUID();
const email = () => randomUUID() + "@example.com";
async function message(address: string, re: RegExp) {
  let result = "";
  await expect
    .poll(
      () => {
        for (const name of readdirSync(mailbox)) {
          const item = JSON.parse(readFileSync(join(mailbox, name), "utf8"));
          if (item.email === address && re.test(item.text))
            result = item.text.match(re)[1];
        }
        return result;
      },
      { timeout: 16000 },
    )
    .toBeTruthy();
  return result;
}
async function signup(page: Page, address: string) {
  await page.goto("/register");
  await page.getByLabel("Электронная почта").fill(address);
  await page.getByLabel("Пароль").fill(password);
  await page.getByText("Зарегистрироваться").click();
  await expect(page.getByLabel("Код подтверждения")).toBeVisible();
  await page.getByLabel("Пароль").fill(password);
  await page
    .getByLabel("Код подтверждения")
    .fill(await message(address, /(\d{6})/));
  await page.getByRole("button", { name: "Подтвердить" }).click();
  await expect(page.getByText(/Почта подтверждена/)).toBeVisible();
}
async function login(page: Page, address: string, p = password) {
  await page.goto("/login");
  await page.getByLabel("Электронная почта").fill(address);
  await page.getByLabel("Пароль").fill(p);
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(page).toHaveURL(/\/orders$/);
}
function grant(address: string, role: string) {
  execFileSync(
    process.cwd() + "/../.venv/bin/python",
    ["-m", "services.identity.app.member", address, role],
    { cwd: process.cwd() + "/..", env: { ...process.env, PYTHONPATH: ".." } },
  );
}
test("Почта, изоляция, отзыв и восстановление", async ({ page }) => {
  const address = email();
  await signup(page, address);
  await login(page, address);
  await expect(page.getByText(/Компания пока/)).toBeVisible();
  await page.goto("/orders/853933");
  await expect(page.getByText("Доступ ограничен")).toBeVisible();
  await page.goto("/profile");
  page.on("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Завершить", exact: true }).click();
  await expect(page).toHaveURL(/login$/);
  await page.goto("/forgot");
  await page.getByLabel("Электронная почта").fill(address);
  await page.getByText("Запросить ссылку").click();
  const url = await message(address, /(http[^\s]+\/reset#[\w-]+)/);
  await page.goto(url);
  const next = randomUUID();
  await page.locator("input[type=password]").fill(next);
  await page.getByText("Сохранить пароль").click();
  await expect(page.getByText(/Пароль изменён/)).toBeVisible();
  await login(page, address, next);
  await page.goto("/profile");
  await page.getByRole("button", { name: "Выйти", exact: true }).click();
  await expect(page).toHaveURL(/login$/);
});
test("Менеджер и покупатель", async ({ page, browser }) => {
  const manager = email(),
    buyer = email();
  const view = await browser.newPage();
  await signup(page, manager);
  await signup(view, buyer);
  grant(manager, "manager");
  grant(buyer, "buyer");
  await login(page, manager);
  await login(view, buyer);
  await page.getByText("Заявка №853933").click();
  await view.getByText("Заявка №853933").click();
  await expect(view.locator(".badge")).toHaveText("Часть предложения готова");
  page.on("dialog", (d) => d.accept());
  await page.getByLabel("Новый этап").selectOption("confirmed");
  await page
    .getByLabel("Причина изменения")
    .fill("Согласовано в учебном сценарии");
  try {
    await page.getByText("Изменить этап").click();
    await expect(page.locator(".badge")).toHaveText("Подтверждена");
    await view.reload();
    await expect(view.locator(".badge")).toHaveText("Подтверждена");
    await message(buyer, /(Подтверждена)/);
  } finally {
    await view.close();
    execFileSync(
      process.cwd() + "/../.venv/bin/python",
      [
        "-c",
        `import os
from tests.integration.test_api import sql
if os.environ['ENVIRONMENT']=='test':
 sql("orders","update orders set stage='partial_offer_ready',version=version+1 where company='training'")`,
      ],
      { env: { ...process.env, PYTHONPATH: ".." } },
    );
  }
});
