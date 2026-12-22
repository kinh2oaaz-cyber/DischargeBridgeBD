const TONES: Record<string, string> = {
  // discharge records
  draft: 'badge-neutral',
  extracted: 'badge-info',
  reviewed: 'badge-warning',
  verified: 'badge-success',
  archived: 'badge-neutral',
  // care items
  active: 'badge-success',
  completed: 'badge-success',
  stopped: 'badge-danger',
  cancelled: 'badge-neutral',
  scheduled: 'badge-info',
  missed: 'badge-danger',
  rescheduled: 'badge-warning',
  pending: 'badge-warning',
  done: 'badge-success',
  taken: 'badge-success',
  skipped: 'badge-warning',
  // warnings / review
  open: 'badge-warning',
  acknowledged: 'badge-info',
  resolved: 'badge-success',
  info: 'badge-info',
  contact_professional: 'badge-warning',
  urgent_medical_evaluation: 'badge-danger',
  emergency: 'badge-danger',
  approved: 'badge-success',
  in_review: 'badge-info',
  retired: 'badge-neutral',
  // notifications / consents
  sent: 'badge-success',
  not_sent: 'badge-neutral',
  failed: 'badge-danger',
  revoked: 'badge-neutral',
  needs_manual: 'badge-warning',
  complete: 'badge-success',
  overdue: 'badge-danger',
}

const LABELS: Record<string, string> = {
  info: 'Information',
  contact_professional: 'Contact a professional',
  urgent_medical_evaluation: 'Urgent - get seen today',
  emergency: 'Emergency',
  in_review: 'In review',
  not_sent: 'Not sent',
  needs_manual: 'Needs manual text',
}

export function StatusBadge({ status }: { status: string | null | undefined }) {
  if (!status) return null
  const tone = TONES[status] ?? 'badge-neutral'
  const label = LABELS[status] ?? status.replace(/_/g, ' ')
  return <span className={`badge ${tone}`}>{label.charAt(0).toUpperCase() + label.slice(1)}</span>
}
