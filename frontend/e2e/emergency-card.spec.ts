/** Emergency QR card journey: generate, open publicly, revoke. */
import { expect, test } from '@playwright/test'

const stamp = Date.now()
const email = `e2e.qr.${stamp}@example.com`
const password = 'e2e-password-123'

test('patient generates, opens and revokes the emergency QR card', async ({ page, request }) => {
  const registered = await request.post('http://localhost:8000/api/v1/auth/register', {
    data: { email, password, full_name: 'E2E QR Patient', role: 'patient' },
  })
  expect(registered.ok()).toBeTruthy()

  await page.goto('/signin')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/app$/)

  await page.goto('/app/emergency-card')
  await page.getByLabel('Emergency instructions').fill('I am diabetic - call my son first.')
  await page.getByRole('button', { name: 'Generate card' }).click()
  await expect(page.getByText('Emergency card saved')).toBeVisible()
  await expect(page.getByAltText('QR code linking to the emergency card')).toBeVisible()

  const link = await page.getByLabel('Card link').inputValue()
  expect(link).toContain('/emergency-card/')

  // The public card is readable without the patient's session.
  const publicPage = await page.context().newPage()
  await publicPage.goto(link)
  await expect(publicPage.getByRole('heading', { name: 'E2E QR Patient' })).toBeVisible()
  await expect(publicPage.getByText('I am diabetic - call my son first.')).toBeVisible()
  await publicPage.close()

  // Revoking kills the link immediately.
  await page.getByRole('button', { name: 'Revoke card' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Revoke card' }).click()
  await expect(page.getByText('Emergency card revoked')).toBeVisible()

  const revokedPage = await page.context().newPage()
  await revokedPage.goto(link)
  await expect(revokedPage.getByText('This emergency card is not available').first()).toBeVisible()
  await revokedPage.close()
})

