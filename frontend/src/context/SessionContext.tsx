import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react"
import { currentGenres } from "../data/preferences"
import { ApiError, apiDelete, apiError, apiGet, apiPatch, apiPost } from "../lib/api"
import { purgeLegacyStorage } from "../lib/legacyProfile"
import type { UserProfile } from "../types"

type RegisterInput = {
  name: string
  email: string
  password: string
  /** Declaração de ter 18 anos ou mais. */
  adult: boolean
}

type ProfilePatch = Partial<Omit<UserProfile, "id" | "catalogVersion">>

/** Perfil do modo visitante: guardado só neste navegador. A API o recebe para calcular, mas não o grava. */
export const GUEST_KEY = "gamecompass.visitante.v1"
const GUEST_ID = "visitante"
const emptyGuest = (): UserProfile => ({ id: GUEST_ID, name: "Visitante", genres: [], themes: [], anchorIds: [], hardware: null })

function readGuest(): UserProfile | null {
  try {
    const raw = localStorage.getItem(GUEST_KEY)
    if (!raw) return null
    const saved = JSON.parse(raw) as Partial<UserProfile>
    const list = (value: unknown) => Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : []
    return { ...emptyGuest(), genres: currentGenres(list(saved.genres)), themes: list(saved.themes), anchorIds: list(saved.anchorIds),
      hardware: saved.hardware && typeof saved.hardware === "object" ? saved.hardware : null }
  } catch {
    return null
  }
}

function writeGuest(profile: UserProfile | null) {
  try {
    if (profile) localStorage.setItem(GUEST_KEY, JSON.stringify({ genres: profile.genres, themes: profile.themes,
      anchorIds: profile.anchorIds, hardware: profile.hardware }))
    else localStorage.removeItem(GUEST_KEY)
  } catch {
    // Navegador sem armazenamento: o modo visitante dura só até fechar a página.
  }
}

/** O que o visitante já escolheu, para levar à conta nova. Vazio quando ainda não escolheu nada. */
function guestPatch(profile: UserProfile): ProfilePatch | null {
  const patch: ProfilePatch = {}
  if (profile.genres.length) patch.genres = profile.genres
  if (profile.themes.length) patch.themes = profile.themes
  if (profile.anchorIds.length) patch.anchorIds = profile.anchorIds
  if (profile.hardware) patch.hardware = profile.hardware
  return Object.keys(patch).length ? patch : null
}

const blankAccount = (account: UserProfile) =>
  !account.genres.length && !account.themes.length && !account.anchorIds.length && !account.hardware

type SessionContextValue = {
  user: UserProfile | null
  /** Verdadeiro no modo visitante: o perfil fica só neste navegador e nada precisa de conta. */
  guest: boolean
  /** Entra no modo visitante (retoma o perfil guardado neste navegador, se houver). */
  startGuest: () => void
  /** "loading" enquanto a API confirma se já existe uma sessão válida. */
  status: "loading" | "ready"
  /** Verdadeiro depois que a pessoa clicou em sair (a Landing é o destino, não o login). */
  signedOut: boolean
  /** Falha ao falar com a API (verificação da sessão ou saída). */
  error: string | null
  /** Falha ao gravar o perfil no servidor. */
  saveError: string | null
  /** Verdadeiro enquanto há alterações do perfil ainda a caminho do servidor. */
  saving: boolean
  dismissSaveError: () => void
  login: (email: string, password: string) => Promise<string | null>
  register: (input: RegisterInput) => Promise<string | null>
  logout: () => Promise<void>
  updateUser: (patch: ProfilePatch) => void
  changePassword: (current: string, next: string) => Promise<string | null>
  /** Exclui a conta de vez, confirmada pela senha. Devolve a mensagem de erro, ou null quando a conta foi excluída. */
  deleteAccount: (password: string) => Promise<string | null>
}

/** Pausa nos cliques antes de enviar as edições do perfil. */
export const SAVE_DELAY_MS = 600

