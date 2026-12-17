import { useEffect, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { PageHeader } from "../components/PageHeader"
import { SuggestionHistory } from "../components/SuggestionHistory"
import { useCatalog } from "../context/CatalogContext"
import { useSession } from "../context/SessionContext"
import { apiError, apiGet } from "../lib/api"
import { Avatar, CHARACTERS, HeartIcon } from "../components/PixelIcons"
import type { AvatarId } from "../types"
import "../styles/results.css"
import type { Interaction } from "../types"

export function Account() {
  const { user, guest, updateUser, changePassword, logout, deleteAccount } = useSession()
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteNote, setDeleteNote] = useState<string | null>(null)
  const navigate = useNavigate()
  const [name, setName] = useState(user?.name ?? "")
  const [nameNote, setNameNote] = useState<string | null>(null)
  const [passwordNote, setPasswordNote] = useState<string | null>(null)
  const [confirmClear, setConfirmClear] = useState(false)
  const { reactToGame, setWishlist, clearHistory } = useCatalog()
  const [history, setHistory] = useState<Interaction[] | null>(null)
  const [historyNote, setHistoryNote] = useState<string | null>(null)
  const [confirmHistory, setConfirmHistory] = useState(false)
  const [email, setEmail] = useState<string | null>(null)
  const [emailNote, setEmailNote] = useState<string | null>(null)
  const userId = user?.id
  useEffect(() => {
    if (!userId || guest) return
    const controller = new AbortController()
    apiGet<{ items: Interaction[] }>("/me/interactions", controller.signal)
      .then((data) => { if (!controller.signal.aborted) setHistory(data.items) })
      .catch((error) => { if (!controller.signal.aborted) setHistoryNote(apiError(error)) })
    return () => controller.abort()
  }, [userId, guest])
  if (!user) return null
  if (guest) return <GuestAccount onLeave={() => { void logout().then(() => navigate("/", { replace: true })) }} />
  // A lista quero jogar é guardada na mesma relação, mas não é histórico: fica fora das contagens e da limpeza.
  const wishlist = (history ?? []).filter((item) => item.wishlistedAt)
    .sort((a, b) => (b.wishlistedAt ?? 0) - (a.wishlistedAt ?? 0))
  const seen = (history ?? []).filter((item) => item.reaction || item.views > 0)
  const reacted = seen.filter((item) => item.reaction)
  const viewedOnly = seen.filter((item) => !item.reaction)

  return (
    <div className="page narrow">
      <PageHeader
        eyebrow="Conta"
        title="Sua conta"
        lede="Nome, senha e perfil de jogo ficam na sua conta e acompanham você em qualquer navegador."
      />
      <div className="account-me">
        <Avatar name={user.name} avatar={user.avatar} />
        <strong>{user.name}</strong>
      </div>

      <section className="panel account-panel">
        <h2>Personagem</h2>
        <p className="hint">Aparece no cabeçalho e fica salvo na sua conta.</p>
        <div className="avatar-picker" role="group" aria-label="Escolha o seu personagem">
          {([null, ...Object.keys(CHARACTERS)] as (AvatarId | null)[]).map((id) => {
            const chosen = (user.avatar ?? null) === id
            return (
              <button key={id ?? "padrao"} type="button" className={chosen ? "avatar-choice on" : "avatar-choice"} aria-pressed={chosen}
                onClick={() => updateUser({ avatar: id })}>
                <Avatar name={user.name} avatar={id} />
                <span>{id ? CHARACTERS[id].name : "Padrão"}</span>
              </button>
            )
          })}
        </div>
      </section>

      <form
        className="panel account-panel"
        onSubmit={(event) => {
          event.preventDefault()
          const next = name.trim()
          if (next.length < 2) {
            setNameNote("O nome precisa ter pelo menos 2 caracteres.")
            return
          }
          updateUser({ name: next })
          setNameNote("Nome salvo.")
        }}
      >
        <h2>Nome</h2>
        <label>
          Como quer ser chamado
          <input value={name} onChange={(event) => setName(event.target.value)} />
        </label>
        <p className="hint account-email">
          E-mail da conta:{" "}
          {email ? (
            <>
              <span>{email}</span>{" "}
              <button type="button" className="link-btn" onClick={() => setEmail(null)}>Ocultar</button>
            </>
          ) : (
            <button type="button" className="link-btn" onClick={() => {
              setEmailNote(null)
              apiGet<{ email: string }>("/me/account")
                .then((data) => setEmail(data.email))
                .catch((error) => setEmailNote(apiError(error)))
            }}>
              Mostrar
            </button>
          )}
        </p>
        {emailNote && <p className="hint" role="alert">{emailNote}</p>}
        {nameNote && <p className="hint">{nameNote}</p>}
        <button className="btn" type="submit">
          Salvar nome
        </button>
      </form>

      <form
        className="panel account-panel"
        onSubmit={async (event) => {
          event.preventDefault()
          const form = event.currentTarget
          const data = new FormData(form)
          const message = await changePassword(String(data.get("current") ?? ""), String(data.get("next") ?? ""))
          setPasswordNote(message ?? "Senha alterada. As demais sessões desta conta foram encerradas.")
          if (!message) form.reset()
        }}
      >
        <h2>Senha</h2>
        <label>
          Senha atual
          <input name="current" type="password" autoComplete="current-password" required />
        </label>
        <label>
          Nova senha
          <input name="next" type="password" autoComplete="new-password" minLength={8} maxLength={128} required />
        </label>
        {passwordNote && <p className="hint">{passwordNote}</p>}
        <button className="btn" type="submit">
          Alterar senha
        </button>
      </form>

      <section className="panel account-panel">
        <h2>Perfil de jogo</h2>
        <p>Limpar remove gêneros, temáticas, jogos âncora e computador. A conta continua existindo.</p>
        {confirmClear ? (
          <div className="row confirm-box">
            <p className="form-error">Tem certeza? Isso não pode ser desfeito.</p>
            <button
              type="button"
              className="btn danger"
              onClick={() => {
                updateUser({ genres: [], themes: [], anchorIds: [], hardware: null })
                setConfirmClear(false)
              }}
            >
              Confirmar limpeza
            </button>
            <button type="button" className="btn ghost" onClick={() => setConfirmClear(false)}>
              Cancelar
            </button>
          </div>
        ) : (
          <button type="button" className="btn ghost" onClick={() => setConfirmClear(true)}>
            Limpar perfil
          </button>
        )}
      </section>

      <section className="panel account-panel">
        <h2>Quero jogar</h2>
        <p>Jogos que você guardou na ficha para ver depois. A lista não muda as sugestões e continua mesmo se você limpar o histórico.</p>
        {history !== null && wishlist.length === 0 && (
          <p className="hint">Nenhum jogo na lista. Use o botão "Quero jogar" na ficha de um jogo.</p>
        )}
        {wishlist.length > 0 && (
          <ul className="plain-list history-list">
            {wishlist.map((item) => (
              <li key={item.gameId}>
                <span className="history-game">
                  <span className="history-star" aria-hidden="true">★</span>
                  <Link to={`/app/jogos/${encodeURIComponent(item.gameId)}`}>{item.title ?? `Jogo ${item.gameId}`}</Link>
                </span>
                <button type="button" className="btn ghost small" onClick={() => {
                  setHistoryNote(null)
                  setWishlist(item.gameId, false)
                    .then(() => setHistory((current) => (current ?? []).map((entry) => entry.gameId === item.gameId ? { ...entry, wishlistedAt: null } : entry)))
                    .catch((error) => setHistoryNote(apiError(error)))
                }}>
                  Tirar da lista
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="panel account-panel">
        <h2>Histórico de jogos</h2>
        <p>
          Guardamos só o código do jogo, se você curtiu ou não, quantas vezes abriu a página dele e as datas. Jogos que
          você não curtiu deixam de ser recomendados; os curtidos reforçam a afinidade das próximas sugestões. A partir de três
          reações, os gêneros e as temáticas dos jogos avaliados também sobem ou descem a afinidade de jogos parecidos.
        </p>
        {history === null && !historyNote && <p className="hint" role="status">Carregando o histórico…</p>}
        {history !== null && (
          <p className="hint">{seen.length} {seen.length === 1 ? "jogo visto" : "jogos vistos"} · {reacted.length} com reação.</p>
        )}
        {reacted.length > 0 && (
          <ul className="plain-list history-list">
            {reacted.map((item) => (
              <li key={item.gameId}>
                <span className="history-game">
                  <span className="history-heart" aria-hidden="true"><HeartIcon broken={item.reaction === "disliked"} filled /></span>
                  <span className="sr-only">{item.reaction === "liked" ? "Curtiu: " : "Não curtiu: "}</span>
                  {item.title ?? `Jogo ${item.gameId}`}
                </span>
                <button type="button" className="btn ghost small" onClick={() => {
                  setHistoryNote(null)
                  reactToGame(item.gameId, null)
                    .then(() => setHistory((current) => (current ?? []).map((entry) => entry.gameId === item.gameId ? { ...entry, reaction: null } : entry)))
                    .catch((error) => setHistoryNote(apiError(error)))
                }}>
                  Remover reação
                </button>
              </li>
            ))}
          </ul>
        )}
        {viewedOnly.length > 0 && (
          <>
            <h3 className="history-sub">Só visualizados</h3>
            <ul className="plain-list history-list">
              {viewedOnly.map((item) => (
                <li key={item.gameId}>
                  <span className="history-game">
                    <span className="history-eye" aria-hidden="true">◉</span>
                    {item.title ?? `Jogo ${item.gameId}`}
                  </span>
                  <span className="hint">{item.views === 1 ? "aberto 1 vez" : `aberto ${item.views} vezes`}</span>
                </li>
              ))}
            </ul>
          </>
        )}
        {historyNote && <p className="hint" role="status">{historyNote}</p>}
        {confirmHistory ? (
          <div className="row confirm-box">
            <p className="form-error">Tem certeza? Isso não pode ser desfeito.</p>
            <button type="button" className="btn danger" onClick={() => {
              clearHistory()
                .then((removed) => {
                  // A lista quero jogar sobrevive à limpeza; o resto da relação zera.
                  setHistory((current) => (current ?? []).filter((item) => item.wishlistedAt)
                    .map((item) => ({ ...item, reaction: null, reactedAt: null, views: 0, firstViewedAt: null, lastViewedAt: null })))
                  setHistoryNote(`Histórico removido (${removed} ${removed === 1 ? "registro" : "registros"}).`) })
                .catch((error) => setHistoryNote(apiError(error)))
                .finally(() => setConfirmHistory(false))
            }}>
              Confirmar limpeza do histórico
            </button>
            <button type="button" className="btn ghost" onClick={() => setConfirmHistory(false)}>Cancelar</button>
          </div>
        ) : (
          <button type="button" className="btn ghost" disabled={!seen.length} onClick={() => setConfirmHistory(true)}>
            Limpar histórico de jogos
          </button>
        )}
      </section>

      <SuggestionHistory />

      <button
        type="button"
        className="btn danger"
        onClick={() => {
          void navigate("/")
          void logout()
        }}
      >
        Sair da conta
      </button>

      <section className="panel account-panel delete-account" aria-labelledby="delete-title">
        <h2 id="delete-title">Excluir conta</h2>
        <p>
          Apaga de vez o seu nome, e-mail, senha, perfil de jogo, reações, histórico e a lista quero jogar. Os jogos do
          catálogo não mudam. Depois disso, o mesmo e-mail pode criar uma conta nova, vazia. Veja os prazos na{" "}
          <Link to="/privacidade">política de privacidade</Link>.
        </p>
        {confirmDelete ? (
          <form
            className="stack"
            onSubmit={async (event) => {
              event.preventDefault()
              setDeleting(true)
              const password = (event.currentTarget.elements.namedItem("password") as HTMLInputElement).value
              const message = await deleteAccount(password)
              setDeleting(false)
              if (message) setDeleteNote(message)
              else void navigate("/")
            }}
          >
            <p className="form-error">Isso não pode ser desfeito.</p>
            <label>
              Digite sua senha para confirmar
              <input name="password" type="password" autoComplete="current-password" required />
            </label>
            {deleteNote && <p className="form-error" role="alert">{deleteNote}</p>}
            <div className="row">
              <button type="submit" className="btn danger" disabled={deleting}>
                {deleting ? "Excluindo…" : "Excluir conta de vez"}
              </button>
              <button type="button" className="btn ghost" onClick={() => { setConfirmDelete(false); setDeleteNote(null) }}>
                Cancelar
              </button>
            </div>
          </form>
        ) : (
          <button type="button" className="btn ghost" onClick={() => setConfirmDelete(true)}>
            Excluir minha conta
          </button>
        )}
      </section>
    </div>
  )
}

/** Conta no modo visitante: explica o que fica onde e leva ao cadastro, que leva junto o que já foi escolhido. */
function GuestAccount({ onLeave }: { onLeave: () => void }) {
  const [confirm, setConfirm] = useState(false)
  return (
    <div className="page narrow">
      <PageHeader
        eyebrow="Modo visitante"
        title="Você está sem conta"
        lede="Gêneros, temáticas, jogos âncora e computador ficam guardados só neste navegador. O servidor os recebe para calcular as sugestões, mas não os grava."
      />
      <section className="panel account-panel">
        <h2>Criar uma conta</h2>
        <p>
          Com uma conta, o perfil acompanha você em qualquer navegador, e dá para curtir jogos, montar a lista quero
          jogar e ver o histórico. O que você já escolheu aqui vai junto para a conta nova.
        </p>
        <div className="row">
          <Link className="btn" to="/cadastro">Criar conta</Link>
          <Link className="btn ghost" to="/entrar">Já tenho conta</Link>
        </div>
        <p className="hint">Ao entrar numa conta que já tem perfil, o perfil dela é mantido e as escolhas daqui são descartadas.</p>
      </section>
      <section className="panel account-panel">
        <h2>Sair do modo visitante</h2>
        <p>Apaga deste navegador as escolhas feitas sem conta.</p>
        {confirm ? (
          <div className="row confirm-box">
            <button type="button" className="btn danger" onClick={onLeave}>Apagar e sair</button>
            <button type="button" className="btn ghost" onClick={() => setConfirm(false)}>Cancelar</button>
          </div>
        ) : (
          <button type="button" className="btn ghost" onClick={() => setConfirm(true)}>Sair do modo visitante</button>
        )}
      </section>
    </div>
  )
}
