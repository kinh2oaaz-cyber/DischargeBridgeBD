import { ApiError } from './api'

/** Human-readable message for any thrown error. */
export function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof TypeError) {
    return 'We could not reach the server. Check your connection and try again.'
  }
  if (error instanceof Error && error.message) return error.message
  return 'Something went wrong. Please try again.'
}

/** Per-field validation messages from a 422 response. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (error instanceof ApiError && error.fields) {
    const map: Record<string, string> = {}
    for (const [field, messages] of Object.entries(error.fields)) {
      // "body.email" / "email" -> "email"
      const key = field.split('.').pop() ?? field
      map[key] = messages[0] ?? 'Invalid value'
    }
    return map
  }
  return {}
}
