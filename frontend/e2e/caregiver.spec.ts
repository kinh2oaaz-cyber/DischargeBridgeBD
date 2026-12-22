/** Caregiver journey: shared patient, assigned task, completion, revoked access. */
import { expect, test, type APIRequestContext } from '@playwright/test'

const stamp = Date.now()
const patientEmail = `e2e.carer-patient.${stamp}@example.com`
const caregiverEmail = `e2e.caregiver.${stamp}@example.com`
const password = 'e2e-password-123'
const API = 'http://localhost:8000/api/v1'

const headers = (token: string) => ({ Authorization: `Bearer ${token}` })

async function registerViaApi(
  request: APIRequestContext,
  email: string,
  fullName: string,
  role: 'patient' | 'caregiver',
): Promise<{ token: string; userId: string }> {
  const resp = await request.post(`${API}/auth/register`, {
    data: { email, password, full_name: fullName, role },
  })
  expect(resp.ok()).toBeTruthy()
  const body = await resp.json()
  return { token: body.access_token, userId: body.user.id }
}

test('caregiver journey', async ({ page, request }) => {
  const patient = await registerViaApi(request, patientEmail, 'E2E Carer Patient', 'patient')
  const caregiver = await registerViaApi(request, caregiverEmail, 'E2E Caregiver', 'caregiver')

  // Setup through the API (the UI flows for these are covered by backend tests):
  const invite = await request.post(`${API}/consents`, {
    headers: headers(patient.token),
    data: { caregiver_email: caregiverEmail, scopes: ['tasks', 'discharges'] },
  })
  expect(invite.ok()).toBeTruthy()
  const consentId = (await invite.json()).id
  expect(
    (await request.post(`${API}/consents/${consentId}/accept`, { headers: headers(caregiver.token) })).ok(),
  ).toBeTruthy()

  const task = await request.post(`${API}/tasks`, {
    headers: headers(patient.token),
    data: { title: 'Collect lab report' },
  })
  const taskId = (await task.json()).id
  const assigned = await request.post(`${API}/tasks/${taskId}/assign`, {
    headers: headers(patient.token),
    data: { caregiver_user_id: caregiver.userId, priority: 'high', note: 'From Square Hospital' },
  })
  expect(assigned.ok()).toBeTruthy()

  // 1-3. The caregiver signs in and opens their assigned tasks.
  await page.goto('/signin')
  await page.getByLabel('Email address').fill(caregiverEmail)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/app$/)

  await page.goto('/app/tasks')
  await page.getByRole('button', { name: 'Assigned to me' }).click()
  await expect(page.getByText('Collect lab report')).toBeVisible()

  // 4-5. Accept and complete it with a note.
  await page.getByRole('button', { name: 'Accept' }).click()
  await expect(page.getByText('Task accepted')).toBeVisible()

  await page.getByRole('button', { name: 'Mark complete' }).first().click()
  await page.getByLabel('What did you do? (optional)').fill('Picked up the report')
  await page.getByRole('dialog').getByRole('button', { name: 'Mark complete' }).click()
  await expect(page.getByText('Task completed')).toBeVisible()
  await expect(page.getByText('Completion note: Picked up the report')).toBeVisible()

  // 6. After the patient revokes consent, the caregiver loses access immediately.
  const revoke = await request.post(`${API}/consents/${consentId}/revoke`, {
    headers: headers(patient.token),
  })
  expect(revoke.ok()).toBeTruthy()

  await page.goto('/app/tasks')
  await page.getByRole('button', { name: 'Assigned to me' }).click()
  await expect(page.getByText('Collect lab report')).toHaveCount(0)
})
