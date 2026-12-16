import { Link, useLocation, useSearchParams } from "react-router-dom"
import { CatalogStatus } from "../components/CatalogStatus"
import { GameCard } from "../components/GameCard"
import { ReactionButtons } from "../components/ReactionButtons"
import { PageHeader } from "../components/PageHeader"
import { useCatalog } from "../context/CatalogContext"
import { useSession } from "../context/SessionContext"
import { splitByAffinity, STRONG_AFFINITY, weakTierOpen } from "../lib/affinityTiers"
import { explanationChips } from "../lib/explain"
import { nextPendingStep, profileSteps } from "../lib/profile"
import { compatibilityBadge, compatibilityLabel, profileReady } from "../lib/recommend"
import { usePrices, withBestPrice } from "../lib/prices"
import { fold } from "../lib/text"
import { useEffect, useRef, useState } from "react"
import { Pager, usePage } from "../components/Pager"
import { HeartIcon } from "../components/PixelIcons"
import { useGridCols, usePerRow } from "../lib/useGridCols"
import { LoadingBar } from "../components/PhaseOverlay"
import { StepNav } from "../components/StepNav"
import { UpgradePanel } from "../components/UpgradePanel"
import { BelowCut } from "../components/BelowCut"
import { activeOptions, LIST_PARAMS, MODE_OPTIONS, PRICE_OPTIONS, readListOptions, sortByOption, SORT_OPTIONS, matchesOptions, YEAR_OPTIONS, type ListOptions } from "../lib/listFilters"
import "../styles/results.css"
import { apiError } from "../lib/api"
import type { GameMatch, Reaction } from "../types"

const STATUS_FILTERS: [string, string][] = [
  ["all", "Todos"],
  ["recommended", "Recomendados atendidos"],
  ["minimum", "Apenas mínimos atendidos"],
  ["pending", "Validação pendente"],
  ["incompatible", "Com restrições"],
]

/** Três linhas completas por página (5 por linha = 15 jogos; 4 = 12; ...), no mínimo 6. Antes de medir, 12. */
const pageSize = (perRow: number) => (perRow ? Math.max(6, perRow * 3) : 12)
const EMPTY_RESULT = { items: [] as GameMatch[], pending: [] as GameMatch[], excluded: [] as GameMatch[] }
const HELP_KEY = "gc_help_reactions"
/** Na URL: "1" abre e "0" fecha as sugestões de menor afinidade; sem ele, a página decide. */
const WEAK_PARAM = "outras"

function readHelpHidden() {
  try { return localStorage.getItem(HELP_KEY) === "off" } catch { return false }
}

/** Explica os dois corações antes de a pessoa reagir, numa faixa curta para não empurrar a lista para baixo. */
function ReactionHelp() {
  const [hidden, setHidden] = useState(readHelpHidden)
  if (hidden) return null
  return (
    <aside className="panel rx-help" aria-label="Como funcionam as reações">
      <p>
        <span className="rx-item"><span className="rx-help-icon" aria-hidden="true"><HeartIcon filled /></span>
          <span><b>Curtir</b> reforça a afinidade das próximas sugestões e, com três reações ou mais, sobe jogos parecidos.</span></span>
        <span className="rx-item"><span className="rx-help-icon" aria-hidden="true"><HeartIcon broken filled /></span>
          <span><b>Não curtir</b> tira o jogo da lista de vez e, com três reações ou mais, desce jogos parecidos. Clique de novo para desfazer.</span></span>
      </p>
      <button type="button" className="btn small ghost" onClick={() => {
        setHidden(true)
        try { localStorage.setItem(HELP_KEY, "off") } catch { /* sem armazenamento: só esconde agora */ }
      }}>Entendi</button>
    </aside>
  )
}

