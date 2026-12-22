/** Patient journey: sign up, check in, timeline, assistant, PDF. */
import { expect, test } from '@playwright/test'

const stamp = Date.now()
const email = `e2e.patient.${stamp}@example.com`
const password = 'e2e-password-123'

test('patient journey', async ({ page, request }) => {
  // 1-2. Sign up through the real form and land on the dashboard.
  await page.goto('/signup')
  await page.getByLabel('Full name').fill('E2E Patient')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page).toHaveURL(/\/app$/)
  await expect(page.getByRole('heading', { name: /Hello, E2E/ })).toBeVisible()

  // 3-4. Recovery check-in with a symptom.
  await page.goto('/app/recovery')
  await expect(page.getByRole('heading', { name: 'How are you today?' })).toBeVisible()
  await page.getByRole('button', { name: 'Better', exact: true }).click()
  await page.getByLabel('Notes').fill('Feeling a bit better after resting')
  await page.getByRole('button', { name: 'Save check-in' }).click()
  await expect(page.getByText('Check-in saved')).toBeVisible()
  await expect(page.getByText(/Feeling a bit better after resting/).first()).toBeVisible()

  // 5. Timeline aggregates the real event.
  await page.goto('/app/timeline')
  await expect(page.getByRole('heading', { name: 'Timeline', exact: true })).toBeVisible()
  await expect(page.getByText('Daily check-in').first()).toBeVisible()

  // 6. Assistant page renders and a conversation can be started.
  //    (No AI call is made in E2E - the provider is live and paid.)
  await page.goto('/app/assistant')
  await expect(page.getByRole('heading', { name: 'What would you like to know?' })).toBeVisible()
  await page.getByRole('button', { name: 'New conversation' }).click()
  await expect(page.getByLabel('Your question')).toBeVisible()

  // 7. Generate a PDF summary for a record created through the API.
  const login = await request.post('http://localhost:8000/api/v1/auth/login', {
    data: { email, password },
  })
  expect(login.ok(), `login failed: ${login.status()} ${await login.text()}`).toBeTruthy()
  const accessToken = (await login.json()).access_token
  const record = await request.post('http://localhost:8000/api/v1/discharges', {
    headers: { Authorization: `Bearer ${accessToken}` },
    data: {
      title: 'E2E record',
      hospital_name: 'E2E Hospital',
      source_text: 'Tab. Paracetamol 500 mg twice daily for 2 days',
    },
  })
  expect(record.ok(), `record failed: ${record.status()} ${await record.text()}`).toBeTruthy()
  const recordId = (await record.json()).id

  await page.goto(`/app/records/${recordId}`)
  await page.getByRole('button', { name: 'Summary' }).click()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download PDF' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toMatch(/discharge-summary-.*\.pdf/)
})
