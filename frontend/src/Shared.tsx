import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, Download, FileDown, LoaderCircle, X } from "lucide-react";
import { ApiError, download } from "./api";
export function Problem({
  error,
  retry,
}: {
  error: Error;
  retry?: () => void;
}) {
  const code = error instanceof ApiError ? error.status : 500;
  return (
    <section className="card center" role="alert">
      <AlertCircle />
      <h1>
        {(
          {
            401: "Войдите в кабинет",
            403: "Доступ ограничен",
            404: "Страница не найдена",
          } as Record<number, string>
        )[code] ?? "Не удалось загрузить данные"}
      </h1>
      <p>{error.message}</p>
      <div className="flex flex-wrap gap-3 justify-center">
        {code === 401 ? (
          <Link className="btn primary" to="/login">
            Войти
          </Link>
        ) : (
          retry && (
            <button className="primary" onClick={retry}>
              Повторить
            </button>
          )
        )}
        <Link className="btn" to="/">
          К демоверсии
        </Link>
      </div>
    </section>
  );
}
export function FileButton({
  path,
  pdf = false,
}: {
  path: string;
  pdf?: boolean;
}) {
  const [loading, set] = useState(false),
    [error, fail] = useState("");
  async function save() {
    set(true);
    fail("");
    try {
      await download(path, pdf);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      set(false);
    }
  }
  return (
    <div>
      <button
        disabled={loading}
        onClick={save}
        className={pdf ? "primary" : "export"}
      >
        {loading ? (
          <LoaderCircle className="animate-spin" />
        ) : pdf ? (
          <Download />
        ) : (
          <FileDown />
        )}
        {pdf ? "Скачать счёт PDF" : "Экспорт CSV"}
      </button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
export function Modal({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="p-6">
        <div className="flex items-center justify-between mb-5">
          <h2>{title}</h2>
          <button className="flat" onClick={close} aria-label="Закрыть">
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
export const Skeleton = () => (
  <div
    aria-label="Загрузка"
    role="status"
    className="space-y-5 motion-safe:animate-pulse"
  >
    <div className="bg-white rounded-xl h-20" />
    <div className="bg-white rounded-xl h-56" />
    <div className="bg-white rounded-xl h-96" />
  </div>
);
