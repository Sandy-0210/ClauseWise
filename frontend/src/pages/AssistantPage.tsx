import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { AnimatePresence, motion } from 'framer-motion'
import { Bot, History, Info, Loader2, MessagesSquare, RotateCw, Sparkles, X } from 'lucide-react'
import { Button, EmptyState, LoadError } from '@/components/ui'
import { errorMessage, useAsync } from '@/hooks/useAsync'
import { ChatMessageView, MessageContent } from '@/components/assistant/ChatMessageView'
import { Composer } from '@/components/assistant/Composer'
import { ScopePicker } from '@/components/assistant/ScopePicker'
import { SessionList } from '@/components/assistant/SessionList'
import { DocumentPreviewModal } from '@/components/contract-details/DocumentPreviewModal'
import { suggestedQuestions, titleFromQuestion, type ScopeValue } from '@/lib/chat'
import {
  askQuestion,
  createSession,
  deleteSession,
  getSession,
  listChatContracts,
  listSessions,
  renameSession,
  setFeedback,
  updateScope,
} from '@/services/chat'
import { getContractDetails } from '@/services/contractDetails'
import type { ChatSession, ChatSource, ContractDocument } from '@/types'

/** An answer that is still being produced (not yet saved as a message). */
interface Pending {
  sessionId: number
  question: string
  partial: string
  phase: 'searching' | 'answering'
}

