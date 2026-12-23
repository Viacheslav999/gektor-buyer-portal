import { test, expect } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { Products } from "./Products";
import { money, type Item } from "./api";
test("ожидание, отсутствие цены и безопасный вывод текста", () => {
  const item: Item = {
    id: 1,
    clientName: "<b>Запрос</b>",
    status: "pending",
    unit: "шт.",
    quantity: 4,
    supplierName: null,
    supplierSku: null,
    unitPriceKopecks: null,
    lineTotalKopecks: null,
    shippingEta: null,
  };
  render(<Products items={[item]} path="demo/export" />);
  expect(screen.getByText("Цена уточняется")).toBeTruthy();
  expect(screen.getByText(item.clientName).querySelector("b")).toBeNull();
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "нет" } });
  expect(screen.queryByText(item.clientName)).toBeNull();
  fireEvent.click(screen.getByText("Сбросить фильтры"));
  expect(screen.getByText(item.clientName)).toBeTruthy();
});
test("копейки", () => expect(money(1056)).toContain("10,56"));
