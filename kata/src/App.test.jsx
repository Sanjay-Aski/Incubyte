/** @vitest-environment jsdom */

import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App.jsx'

const eventRecord = (overrides = {}) => ({
  id: 7,
  event_code: 'JAM-2030',
  name: 'The Tuesday Jam',
  venue: 'Riverside Hall',
  category: 'concert',
  starts_at: '2030-05-15T18:00:00Z',
  ticket_price: '18.50',
  seats_available: 4,
  ...overrides,
})

const signedInSession = {
  access: 'test-access-token',
  refresh: 'test-refresh-token',
  username: 'mira',
  isStaff: false,
}

function apiResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  }
}

function renderApp({ events = [eventRecord()], session, bookings = [], overrides = {} } = {}) {
  if (session) localStorage.setItem('ticket-session', JSON.stringify(session))

  const fetchMock = vi.fn(async (input, options = {}) => {
    const url = new URL(String(input), window.location.origin)
    const method = options.method || 'GET'
    const payload = options.body ? JSON.parse(options.body) : undefined
    const handler = overrides[`${method} ${url.pathname}`]
    if (handler) return handler({ url, method, payload, options })

    switch (url.pathname) {
      case '/api/health':
        return apiResponse({ status: 'ok' })
      case '/api/events':
        return apiResponse(events)
      case '/api/auth/me':
        return apiResponse({ username: session?.username || 'mira', is_staff: false })
      case '/api/bookings/me':
        return apiResponse(bookings)
      case '/api/auth/login':
        return apiResponse({ access: 'logged-in-access', refresh: 'logged-in-refresh' })
      case '/api/auth/register':
        return apiResponse({ id: 22 }, 201)
      default:
        return apiResponse({ detail: `Unexpected request: ${method} ${url.pathname}` }, 404)
    }
  })

  vi.stubGlobal('fetch', fetchMock)
  render(<App />)
  return fetchMock
}

function installCheckoutMock() {
  const instances = []
  const Razorpay = vi.fn(function Razorpay(options) {
    const instance = {
      options,
      callbacks: {},
      open: vi.fn(),
      close: vi.fn(),
      on: vi.fn((name, callback) => { instance.callbacks[name] = callback }),
    }
    instances.push(instance)
    return instance
  })
  vi.stubGlobal('Razorpay', Razorpay)
  return instances
}

function paidOrder() {
  return {
    key_id: 'rzp_test_public_key',
    order_id: 'order_test_123',
    amount: 3700,
    currency: 'INR',
    event_name: 'The Tuesday Jam',
    tickets: 2,
    attempt_expires_at: new Date(Date.now() + 60_000).toISOString(),
  }
}

function capturedPayment() {
  return {
    razorpay_order_id: 'order_test_123',
    razorpay_payment_id: 'pay_test_123',
    razorpay_signature: 'valid-test-signature',
  }
}

async function waitForEvent(name = 'The Tuesday Jam') {
  await screen.findByRole('heading', { name })
}

