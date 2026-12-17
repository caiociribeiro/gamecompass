import { lazy, Suspense } from "react"
import { Route, Routes } from "react-router-dom"
import { AppShell } from "./components/AppShell"
import { SkipLink } from "./components/SkipLink"
import { GuestOnly, RequireAuth } from "./components/Guards"
import { Landing } from "./pages/Landing"

// Cada tela é baixada só quando é aberta; a página inicial vem junto, porque é a porta de entrada.
const About = lazy(() => import("./pages/About").then((module) => ({ default: module.About })))
const Account = lazy(() => import("./pages/Account").then((module) => ({ default: module.Account })))
const Anchors = lazy(() => import("./pages/Anchors").then((module) => ({ default: module.Anchors })))
const Dashboard = lazy(() => import("./pages/Dashboard").then((module) => ({ default: module.Dashboard })))
const GameDetail = lazy(() => import("./pages/GameDetail").then((module) => ({ default: module.GameDetail })))
const Hardware = lazy(() => import("./pages/Hardware").then((module) => ({ default: module.Hardware })))
const Login = lazy(() => import("./pages/Login").then((module) => ({ default: module.Login })))
const NotFound = lazy(() => import("./pages/NotFound").then((module) => ({ default: module.NotFound })))
const Preferences = lazy(() => import("./pages/Preferences").then((module) => ({ default: module.Preferences })))
const Privacy = lazy(() => import("./pages/Privacy").then((module) => ({ default: module.Privacy })))
const Recommendations = lazy(() => import("./pages/Recommendations").then((module) => ({ default: module.Recommendations })))
const Recover = lazy(() => import("./pages/Recover").then((module) => ({ default: module.Recover })))
const Register = lazy(() => import("./pages/Register").then((module) => ({ default: module.Register })))

export function App() {
  return (
    <>
    <SkipLink />
    <Suspense fallback={<p className="hint page-loading" role="status">Carregando…</p>}>
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/privacidade" element={<Privacy />} />
      <Route
        path="/entrar"
        element={
          <GuestOnly>
            <Login />
          </GuestOnly>
        }
      />
      <Route
        path="/cadastro"
        element={
          <GuestOnly>
            <Register />
          </GuestOnly>
        }
      />
      <Route
        path="/recuperar"
        element={
          <GuestOnly>
            <Recover />
          </GuestOnly>
        }
      />
      <Route
        path="/app"
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="preferencias" element={<Preferences />} />
        <Route path="ancoras" element={<Anchors />} />
        <Route path="hardware" element={<Hardware />} />
        <Route path="recomendacoes" element={<Recommendations />} />
        <Route path="jogos/:id" element={<GameDetail />} />
        <Route path="conta" element={<Account />} />
        <Route path="sobre" element={<About />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
    </Suspense>
    </>
  )
}