export function AssistantPage() {
  const { sessionId: sessionParam } = useParams()
  const sessionId = sessionParam ? Number(sessionParam) : null
  const [params] = useSearchParams()
  const navigate = useNavigate()

  // Deep link from other pages: /assistant?contract=101&q=Explain%20this%20clause
  const linkedContract = Number(params.get('contract')) || null
  const linkedQuestion = params.get('q')

  const contractsLoad = useAsync(listChatContracts)
  const contracts = contractsLoad.data ?? []
  const { data: sessions, error: sessionsError, retry: refreshSessions } = useAsync(listSessions)
  const [session, setSession] = useState<ChatSession | null>(null)
  const [notFoundId, setNotFoundId] = useState<number | null>(null)
  // A saved chat that failed to open: which id, why, and a counter that "Try again" bumps to re-run the load.
  const [sessionError, setSessionError] = useState<{ id: number; message: string } | null>(null)
  const [sessionAttempt, setSessionAttempt] = useState(0)
  const [draftScope, setDraftScope] = useState<ScopeValue>(() => (linkedContract ? { scope: 'selected', contractIds: [linkedContract] } : { scope: 'all', contractIds: [] }))
  const [input, setInput] = useState('')
  const [pending, setPending] = useState<Pending | null>(null)
  const [highlight, setHighlight] = useState<{ messageId: number; n: number } | null>(null)
  const [preview, setPreview] = useState<{ doc: ContractDocument; page: number } | null>(null)
  const [historyOpen, setHistoryOpen] = useState(false)

  const abortRef = useRef<AbortController | null>(null)
  const sessionRef = useRef<ChatSession | null>(null) // latest session, readable inside effects without re-running them
  const scrollRef = useRef<HTMLDivElement>(null)
  const stickToBottom = useRef(true)

  useEffect(() => {
    sessionRef.current = session
  }, [session])

  // The session on screen is only "active" if it matches the URL. (Derived, so no reset effect is needed.)
  const active = session && session.id === sessionId ? session : null
  const sessionFailed = sessionId !== null && sessionError?.id === sessionId
  const loadingSession = sessionId !== null && !active && notFoundId !== sessionId && !sessionFailed
  const scope: ScopeValue = active ? { scope: active.scope, contractIds: active.contractIds } : draftScope

  useEffect(() => {
    return () => abortRef.current?.abort() // leaving the page stops any answer in progress
  }, [])

  // Load the session named in the URL (skipped when it's the one we just created and already hold).
  useEffect(() => {
    if (sessionId === null || sessionRef.current?.id === sessionId) return
    let ignore = false
    getSession(sessionId)
      .then((s) => {
        if (ignore) return
        if (s) setSession(s)
        else setNotFoundId(sessionId)
      })
      .catch((e) => !ignore && setSessionError({ id: sessionId, message: errorMessage(e) }))
    return () => {
      ignore = true
    }
  }, [sessionId, sessionAttempt])

  const retrySession = () => {
    setSessionError(null)
    setSessionAttempt((a) => a + 1)
  }

  useEffect(() => {
    document.title = `${active?.title ?? 'AI Assistant'} · ClauseWise`
  }, [active?.title])

  // ---------- scrolling ----------
  const onScroll = () => {
    const el = scrollRef.current
    if (el) stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120
  }
  // useLayoutEffect: scroll before the browser paints, so new text never "jumps" into view.
  useLayoutEffect(() => {
    const el = scrollRef.current
    if (el && stickToBottom.current) el.scrollTop = el.scrollHeight
  }, [pending?.partial, pending?.phase, active?.messages.length, sessionId])

  // ---------- asking ----------
  const send = useCallback(
    async (raw: string) => {
      const question = raw.trim()
      if (!question || abortRef.current) return
      setInput('')
      stickToBottom.current = true

      let target = sessionRef.current && sessionRef.current.id === sessionId ? sessionRef.current : null
      if (!target) {
        // First question of a new chat: create the session, titled after the question.
        try {
          target = await createSession({ title: titleFromQuestion(question), ...draftScope })
        } catch (e) {
          setInput(question) // give the question back so nothing the user typed is lost
          toast.error(errorMessage(e))
          return
        }
        sessionRef.current = target
        setSession(target)
        navigate(`/assistant/${target.id}`, { replace: true }) // replace: also drops ?contract=&q= from the URL
      }

      const controller = new AbortController()
      abortRef.current = controller
      const sid = target.id
      setPending({ sessionId: sid, question, partial: '', phase: 'searching' })
      try {
        const { user, assistant } = await askQuestion(
          sid,
          question,
          {
            onRetrieved: () => setPending((p) => p && { ...p, phase: 'answering' }),
            onToken: (partial) => setPending((p) => p && { ...p, partial }),
          },
          controller.signal,
        )
        setSession((cur) => (cur && cur.id === sid ? { ...cur, messages: assistant ? [...cur.messages, user, assistant] : [...cur.messages, user] } : cur))
      } catch (e) {
        // Nothing was saved (e.g. Ollama or the search index isn't running): say why and give the question back.
        setInput((current) => current || question)
        toast.error(errorMessage(e, 'Something went wrong while answering. Please try again.'), { duration: 6000 })
      } finally {
        abortRef.current = null
        setPending(null)
        refreshSessions()
      }
    },
    [draftScope, navigate, refreshSessions, sessionId],
  )

  // Auto-ask a question passed in the URL (e.g. "Ask AI" on a clause) — exactly once.
  const autoAsked = useRef(false)
  useEffect(() => {
    if (autoAsked.current || sessionId !== null || !linkedQuestion) return
    autoAsked.current = true
    void send(linkedQuestion)
  }, [linkedQuestion, send, sessionId])

  const stop = () => abortRef.current?.abort()

  // ---------- other actions ----------
  const changeScope = async (v: ScopeValue) => {
    if (active) {
      setSession({ ...active, ...v }) // optimistic
      try {
        await updateScope(active.id, v.scope, v.contractIds)
      } catch (e) {
        setSession(active) // roll back
        toast.error(errorMessage(e))
        return
      }
      refreshSessions()
      toast.success('Scope updated — new questions use these contracts')
    } else {
      setDraftScope(v)
    }
  }

  const newChat = () => {
    stop()
    setDraftScope({ scope: 'all', contractIds: [] })
    setInput('')
    setHistoryOpen(false)
    navigate('/assistant')
  }

  // Rename/delete: show the error, then re-throw so the dialog in SessionList stays open.
  const onRename = async (id: number, title: string) => {
    await renameSession(id, title).catch((e) => {
      toast.error(errorMessage(e))
      throw e
    })
    if (active?.id === id) setSession({ ...active, title: title.trim() })
    refreshSessions()
    toast.success('Chat renamed')
  }

  const onDelete = async (id: number) => {
    await deleteSession(id).catch((e) => {
      toast.error(errorMessage(e))
      throw e
    })
    refreshSessions()
    toast.success('Chat deleted')
    if (active?.id === id) navigate('/assistant', { replace: true })
  }

  const onCite = (messageId: number, n: number) => {
    setHighlight({ messageId, n })
    document.getElementById(`src-${messageId}-${n}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }

  const openSource = async (src: ChatSource) => {
    if (src.contractId === null) return toast.error('That contract was deleted after this answer; the quoted passage is all that is left.')
    const details = await getContractDetails(src.contractId).catch(() => null)
    const doc = details?.documents.find((d) => d.id === src.documentId) ?? details?.documents[0]
    if (!doc) return toast.error('That document is no longer available.')
    setPreview({ doc, page: src.pageNumber })
  }

  const onFeedback = async (messageId: number, f: 'up' | 'down' | null) => {
    if (!active) return
    setSession({ ...active, messages: active.messages.map((m) => (m.id === messageId ? { ...m, feedback: f } : m)) })
    await setFeedback(active.id, messageId, f)
    if (f) toast.success('Thanks for the feedback')
  }

  // ---------- render ----------
  const singleType = scope.scope === 'selected' && scope.contractIds.length === 1 ? (contracts.find((c) => c.id === scope.contractIds[0])?.contractType ?? null) : null
  const showPending = pending && pending.sessionId === (active?.id ?? -1)
  const isEmpty = !active || (active.messages.length === 0 && !showPending)

  const history = <SessionList sessions={sessions} error={sessionsError} onRetry={refreshSessions} onNewChat={newChat} onRename={onRename} onDelete={onDelete} onNavigate={() => setHistoryOpen(false)} />

  return (
    // Bleed to the edges of the content area and fill the screen height under the top bar (4 rem).
    <div className="-mx-4 -my-6 flex h-[calc(100dvh-4rem)] sm:-mx-6 lg:-mx-8 lg:-my-8">
      {/* Chat history: a column from 1280 px (xl), a drawer below — the chat itself needs the width. */}
      <aside className="hidden w-72 shrink-0 border-r border-border bg-surface xl:block">{history}</aside>
      <AnimatePresence>
        {historyOpen && (
          <div className="fixed inset-0 z-40 xl:hidden">
            <motion.div className="absolute inset-0 bg-black/40" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setHistoryOpen(false)} aria-hidden />
            <motion.div
              className="absolute inset-y-0 left-0 w-80 max-w-[85vw] bg-surface shadow-pop"
              initial={{ x: '-100%' }}
              animate={{ x: 0 }}
              exit={{ x: '-100%' }}
              transition={{ type: 'tween', duration: 0.2 }}
              role="dialog"
              aria-label="Chat history"
            >
              <button onClick={() => setHistoryOpen(false)} className="absolute top-3 right-3 z-10 cursor-pointer rounded-lg p-1.5 text-fg-muted hover:bg-surface-muted" aria-label="Close chat history">
                <X className="size-4" />
              </button>
              <div className="h-full pt-10">{history}</div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      <section className="flex min-w-0 flex-1 flex-col" aria-label="Chat">
        {/* Header */}
        <div className="flex items-center gap-2 border-b border-border px-4 py-3 sm:px-6">
          <Button variant="ghost" size="icon" className="xl:hidden" onClick={() => setHistoryOpen(true)} aria-label="Open chat history">
            <History className="size-4" />
          </Button>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-base font-semibold">{active?.title ?? 'New chat'}</h1>
          </div>
          <div className="flex min-w-0 items-center gap-2">
            <span className="hidden text-xs text-fg-subtle sm:inline">Searching:</span>
            {contractsLoad.error && !contractsLoad.data ? (
              <Button variant="outline" size="sm" leftIcon={<RotateCw className="size-3.5" />} onClick={contractsLoad.retry} title={contractsLoad.error}>
                Retry loading contracts
              </Button>
            ) : (
              <ScopePicker value={scope} contracts={contracts} onChange={changeScope} disabled={!!pending} />
            )}
          </div>
        </div>

        {/* Messages */}
        <div ref={scrollRef} onScroll={onScroll} className="flex-1 overflow-y-auto px-4 py-6 sm:px-6" aria-live="polite" aria-busy={!!pending}>
          <div className="mx-auto max-w-3xl space-y-6">
            {sessionFailed ? (
              <LoadError title="Couldn't open this chat" message={sessionError?.message} onRetry={retrySession} />
            ) : notFoundId === sessionId && sessionId !== null ? (
              <EmptyState icon={<MessagesSquare />} title="Chat not found" description="It may have been deleted." action={<Button onClick={newChat}>Start a new chat</Button>} />
            ) : loadingSession ? (
              <div className="flex items-center justify-center gap-2 py-16 text-sm text-fg-muted">
                <Loader2 className="size-4 animate-spin" aria-hidden /> Loading chat…
              </div>
            ) : isEmpty ? (
              <div className="py-8 text-center sm:py-12">
                <span className="mx-auto mb-4 flex size-12 items-center justify-center rounded-2xl bg-primary-soft text-primary-soft-fg">
                  <Sparkles className="size-6" aria-hidden />
                </span>
                <h2 className="text-xl font-semibold tracking-tight">Ask anything about your contracts</h2>
                <p className="mx-auto mt-2 max-w-md text-sm text-fg-muted">Answers come only from your documents, with the page they came from. If the answer isn't there, I'll say so.</p>
                <div className="mx-auto mt-6 grid max-w-xl gap-2 sm:grid-cols-2">
                  {suggestedQuestions(singleType).map((q) => (
                    <button
                      key={q}
                      onClick={() => send(q)}
                      disabled={!!pending}
                      className="cursor-pointer rounded-xl border border-border bg-surface px-4 py-3 text-left text-sm text-fg transition-colors hover:border-primary/50 hover:bg-surface-muted disabled:opacity-50"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <>
                {active?.messages.map((m) => (
                  <ChatMessageView
                    key={m.id}
                    message={m}
                    highlightedSource={highlight?.messageId === m.id ? highlight.n : null}
                    onCite={(n) => onCite(m.id, n)}
                    onOpenSource={openSource}
                    onFeedback={m.role === 'assistant' ? (f) => onFeedback(m.id, f) : undefined}
                  />
                ))}
                {showPending && (
                  <>
                    <div className="flex justify-end">
                      <div className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm whitespace-pre-wrap text-primary-fg">{pending.question}</div>
                    </div>
                    <div className="flex gap-3">
                      <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary-soft-fg">
                        <Bot className="size-4" aria-hidden />
                      </span>
                      <div className="min-w-0 flex-1 pt-1 text-sm text-fg">
                        {pending.phase === 'searching' || !pending.partial ? (
                          <span className="flex items-center gap-2 text-fg-muted">
                            <Loader2 className="size-4 animate-spin" aria-hidden /> Searching your documents…
                          </span>
                        ) : (
                          <>
                            {/* Citations aren't clickable until the answer is saved with its sources. */}
                            <MessageContent text={pending.partial} onCite={() => {}} citeOk={() => false} />
                            <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-primary align-middle" aria-hidden />
                          </>
                        )}
                      </div>
                    </div>
                  </>
                )}
              </>
            )}
          </div>
        </div>

        {/* Composer */}
        <div className="border-t border-border bg-bg px-4 pt-3 pb-4 sm:px-6">
          <div className="mx-auto max-w-3xl">
            <Composer value={input} onChange={setInput} onSend={() => send(input)} onStop={stop} busy={!!pending} disabled={loadingSession || (notFoundId === sessionId && sessionId !== null)} />
            <p className="mt-2 flex items-center justify-center gap-1.5 text-center text-[11px] text-fg-subtle">
              <Info className="size-3" aria-hidden /> AI can make mistakes — check the cited pages. This is not legal advice.
            </p>
          </div>
        </div>
      </section>

      <DocumentPreviewModal document={preview?.doc ?? null} page={preview?.page ?? 1} onPageChange={(p) => setPreview((s) => s && { ...s, page: p })} onClose={() => setPreview(null)} />
    </div>
  )
}
