import { useEffect, useRef, useState } from 'react'

/**
 * Browser speech helpers for the assistant.
 *
 * Honest about support: recognition and synthesis are browser features that
 * vary by device, and Bangla support especially. Nothing is recorded or sent
 * by this code itself - it only drives the browser APIs the user consented to.
 */

interface SpeechResultEventLike {
  results: { length: number; [index: number]: { isFinal: boolean; 0: { transcript: string } } }
}

interface SpeechRecognitionLike {
  lang: string
  continuous: boolean
  interimResults: boolean
  start: () => void
  stop: () => void
  onresult: ((event: SpeechResultEventLike) => void) | null
  onerror: ((event: { error?: string }) => void) | null
  onend: (() => void) | null
}

type SpeechRecognitionConstructor = new () => SpeechRecognitionLike
type SpeechWindow = Window & {
  SpeechRecognition?: SpeechRecognitionConstructor
  webkitSpeechRecognition?: SpeechRecognitionConstructor
}

export function useSpeechRecognition(
  lang: string,
  onText: (text: string, final: boolean) => void,
) {
  const [supported, setSupported] = useState(false)
  const [listening, setListening] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null)
  const onTextRef = useRef(onText)
  onTextRef.current = onText

  useEffect(() => {
    const speechWindow = window as SpeechWindow
    const Constructor = speechWindow.SpeechRecognition ?? speechWindow.webkitSpeechRecognition
    if (!Constructor) {
      setSupported(false)
      return
    }
    setSupported(true)
    const recognition = new Constructor()
    recognition.lang = lang
    recognition.continuous = false
    recognition.interimResults = true
    recognition.onresult = (event) => {
      const result = event.results[event.results.length - 1]
      if (result) onTextRef.current(result[0].transcript, result.isFinal)
    }
    recognition.onerror = (event) => {
      setError(event.error ?? 'unknown')
      setListening(false)
    }
    recognition.onend = () => setListening(false)
    recognitionRef.current = recognition
    return () => {
      try {
        recognition.stop()
      } catch {
        /* already stopped */
      }
      recognitionRef.current = null
    }
  }, [lang])

  const start = () => {
    setError(null)
    try {
      recognitionRef.current?.start()
      setListening(true)
    } catch {
      setListening(false)
    }
  }
  const stop = () => {
    try {
      recognitionRef.current?.stop()
    } catch {
      /* not running */
    }
    setListening(false)
  }

  return { supported, listening, error, start, stop }
}

export function useSpeechSynthesis() {
  const [supported, setSupported] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([])

  useEffect(() => {
    if (!('speechSynthesis' in window)) return
    setSupported(true)
    const load = () => setVoices(window.speechSynthesis.getVoices())
    load()
    window.speechSynthesis.addEventListener('voiceschanged', load)
    return () => {
      window.speechSynthesis.removeEventListener('voiceschanged', load)
      window.speechSynthesis.cancel()
    }
  }, [])

  const hasVoiceFor = (lang: string) =>
    voices.some((voice) => voice.lang.toLowerCase().startsWith(lang.slice(0, 2).toLowerCase()))

  const speak = (text: string, lang: string) => {
    if (!supported || !text.trim()) return
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = lang
    const voice = voices.find((item) => item.lang.toLowerCase().startsWith(lang.slice(0, 2).toLowerCase()))
    if (voice) utterance.voice = voice
    utterance.onend = () => setSpeaking(false)
    utterance.onerror = () => setSpeaking(false)
    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(utterance)
    setSpeaking(true)
  }

  const stop = () => {
    window.speechSynthesis.cancel()
    setSpeaking(false)
  }

  return { supported, speaking, speak, stop, hasVoiceFor }
}
