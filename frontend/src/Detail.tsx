import { useState, useEffect } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  ArrowLeft,
  Building2,
  ChevronDown,
  History,
  PackageCheck,
  Clock3,
  Check,
  SlidersHorizontal,
  Info,
} from "lucide-react";
import { api, client, type Order, money, stages } from "./api";
import { FileButton, Modal, Problem, Skeleton } from "./Shared";
import { Products } from "./Products";

const scenarios = {
  actual: "Исходная заявка",
  received: "Заявка принята",
  sourcing: "Подбор начат",
  confirmed: "Предложение подтверждено",
  paid: "Счёт оплачен",
};
const notes: Record<string, string> = {
  received:
    "Мы получили список товаров. Следующий шаг — подбор у поставщиков. От вас ничего не требуется.",
  sourcing: "Уточняем цены и сроки у поставщиков. Дождитесь предложения.",
  partial_offer_ready:
    "Проверьте подобранные товары и счёт. Подбор оставшейся позиции продолжается.",
  confirmed:
    "Подобранные товары согласованы. Неподобранная позиция в счёт не входит.",
  cancelled: "Обработка остановлена. Действия не требуются.",
  offer_ready: "Проверьте цены и сроки отгрузки перед согласованием.",
};
function Timeline({ order: o }: { order: Order }) {
  const steps = ["received", "sourcing", "partial_offer_ready", "confirmed"];
  if (o.stage === "cancelled") steps[3] = "cancelled";
  if (o.stage === "offer_ready") steps.splice(3, 0, "offer_ready");
  return (
    <>
      <ol className="steps">
        {steps.map((s, i) => (
          <li
            className={
              s === o.stage ? "now" : i < steps.indexOf(o.stage) ? "past" : ""
            }
            key={s}
          >
            <b>{i < steps.indexOf(o.stage) ? <Check /> : i + 1}</b>
            <div>
              {stages[s]}
              {s === o.stage && <p>{notes[s]}</p>}
            </div>
          </li>
        ))}
      </ol>
      {o.history.length > 0 && (
        <>
          <h3>Журнал изменений</h3>
          {o.history.map((h) => (
            <div key={h.at} className="mt-3">
              <strong>{stages[h.current_stage]}</strong>
              <p>
                {new Date(h.at).toLocaleString("ru-RU")} ·{" "}
                {h.actor === "import" ? "Система" : "Менеджер"}
              </p>
              {h.reason}
            </div>
          ))}
        </>
      )}
    </>
  );
}

function Management({ order: o }: { order: Order }) {
  const [stage, set] = useState(o.allowed[0]),
    [reason, explain] = useState("");
  const notify = useMutation({
    mutationFn: () =>
      api("manager/orders/" + o.number + "/notify-invoice", "POST"),
  });
  const update = useMutation({
    mutationFn: () =>
      api<Order>("manager/orders/" + o.number + "/status", "PATCH", {
        stage,
        reason,
        version: o.version,
      }),
    onSuccess: (data) => {
      client.setQueryData(["orders/" + o.number], data);
      client.invalidateQueries({ queryKey: ["list"] });
    },
  });
  return (
    <section className="card management">
      <h2>Учебная заявка · Управление</h2>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (
            confirm(
              "Изменить этап и поставить уведомление покупателям в очередь?",
            )
          )
            update.mutate();
        }}
      >
        <select
          aria-label="Новый этап"
          value={stage}
          onChange={(e) => set(e.target.value)}
        >
          {o.allowed.map((s) => (
            <option key={s} value={s}>
              {stages[s]}
            </option>
          ))}
        </select>
        <input
          aria-label="Причина изменения"
          placeholder="Причина изменения"
          minLength={3}
          maxLength={300}
          required
          value={reason}
          onChange={(e) => explain(e.target.value)}
        />
        <button className="primary" disabled={update.isPending}>
          Изменить этап
        </button>
      </form>
      {o.invoice?.payment === "awaiting_payment" && (
        <div className="mt-4">
          {notify.isSuccess ? (
            <p role="status">Запрос на уведомление о счёте принят.</p>
          ) : (
            <button
              onClick={() =>
                confirm("Уведомить покупателей о счёте?") && notify.mutate()
              }
              disabled={notify.isPending}
            >
              Уведомить о счёте
            </button>
          )}
          {notify.error && <p role="alert">{notify.error.message}</p>}
        </div>
      )}
      {update.error && <p role="alert">{update.error.message}</p>}
    </section>
  );
}

