/** Shared API types - mirror of the backend contract in docs/API.md. */

export type Role = 'patient' | 'caregiver' | 'professional' | 'hospital_admin' | 'system_admin'
export type Locale = 'en' | 'bn'

export interface User {
  id: string
  email: string
  full_name: string
  role: Role
  locale: Locale
  phone: string | null
  is_active: boolean
  email_verified: boolean
  created_at: string
  last_login_at: string | null
}

export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  user: User
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

/** Compact record row returned by GET /discharges. */
export interface RecordSummaryItem {
  id: string
  title: string | null
  hospital_name: string | null
  discharged_on: string | null
  status: RecordStatus
  created_at: string
}

export interface DetailResponse {
  detail: string
}

/* ---------------------------------- Records --------------------------------- */

export type RecordStatus = 'draft' | 'extracted' | 'reviewed' | 'verified' | 'archived'

export interface DischargeRecord {
  id: string
  patient_user_id: string
  hospital_id: string | null
  hospital_name: string | null
  title: string
  admitted_on: string | null
  discharged_on: string | null
  source_text: string | null
  notes: string | null
  status: RecordStatus
  verified_by: string | null
  verified_at: string | null
  created_at: string
  updated_at: string
}

export interface DischargeDocument {
  id: string
  discharge_record_id: string
  original_filename: string
  content_type: string
  size_bytes: number
  sha256: string
  ocr_engine: string | null
  extraction_status: 'pending' | 'processing' | 'complete' | 'failed' | 'needs_manual'
  uploaded_by: string
  created_at: string
}

export interface ExtractedMedication {
  name: string
  dosage?: string | null
  frequency?: string | null
  duration?: string | null
  instructions?: string | null
  confidence?: number | null
  source_span?: string | null
}

export interface ExtractedFollowUp {
  date?: string | null
  time?: string | null
  hospital?: string | null
  doctor?: string | null
  purpose?: string | null
  confidence?: number | null
}

export interface ExtractedInvestigation {
  name: string
  when?: string | null
  prep?: string | null
  confidence?: number | null
}

export interface ExtractedInstruction {
  text: string
  confidence?: number | null
}

export interface ExtractedWarningSign {
  text: string
  level?: WarningLevel | null
  confidence?: number | null
}

export interface Extraction {
  id: string
  version: number
  is_current: boolean
  extraction_source: 'ai' | 'ocr' | 'manual' | 'hybrid'
  input_kind: 'document' | 'manual_text'
  patient_name?: string | null
  hospital_name?: string | null
  discharge_date?: string | null
  diagnosis?: string | null
  medications: ExtractedMedication[]
  follow_ups: ExtractedFollowUp[]
  investigations: ExtractedInvestigation[]
  instructions: ExtractedInstruction[]
  warning_signs: ExtractedWarningSign[]
  explanation_en?: string | null
  explanation_bn?: string | null
  missing_fields: string[]
  ambiguous_fields: string[]
  needs_review: boolean
  model_used?: string | null
  prompt_version?: string | null
  created_by: string
  reviewed_by?: string | null
  reviewed_at?: string | null
  created_at: string
}

export interface RecordDetail {
  record: DischargeRecord
  documents: DischargeDocument[]
  extraction: Extraction | null
  medication_orders: MedicationOrder[]
  follow_ups: FollowUp[]
  care_tasks: CareTask[]
  warning_events: WarningEvent[]
}

/* --------------------------------- Medications -------------------------------- */

export type OrderStatus = 'active' | 'completed' | 'stopped' | 'cancelled'
export type LogStatus = 'taken' | 'skipped' | 'missed' | 'pending'

export interface MedicationSchedule {
  id: string
  time_of_day: string
  label: string
  is_active: boolean
}

export interface MedicationOrder {
  id: string
  discharge_record_id: string | null
  name: string
  generic_name: string | null
  generic_name_verified: boolean
  dosage_text: string | null
  frequency_text: string | null
  times_per_day: number | null
  route: string | null
  start_date: string | null
  end_date: string | null
  duration_text: string | null
  special_instructions: string | null
  source: 'document' | 'manual' | 'correction'
  status: OrderStatus
  confirmed_by: string | null
  stopped_at: string | null
  stop_reason: string | null
  created_at: string
  schedules: MedicationSchedule[]
}

export interface MedicationLog {
  id: string
  order_id: string
  patient_user_id: string
  scheduled_for: string
  status: LogStatus
  reason: string | null
  taken_at: string | null
  note: string | null
  recorded_by: string | null
}

