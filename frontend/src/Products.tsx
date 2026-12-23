import { useState } from "react";
import {
  Search,
  ArrowUpDown,
  CheckCircle2,
  Clock3,
  X,
  SearchX,
} from "lucide-react";
import { type Item, money } from "./api";
import { FileButton } from "./Shared";

const labels = {
  all: "Все",
  matched: "Подобрано",
  pending: "Ожидает подбора",
  unavailable: "Недоступно",
};
const orderBy = {
  id: "По заявке",
  clientName: "По названию",
  lineTotalKopecks: "Сначала дороже",
  quantity: "По количеству",
};
type Filter = keyof typeof labels;
type Sort = keyof typeof orderBy;
export function Products({ items, path }: { items: Item[]; path: string }) {
  const [q, search] = useState(""),
    [status, filter] = useState<Filter>("all"),
    [sort, by] = useState<Sort>("id");
  const list = items
    .filter(
      (i) =>
        (status === "all" || i.status === status) &&
        [i.clientName, i.supplierName, i.supplierSku].some((s) =>
          s?.toLowerCase().includes(q.trim().toLowerCase()),
        ),
    )
    .sort((a, b) =>
      sort === "clientName"
        ? a.clientName.localeCompare(b.clientName, "ru")
        : sort === "id"
          ? a.id - b.id
          : (b[sort] ?? -1) - (a[sort] ?? -1),
    );
  const reset = () => {
    search("");
    filter("all");
    by("id");
  };
  return (
    <section className="card products">
      <div className="bar">
        <h2>
          Позиции заявки{" "}
          <span className="count" aria-live="polite">
            {list.length}
          </span>
        </h2>
        <FileButton path={path} />
      </div>
      <div className="tools">
        <label className="search">
          <Search />
          <input
            placeholder="Название или артикул"
            aria-label="Поиск по названию или артикулу"
            maxLength={150}
            value={q}
            onChange={(e) => search(e.target.value)}
          />
          {q && (
            <button
              aria-label="Очистить поиск"
              onClick={() => search("")}
              className="flat"
            >
              <X />
            </button>
          )}
        </label>
        <div className="filters">
          {(Object.keys(labels) as Filter[]).map((k) => {
            const n =
              k === "all"
                ? items.length
                : items.filter((i) => i.status === k).length;
            return n || k === "all" ? (
              <button
                key={k}
                aria-pressed={status === k}
                onClick={() => filter(k)}
              >
                {labels[k]} <span>{n}</span>
              </button>
            ) : null;
          })}
        </div>
        <label className="sort">
          <ArrowUpDown />
          <select
            aria-label="Сортировка"
            value={sort}
            onChange={(e) => by(e.target.value as Sort)}
          >
            {Object.entries(orderBy).map(([v, s]) => (
              <option key={v} value={v}>
                {s}
              </option>
            ))}
          </select>
        </label>
      </div>
      {(q || status !== "all" || sort !== "id") && (
        <div className="result" aria-live="polite">
          Найдено позиций: {list.length}
          <button className="link" onClick={reset}>
            Сбросить фильтры
          </button>
        </div>
      )}
      {list.length ? (
        <table>
          <thead>
            <tr>
              {[
                "№",
                "Ваша позиция",
                "Товар поставщика",
                "Кол-во",
                "Цена за ед.",
                "Сумма",
                "Отгрузка",
                "Статус",
              ].map((s) => (
                <th key={s}>{s}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {list.map((i) => (
              <tr key={i.id}>
                <td>{i.id}</td>
                <td>{i.clientName}</td>
                <td data-field="Товар поставщика">
                  {i.supplierName ? (
                    <>
                      {i.supplierName}
                      <span className="sku">{i.supplierSku}</span>
                    </>
                  ) : (
                    <span className="muted">Идёт подбор</span>
                  )}
                </td>
                <td data-field="Количество">
                  {i.quantity} {i.unit}
                </td>
                <td data-field="Цена за ед.">
                  {i.unitPriceKopecks === null ? (
                    <span className="muted">Цена уточняется</span>
                  ) : (
                    money(i.unitPriceKopecks)
                  )}
                </td>
                <td data-field="Сумма">
                  {i.lineTotalKopecks === null
                    ? "—"
                    : money(i.lineTotalKopecks)}
                </td>
                <td data-field="Отгрузка">
                  {i.shippingEta ?? "Срок уточняется"}
                </td>
                <td>
                  <span className={"item " + i.status}>
                    {i.status === "matched" ? <CheckCircle2 /> : <Clock3 />}
                    {labels[i.status]}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="center">
          <SearchX />
          <h3>Позиции не найдены</h3>
          <p>Попробуйте другое название или артикул.</p>
        </div>
      )}
    </section>
  );
}
