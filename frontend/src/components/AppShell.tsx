import { useEffect, useRef, useState } from "react"
import { Link, Outlet, useLocation } from "react-router-dom"
import { useSession } from "../context/SessionContext"
import { useSound } from "../context/SoundContext"
import { Avatar } from "./PixelIcons"
import { mainContent } from "./SkipLink"

const PHASE: [RegExp, string][] = [
  [/^\/app\/preferencias/, "FASE 1 · PERFIL"],
  [/^\/app\/ancoras/, "FASE 2 · ÂNCORAS"],
  [/^\/app\/hardware/, "FASE 3 · COMPUTADOR"],
  [/^\/app\/recomendacoes/, "FASE 4 · SUGESTÕES"],
  [/^\/app\/jogos/, "FICHA DO JOGO"],
  [/^\/app\/conta/, "SUA CONTA"],
  [/^\/app\/sobre/, "SOBRE"],
]

const MENU: [string, string, string][] = [
  ["/app", "★", "INÍCIO"],
  ["/app/preferencias", "1", "PERFIL"],
  ["/app/ancoras", "2", "ÂNCORAS"],
  ["/app/hardware", "3", "COMPUTADOR"],
  ["/app/recomendacoes", "4", "SUGESTÕES"],
]

function SideMenu({ pathname, onClose }: { pathname: string; onClose: () => void }) {
  const menu = useRef<HTMLDivElement>(null)
  useEffect(() => menu.current?.querySelector<HTMLElement>("li a")?.focus(), [])
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose()
      if (event.key !== "Tab" || !menu.current) return
      // O Tab dá a volta dentro do menu: a página de trás está coberta.
      const items = [...menu.current.querySelectorAll<HTMLElement>("a, button")]
      const index = items.findIndex((item) => item === document.activeElement)
      const leaving = event.shiftKey ? index <= 0 : index === -1 || index === items.length - 1
      if (!leaving) return
      event.preventDefault()
      items[event.shiftKey ? items.length - 1 : 0].focus()
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [onClose])
  const current = (to: string) => (to === "/app" ? pathname === "/app" || pathname === "/app/" : pathname.startsWith(to))
  return (
    <>
      <div className="drawer-backdrop" onClick={onClose} aria-hidden="true" />
      <div className="drawer" id="menu-lateral" role="dialog" aria-modal="true" aria-label="Menu das fases" ref={menu}>
        <div className="drawer-head">
          <p className="drawer-title">MENU</p>
          <button type="button" className="top-btn" onClick={onClose}>FECHAR</button>
        </div>
        <nav aria-label="Fases">
        <ul>
          {MENU.map(([to, mark, name]) => (
            <li key={to}>
              <Link to={to} className={current(to) ? "cur" : ""} aria-current={current(to) ? "page" : undefined} onClick={onClose}>
                <b aria-hidden="true">{mark}</b>
                {name}
              </Link>
            </li>
          ))}
        </ul>
        </nav>
      </div>
    </>
  )
}

/** Cabeçalho fixo do app: botão de início, nome da fase, som, sobre e a conta (avatar e nome). */
export function AppShell() {
  const { user, guest, saveError, dismissSaveError } = useSession()
  const { enabled, toggle } = useSound()
  const { pathname } = useLocation()
  const label = PHASE.find(([pattern]) => pattern.test(pathname))?.[1] ?? "INÍCIO"
  const [open, setOpen] = useState(false)
  const toggleRef = useRef<HTMLButtonElement>(null)
  const close = () => {
    setOpen(false)
    toggleRef.current?.focus()
  }
  useEffect(() => setOpen(false), [pathname])
  const atHome = pathname === "/app" || pathname === "/app/"
  return (
    <div className="shell">
      <i className="stars" aria-hidden="true" />
      <header className={atHome ? "app-top home" : "app-top"}>
        <div className="top-side">
        <button ref={toggleRef} type="button" className="top-btn menu-btn" aria-expanded={open} aria-controls="menu-lateral" aria-label="Abrir menu das fases" onClick={() => setOpen((value) => !value)}>
          ☰
        </button>
        {atHome ? <span className="top-btn ghost" aria-hidden="true">GAMECOMPASS</span> : <Link className="top-btn" to="/app" aria-label="Voltar ao início">◀<span className="lbl"> INÍCIO</span></Link>}
        </div>
        {/* No celular só cabe "FASE 4": o nome da fase já aparece na trilha logo abaixo. */}
        <span className="grow" aria-live="polite">
          {label.split(" · ").map((part, index) => (
            <span key={part} className={index ? "top-sub" : undefined}>{index ? ` · ${part}` : part}</span>
          ))}
        </span>
        <div className="top-side end">
        <button type="button" className="top-btn ghost" aria-pressed={enabled} aria-label={`Som: ${enabled ? "ligado" : "desligado"}`} onClick={toggle}>
          ♪<span className="lbl"> SOM: {enabled ? "LIGADO" : "DESLIGADO"}</span>
        </button>
        <Link className="top-btn ghost" to="/app/sobre">SOBRE</Link>
        <Link className="me" to="/app/conta" aria-label={guest ? "Modo visitante" : "Sua conta"}>
          <Avatar name={user?.name} avatar={user?.avatar} />
          <span className="lbl">{user?.name}</span>
        </Link>
        </div>
      </header>
      {open && <SideMenu pathname={pathname} onClose={close} />}
      <main className="workspace-main" {...mainContent}>
        {guest && (
          <p className="guest-banner" role="note">
            <b>MODO VISITANTE.</b> <span className="guest-more">Suas escolhas ficam guardadas só neste navegador. </span>
            <Link to="/cadastro">Crie uma conta</Link> para guardar tudo<span className="guest-more">, curtir jogos e montar a lista quero jogar</span>.
          </p>
        )}
        {saveError && (
          <p className="form-error" role="alert" style={{ padding: "10px 20px" }}>
            {saveError}{" "}
            <button type="button" className="btn small" onClick={dismissSaveError}>
              Fechar
            </button>
          </p>
        )}
        <Outlet />
      </main>
    </div>
  )
}