export interface MedicationHistoryItem {
  id: string
  order_id: string
  medicine_name: string
  scheduled_for: string
  status: LogStatus
  reason: string | null
  note: string | null
  taken_at: string | null
  recorded_by: string | null
  created_at: string
  updated_at: string
}

export interface ScheduleSlot {
  order_id: string
  name: string
  dosage_text: string | null
  slot_time: string
  slot_label: string
  log: MedicationLog | null
}

export interface Adherence {
  expected: number
  taken: number
  skipped: number
  missed: number
  unlogged: number
  rate: number
  by_day: { date: string; expected: number; taken: number }[]
}

/* --------------------------------- Follow-ups --------------------------------- */

export type FollowUpStatus = 'scheduled' | 'completed' | 'missed' | 'rescheduled' | 'cancelled'

export interface FollowUp {
  id: string
  discharge_record_id: string | null
  patient_user_id: string
  scheduled_date: string
  scheduled_time: string | null
  hospital_name: string | null
  doctor_name: string | null
  purpose: string | null
  investigations: { name: string; when?: string | null; prep?: string | null }[]
  notes: string | null
  status: FollowUpStatus
  completed_at: string | null
  rescheduled_from_id: string | null
  reschedule_reason: string | null
  created_at: string
}

export type TaskStatus = 'pending' | 'assigned' | 'in_progress' | 'done' | 'missed' | 'cancelled'
export type TaskType =
  | 'wound_care'
  | 'investigation'
  | 'diet'
  | 'activity'
  | 'medication_education'
  | 'other'

export interface CareTask {
  id: string
  discharge_record_id: string | null
  patient_user_id: string
  title: string
  description: string | null
  task_type: TaskType
  due_date: string | null
  status: TaskStatus
  completed_by: string | null
  completed_at: string | null
  assigned_to_user_id: string | null
  assigned_at: string | null
  accepted_at: string | null
  priority: 'low' | 'normal' | 'high'
  completion_note: string | null
  created_at: string
}

/* ----------------------------------- Content ---------------------------------- */

export type ReviewStatus = 'draft' | 'in_review' | 'approved' | 'retired'
export type WarningLevel = 'info' | 'contact_professional' | 'urgent_medical_evaluation' | 'emergency'

export interface GuideSource {
  id: string
  title: string
  url: string | null
  reference_text: string | null
}

export interface GuideSummary {
  slug: string
  category: string
  audience: string
  title_en: string
  title_bn: string | null
  description_en: string
  description_bn: string | null
  review_status: ReviewStatus
  last_reviewed_at: string | null
}

export interface Guide extends GuideSummary {
  id: string
  content_en: string
  content_bn: string | null
  warnings: string[]
  sources: GuideSource[]
  reviewed_by: string | null
  created_at: string
  updated_at: string
}

export interface WarningRule {
  code: string
  category: string
  level: WarningLevel
  title_en: string
  title_bn: string
  description_en: string
  description_bn: string
  action_en: string
  action_bn: string
  source_reference: string
  reviewed?: boolean
}

export interface WarningMatch extends WarningRule {
  reviewed: boolean
}

export interface WarningEvaluation {
  matches: WarningMatch[]
  emergency: boolean
  unreviewed?: boolean
  disclaimer: string
}

export type WarningEventStatus = 'open' | 'acknowledged' | 'resolved'

export interface WarningEvent {
  id: string
  patient_user_id: string
  discharge_record_id: string | null
  title: string
  description: string | null
  level: WarningLevel
  source: 'user_reported' | 'document_extracted' | 'system'
  status: WarningEventStatus
  acknowledged_by: string | null
  acknowledged_at: string | null
  resolved_by: string | null
  resolved_at: string | null
  resolution_notes: string | null
  created_at: string
}

export interface EmergencyGuidance {
  level: WarningLevel
  title_en: string
  title_bn: string
  body_en: string
  body_bn: string
  source_reference: string
}

/* -------------------------------- Consent / caregivers ------------------------ */

export type ConsentScope = 'discharges' | 'medications' | 'followups' | 'tasks' | 'guides'
export type ConsentStatus = 'pending' | 'active' | 'revoked'

export interface Consent {
  id: string
  patient: { id: string; full_name: string }
  caregiver: { id: string; full_name: string }
  scopes: ConsentScope[]
  status: ConsentStatus
  note: string | null
  granted_at: string | null
  revoked_at: string | null
  created_at: string
}

