import { Fragment, type ReactNode } from 'react'

/** Minimal, safe markdown renderer (headings, lists, bold) - no HTML injection. */
function inline(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*)/g)
  return parts.map((part, index) =>
    part.startsWith('**') && part.endsWith('**') ? (
      <strong key={index}>{part.slice(2, -2)}</strong>
    ) : (
      <Fragment key={index}>{part}</Fragment>
    ),
  )
}

export function Markdown({ text, className = '' }: { text: string; className?: string }) {
  const lines = text.split(/\r?\n/)
  const blocks: ReactNode[] = []
  let paragraph: string[] = []
  let list: string[] = []

  const flushParagraph = () => {
    if (paragraph.length) {
      blocks.push(<p key={`p-${blocks.length}`}>{inline(paragraph.join(' '))}</p>)
      paragraph = []
    }
  }
  const flushList = () => {
    if (list.length) {
      blocks.push(
        <ul key={`u-${blocks.length}`}>
          {list.map((item, index) => (
            <li key={index}>{inline(item)}</li>
          ))}
        </ul>,
      )
      list = []
    }
  }

  for (const raw of lines) {
    const line = raw.trimEnd()
    if (!line.trim()) {
      flushParagraph()
      flushList()
    } else if (line.startsWith('### ')) {
      flushParagraph()
      flushList()
      blocks.push(<h3 key={`h3-${blocks.length}`}>{inline(line.slice(4))}</h3>)
    } else if (line.startsWith('## ')) {
      flushParagraph()
      flushList()
      blocks.push(<h2 key={`h2-${blocks.length}`}>{inline(line.slice(3))}</h2>)
    } else if (/^[-*] /.test(line.trim())) {
      flushParagraph()
      list.push(line.trim().slice(2))
    } else {
      flushList()
      paragraph.push(line.trim())
    }
  }
  flushParagraph()
  flushList()

  return <div className={`prose-guide ${className}`}>{blocks}</div>
}