export function Recommendations() {
  const { user, guest } = useSession()
  const location = useLocation()
  const [params, setParams] = useSearchParams()
  const { games, hardware, discovered, discoverGames, gamesLoading, gamesError, candidateSource, gameIssues, recommendations,
    reactions, reactionsStale, reactToGame, leaving } = useCatalog()
  const [reactionError, setReactionError] = useState<string | null>(null)
  const prices = usePrices()
  const ready = user ? profileReady(user, games, hardware) : false
  // Com o perfil completo, as sugestões aparecem sozinhas ao abrir a página (uma vez; um erro não vira repetição).
  const autoRequested = useRef(false)
  useEffect(() => {
    if (!ready || discovered || gamesLoading || gamesError || autoRequested.current) return
    autoRequested.current = true
    void discoverGames()
  }, [ready, discovered, gamesLoading, gamesError, discoverGames])
  const reactionOf = (match: GameMatch) => reactions[match.game.id] !== undefined ? reactions[match.game.id] : match.reaction
  const card = (match: GameMatch) => (
    <GameCard
      key={match.game.id}
      game={match.game}
      affinity={match.affinity}
      href={`/app/jogos/${match.game.id}`}
      note={compatibilityLabel(match)}
      badge={compatibilityBadge(match)}
      reason={match.reasons.find((reason) => reason.startsWith("Em comum com "))}
      leaving={leaving.has(match.game.id)}
      offer={prices[match.game.id]}
      chips={explanationChips(match)}
      actions={guest ? undefined :
        <ReactionButtons compact reaction={reactionOf(match)} onReact={(next: Reaction | null) => {
          setReactionError(null)
          reactToGame(match.game.id, next).catch((error) => setReactionError(apiError(error)))
        }} />
      }
    />
  )
  const query = params.get("q") ?? ""
  const status = params.get("status") ?? "all"
  const filter = ["recommended", "minimum", "pending", "incompatible"].includes(status) ? status : "all"
  function updateFilter(key: "q" | "status", value: string) {
    const next = new URLSearchParams(params)
    if (value && !(key === "status" && value === "all")) next.set(key, value)
    else next.delete(key)
    // Mudou o filtro: um "fechado" antigo não pode esconder o resultado novo.
    next.delete(WEAK_PARAM)
    setParams(next, { replace: true })
  }
  const options = readListOptions(params)
  function updateOption(key: keyof ListOptions, value: string) {
    const next = new URLSearchParams(params)
    if (value === "any" || value === "affinity") next.delete(LIST_PARAMS[key])
    else next.set(LIST_PARAMS[key], value)
    next.delete(WEAK_PARAM)
    setParams(next, { replace: true })
  }
  function clearOptions() {
    const next = new URLSearchParams(params)
    for (const key of ["price", "year", "mode"] as const) next.delete(LIST_PARAMS[key])
    next.delete(WEAK_PARAM)
    setParams(next, { replace: true })
  }
  const optionSelects: [keyof ListOptions, string, [string, string][]][] = [
    ["price", "Preço", PRICE_OPTIONS], ["year", "Lançamento", YEAR_OPTIONS], ["mode", "Modo de jogo", MODE_OPTIONS], ["sort", "Ordenar por", SORT_OPTIONS],
  ]
  const result = recommendations ?? EMPTY_RESULT
  const needle = fold(query.trim())
  const matches = (match: GameMatch) => fold(match.game.title).includes(needle) && matchesOptions(withBestPrice(match.game, prices), options)
  const sorted = (list: GameMatch[]) => sortByOption(list, options.sort, (match) => withBestPrice(match.game, prices))
  const items = sorted(result.items.filter((match) => matches(match) && (filter === "all" || match.meets === filter)))
  const pending = filter === "all" || filter === "pending" ? sorted(result.pending.filter(matches)) : []
  const excluded = filter === "all" || filter === "incompatible" ? sorted(result.excluded.filter(matches)) : []
  const bestItems = splitByAffinity(items).strong
  const bestPending = splitByAffinity(pending).strong
  // As duas situações juntas, na ordem escolhida; o selo do card diz se os requisitos foram atendidos.
  const weak = sorted(splitByAffinity([...items, ...pending]).weak.sort((a, b) => b.affinity - a.affinity))
  const strongCount = bestItems.length + bestPending.length
  const filtering = needle !== "" || filter !== "all" || activeOptions(options) > 0 || options.sort !== "affinity"
  const weakOpen = weakTierOpen(params.get(WEAK_PARAM), strongCount, filtering)
  function toggleWeak() {
    const next = new URLSearchParams(params)
    next.set(WEAK_PARAM, weakOpen ? "0" : "1")
    setParams(next, { replace: true })
  }
  // Sem o "outras": abrir o bloco não volta as outras listas para a primeira página.
  const filterKey = [query, filter, ...Object.values(options)].join("|")
  const resetKey = `${filterKey}|${result.items.length}|${result.pending.length}`
  const width = usePerRow()
  const size = pageSize(width.perRow)
  const itemPage = usePage(bestItems, size, `${resetKey}|${size}`)
  const pendingPage = usePage(bestPending, size, `${resetKey}|${size}`)
  const weakPage = usePage(weak, size, `${resetKey}|${size}`)
  const weakGrid = useGridCols(weakPage.items.length)
  const itemGrid = useGridCols(itemPage.items.length)
  const pendingGrid = useGridCols(pendingPage.items.length)
  if (!user) return null
  const statusCount: Record<string, number> = {
    all: result.items.length + result.pending.length + result.excluded.length,
    recommended: result.items.filter((match) => match.meets === "recommended").length,
    minimum: result.items.filter((match) => match.meets === "minimum").length,
    pending: result.pending.length,
    incompatible: result.excluded.length,
  }
  const moreFilters = activeOptions(options) + (options.sort !== "affinity" ? 1 : 0)
  const visible = items.length + pending.length + excluded.length
  const total = result.items.length + result.pending.length + result.excluded.length
  return (
    <div className={ready && discovered ? "page has-results" : "page"}>
      {!(ready && discovered) && <StepNav current="recs" />}
      <PageHeader
        eyebrow="Recomendações"
        title="Jogos para o seu perfil e para o seu PC"
        lede="A afinidade considera gêneros e temáticas dos seus jogos âncora. As verificações mostram o que já foi comparado e o que ainda precisa de revisão."
      />
      <CatalogStatus />
      <CatalogStatus scope="hardware" />
      {!ready && (() => {
        const steps = profileSteps(user, games, hardware)
        const next = nextPendingStep(steps)
        return (
          <section className="stack">
            <h2>Falta pouco para as suas recomendações</h2>
            <p className="hint">
              {steps.filter((step) => step.done).length} de {steps.length} etapas concluídas. Termine as que faltam
              para ver os jogos que combinam com você e funcionam no seu computador.
            </p>
            <ul className="plain-list">
              {steps
                .filter((step) => !step.done)
                .map((step) => (
                  <li key={step.id}>
                    <Link to={step.to}>{step.label}</Link>
                    <span>{step.hint}</span>
                  </li>
                ))}
            </ul>
            {next && (
              <Link className="btn next-cta" to={next.to}>
                Continuar: {next.label}
              </Link>
            )}
          </section>
        )
      })()}
      {ready && (
        !discovered && (
          <div className="stack">
            {gamesLoading
              ? <p className="hint" role="status">Buscando sugestões para o seu perfil…</p>
              : <button type="button" className="btn" onClick={() => void discoverGames()}>Buscar sugestões</button>}
            {gamesLoading && <LoadingBar />}
          </div>
        )
      )}
      {ready && discovered && (
        <>
          {total > 0 && ![...result.items, ...result.pending, ...result.excluded].some((match) => match.preferredGenres?.length) && (
            <p className="hint">Não há outros jogos dos gêneros escolhidos entre os candidatos desta busca. A lista usa afinidade com suas âncoras e temáticas.</p>
          )}
          {gameIssues.filter((issue) => !issue.appid).map((issue) => (
            <p className="hint" key={issue.message}>{issue.message}</p>
          ))}
          <div className="flt">
            {/* A contagem de cada situação fica no próprio filtro: uma linha a menos antes dos jogos. */}
            <div className="chips" role="group" aria-label="Situação dos requisitos">
              {STATUS_FILTERS.map(([value, label]) => (
                <button key={value} type="button" data-status={value} className={`chip${filter === value ? " on" : ""}`}
                  aria-pressed={filter === value} onClick={() => updateFilter("status", value)}>
                  {label} <span className="chip-n">{statusCount[value]}</span>
                </button>
              ))}
            </div>
            <div className="flt-row">
              <label className="flt-name">
                <span className="sr-only">Filtrar a lista pelo nome</span>
                <input
                  value={query}
                  placeholder="Filtrar pelo nome do jogo"
                  onChange={(event) => updateFilter("q", event.target.value)}
                />
              </label>
              <details className="flt-more">
                <summary>Preço, ano, modo e ordem{moreFilters > 0 ? ` (${moreFilters})` : ""}</summary>
                <div className="flt-options">
                  {optionSelects.map(([key, label, choices]) => (
                    <label key={key}>
                      {label}
                      <select value={options[key]} onChange={(event) => updateOption(key, event.target.value)}>
                        {choices.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
                      </select>
                    </label>
                  ))}
                  {activeOptions(options) > 0 && (
                    <button type="button" className="btn small ghost" onClick={clearOptions}>Limpar filtros</button>
                  )}
                </div>
              </details>
              <button type="button" className="btn small ghost" disabled={gamesLoading} onClick={() => void discoverGames()}>
                {gamesLoading ? "Atualizando…" : "Atualizar sugestões"}
              </button>
            </div>
          </div>
          {gamesLoading && <LoadingBar />}
          {!guest && <ReactionHelp />}
          <p className="count" role="status" ref={width.ref}>Exibindo {visible} de {total} resultados.</p>
          {strongCount > 0 && weak.length > 0 && (
            <p className="hint tier-hint">
              {strongCount === 1 ? "1 combina" : `${strongCount} combinam`} mais com você; {weak.length === 1 ? "1 tem" : `${weak.length} têm`} menos
              afinidade e {weak.length === 1 ? "fica" : "ficam"} no fim da lista.
            </p>
          )}
          {reactionError && <p className="hint" role="alert">{reactionError}</p>}
          {reactionsStale && (
            <p className="banner reactions-banner" role="status">
              Suas reações foram salvas. Jogos que você não curtiu já saíram da lista; as curtidas entram no cálculo de
              afinidade quando você atualizar as sugestões.{" "}
              <button type="button" className="btn small" disabled={gamesLoading} onClick={() => void discoverGames()}>
                Atualizar sugestões
              </button>
            </p>
          )}
          {visible === 0 && <p className="empty">{total > 0
            ? "Nenhum jogo encontrado com esses filtros."
            : "Nenhuma sugestão disponível para este conjunto de âncoras e preferências. Experimente outras escolhas."}</p>}
          {bestItems.length > 0 && (
            <section className="stack" id="pager-requisitos-atendidos">
              <h2>Melhores para você</h2>
              <p className="hint">{STRONG_AFFINITY}% ou mais de afinidade, e o seu computador atende aos requisitos.</p>
              <div className="card-grid" ref={itemGrid}>
                {itemPage.items.map(card)}
              </div>
              <Pager page={itemPage.page} pages={itemPage.pages} onChange={itemPage.setPage} label="requisitos-atendidos" />
            </section>
          )}
          {bestPending.length > 0 && (
          <section className="stack" id="pager-aguardando-validacao">
            <h2>Com afinidade, aguardando validação</h2>
            <p className="hint">
              Esses jogos combinam com seu perfil. Consulte as pendências antes de concluir se atendem ao
              computador.
            </p>
            <div className="card-grid" ref={pendingGrid}>
              {pendingPage.items.map(card)}
            </div>
            <Pager page={pendingPage.page} pages={pendingPage.pages} onChange={pendingPage.setPage} label="aguardando-validacao" />
          </section>
          )}
          {weak.length > 0 && (
            <details className="weak-tier" open={weakOpen} id="pager-outras-sugestoes">
              {/* O estado fica na URL: o clique (e o Enter) muda a URL, e ela abre ou fecha o bloco. */}
              <summary onClick={(event) => { event.preventDefault(); toggleWeak() }}>
                Outras com alguma afinidade ({weak.length})
              </summary>
              {weakOpen && (
                <>
                  <p className="hint">
                    Menos de {STRONG_AFFINITY}% de afinidade: têm algo em comum com o seu perfil, mas não são as apostas mais seguras.
                  </p>
                  <div className="card-grid" ref={weakGrid}>
                    {weakPage.items.map(card)}
                  </div>
                  <Pager page={weakPage.page} pages={weakPage.pages} onChange={weakPage.setPage} label="outras-sugestoes" />
                </>
              )}
            </details>
          )}
          <UpgradePanel options={recommendations?.upgrades ?? []} excluded={result.excluded.length} />
          {excluded.length > 0 && (
            <details className="excluded" open={filter === "incompatible"}>
              <summary>Restrições identificadas</summary>
              <ul>
                {excluded.map((match) => (
                    <li key={match.game.id}>
                      <div>
                        <strong>{match.game.title}</strong>
                        <span>
                          {match.checks
                            .filter((check) => check.ok === false)
                            .map((check) => check.label)
                            .join(", ")}
                        </span>
                      </div>
                      <Link to={`/app/jogos/${match.game.id}`} state={{ returnTo: location.pathname + location.search, returnKey: location.key }}>Ver o motivo</Link>
                    </li>
                  ))}
              </ul>
            </details>
          )}
          {recommendations?.below && (
            <BelowCut below={recommendations.below} hidden={(id) => reactions[id] === "disliked"} />
          )}
          <p className="hint">
            {candidateSource === "neo4j"
              ? "Sugestões encontradas pelas ligações de gêneros e temáticas no catálogo."
              : "Sugestões consultadas diretamente na Steam."}
          </p>
        </>
      )}
    </div>
  )
}