beforeEach(() => localStorage.clear())
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('event discovery and filters', () => {
  it('loads upcoming event details and reports the API connection', async () => {
    renderApp()

    await waitForEvent()

    expect(screen.getByText(/Riverside Hall/)).toBeTruthy()
    expect(screen.getByText(/4 spots left/)).toBeTruthy()
    expect(screen.getByText('API connected')).toBeTruthy()
  })

  it('shows an API error when events cannot be loaded', async () => {
    renderApp({ overrides: { 'GET /api/events': () => apiResponse({ detail: 'Events are temporarily unavailable.' }, 503) } })

    expect((await screen.findByRole('status')).textContent).toContain('Events are temporarily unavailable.')
  })

  it('shows a useful empty state when no events match', async () => {
    renderApp({ events: [] })

    expect(await screen.findByText('No events found just yet.')).toBeTruthy()
    expect(screen.getByText(/Try another search/)).toBeTruthy()
  })

  it('sends text, category, date, and price filters together', async () => {
    const fetchMock = renderApp()
    await waitForEvent()

    fireEvent.change(screen.getByLabelText("I'm looking for"), { target: { value: 'Jazz night' } })
    fireEvent.change(screen.getByLabelText('Where'), { target: { value: 'Riverside' } })
    fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'concert' } })
    fireEvent.click(screen.getByText('More filters'))
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2030-05-01' } })
    fireEvent.change(screen.getByLabelText('To'), { target: { value: '2030-05-31' } })
    fireEvent.change(screen.getByLabelText('Min price'), { target: { value: '10' } })
    fireEvent.change(screen.getByLabelText('Max price'), { target: { value: '50' } })
    fireEvent.click(screen.getByRole('button', { name: /Search/ }))

    await waitFor(() => {
      expect(fetchMock.mock.calls.some(([input]) => String(input).startsWith('/api/events?'))).toBe(true)
    })
    const filteredRequest = fetchMock.mock.calls
      .map(([input]) => new URL(String(input), window.location.origin))
      .find((url) => url.pathname === '/api/events' && url.search)
    expect(Object.fromEntries(filteredRequest.searchParams)).toEqual({
      name: 'Jazz night',
      venue: 'Riverside',
      category: 'concert',
      date_from: '2030-05-01',
      date_to: '2030-05-31',
      price_min: '10',
      price_max: '50',
    })
  })

  it('clears every filter and reloads the unfiltered event list', async () => {
    const fetchMock = renderApp()
    await waitForEvent()
    fireEvent.change(screen.getByLabelText("I'm looking for"), { target: { value: 'Jazz' } })
    fireEvent.change(screen.getByLabelText('Where'), { target: { value: 'Riverside' } })
    fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'sports' } })
    fireEvent.click(screen.getByText('More filters'))
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2030-05-01' } })
    fireEvent.change(screen.getByLabelText('To'), { target: { value: '2030-05-31' } })
    fireEvent.change(screen.getByLabelText('Min price'), { target: { value: '10' } })
    fireEvent.change(screen.getByLabelText('Max price'), { target: { value: '50' } })
    fireEvent.click(screen.getByRole('button', { name: /Search/ }))
    await waitFor(() => expect(fetchMock.mock.calls.some(([input]) => String(input).includes('name=Jazz'))).toBe(true))

    fireEvent.click(screen.getByRole('button', { name: 'Clear filters' }))

    await waitFor(() => expect(fetchMock.mock.calls.some(([input]) => input === '/api/events')).toBe(true))
    expect(screen.getByLabelText("I'm looking for").value).toBe('')
    expect(screen.getByLabelText('Where').value).toBe('')
    expect(screen.getByLabelText('Category').value).toBe('')
    expect(screen.getByLabelText('From').value).toBe('')
    expect(screen.getByLabelText('To').value).toBe('')
    expect(screen.getByLabelText('Min price').value).toBe('')
    expect(screen.getByLabelText('Max price').value).toBe('')
  })

  it('disables booking when an event is sold out', async () => {
    renderApp({ events: [eventRecord({ seats_available: 0 })] })

    const soldOutButton = await screen.findByRole('button', { name: /^Sold out/ })
    expect(soldOutButton.disabled).toBe(true)
    expect(screen.queryByLabelText('Tickets for The Tuesday Jam')).toBeNull()
  })
})

