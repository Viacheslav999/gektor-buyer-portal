import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useQuery, useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { ChevronRight, LogOut } from "lucide-react";
import { api, client, stages, type User, type Order } from "./api";
import { Problem, Skeleton } from "./Shared";

const labels: Record<string, string> = {
  login: "Вход в кабинет",
  register: "Регистрация",
  forgot: "Восстановление пароля",
  reset: "Новый пароль",
  verify: "Подтверждение почты",
  change: "Изменение пароля",
};
const actions: Record<string, string> = {
  login: "Войти",
  register: "Зарегистрироваться",
  forgot: "Запросить ссылку",
  reset: "Сохранить пароль",
  verify: "Подтвердить",
  change: "Сменить пароль",
};
const paths: Record<string, string> = {
  verify: "verify-email",
  forgot: "forgot-password",
  reset: "reset-password",
};
const password = z
  .string()
  .min(12, "Минимум 12 символов")
  .max(128, "Максимум 128 символов");
function Auth({ page }: { page: string }) {
  const nav = useNavigate(),
    loc = useLocation();
  const [info, notify] = useState(loc.state?.message || "");
  const email = !["change", "reset"].includes(page),
    pass = page !== "forgot";
  const schema = z.object({
    email: email ? z.email("Введите корректную почту") : z.string().optional(),
    password: pass ? password : password.optional(),
    current: page === "change" ? password : password.optional(),
    code:
      page === "verify"
        ? z.string().regex(/^\d{6}$/, "Введите шесть цифр")
        : z.string().optional(),
  });
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    getValues,
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: email ? { email: loc.state?.email || "" } : {},
  });
  const [error, fail] = useState("");
  const submit = handleSubmit(async (data) => {
    fail("");
    notify("");
    try {
      const body =
        page === "reset" ? { ...data, token: loc.hash.slice(1) } : data;
      await api(
        page === "change"
          ? "users/me/password"
          : "auth/" + (paths[page] || page),
        "POST",
        body,
      );
      client.clear();
      if (page === "forgot") {
        notify(
          "Если адрес подтверждён, запрос на восстановление будет обработан. Проверьте почту.",
        );
        return;
      }
      if (page === "register") nav("/verify", { state: { email: data.email } });
      else if (page === "login") nav("/orders", { replace: true });
      else
        nav("/login", {
          replace: true,
          state: {
            message:
              page === "verify"
                ? "Почта подтверждена. Войдите в кабинет."
                : "Пароль изменён. Войдите повторно.",
          },
        });
    } catch (e) {
      fail((e as Error).message);
    }
  });
  const resend = useMutation({
    mutationFn: () =>
      api("auth/resend-code", "POST", { email: getValues("email") }),
    onSuccess: () => notify("Запрос принят. Используйте последний код."),
  });
  return (
    <section className="card auth">
      <h2>{labels[page]}</h2>
      {page === "verify" && (
        <p>
          Повторите пароль, указанный при регистрации, и введите код из письма.
          Код действует 5 минут.
        </p>
      )}
      {page === "change" && <p>Будут завершены все активные сессии.</p>}
      <form onSubmit={submit} noValidate>
        {email && (
          <label>
            Электронная почта
            <input type="email" autoComplete="email" {...register("email")} />
          </label>
        )}
        {page === "change" && (
          <label>
            Текущий пароль
            <input
              type="password"
              autoComplete="current-password"
              {...register("current")}
            />
          </label>
        )}
        {pass && (
          <label>
            {["change", "reset"].includes(page) ? "Новый пароль" : "Пароль"}
            <input
              type="password"
              placeholder="Не менее 12 символов"
              autoComplete={
                page === "login" ? "current-password" : "new-password"
              }
              {...register("password")}
            />
          </label>
        )}
        {page === "verify" && (
          <label>
            Код подтверждения
            <input
              inputMode="numeric"
              maxLength={6}
              autoComplete="one-time-code"
              {...register("code")}
            />
          </label>
        )}
        {Object.values(errors).map((e) => (
          <p key={e.message} role="alert">
            {e.message}
          </p>
        ))}
        {(error || resend.error) && (
          <p role="alert">{error || resend.error?.message}</p>
        )}
        {info && <p role="status">{info}</p>}
        <button disabled={isSubmitting} className="primary">
          {actions[page]}
        </button>
      </form>
      {page === "verify" && (
        <button
          className="link"
          disabled={resend.isPending}
          onClick={() => resend.mutate()}
        >
          Запросить код повторно
        </button>
      )}
      {page === "login" ? (
        <div className="flex flex-wrap justify-between gap-2">
          <Link className="link" to="/forgot">
            Забыли пароль?
          </Link>
          <Link className="link" to="/register">
            Регистрация
          </Link>
        </div>
      ) : (
        page !== "change" && (
          <Link className="link" to="/login">
            Ко входу
          </Link>
        )
      )}
    </section>
  );
}

