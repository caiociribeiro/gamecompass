import { useState } from "react"
import { apiError, apiGet, apiPost } from "../lib/api"

/** E-mail da conta: buscado só quando a pessoa pede para ver, e trocado com a senha atual. */
export function EmailPanel() {
  const [email, setEmail] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<string | null>(null)
  return (
    <section className="panel account-panel">
      <h2>E-mail</h2>
      <p className="hint account-email">
        E-mail da conta:{" "}
        {email ? (
          <>
            <span>{email}</span>{" "}
            <button type="button" className="link-btn" onClick={() => { setEmail(null); setDone(null) }}>Ocultar</button>
          </>
        ) : (
          <button type="button" className="link-btn" onClick={() => {
            setError(null)
            apiGet<{ email: string }>("/me/account")
              .then((data) => setEmail(data.email))
              .catch((failure) => setError(apiError(failure)))
          }}>
            Mostrar
          </button>
        )}
      </p>
      {editing ? (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault()
            const data = new FormData(event.currentTarget)
            setError(null)
            setPending(true)
            apiPost<{ email: string }>("/me/email", { email: String(data.get("email") ?? "").trim(), password: String(data.get("password") ?? "") })
              .then((saved) => {
                setDone(`E-mail trocado. Da próxima vez, entre com ${saved.email}.`)
                setEmail(null)
                setEditing(false)
              })
              .catch((failure) => setError(apiError(failure)))
              .finally(() => setPending(false))
          }}
        >
          <label>
            Novo e-mail
            <input name="email" type="email" autoComplete="email" required />
          </label>
          <label>
            Senha atual
            <input name="password" type="password" autoComplete="current-password" required />
          </label>
          <p className="hint">Confira o endereço antes de salvar: ainda não enviamos e-mail de confirmação.</p>
          <div className="row">
            <button type="submit" className="btn" disabled={pending}>{pending ? "Salvando…" : "Salvar e-mail"}</button>
            <button type="button" className="btn ghost" onClick={() => { setEditing(false); setError(null) }}>Cancelar</button>
          </div>
        </form>
      ) : (
        <button type="button" className="btn ghost" onClick={() => { setEditing(true); setDone(null); setError(null) }}>Trocar e-mail</button>
      )}
      {error && <p className="form-error" role="alert">{error}</p>}
      {done && <p className="hint" role="status">{done}</p>}
    </section>
  )
}

/** Cópia dos dados da conta em JSON, montada pela API. */
export function DownloadData() {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  return (
    <section className="panel account-panel">
      <h2>Seus dados</h2>
      <p>
        Baixe uma cópia do que guardamos sobre você: conta, perfil, jogos, histórico de sugestões e sessões. A senha não vai
        no arquivo. Ele tem seu e-mail, então guarde em lugar seguro.
      </p>
      <button type="button" className="btn ghost" disabled={pending} onClick={() => {
        setError(null)
        setDone(false)
        setPending(true)
        apiGet<object>("/me/export")
          .then((data) => {
            const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }))
            const link = document.createElement("a")
            link.href = url
            link.download = "gamecompass-meus-dados.json"
            link.click()
            URL.revokeObjectURL(url)
            setDone(true)
          })
          .catch((failure) => setError(apiError(failure)))
          .finally(() => setPending(false))
      }}>
        {pending ? "Preparando…" : "Baixar meus dados"}
      </button>
      {error && <p className="form-error" role="alert">{error}</p>}
      {done && <p className="hint" role="status">Arquivo pronto. Veja nos downloads do navegador.</p>}
    </section>
  )
}