export interface AccessLogEntry {
  id: string
  action: string
  actor: { id: string; full_name: string; role: Role } | null
  resource: string | null
  ip_address: string | null
  created_at: string
}

/* -------------------------------- Notifications ------------------------------- */

export interface Notification {
  id: string
  type: string
  title: string
  body: string
  severity: 'info' | 'warning' | 'danger'
  channel: 'in_app' | 'email'
  delivery_status: 'pending' | 'sent' | 'not_sent' | 'failed'
  read_at: string | null
  created_at: string
}

export interface NotificationPreferences {
  medication_reminders: boolean
  followup_reminders: boolean
  care_task_reminders: boolean
  caregiver_updates: boolean
  channel: 'in_app' | 'email'
}

/* ---------------------------------- Profiles ---------------------------------- */

export interface PatientProfile {
  user_id: string
  date_of_birth: string | null
  sex: string | null
  blood_group: string | null
  address: string | null
  district: string | null
  emergency_contact_name: string | null
  emergency_contact_phone: string | null
  primary_language: Locale
}

export interface ProfessionalProfile {
  user_id: string
  hospital_id: string | null
  designation: string | null
  department: string | null
  license_number: string | null
  is_verified: boolean
  verified_at: string | null
}

export interface UserPreferences {
  notification_prefs: Record<string, unknown>
  ui_prefs: Record<string, unknown>
}

/* --------------------------------- Analytics ---------------------------------- */

export interface PatientAnalytics {
  adherence: { expected: number; taken: number; rate: number }
  followups: { scheduled: number; completed: number; missed: number }
  tasks: { pending: number; done: number }
  activity: { date: string; type: string; label: string }[]
}

export interface HospitalAnalytics {
  discharges: { date: string; count: number }[]
  followup_completion: { rate: number; completed: number; missed: number }
  documentation_gaps: { needs_review: number; missing_fields_total: number }
  support_activity: { records: number; warnings: number; notifications: number }
}

/* ------------------------------------ Admin ----------------------------------- */

export interface Hospital {
  id: string
  name: string
  district: string | null
  address: string | null
  phone: string | null
  hospital_type: string | null
  created_at: string
}

export interface AuditLog {
  id: string
  action: string
  actor: { id: string; email: string; full_name: string; role: Role } | null
  entity_type: string | null
  entity_id: string | null
  ip_address: string | null
  created_at: string
}

export interface SystemSetting {
  key: string
  value: unknown
  description: string | null
  updated_at: string | null
}

export interface AdminOverview {
  users: { total: number; by_role: Record<string, number> }
  records: { total: number; by_status: Record<string, number> }
  extractions_needing_review: number
  guides_by_status: Record<string, number>
  warnings_by_status?: Record<string, number>
  notifications: { pending: number; sent: number; not_sent: number; read: number; unread: number }
}

/* ------------------------- Stage 1: recovery tracking ------------------------ */

export interface SymptomCatalogueItem {
  key: string
  en: string
  bn: string
}

export interface SymptomEntry {
  id: string
  symptom_key: string | null
  label_en: string | null
  label_bn: string | null
  custom_text: string | null
  severity: number
  started_at: string | null
  trend: 'improving' | 'unchanged' | 'worsening'
  notes: string | null
  created_at: string
}

export interface WarningSummary {
  matches: {
    code: string
    level: WarningLevel
    title_en: string
    title_bn: string | null
    description_en?: string | null
    description_bn?: string | null
    action_en: string
    action_bn: string | null
    source_reference: string | null
    reviewed: boolean
  }[]
  emergency: boolean
  unreviewed: boolean
  events_created: number
  disclaimer: string
}

export interface SymptomCheckIn {
  id: string
  patient_user_id: string
  discharge_record_id: string | null
  overall_feeling: number
  pain_score: number | null
  pain_location: string | null
  pain_trend: string | null
  sleep_quality: number | null
  appetite: number | null
  mobility: number | null
  temperature_c: number | null
  systolic: number | null
  diastolic: number | null
  blood_glucose: number | null
  oxygen_saturation: number | null
  notes: string | null
  created_by: string | null
  created_at: string
  updated_at: string
}

export interface CheckInResponse {
  checkin: SymptomCheckIn
  symptoms: SymptomEntry[]
  warning: WarningSummary
  pain_label: { key: string; tone: string } | null
}

