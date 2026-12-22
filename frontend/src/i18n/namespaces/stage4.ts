/** Stage 4 copy: personalised recovery insights. */

export const en: Record<string, string> = {
  'insights.title': 'Your recovery insights',
  'insights.range': 'Based on your records from the last {days} days',
  'insights.disclaimer':
    'These are observations from your own recorded information - not a medical assessment. They cannot tell whether you are recovering normally. Follow your discharge instructions and contact your doctor if you are worried.',
  'insights.obs.insufficient_checkins':
    'Only {recorded} check-in(s) in the last {days} days. Record at least {needed} to describe a trend.',
  'insights.obs.checkin_count': 'You recorded {count} check-ins in the last {days} days.',
  'insights.obs.pain_decreased':
    'Your reported pain level has decreased over your recent check-ins (about {change} points).',
  'insights.obs.pain_increased':
    'Your reported pain level has increased over your recent check-ins (about {change} points). If the pain is worsening or worrying you, contact your healthcare professional.',
  'insights.obs.pain_stable': 'Your reported pain level has stayed about the same recently.',
  'insights.obs.pain_not_enough':
    'Pain was recorded {count} time(s) - not enough yet to describe a trend.',
  'insights.obs.repeated_symptoms': 'You reported these symptoms more than once:',
  'insights.obs.tasks_progress':
    'You completed {done} of {total} recovery activities recorded in this period.',
  'insights.obs.medicine_activity':
    'Medicine records in this period: {taken} taken, {skipped} skipped, {missed} missed.',
  'insights.obs.no_recent_checkins': 'You have no check-ins in this period.',
  'insights.obs.checkin_gap': 'Your last check-in was {days} days ago.',

  'warn.why': 'Why this appeared',
  'reason.forgot': 'I forgot',
  'reason.unavailable': 'Medicine was not available',
  'reason.unwell': 'I felt unwell',
  'reason.unclear_instructions': 'I did not understand the instructions',
  'reason.intentional': 'I chose to skip it',
  'reason.other': 'Other',
  'meds.skipTitle': 'Skipping {name}',
  'meds.skipBody':
    'You can say why (optional). This is your own record - it does not change the prescription.',
  'meds.reason': 'Reason',
  'meds.noReason': 'Prefer not to say',
  'meds.note': 'Note',
  'meds.noExtraDose':
    'Skipping a dose is only recorded. The app will never tell you to take an extra dose - ask your doctor or pharmacist if you are unsure.',
  'meds.correct': 'Correct entry',
  'meds.correctTitle': 'Correct a medicine entry',
  'meds.correctBody': 'Fix an accidental entry. The change is kept in the audit history.',
  'meds.status': 'Status',
  'meds.corrected': 'Entry corrected',
  'meds.correctionNotice':
    'This corrects your tracking record only - the prescription itself is unchanged.',
  'meds.historyTitle': 'Medicine history',
  'meds.historyBody': 'Doses you recorded as taken, skipped or missed, with your reasons.',
  'meds.noHistory': 'No medicine activity yet',
  'meds.noHistoryBody': 'Your recorded doses will appear here.',
}
