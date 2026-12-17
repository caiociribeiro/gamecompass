import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react"
import { searchRanked } from "../lib/hardwareRank"
import "../styles/results.css"

type Option = {
  id: string
  label: string
  hint?: string
}

export function SearchSelect({
  label,
  options,
  value,
  onChange,
  placeholder,
  empty,
  disabled = false,
  topLabel,
}: {
  label: string
  options: Option[]
  value: string
  onChange: (id: string) => void
  placeholder: string
  empty: string
  disabled?: boolean
  /** Título da lista quando nada foi digitado (ex.: "Mais usadas na Steam"). */
  topLabel?: string
}) {
  const [query, setQuery] = useState("")
  const [open, setOpen] = useState(false)
  /** Opção marcada pelo teclado; -1 quando nenhuma. */
  const [active, setActive] = useState(-1)
  const box = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const change = useRef<HTMLButtonElement>(null)
  const list = useRef<HTMLUListElement>(null)
  const moveFocus = useRef(false)
  const listId = useId()
  const inputId = useId()
  const selected = options.find((option) => option.id === value) ?? null
  const filtered = searchRanked(options, query)
  const showing = open && !disabled
  const optionId = (index: number) => `${listId}-${index}`

  useEffect(() => {
    function onDoc(event: MouseEvent) {
      if (!box.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener("mousedown", onDoc)
    return () => document.removeEventListener("mousedown", onDoc)
  }, [])

  // O campo vira a peça escolhida (e vice-versa): sem isto, o foco do teclado voltaria ao começo da página.
  useEffect(() => {
    if (!moveFocus.current) return
    moveFocus.current = false
    ;(input.current ?? change.current)?.focus()
  }, [value])

  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView?.({ block: "nearest" })
  }, [active])

  function close() {
    setOpen(false)
    setActive(-1)
  }

  function choose(id: string) {
    moveFocus.current = true
    onChange(id)
    setQuery("")
    close()
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") close()
    if (event.key === "Enter" && showing && filtered[active]) {
      event.preventDefault()
      choose(filtered[active].id)
    }
    if ((event.key === "ArrowDown" || event.key === "ArrowUp") && filtered.length) {
      event.preventDefault()
      setOpen(true)
      const last = filtered.length - 1
      if (event.key === "ArrowDown") setActive(active >= last ? 0 : active + 1)
      else setActive(active <= 0 ? last : active - 1)
    }
  }

  return (
    <div className="search-select" ref={box} onBlur={(event) => { if (!box.current?.contains(event.relatedTarget)) close() }}>
      <label className="field-label" htmlFor={inputId}>
        {label}
      </label>
      {selected ? (
        <div className="picked">
          <div>
            <strong>{selected.label}</strong>
            {selected.hint && <span>{selected.hint}</span>}
          </div>
          <button ref={change} type="button" className="picked-x" aria-label={`Trocar ${selected.label}`} title="Trocar" disabled={disabled}
            onClick={() => { moveFocus.current = true; onChange("") }}>
            <span aria-hidden="true">✕</span>
          </button>
        </div>
      ) : (
        <>
          <input
            ref={input}
            id={inputId}
            role="combobox"
            autoComplete="off"
            aria-autocomplete="list"
            disabled={disabled}
            value={query}
            placeholder={placeholder}
            aria-expanded={showing}
            aria-controls={listId}
            aria-activedescendant={showing && filtered[active] ? optionId(active) : undefined}
            onChange={(event) => {
              setQuery(event.target.value)
              setOpen(true)
              // Quem digitou vê marcada a opção que o Enter escolhe.
              setActive(event.target.value.trim() ? 0 : -1)
            }}
            onFocus={() => setOpen(true)}
            onKeyDown={onKeyDown}
          />
          {showing && (
            <ul id={listId} role="listbox" aria-label={label} tabIndex={-1} ref={list}>
              {!query.trim() && topLabel && filtered.length > 0 && <li className="list-head" role="presentation">{topLabel}</li>}
              {filtered.length === 0 && <li className="muted" role="presentation">{empty}</li>}
              {filtered.map((option, index) => (
                <li key={option.id} role="presentation">
                  <button
                    type="button"
                    role="option"
                    id={optionId(index)}
                    tabIndex={-1}
                    aria-selected={index === active}
                    // O foco fica no campo; sem isto, o clique fecharia a lista antes de escolher.
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => choose(option.id)}
                  >
                    <strong>{option.label}</strong>
                    {option.hint && <span>{option.hint}</span>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  )
}
