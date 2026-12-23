import { QueryClient } from "@tanstack/react-query";
export const client = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
      refetchOnWindowFocus: true,
      networkMode: "always",
    },
  },
});
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
const call = (path: string, method: string, body?: unknown) =>
  fetch("/api/v1/" + path, {
    method,
    headers: { "X-Gektor-CSRF": "1", "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(12000),
  }).catch(() => {
    throw new ApiError(0, "Сеть недоступна. Проверьте подключение.");
  });
let renewing: Promise<boolean> | undefined;
function refresh() {
  async function rotate() {
    if ((await call("users/me", "GET")).ok) return true;
    return (await call("auth/refresh", "POST")).ok;
  }
  renewing ??= Promise.resolve(
    navigator.locks
      ? navigator.locks.request("gektor-refresh", rotate)
      : rotate(),
  ).finally(() => {
    renewing = undefined;
  });
  return renewing;
}
async function request(path: string, method = "GET", body?: unknown) {
  let r = await call(path, method, body);
  if (r.status === 401 && !path.startsWith("auth/") && (await refresh()))
    r = await call(path, method, body);
  if (!r.ok)
    throw new ApiError(
      r.status,
      (await r.json().catch(() => ({}))).detail || "Сервис временно недоступен",
    );
  return r;
}
export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  return (await request(path, method, body)).json();
}
export async function download(path: string, pdf: boolean) {
  const response = await request(path);
  if (
    !response.headers
      .get("Content-Type")
      ?.startsWith(pdf ? "application/pdf" : "text/csv")
  )
    throw new Error("Не удалось получить документ");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await response.blob());
  a.download = pdf ? "invoice-demo.pdf" : "positions.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
export const stages: Record<string, string> = {
  received: "Заявка принята",
  sourcing: "Подбираем товары",
  partial_offer_ready: "Часть предложения готова",
  offer_ready: "Предложение готово",
  confirmed: "Подтверждена",
  cancelled: "Отменена",
};
export type Item = {
  id: number;
  clientName: string;
  supplierName: string | null;
  supplierSku: string | null;
  quantity: number;
  unit: string;
  unitPriceKopecks: number | null;
  lineTotalKopecks: number | null;
  shippingEta: string | null;
  status: "matched" | "pending" | "unavailable";
};
export type Order = {
  number: string;
  version: number;
  stage: string;
  processedCount: number;
  totalCount: number;
  totalKopecks: number;
  items: Item[];
  invoice: null | { number: string; payment: string; total: number };
  payer: {
    name: string;
    inn: string;
    kpp: string;
    address: string;
    email: string;
    note: string;
  };
  allowed: string[];
  history: {
    at: string;
    current_stage: string;
    reason: string;
    actor: string;
  }[];
};
export type User = {
  email: string;
  id: string;
  role: string;
  company: string | null;
  sid: string;
};
export const money = (v: number) =>
  new Intl.NumberFormat("ru-RU", {
    style: "currency",
    currency: "RUB",
    minimumFractionDigits: v % 100 ? 2 : 0,
  }).format(v / 100);