const SessionContext = createContext<SessionContextValue | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [guest, setGuest] = useState(false)
  const guestRef = useRef(false)
  guestRef.current = guest
  const [status, setStatus] = useState<"loading" | "ready">("loading")
  const [signedOut, setSignedOut] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  // Todas as operações que dependem do cookie correm em fila: uma edição feita antes de
  // sair é enviada ainda com a sessão antiga, e nunca chega à conta seguinte.
  const chain = useRef<Promise<unknown>>(Promise.resolve())
  const pendingSaves = useRef(0)
  // Muda a cada entrada ou saída; descarta a resposta atrasada da verificação inicial.
  const epoch = useRef(0)
  // Edições do perfil feitas em sequência (vários cliques) viajam juntas em um único PATCH.
  const draft = useRef<ProfilePatch | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const flushRef = useRef<(leaving?: boolean) => void>(() => undefined)

  const enqueue = useCallback(<T,>(task: () => Promise<T>): Promise<T> => {
    const result = chain.current.then(task)
    chain.current = result.then(() => undefined, () => undefined)
    return result
  }, [])

  useEffect(() => {
    purgeLegacyStorage()
    const controller = new AbortController()
    const started = epoch.current
    apiGet<UserProfile>("/auth/me", controller.signal)
      .then((account) => {
        if (!controller.signal.aborted && epoch.current === started) setUser(account)
      })
      .catch((failure) => {
        if (controller.signal.aborted || epoch.current !== started) return
        if (!(failure instanceof ApiError && failure.status === 401)) { setError(apiError(failure)); return }
        // Sem sessão: quem já estava no modo visitante neste navegador continua de onde parou.
        const saved = readGuest()
        if (saved) { setUser(saved); setGuest(true) }
      })
      .finally(() => {
        if (!controller.signal.aborted) setStatus("ready")
      })
    return () => controller.abort()
  }, [])

  const value = useMemo<SessionContextValue>(() => {
    function enter(path: string, body: unknown) {
      flushRef.current()
      const visitor = guestRef.current ? user : null
      return enqueue(async () => {
        try {
          let account = await apiPost<UserProfile>(path, body)
          // O que o visitante já escolheu vai para a conta, mas nunca por cima de um perfil que a conta já tem.
          const patch = visitor && blankAccount(account) ? guestPatch(visitor) : null
          let carried: string | null = null
          if (patch) {
            try {
              await apiPatch("/me/profile", patch)
              account = { ...account, ...patch }
            } catch {
              carried = "A conta foi criada, mas não foi possível levar as escolhas do modo visitante. Refaça as fases que faltarem."
            }
          }
          // Com conta aberta, um perfil de visitante antigo não pode reaparecer depois de sair.
          writeGuest(null)
          setGuest(false)
          epoch.current += 1
          setUser(account)
          setSignedOut(false)
          setError(null)
          setSaveError(carried)
          return null
        } catch (failure) {
          return apiError(failure)
        }
      })
    }

    /** Envia as edições acumuladas. `leaving`: a aba está sendo escondida ou fechada. */
    function flush(leaving = false) {
      if (timer.current) clearTimeout(timer.current)
      timer.current = null
      const patch = draft.current
      draft.current = null
      if (!patch) return
      pendingSaves.current += 1
      const send = async () => {
        try {
          await apiPatch("/me/profile", patch, undefined, { keepalive: leaving })
          setSaveError(null)
        } catch (failure) {
          if (failure instanceof ApiError && failure.status === 401) {
            epoch.current += 1
            setUser(null)
            return
          }
          setSaveError(`Não foi possível salvar no servidor. ${apiError(failure)}`)
          // Sem outras edições pendentes, volta a mostrar o que o servidor realmente guardou.
          if (pendingSaves.current === 1 && !draft.current) {
            try {
              setUser(await apiGet<UserProfile>("/auth/me"))
            } catch {
              // API fora do ar: a edição local continua visível, mas o aviso permanece.
            }
          }
        } finally {
          pendingSaves.current -= 1
          if (pendingSaves.current === 0 && !draft.current) setSaving(false)
        }
      }
      // Ao esconder ou fechar a aba, o envio sai na hora e com keepalive: a fila pode estar ocupada
      // e a página não espera por ela. Se a pessoa só trocou de aba, o resultado aparece ao voltar.
      if (leaving) void send()
      else void enqueue(send)
    }
    flushRef.current = flush

    return {
      user,
      guest,
      startGuest() {
        epoch.current += 1
        // Grava já o perfil vazio: recarregar a página antes da primeira escolha continua no modo visitante.
        const profile = readGuest() ?? emptyGuest()
        writeGuest(profile)
        setUser(profile)
        setGuest(true)
        setSignedOut(false)
        setError(null)
      },
      status,
      error,
      saveError,
      saving,
      signedOut,
      dismissSaveError: () => setSaveError(null),
      login: (email, password) => enter("/auth/login", { email: email.trim().toLowerCase(), password }),
      register: (input) =>
        enter("/auth/register", { name: input.name.trim(), email: input.email.trim().toLowerCase(), password: input.password, adult: input.adult }),
      logout() {
        if (guest) {
          // Sair do modo visitante apaga o perfil deste navegador; não há sessão no servidor.
          writeGuest(null)
          epoch.current += 1
          setGuest(false)
          setUser(null)
          setSignedOut(true)
          return Promise.resolve()
        }
        // A interface sai na hora; o servidor encerra a sessão logo depois, na ordem da fila.
        // Edições ainda não enviadas saem antes, com a sessão antiga.
        flushRef.current()
        epoch.current += 1
        setUser(null)
        setSignedOut(true)
        setSaveError(null)
        return enqueue(async () => {
          try {
            await apiPost("/auth/logout", {})
          } catch {
            setError("Você saiu, mas não foi possível avisar o servidor. Tente sair novamente antes de fechar este navegador.")
          }
        })
      },
      updateUser(patch) {
        if (guest) {
          // Visitante: grava só neste navegador.
          setUser((current) => {
            if (!current) return current
            const next = { ...current, ...patch }
            writeGuest(next)
            return next
          })
          return
        }
        // Atualização otimista; o envio espera uma pausa nos cliques e junta tudo em um PATCH.
        setUser((current) => (current ? { ...current, ...patch } : current))
        draft.current = { ...draft.current, ...patch }
        setSaving(true)
        if (timer.current) clearTimeout(timer.current)
        timer.current = setTimeout(flush, SAVE_DELAY_MS)
      },
      changePassword: (current, next) => {
        flushRef.current()
        return enqueue(async () => {
          try {
            await apiPost("/auth/password", { current, next })
            return null
          } catch (failure) {
            if (failure instanceof ApiError && failure.status === 401) {
              epoch.current += 1
              setUser(null)
            }
            return apiError(failure)
          }
        })
      },
      deleteAccount: (password) => {
        // Edições ainda não enviadas não importam mais: a conta vai deixar de existir.
        if (timer.current) clearTimeout(timer.current)
        timer.current = null
        draft.current = null
        return enqueue(async () => {
          try {
            await apiDelete("/me/account", undefined, { password })
            epoch.current += 1
            setUser(null)
            setSignedOut(true)
            setSaving(false)
            setSaveError(null)
            return null
          } catch (failure) {
            if (failure instanceof ApiError && failure.status === 401) {
              epoch.current += 1
              setUser(null)
            }
            return apiError(failure)
          }
        })
      },
    }
  }, [user, guest, status, error, saveError, saving, signedOut, enqueue])

  // Fechar ou esconder a aba envia o que ainda estiver esperando.
  useEffect(() => {
    const send = () => { if (document.visibilityState === "hidden") flushRef.current(true) }
    const leave = () => flushRef.current(true)
    document.addEventListener("visibilitychange", send)
    window.addEventListener("pagehide", leave)
    return () => {
      document.removeEventListener("visibilitychange", send)
      window.removeEventListener("pagehide", leave)
    }
  }, [])

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

export function useSession() {
  const value = useContext(SessionContext)
  if (!value) throw new Error("useSession precisa estar dentro de SessionProvider.")
  return value
}