export default function Detail() {
  const { number } = useParams(),
    [params, change] = useSearchParams();
  const scenario = number ? "actual" : params.get("scenario") || "actual";
  const base = number ? "orders/" + encodeURIComponent(number) : "demo";
  const suffix =
    scenario === "actual" ? "" : "?scenario=" + encodeURIComponent(scenario);
  const path = number ? base : base + "/order" + suffix;
  const query = useQuery({
    queryKey: [path],
    queryFn: () => api<Order>(path),
    refetchInterval: number ? 15000 : false,
  });
  useEffect(() => {
    if (!number) return;

    const events = new EventSource(
      "/api/v1/orders/" + encodeURIComponent(number) + "/events",
    );

    const refresh = () => {
      void client.invalidateQueries({ queryKey: [path] });
      void client.invalidateQueries({ queryKey: ["list"] });
    };

    events.addEventListener("ready", refresh);
    events.addEventListener("order_updated", refresh);

    return () => events.close();
  }, [number, path]);

  const [modal, open] = useState("");
  const o = query.data;
  if (query.error)
    return (
      <Problem
        error={query.error}
        retry={scenario === "actual" ? query.refetch : () => change({})}
      />
    );
  if (!o) return <Skeleton />;
  const paid = o.invoice?.payment === "paid";
  return (
    <>
      <div className="heading">
        <div>
          <div className="title">
            <h1>Заявка №{o.number}</h1>
            <span className="badge">
              <i />
              {stages[o.stage]}
            </span>
          </div>
          <div className="company">
            <Building2 />
            {o.payer.name}
            <button className="link" onClick={() => open("payer")}>
              Реквизиты
              <ChevronDown />
            </button>
          </div>
        </div>
        <div className="actions">
          {number ? (
            <Link className="btn" to="/orders">
              <ArrowLeft />К заявкам
            </Link>
          ) : (
            <label className="scenario">
              <SlidersHorizontal />
              Сценарий демо
              <ChevronDown />
              <select
                aria-label="Сценарий демо"
                value={scenario}
                onChange={(e) =>
                  change(
                    e.target.value === "actual"
                      ? {}
                      : { scenario: e.target.value },
                  )
                }
              >
                {Object.entries(scenarios).map(([v, s]) => (
                  <option key={v} value={v}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button onClick={() => open("history")}>
            <History />
            История
          </button>
        </div>
      </div>
      {scenario !== "actual" && (
        <div className="notice">
          Учебный сценарий «{scenarios[scenario as keyof typeof scenarios]}»
          <button className="link" onClick={() => change({})}>
            Вернуть исходную заявку
          </button>
        </div>
      )}
      <section className="card overview">
        <div className="progress">
          <div className="flex items-center justify-between gap-3">
            <h2>
              <PackageCheck />
              Подбор товаров
            </h2>
            <strong>
              {o.processedCount} <span>из {o.totalCount}</span>
            </strong>
          </div>
          <div
            role="progressbar"
            aria-label="Подобрано"
            aria-valuenow={o.processedCount}
            aria-valuemax={o.totalCount}
            className="meter"
          >
            {o.items.map((item, k) => (
              <i
                key={item.id}
                className={k < o.processedCount ? "filled" : ""}
              />
            ))}
          </div>
          <p>
            {paid
              ? "Учебная оплата отмечена. Подбор последней позиции продолжается."
              : notes[o.stage]}
          </p>
        </div>
        <div className="bill">
          <div className="billTop">
            <div>
              <p>Стоимость подобранных позиций</p>
              <div className="amount">
                {o.processedCount ? money(o.totalKopecks) : "Уточняется"}
              </div>
            </div>
            {o.invoice ? (
              <span className={"payment " + (paid ? "matched" : "")}>
                {paid ? <Check /> : <Clock3 />}
                {paid
                  ? "Оплачен"
                  : o.invoice.payment === "cancelled"
                    ? "Аннулирован"
                    : "Не оплачен"}
              </span>
            ) : (
              <span className="muted">Счёт не выставлен</span>
            )}
          </div>
          {o.invoice && (
            <>
              <div className="invoice">
                <div>
                  <strong>Счёт №{o.invoice.number}</strong>
                  <small>Учебный, не для оплаты</small>
                  {o.invoice.total !== o.totalKopecks && (
                    <div>{money(o.invoice.total)}</div>
                  )}
                </div>
                <FileButton path={base + "/invoice/download"} pdf />
              </div>
            </>
          )}
        </div>
        {o.processedCount > 0 && o.processedCount < o.totalCount && (
          <div className="hint">
            <Info />В сумму входят только подобранные позиции. После завершения
            подбора итог может измениться.
          </div>
        )}
      </section>
      {!!o.allowed.length && <Management key={o.version} order={o} />}
      <Products items={o.items} path={base + "/export" + suffix} key={path} />
      <section className="card payer">
        <h2>Реквизиты плательщика</h2>
        <Payer payer={o.payer} />
      </section>
      {modal && (
        <Modal
          title={modal === "payer" ? "Реквизиты плательщика" : "История заявки"}
          close={() => open("")}
        >
          {modal === "payer" ? (
            <Payer payer={o.payer} />
          ) : (
            <Timeline order={o} />
          )}
        </Modal>
      )}
    </>
  );
}
function Payer({ payer: p }: { payer: Order["payer"] }) {
  return (
    <>
      <dl>
        {Object.entries({
          Организация: p.name,
          ИНН: p.inn,
          КПП: p.kpp,
          Адрес: p.address,
          "Электронная почта": p.email,
        }).map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      <p>{p.note}</p>
    </>
  );
}
