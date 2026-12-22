import { useCallback, useEffect, useRef, useState, type DependencyList } from 'react'

interface AsyncState<T> {
  data: T | null
  error: unknown
  loading: boolean
}

/**
 * Load data on mount / when deps change, with a reload function.
 * A stale response from a previous run never overwrites a newer one.
 */
export function useAsync<T>(loader: () => Promise<T>, deps: DependencyList = []) {
  const [state, setState] = useState<AsyncState<T>>({ data: null, error: null, loading: true })
  const [nonce, setNonce] = useState(0)
  const runId = useRef(0)

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const stableLoader = useCallback(loader, deps)

  useEffect(() => {
    const id = ++runId.current
    setState((current) => ({ ...current, loading: true, error: null }))
    stableLoader()
      .then((data) => {
        if (id === runId.current) setState({ data, error: null, loading: false })
      })
      .catch((error: unknown) => {
        if (id === runId.current) setState({ data: null, error, loading: false })
      })
    return () => {
      runId.current += 1
    }
  }, [stableLoader, nonce])

  const reload = useCallback(() => setNonce((value) => value + 1), [])
  return { ...state, reload, setData: (data: T) => setState({ data, error: null, loading: false }) }
}