function List({ user }: { user: User }) {
  const [q, set] = useState(""),
    [page, move] = useState(1);
  const list = useQuery({
    queryKey: ["list", user.id, q, page],
    enabled: !!user.company,
    queryFn: () =>
      api<Order[]>("orders?q=" + encodeURIComponent(q) + "&page=" + page),
  });
  return (
    <>
      <h1>{user.role === "buyer" ? "Мои заявки" : "Кабинет менеджера"}</h1>
      <section className="card mt-6 p-6 space-y-4">
        {!user.company ? (
          <p>
            Компания пока не назначена. Обратитесь к администратору для
            получения доступа.
          </p>
        ) : (
          <>
            <input
              aria-label="Номер заявки"
              placeholder="Номер заявки"
              value={q}
              maxLength={64}
              onChange={(e) => {
                set(e.target.value);
                move(1);
              }}
            />
            {list.error ? (
              <Problem error={list.error} retry={list.refetch} />
            ) : list.isPending ? (
              <Skeleton />
            ) : list.data?.length ? (
              list.data.map((o) => (
                <Link
                  className="orderRow"
                  key={o.number}
                  to={"/orders/" + o.number}
                >
                  <strong>Заявка №{o.number}</strong>
                  {stages[o.stage]}
                  <ChevronRight />
                </Link>
              ))
            ) : (
              <p>Заявки не найдены</p>
            )}
            {page > 1 && <button onClick={() => move(page - 1)}>Назад</button>}{" "}
            {list.data?.length === 20 && (
              <button onClick={() => move(page + 1)}>Далее</button>
            )}
          </>
        )}
        <Link className="link" to="/">
          Открыть демоверсию
        </Link>
      </section>
    </>
  );
}

function Profile({ user }: { user: User }) {
  const nav = useNavigate();
  const sessions = useQuery({
    queryKey: ["sessions", user.sid],
    queryFn: () =>
      api<{ id: string; created: string; expires: string }[]>(
        "users/me/sessions",
      ),
  });
  const action = useMutation({
    mutationFn: (path: string) =>
      api(path, path.startsWith("auth") ? "POST" : "DELETE"),
    onSuccess: (_, path) => {
      if (path.startsWith("auth") || path.endsWith(user.sid)) {
        client.clear();
        nav("/login", { replace: true });
      } else sessions.refetch();
    },
  });
  return (
    <>
      <h1>Профиль</h1>
      <section className="card p-6 mt-6 space-y-4">
        <div className="orderRow">
          <strong>{user.email}</strong>
          <button onClick={() => action.mutate("auth/logout")}>
            <LogOut />
            Выйти
          </button>
        </div>
        <h2>Активные сессии</h2>
        {sessions.error && (
          <Problem error={sessions.error} retry={sessions.refetch} />
        )}
        {sessions.data?.map((s) => (
          <div className="orderRow" key={s.id}>
            <div>
              {s.id === user.sid ? "Текущая сессия" : "Другая сессия"} ·{" "}
              {new Date(s.created).toLocaleString("ru-RU")}
              <p>До {new Date(s.expires).toLocaleString("ru-RU")}</p>
            </div>
            <button
              onClick={() =>
                confirm("Завершить сессию?") &&
                action.mutate("users/me/sessions/" + s.id)
              }
            >
              Завершить
            </button>
          </div>
        ))}
        <button
          onClick={() =>
            confirm("Выйти на всех устройствах?") &&
            action.mutate("auth/logout-all")
          }
        >
          Выйти на всех устройствах
        </button>
        {action.error && <p role="alert">{action.error.message}</p>}
      </section>
      <Auth page="change" />
    </>
  );
}
export default function Account() {
  const page = useLocation().pathname.slice(1);
  const options = useQuery({
    queryKey: ["options"],
    queryFn: () => api<{ mail: boolean }>("auth/options"),
    enabled: ["register", "login", "forgot", "verify"].includes(page),
  });
  const needsUser = page === "orders" || page === "profile";
  const profile = useQuery({
    queryKey: ["me"],
    queryFn: () => api<User>("users/me"),
    enabled: needsUser,
  });
  if (!needsUser) {
    if (
      options.data?.mail === false &&
      ["register", "login", "forgot", "verify"].includes(page)
    )
      return (
        <section className="card auth">
          <h2>Учебная демоверсия</h2>
          <p>
            Почтовый сервис не подключён. Регистрация и восстановление доступа
            временно недоступны.
          </p>
          <Link className="link" to="/">
            Открыть заявку без входа
          </Link>
          {page === "login" && <Auth page="login" />}
        </section>
      );
    return <Auth page={page} />;
  }
  if (profile.error)
    return <Problem error={profile.error} retry={profile.refetch} />;
  if (!profile.data) return <Skeleton />;
  return page === "orders" ? (
    <List user={profile.data} />
  ) : (
    <Profile user={profile.data} />
  );
}
