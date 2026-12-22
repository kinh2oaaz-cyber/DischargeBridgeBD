import { useEffect, useRef, useState } from 'react'
import { Bot, MessageSquarePlus, Mic, Send, Sparkles, Square, Trash2, User, Volume2, VolumeX } from 'lucide-react'
import { Markdown } from '../components/Markdown'
import { WarningPanel } from '../components/WarningPanel'
import { EmptyState, InlineNotice, LoadingState } from '../components/ui/feedback'
import { ConfirmDialog } from '../components/ui/overlay'
import { PageHeader, SectionCard } from '../components/ui/layout'
import { useToast } from '../components/ui/toast'
import { useAsync } from '../hooks/useAsync'
import { usePageTitle } from '../hooks/usePageTitle'
import { useSpeechRecognition, useSpeechSynthesis } from '../hooks/useSpeech'
import { useLocale, useT } from '../i18n'
import { api } from '../services/api'
import { errorText } from '../services/errors'
import type {
  AssistantConversation,
  AssistantConversationDetail,
  AssistantMessage,
  AssistantReply,
  WarningSummary,
} from '../types/api'

const SUGGESTIONS = ['assistant.suggest1', 'assistant.suggest2', 'assistant.suggest3', 'assistant.suggest4']

function MessageBubble({ message, onListen }: { message: AssistantMessage; onListen?: (text: string) => void }) {
  const t = useT()
  const isUser = message.role === 'user'
  return (
    <li className={`flex gap-3 ${isUser ? 'flex-row-reverse' : ''}`}>
      <span
        className={`mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full ${
          isUser ? 'bg-surface-sunken text-ink' : 'bg-primary-soft text-primary-strong'
        }`}
        aria-hidden="true"
      >
        {isUser ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
      </span>
      <div className={`min-w-0 max-w-[85%] ${isUser ? 'text-right' : ''}`}>
        <div
          className={`inline-block rounded-card px-4 py-2.5 text-left text-sm ${
            isUser ? 'bg-primary text-white' : 'border border-line bg-surface text-ink'
          }`}
        >
          {isUser ? <p className="whitespace-pre-line">{message.content}</p> : <Markdown text={message.content} />}
        </div>
        {!isUser ? (
          <div className="mt-1 space-y-1 text-left">
            {onListen ? (
              <button
                type="button"
                className="inline-flex items-center gap-1 text-caption font-medium text-primary hover:underline"
                onClick={() => onListen(message.content)}
              >
                <Volume2 className="h-3.5 w-3.5" aria-hidden="true" /> {t('assistant.listen')}
              </button>
            ) : null}
            {message.status === 'fallback' ? (
              <p className="text-caption text-warning">{t('assistant.fallbackNote')}</p>
            ) : null}
            {message.status === 'emergency' ? (
              <p className="text-caption font-semibold text-danger">{t('assistant.emergencyNote')}</p>
            ) : null}
            {message.sources.length ? (
              <ul className="space-y-0.5">
                {message.sources.map((source) => (
                  <li key={source.url}>
                    <a href={source.url} target="_blank" rel="noreferrer noopener" className="text-caption text-primary underline underline-offset-2">
                      {source.title}
                    </a>
                  </li>
                ))}
              </ul>
            ) : null}
            {message.safety_flags.length && message.status === 'fallback' ? (
              <p className="text-caption text-ink-faint">{t('assistant.screened')}</p>
            ) : null}
          </div>
        ) : null}
      </div>
    </li>
  )
}

export default function Assistant() {
  const t = useT()
  const { locale } = useLocale()
  const toast = useToast()
  usePageTitle(`${t('nav.assistant')} - DischargeBridge BD`)

  const [refresh, setRefresh] = useState(0)
  const [activeId, setActiveId] = useState<string | null>(null)
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [warning, setWarning] = useState<WarningSummary | null>(null)
  const [providerAvailable, setProviderAvailable] = useState<boolean | null>(null)
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null)
  const endRef = useRef<HTMLDivElement | null>(null)
  const speechLang = locale === 'bn' ? 'bn-BD' : 'en-US'
  const recognition = useSpeechRecognition(speechLang, (text) => setInput(text))
  const synthesis = useSpeechSynthesis()
  const listen = (text: string) => {
    if (!synthesis.hasVoiceFor(speechLang)) toast.info(t('assistant.noVoice'))
    synthesis.speak(text, speechLang)
  }

  const conversations = useAsync(
    () => api.get<AssistantConversation[]>('/api/v1/assistant/conversations'),
    [refresh],
  )
  const detail = useAsync(
    () =>
      activeId
        ? api.get<AssistantConversationDetail>(`/api/v1/assistant/conversations/${activeId}`)
        : Promise.resolve(null),
    [activeId, refresh],
  )

  useEffect(() => {
    if (!activeId && conversations.data?.length) setActiveId(conversations.data[0].id)
  }, [conversations.data, activeId])

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'nearest' })
  }, [detail.data?.messages.length, sending])

  const startConversation = async () => {
    try {
      const conversation = await api.post<AssistantConversation>('/api/v1/assistant/conversations', { locale })
      setRefresh((value) => value + 1)
      setActiveId(conversation.id)
      setWarning(null)
      setProviderAvailable(null)
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  const send = async (text?: string) => {
    const content = (text ?? input).trim()
    if (!content) return
    let conversationId = activeId
    setSending(true)
    setWarning(null)
    try {
      if (!conversationId) {
        const conversation = await api.post<AssistantConversation>('/api/v1/assistant/conversations', { locale })
        conversationId = conversation.id
        setActiveId(conversation.id)
      }
      const reply = await api.post<AssistantReply>(
        `/api/v1/assistant/conversations/${conversationId}/messages`,
        { content, locale },
      )
      setInput('')
      setWarning(reply.warning.matches.length ? reply.warning : null)
      setProviderAvailable(reply.provider_available)
      setRefresh((value) => value + 1)
    } catch (err) {
      toast.error(errorText(err))
    } finally {
      setSending(false)
    }
  }

  const removeConversation = async (id: string) => {
    try {
      await api.delete(`/api/v1/assistant/conversations/${id}`)
      if (activeId === id) setActiveId(null)
      setConfirmDelete(null)
      setRefresh((value) => value + 1)
      toast.success(t('assistant.deleted'))
    } catch (err) {
      toast.error(errorText(err))
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('nav.assistant')}
        subtitle={t('assistant.subtitle')}
        actions={
          <button type="button" className="btn btn-primary" onClick={startConversation}>
            <MessageSquarePlus className="h-4 w-4" aria-hidden="true" /> {t('assistant.new')}
          </button>
        }
      />

      <p className="rounded-control bg-info-soft px-4 py-3 text-sm text-info">{t('assistant.notice')}</p>

      <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
        <SectionCard title={t('assistant.history')} className="self-start">
          {conversations.loading ? (
            <LoadingState />
          ) : !conversations.data?.length ? (
            <p className="text-sm text-ink-soft">{t('assistant.noConversations')}</p>
          ) : (
            <ul className="space-y-1">
              {conversations.data.map((conversation) => (
                <li key={conversation.id} className="group flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => {
                      setActiveId(conversation.id)
                      setWarning(null)
                      setProviderAvailable(null)
                    }}
                    aria-current={activeId === conversation.id ? 'true' : undefined}
                    className={`min-w-0 flex-1 truncate rounded-control px-2 py-2 text-left text-sm ${
                      activeId === conversation.id ? 'bg-primary-soft font-medium text-primary-strong' : 'text-ink-soft hover:bg-surface-sunken'
                    }`}
                  >
                    {conversation.title || t('assistant.untitled')}
                  </button>
                  <button
                    type="button"
                    className="rounded p-1.5 text-ink-faint hover:text-danger"
                    onClick={() => setConfirmDelete(conversation.id)}
                    aria-label={t('assistant.delete')}
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <SectionCard title={t('assistant.chat')} className="min-h-[28rem]">
          {detail.loading && activeId ? (
            <LoadingState />
          ) : !detail.data?.messages.length ? (
            <div className="space-y-4">
              <EmptyState
                icon={<Sparkles className="h-8 w-8" />}
                title={t('assistant.welcome')}
                body={t('assistant.welcomeBody')}
              />
              <div className="flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((key) => (
                  <button key={key} type="button" className="btn btn-secondary min-h-9 text-left text-caption" onClick={() => send(t(key))}>
                    {t(key)}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <ul className="space-y-4">
              {detail.data.messages.map((message) => (
                <MessageBubble
                  key={message.id}
                  message={message}
                  onListen={synthesis.supported ? listen : undefined}
                />
              ))}
              {sending ? (
                <li className="flex items-center gap-2 text-sm text-ink-soft" aria-live="polite">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-primary" /> {t('assistant.thinking')}
                </li>
              ) : null}
              <div ref={endRef} />
            </ul>
          )}

          {warning ? <div className="mt-4"><WarningPanel warning={warning} /></div> : null}
          {providerAvailable === false ? (
            <div className="mt-3">
              <InlineNotice tone="warning">{t('assistant.providerUnavailable')}</InlineNotice>
            </div>
          ) : null}

          <form
            className="mt-4 flex items-end gap-2"
            onSubmit={(event) => {
              event.preventDefault()
              void send()
            }}
          >
            <label htmlFor="assistant-input" className="sr-only">
              {t('assistant.inputLabel')}
            </label>
            <textarea
              id="assistant-input"
              className="input min-h-11 flex-1 resize-y"
              rows={2}
              maxLength={3000}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey) {
                  event.preventDefault()
                  void send()
                }
              }}
              placeholder={t('assistant.placeholder')}
              disabled={sending}
            />
            <button
              type="button"
              className={`btn min-h-11 px-3 ${recognition.listening ? 'btn-danger' : 'btn-secondary'}`}
              onClick={() => (recognition.listening ? recognition.stop() : recognition.start())}
              disabled={!recognition.supported || sending}
              aria-pressed={recognition.listening}
              aria-label={recognition.listening ? t('assistant.stopListening') : t('assistant.voiceInput')}
              title={recognition.supported ? undefined : t('assistant.voiceUnsupported')}
            >
              {recognition.listening ? (
                <Square className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Mic className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
            <button type="submit" className="btn btn-primary min-h-11" disabled={sending || !input.trim()}>
              <Send className="h-4 w-4" aria-hidden="true" />
              <span className="sr-only sm:not-sr-only">{t('assistant.send')}</span>
            </button>
          </form>
          <p className="mt-2 text-caption text-ink-faint">
            {recognition.supported ? t('assistant.voicePrivacy') : t('assistant.voiceUnsupported')}
          </p>
          {synthesis.speaking ? (
            <button type="button" className="mt-1 inline-flex items-center gap-1 text-caption text-primary" onClick={synthesis.stop}>
              <VolumeX className="h-3.5 w-3.5" aria-hidden="true" /> {t('assistant.stopSpeaking')}
            </button>
          ) : null}
          <p className="mt-2 text-caption text-ink-faint">{t('assistant.disclaimer')}</p>
        </SectionCard>
      </div>

      <ConfirmDialog
        open={confirmDelete !== null}
        title={t('assistant.deleteTitle')}
        body={t('assistant.deleteBody')}
        confirmLabel={t('common.delete')}
        tone="danger"
        onConfirm={() => confirmDelete && removeConversation(confirmDelete)}
        onClose={() => setConfirmDelete(null)}
      />
    </div>
  )
}
