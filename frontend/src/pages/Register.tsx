import { useState } from "react"
import { Link } from "react-router-dom"
import { AuthFrame, FormError, useField } from "../components/AuthFrame"
import { useTitle } from "../components/PageHeader"
import { useSession } from "../context/SessionContext"

export function Register() {
  useTitle("Criar conta")
  const { register } = useSession()
  const { error, pending, onSubmit } = useField()
  const [pwLength, setPwLength] = useState(0)
  const level = Math.min(4, Math.floor(pwLength / 3))

  return (
    <AuthFrame
      title="Criar conta"
      lede="A conta guarda seu gosto, jogos âncora e hardware para você usar em qualquer navegador."
    >
      <form
        className="stack"
        onSubmit={(event) => {
          const data = new FormData(event.currentTarget)
          const password = String(data.get("password") ?? "")
          const confirm = String(data.get("confirm") ?? "")
          void onSubmit(event, () => {
            if (password !== confirm) return Promise.resolve("A confirmação da senha não confere.")
            if (data.get("adult") !== "on") return Promise.resolve("O GameCompass é para maiores de 18 anos. Confirme sua idade para criar a conta.")
            return register({
              name: String(data.get("name") ?? ""),
              email: String(data.get("email") ?? ""),
              password,
              adult: true,
            })
          })
        }}
      >
        <label>
          Nome
          <input name="name" autoComplete="name" required />
        </label>
        <label>
          E-mail
          <input name="email" type="email" autoComplete="email" required />
        </label>
        <label>
          Senha
          <input name="password" type="password" autoComplete="new-password" minLength={8} maxLength={128} required onChange={(e) => setPwLength(e.target.value.length)} />
        </label>
        <div className="pw-meter" data-level={pwLength === 0 ? 0 : Math.max(1, level)} aria-hidden="true">
          <i /><i /><i /><i />
        </div>
        <label>
          Confirmar senha
          <input name="confirm" type="password" autoComplete="new-password" minLength={8} maxLength={128} required />
        </label>
        <p className="hint">Use pelo menos 8 caracteres. Senhas comuns, como 12345678, não são aceitas.</p>
        <label className="check">
          <input name="adult" type="checkbox" required />
          Tenho 18 anos ou mais
        </label>
        <p className="hint">Saiba como usamos seus dados na <Link to="/privacidade">política de privacidade</Link>.</p>
        <FormError message={error} />
        <button className="btn" type="submit" disabled={pending}>
          {pending ? "Criando…" : "Criar conta"}
        </button>
      </form>
      <p className="form-links">
        <Link to="/entrar">Já tenho conta</Link>
      </p>
    </AuthFrame>
  )
}