export interface WoundObservation {
  id: string
  patient_user_id: string
  discharge_record_id: string | null
  observed_at: string
  notes: string | null
  redness: boolean
  swelling: boolean
  fluid_discharge: boolean
  bleeding: boolean
  appearance_change: boolean
  has_photo: boolean
  created_by: string | null
  created_at: string
  warning: WarningSummary
}

export interface TimelineEvent {
  id: string
  category: string
  type: string
  at: string
  status: string | null
  title: string
  description: string | null
  source: string
  details: Record<string, unknown>
}

export interface TimelinePage extends Page<TimelineEvent> {
  categories: string[]
}

export interface Milestone {
  key: string
  achieved: boolean
  at: string | null
}

export interface RecoveryOverview {
  days_since_discharge: number | null
  discharged_on: string | null
  tasks: { pending: number; done: number; completion: number }
  upcoming_followups: { id: string; date: string; time: string | null; purpose: string | null; doctor: string | null }[]
  adherence: { expected: number; taken: number; rate: number }
  recent_checkins: { id: string; at: string; overall_feeling: number; pain_score: number | null }[]
  outstanding: number
  milestones: Milestone[]
}

/* ------------------------------ Assistant ---------------------------------- */

export interface AssistantConversation {
  id: string
  title: string | null
  locale: 'en' | 'bn'
  created_at: string
  updated_at: string
}

export interface AssistantMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  provider: string | null
  sources: { title: string; url: string }[]
  safety_flags: string[]
  status: 'ok' | 'fallback' | 'emergency' | 'error'
  created_at: string
}

export interface AssistantConversationDetail {
  conversation: AssistantConversation
  messages: AssistantMessage[]
}

export interface AssistantReply {
  user_message: AssistantMessage
  assistant_message: AssistantMessage
  warning: WarningSummary
  provider_available: boolean
}

export interface CareTaskEvent {
  id: string
  action: string
  from_status: string | null
  to_status: string | null
  detail: Record<string, unknown> | null
  actor_user_id: string | null
  created_at: string
}

/* ------------------------------- Scanner ----------------------------------- */

export interface ScanMedication {
  name: string
  strength: string | null
  dosage: string | null
  route: string | null
  frequency: string | null
  timing: string | null
  duration: string | null
  special_instructions: string | null
  warnings: string | null
  source_page: number | null
  source_text: string | null
  verification_status: string
}

export interface ScanFollowUp {
  date: string | null
  department: string | null
  clinician: string | null
  instructions: string | null
  source_page: number | null
  verification_status: string
}

export interface ScanInstruction {
  category: string
  instruction: string
  source_page: number | null
  verification_status: string
}

export interface ScanWarningSign {
  text: string
  source_page: number | null
}

export interface ScanUncertainItem {
  field: string
  extracted_text: string | null
  reason_for_uncertainty: string
  source_page: number | null
}

export interface ScanResult {
  document_type: string | null
  language: string | null
  page_count: number | null
  patient_name: string | null
  hospital_name: string | null
  department: string | null
  clinician_name: string | null
  admission_date: string | null
  discharge_date: string | null
  diagnosis: string | null
  hospital_course: string | null
  medications: ScanMedication[]
  follow_ups: ScanFollowUp[]
  recovery_instructions: ScanInstruction[]
  warning_signs: ScanWarningSign[]
  uncertain_items: ScanUncertainItem[]
}

export interface ScanResponse {
  record_id: string
  extraction_id: string
  version: number
  documents: { id: string; original_filename: string; content_type: string; size_bytes: number; extraction_status: string }[]
  result: ScanResult
  provider: string
  model: string
}

/* --------------------------- Emergency QR card ------------------------------ */

export interface EmergencyCard {
  id: string
  is_active: boolean
  fields: string[]
  instructions: string | null
  created_at: string
  updated_at: string
  revoked_at: string | null
  last_accessed_at: string | null
  access_count: number
  /** Only present right after creation/regeneration - never on later reads. */
  link_token: string | null
}

export interface EmergencyCardPreview {
  name?: string | null
  blood_group?: string | null
  emergency_contact?: { name: string; phone: string | null } | null
  medications: { name: string; dosage: string | null; frequency: string | null; times: string[] }[]
  discharge?: { hospital_name: string | null; discharged_on: string | null; title: string | null } | null
  instructions?: string | null
  sources: Record<string, string>
  disclaimer: string
}

export interface EmergencyAccessEvent {
  id: string
  action: string
  ip_address: string | null
  user_agent: string | null
  created_at: string
}
