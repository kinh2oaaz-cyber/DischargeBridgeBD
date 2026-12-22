/** Stage 4 journey: insights, a skipped dose with a reason, and the assistant. */
import { expect, test } from '@playwright/test'

const stamp = Date.now()
const email = `e2e.stage4.${stamp}@example.com`
const password = 'e2e-password-123'

test('patient reads insights, records a skipped dose with a reason, opens the assistant', async ({
  page,
  request,
}) => {
  const registered = await request.post('http://localhost:8000/api/v1/auth/register', {
    data: { email, password, full_name: 'E2E Stage Four', role: 'patient' },
  })
  expect(registered.ok()).toBeTruthy()
  const token = (await registered.json()).access_token

  // a medicine with one daily slot, created through the API
  const medicine = await request.post('http://localhost:8000/api/v1/medications', {
    headers: { Authorization: `Bearer ${token}` },
    data: { name: 'E2E Medicine', dosage_text: '1 tablet', schedule_times: ['08:00'] },
  })
  expect(medicine.ok()).toBeTruthy()

  await page.goto('/signin')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/app$/)

  // --- skip a dose and record why ---
  await page.goto('/app/medications')
  const row = page.locator('li', { hasText: 'E2E Medicine' }).first()
  await row.getByRole('button', { name: 'Skipped' }).click()
  await page.getByLabel('Reason').selectOption('forgot')
  await page.getByRole('dialog').getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Marked as skipped')).toBeVisible()

  // the history section keeps the reason
  await expect(page.getByRole('heading', { name: 'Medicine history' })).toBeVisible()
  await expect(page.getByText(/I forgot/).first()).toBeVisible()

  // --- recovery insights ---
  await page.goto('/app/recovery')
  await expect(page.getByRole('heading', { name: 'Your recovery insights' })).toBeVisible()
  await expect(page.getByText(/not a medical assessment/i)).toBeVisible()

  // --- assistant page ---
  await page.goto('/app/assistant')
  await expect(page.getByText(/does not replace professional medical advice/i)).toBeVisible()
  await expect(page.getByRole('button', { name: 'When should I take my medicines?' })).toBeVisible()
})
