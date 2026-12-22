import { useEffect } from 'react'

/** Set the document title (and optional meta description) for a page. */
export function usePageTitle(title: string, description?: string) {
  useEffect(() => {
    document.title = title
    if (description) {
      let tag = document.head.querySelector<HTMLMetaElement>('meta[name="description"]')
      if (!tag) {
        tag = document.createElement('meta')
        tag.setAttribute('name', 'description')
        document.head.appendChild(tag)
      }
      tag.setAttribute('content', description)
    }
  }, [title, description])
}