describe('account and booking flows', () => {
  it('asks a guest to sign in before booking', async () => {
    renderApp()
    await waitForEvent()

    fireEvent.click(screen.getByRole('button', { name: /Book/ }))

    expect(await screen.findByRole('heading', { name: 'Welcome back.' })).toBeTruthy()
    expect(screen.getByRole('alert').textContent).toContain('Sign in to book tickets.')
  })

  it('submits login credentials and stores the verified session', async () => {
    const fetchMock = renderApp()
    await waitForEvent()
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'mira' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'correct-horse-battery' } })
    fireEvent.click(screen.getAllByRole('button', { name: /Sign in/ }).at(-1))

    expect(await screen.findByText('Welcome, mira.')).toBeTruthy()
    const loginCall = fetchMock.mock.calls.find(([input, options]) => input === '/api/auth/login' && options.method === 'POST')
    expect(JSON.parse(loginCall[1].body)).toEqual({ username: 'mira', password: 'correct-horse-battery' })
    expect(JSON.parse(localStorage.getItem('ticket-session'))).toMatchObject({
      access: 'logged-in-access',
      refresh: 'logged-in-refresh',
      username: 'mira',
      isStaff: false,
    })
  })

  it('registers with the account endpoint and returns to sign in', async () => {
    const fetchMock = renderApp()
    await waitForEvent()
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    fireEvent.click(screen.getByRole('button', { name: 'Create an account' }))
    fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'new-attendee' } })
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'attendee@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'long-test-password' } })
    fireEvent.click(screen.getByRole('button', { name: /Create account/ }))

    expect(await screen.findByRole('heading', { name: 'Welcome back.' })).toBeTruthy()
    const registration = fetchMock.mock.calls.find(([input, options]) => input === '/api/auth/register' && options.method === 'POST')
    expect(JSON.parse(registration[1].body)).toEqual({
      username: 'new-attendee',
      email: 'attendee@example.com',
      password: 'long-test-password',
    })
  })

  it('books a free event without opening Razorpay', async () => {
    const fetchMock = renderApp({
      events: [eventRecord({ ticket_price: '0.00' })],
      session: signedInSession,
      overrides: {
        'POST /api/events/7/book': () => apiResponse({ id: 51, tickets: 1 }, 201),
      },
    })
    await waitForEvent()
    fireEvent.click(screen.getByRole('button', { name: /Book/ }))

    expect(await screen.findByRole('heading', { name: 'Ticket booked.' })).toBeTruthy()
    expect(fetchMock.mock.calls.some(([input]) => String(input).includes('/api/payments/'))).toBe(false)
    expect(window.Razorpay).toBeUndefined()
  })

  it('confirms a paid booking only after the API verifies the checkout response', async () => {
    let resolveVerification
    const verification = new Promise((resolve) => { resolveVerification = resolve })
    const fetchMock = renderApp({
      session: signedInSession,
      overrides: {
        'POST /api/events/7/book': () => apiResponse(paidOrder(), 201),
        'POST /api/payments/verify': () => verification,
      },
    })
    const checkouts = installCheckoutMock()
    await waitForEvent()
    fireEvent.change(screen.getByLabelText('Tickets for The Tuesday Jam'), { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: /Book/ }))
    await waitFor(() => expect(checkouts).toHaveLength(1))
    expect(checkouts[0].open).toHaveBeenCalledOnce()
    expect(checkouts[0].options.amount).toBe(3700)

    let verificationRequest
    const callback = capturedPayment()
    await act(async () => { void checkouts[0].options.handler(callback) })
    await waitFor(() => {
      verificationRequest = fetchMock.mock.calls.find(([input, options]) => input === '/api/payments/verify' && options.method === 'POST')
      expect(verificationRequest).toBeTruthy()
    })
    expect(screen.queryByRole('heading', { name: 'Ticket booked.' })).toBeNull()
    expect(JSON.parse(verificationRequest[1].body)).toEqual(callback)

    await act(async () => {
      resolveVerification(apiResponse({ id: 51, status: 'confirmed' }, 201))
      await verification
    })
    expect(await screen.findByRole('heading', { name: 'Ticket booked.' })).toBeTruthy()
  })

  it('offers a retry when verification fails temporarily and confirms on retry', async () => {
    let verificationCount = 0
    const fetchMock = renderApp({
      session: signedInSession,
      overrides: {
        'POST /api/events/7/book': () => apiResponse(paidOrder(), 201),
        'POST /api/payments/verify': () => {
          verificationCount += 1
          return verificationCount === 1
            ? apiResponse({ detail: 'Temporary verification outage.' }, 502)
            : apiResponse({ id: 51, status: 'confirmed' }, 201)
        },
      },
    })
    const checkouts = installCheckoutMock()
    await waitForEvent()
    fireEvent.click(screen.getByRole('button', { name: /Book/ }))
    await waitFor(() => expect(checkouts).toHaveLength(1))
    await act(async () => { await checkouts[0].options.handler(capturedPayment()) })

    expect(await screen.findByRole('heading', { name: 'We’re checking your payment.' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Retry confirmation' }))

    expect(await screen.findByRole('heading', { name: 'Ticket booked.' })).toBeTruthy()
    expect(verificationCount).toBe(2)
    expect(fetchMock.mock.calls.filter(([input]) => input === '/api/payments/verify')).toHaveLength(2)
  })

  it('releases a checkout reservation after the customer dismisses Razorpay', async () => {
    const fetchMock = renderApp({
      session: signedInSession,
      overrides: {
        'POST /api/events/7/book': () => apiResponse(paidOrder(), 201),
        'POST /api/payments/cancel': () => apiResponse({ released: true }),
      },
    })
    const checkouts = installCheckoutMock()
    await waitForEvent()
    fireEvent.click(screen.getByRole('button', { name: /Book/ }))
    await waitFor(() => expect(checkouts).toHaveLength(1))
    act(() => checkouts[0].options.modal.ondismiss())

    const result = await screen.findByRole('heading', { name: 'We couldn’t book that.' })
    await waitFor(() => expect(fetchMock.mock.calls.some(([input]) => input === '/api/payments/cancel')).toBe(true))
    expect(result).toBeTruthy()
    expect(screen.getByRole('dialog').textContent).toContain('Payment was cancelled.')
    expect(screen.queryByRole('heading', { name: 'Ticket booked.' })).toBeNull()
  })

  it('shows a booking validation error without claiming success', async () => {
    renderApp({
      session: signedInSession,
      overrides: {
        'POST /api/events/7/book': () => apiResponse({ tickets: 'There are not enough seats available.' }, 400),
      },
    })
    await waitForEvent()
    fireEvent.click(screen.getByRole('button', { name: /Book/ }))

    expect(await screen.findByRole('heading', { name: 'We couldn’t book that.' })).toBeTruthy()
    expect(screen.getByRole('dialog').textContent).toContain('There are not enough seats available.')
    expect(screen.queryByRole('heading', { name: 'Ticket booked.' })).toBeNull()
  })

  it('shows cancellation only for future bookings and refreshes after cancellation', async () => {
    const futureBooking = {
      id: 81,
      event_name: 'The Tuesday Jam',
      event_starts_at: '2030-05-15T18:00:00Z',
      venue: 'Riverside Hall',
      tickets: 2,
      total_price: '37.00',
      status: 'confirmed',
    }
    const pastBooking = {
      ...futureBooking,
      id: 82,
      event_name: 'Old Film Night',
      event_starts_at: '2020-05-15T18:00:00Z',
    }
    let currentBookings = [futureBooking, pastBooking]
    renderApp({
      session: signedInSession,
      bookings: currentBookings,
      overrides: {
        'GET /api/bookings/me': () => apiResponse(currentBookings),
        'POST /api/bookings/81/cancel': () => {
          currentBookings = [{ ...futureBooking, status: 'cancelled' }, pastBooking]
          return apiResponse({ ...futureBooking, status: 'cancelled' })
        },
      },
    })
    await waitForEvent()
    fireEvent.click(screen.getByRole('button', { name: /My bookings/ }))
    expect(await screen.findByRole('heading', { name: 'Old Film Night' })).toBeTruthy()
    expect(screen.getAllByRole('button', { name: 'Cancel booking' })).toHaveLength(1)
    fireEvent.click(screen.getByRole('button', { name: 'Cancel booking' }))

    expect(await screen.findByText('cancelled')).toBeTruthy()
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Cancel booking' })).toBeNull())
    expect(screen.getByRole('status').textContent).toContain('Booking cancelled and seats returned.')
  })
})
