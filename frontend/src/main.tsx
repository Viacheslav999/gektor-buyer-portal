import { StrictMode, Suspense, lazy, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Link,
  Routes,
  Route,
  useLocation,
} from "react-router-dom";
import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import { LogIn, UserRound } from "lucide-react";
import "@fontsource-variable/inter";
import "./styles.css";
import Detail from "./Detail";
import { api, client, ApiError, type User } from "./api";
import { Problem, Skeleton } from "./Shared";
const Account = lazy(() => import("./Account"));
function App() {
  const { pathname } = useLocation();
  const [offline, set] = useState(!navigator.onLine);
  useEffect(() => {
    const update = () => set(!navigator.onLine);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);
  const profile = useQuery({
    queryKey: ["me"],
    queryFn: () => api<User>("users/me"),
    enabled: pathname.startsWith("/orders") || pathname === "/profile",
  });
  const logged = profile.data && !profile.error;
  return (
    <>
      <header>
        <nav className="wrap">
          <Link className="logo" to="/">
            <img src="/mark.svg" width="36" height="36" alt="" />
            ГЕКТОР
          </Link>
          <span className="caption">Кабинет покупателя</span>
          <div className="grow" />
          {logged ? (
            <>
              <Link className="link mr-4" to="/orders">
                Заявки
              </Link>
              <Link className="btn" to="/profile">
                <UserRound />
                Профиль
              </Link>
            </>
          ) : (
            <Link className="btn login" to="/login">
              <LogIn />
              Войти
            </Link>
          )}
        </nav>
      </header>
      <main className="wrap">
        {offline && (
          <div className="notice" role="alert">
            Нет подключения к сети. Данные могут устареть.
          </div>
        )}
        <Suspense fallback={<Skeleton />}>
          <Routes>
            <Route path="/" element={<Detail />} />
            <Route path="/orders/:number" element={<Detail />} />
            {[
              "orders",
              "login",
              "register",
              "verify",
              "forgot",
              "reset",
              "profile",
            ].map((page) => (
              <Route
                key={page}
                path={"/" + page}
                element={<Account key={page} />}
              />
            ))}
            {[403, 404, 500].map((code) => (
              <Route
                key={code}
                path={"/" + code}
                element={
                  <Problem
                    error={new ApiError(code, "Вернитесь к демоверсии.")}
                  />
                }
              />
            ))}
            <Route
              path="*"
              element={
                <Problem
                  error={new ApiError(404, "Проверьте адрес страницы.")}
                />
              }
            />
          </Routes>
        </Suspense>
      </main>
      <footer className="wrap">Гектор · Учебный кабинет покупателя</footer>
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
