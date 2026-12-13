import { useCallback, useEffect, useMemo, useState } from 'react'
import './App.css'

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')
const emptyFilters = { name: '', venue: '', category: '', date_from: '', date_to: '', price_min: '', price_max: '' }
const emptyEvent = { event_code: '', name: '', venue: '', category: 'concert', starts_at: '', ticket_price: '', seats_available: '' }
const RAZORPAY_CHECKOUT_URL = 'https://checkout.razorpay.com/v1/checkout.js'
const eventPhotos = {
  concert: { src: 'https://images.unsplash.com/photo-1722332998970-f2335db8ab6d?auto=format&fit=crop&w=1000&q=82', alt: 'Crowd watching a live concert' },
  conference: { src: 'https://images.unsplash.com/photo-1747933891351-4c98829866b9?auto=format&fit=crop&w=1000&q=82', alt: 'Microphone ready on a stage' },
  sports: { src: 'https://images.unsplash.com/photo-1547830100-3ea1f698053c?auto=format&fit=crop&w=1000&q=82', alt: 'Basketball hoop at a sports game' },
  theatre: { src: 'https://images.unsplash.com/photo-1713514116766-d9be318edaf8?auto=format&fit=crop&w=1000&q=82', alt: 'Red theater curtains and seats' },
  other: { src: 'https://images.unsplash.com/photo-1633112046092-a161d99563d1?auto=format&fit=crop&w=1000&q=82', alt: 'Artist shaping clay on a pottery wheel' },
}

/** Load Razorpay's checkout library once and reuse an existing script if present. */
function loadRazorpayCheckout() {
  if (window.Razorpay) return Promise.resolve()
  return new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${RAZORPAY_CHECKOUT_URL}"]`)
    const script = existing || document.createElement('script')
    script.src = RAZORPAY_CHECKOUT_URL
    script.onload = () => resolve()
    script.onerror = () => reject(new Error('Could not load Razorpay checkout. Check your connection and try again.'))
    if (!existing) document.body.appendChild(script)
  })
}

/** Turn the API's common validation and detail responses into readable text. */
function errorMessage(data) {
  if (typeof data === 'string') return data
  if (data?.detail) return data.detail
  if (data && typeof data === 'object') {
    return Object.entries(data).map(([key, value]) => `${key}: ${Array.isArray(value) ? value.join(', ') : value}`).join(' · ')
  }
  return 'Something went wrong. Please try again.'
}

/** Send an API request, refresh an expired access token once, and surface API errors. */
async function api(path, { token, ...options } = {}) {
  const request = async (accessToken) => fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        ...options.headers,
      },
    })
  let response
  try { response = await request(token) } catch {
    throw new Error('Could not reach the API. Check that the backend is running and its URL is configured.')
  }
  // A failed refresh leaves the original 401 response intact for normal handling.
  if (response.status === 401 && token) {
    try {
      const saved = JSON.parse(localStorage.getItem('ticket-session') || 'null')
      if (saved?.refresh) {
        const refreshed = await fetch(`${API_BASE}/api/auth/token/refresh/`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh: saved.refresh }),
        })
        if (refreshed.ok) {
          const tokens = await refreshed.json()
          const updated = { ...saved, access: tokens.access }
          localStorage.setItem('ticket-session', JSON.stringify(updated))
          response = await request(tokens.access)
        }
      }
    } catch { /* The original response will be shown if refresh also fails. */ }
  }
  const data = response.status === 204 ? null : await response.json().catch(() => null)
  if (!response.ok) throw new Error(errorMessage(data))
  return data
}

function money(value) {
  return new Intl.NumberFormat(undefined, { style: 'currency', currency: 'INR' }).format(Number(value))
}

function dateLabel(value) {
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
}

function monthLabel(value) {
  return new Intl.DateTimeFormat(undefined, { month: 'short' }).format(new Date(`${value}-02T12:00:00`))
}

function App() {
  // Keep the session in local storage so reloads retain authentication state.
  const [session, setSession] = useState(() => {
    try { return JSON.parse(localStorage.getItem('ticket-session') || 'null') } catch { return null }
  })
  const [activePage, setActivePage] = useState('events')
  const [authMode, setAuthMode] = useState('login')
  const [authForm, setAuthForm] = useState({ username: '', email: '', password: '' })
  const [events, setEvents] = useState([])
  const [bookings, setBookings] = useState([])
  const [salesAnalytics, setSalesAnalytics] = useState(null)
  const [analyticsLoading, setAnalyticsLoading] = useState(false)
  const [analyticsError, setAnalyticsError] = useState('')
  const [filters, setFilters] = useState(emptyFilters)
  const [authError, setAuthError] = useState('')
  const [notice, setNotice] = useState('')
  const [bookingResult, setBookingResult] = useState(null)
  const [retryPayment, setRetryPayment] = useState(null)
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [backendOnline, setBackendOnline] = useState(false)
  const [eventForm, setEventForm] = useState(emptyEvent)
  const [editingId, setEditingId] = useState(null)
  const [ticketCounts, setTicketCounts] = useState({})
  const accessToken = session?.access

  /** Reload the event list using the current or explicitly supplied filters. */
  const reloadEvents = useCallback(async (activeFilters = filters) => {
    const params = new URLSearchParams()
    Object.entries(activeFilters).forEach(([key, value]) => value && params.set(key, value))
    const query = params.toString()
    setEvents(await api(`/api/events${query ? `?${query}` : ''}`))
  }, [filters])

  /** Clear bookings on sign-out, otherwise fetch bookings for the active session. */
  const reloadBookings = useCallback(async (currentSession = session) => {
    if (!currentSession?.access) { setBookings([]); return }
    setBookings(await api('/api/bookings/me', { token: currentSession.access }))
  }, [session])

  useEffect(() => {
    // Ignore late responses after unmount so they cannot update stale component state.
    let mounted = true
    api('/api/health').then(() => mounted && setBackendOnline(true)).catch(() => mounted && setBackendOnline(false))
    api('/api/events').then((result) => mounted && setEvents(result)).catch((error) => mounted && setNotice(error.message)).finally(() => mounted && setLoading(false))
    return () => { mounted = false }
  }, [])

  useEffect(() => {
    // Refresh profile and staff status from the server instead of trusting stored roles.
    if (!accessToken) return undefined
    let mounted = true
    api('/api/auth/me', { token: accessToken }).then((profile) => {
      if (!mounted) return
      const saved = JSON.parse(localStorage.getItem('ticket-session') || 'null')
      if (!saved?.access) return
      const updated = { ...saved, username: profile.username, isStaff: profile.is_staff }
      setSession(updated)
      localStorage.setItem('ticket-session', JSON.stringify(updated))
    }).catch(() => {
      if (!mounted) return
      localStorage.removeItem('ticket-session')
      setSession(null)
      setBookings([])
    })
    return () => { mounted = false }
  }, [accessToken])

  useEffect(() => {
    // Load private booking data whenever the active access token changes.
    if (!accessToken) return undefined
    let mounted = true
    api('/api/bookings/me', { token: accessToken }).then((result) => mounted && setBookings(result)).catch((error) => mounted && setNotice(error.message))
    return () => { mounted = false }
  }, [accessToken])

  const confirmedCount = useMemo(() => bookings.filter((booking) => booking.status === 'confirmed').length, [bookings])
  const loadSalesAnalytics = useCallback(async () => {
    if (!accessToken) return
    setAnalyticsLoading(true); setAnalyticsError('')
    try { setSalesAnalytics(await api('/api/analytics/sales', { token: accessToken })) }
    catch (error) { setAnalyticsError(error.message) }
    finally { setAnalyticsLoading(false) }
  }, [accessToken])

  useEffect(() => {
    if (activePage === 'analytics' && session?.isStaff) void Promise.resolve().then(loadSalesAnalytics)
  }, [activePage, session?.isStaff, loadSalesAnalytics])

  /** Register an account or sign in, then persist the server-confirmed profile. */
  async function submitAuth(event) {
    event.preventDefault()
    setBusy(true); setAuthError('')
    try {
      if (authMode === 'register') {
        await api('/api/auth/register', { method: 'POST', body: JSON.stringify(authForm) })
        setNotice('Account created. Sign in to start booking.')
        setAuthMode('login')
      } else {
        const tokens = await api('/api/auth/login', { method: 'POST', body: JSON.stringify({ username: authForm.username, password: authForm.password }) })
        const nextSession = { access: tokens.access, refresh: tokens.refresh, username: authForm.username, isStaff: false }
        const profile = await api('/api/auth/me', { token: tokens.access })
        nextSession.username = profile.username
        nextSession.isStaff = profile.is_staff
        setSession(nextSession)
        localStorage.setItem('ticket-session', JSON.stringify(nextSession))
        setAuthForm({ username: '', email: '', password: '' })
        setActivePage('events')
        setNotice(`Welcome, ${profile.username}.`)
      }
    } catch (error) { setAuthError(error.message) }
    finally { setBusy(false) }
  }

  /** Remove local credentials and reset private UI state. */
  function signOut() {
    localStorage.removeItem('ticket-session')
    setSession(null); setBookings([]); setActivePage('events'); setNotice('You have signed out.')
  }

  async function submitFilters(event) {
    event.preventDefault(); setLoading(true); setNotice('')
    try { await reloadEvents(filters) } catch (error) { setNotice(error.message) }
    finally { setLoading(false) }
  }

  async function clearFilters() {
    setFilters(emptyFilters); setLoading(true); setNotice('')
    try { await reloadEvents(emptyFilters) } catch (error) { setNotice(error.message) }
    finally { setLoading(false) }
  }

  /** Ask the API to verify payment before showing the booking as confirmed. */
  async function confirmPayment(paymentResponse, eventItem, tickets) {
    try {
      const booking = await api('/api/payments/verify', {
        method: 'POST', token: session.access, body: JSON.stringify(paymentResponse),
      })
      setRetryPayment(null)
      setBookingResult({ status: 'success', eventName: eventItem.name, eventItem, tickets, bookingId: booking.id })
      await Promise.all([reloadEvents(), reloadBookings()]).catch((error) => setNotice(error.message))
    } catch (error) {
      setRetryPayment(paymentResponse)
      setBookingResult({
        status: 'failure',
        eventName: eventItem.name,
        eventItem,
        tickets,
        message: `${error.message} Your payment reservation is being held while you retry confirmation.`,
      })
    }
  }

  /** Create a booking and coordinate checkout, timeout, cancellation, and recovery. */
  async function book(eventItem) {
    if (!session?.access) { setActivePage('account'); setAuthError('Sign in to book tickets.'); return }
    const tickets = Number(ticketCounts[eventItem.id] ?? 1)
    if (!Number.isSafeInteger(tickets) || tickets < 1 || tickets > eventItem.seats_available) {
      setNotice(`Choose a whole number of tickets between 1 and ${eventItem.seats_available}.`)
      return
    }
    setBusy(true); setNotice('')
    setBookingResult(null); setRetryPayment(null)
    let order = null
    try {
      order = await api(`/api/events/${eventItem.id}/book`, { method: 'POST', token: session.access, body: JSON.stringify({ tickets }) })
      if (!order.order_id) {
        setBookingResult({ status: 'success', eventName: eventItem.name, eventItem, tickets, bookingId: order.id })
        await Promise.all([reloadEvents(), reloadBookings()]).catch((error) => setNotice(error.message))
        return
      }
      await loadRazorpayCheckout()
      let settled = false
      let checkoutTimeout
      // A single settlement guard prevents checkout callbacks and timeout handlers
      // from confirming or releasing the same reservation more than once.
      await new Promise((resolve) => {
        const failCheckout = async (message) => {
          if (settled) return
          settled = true
          window.clearTimeout(checkoutTimeout)
          try {
            const released = await api('/api/payments/cancel', {
              method: 'POST', token: session.access,
              body: JSON.stringify({ razorpay_order_id: order.order_id }),
            })
            if (!released?.released) {
              setRetryPayment({ razorpay_order_id: order.order_id })
              message += ' If you completed payment, check its status to finish booking.'
            }
          } catch {
            setRetryPayment({ razorpay_order_id: order.order_id })
            message += ' Your seats remain reserved temporarily while Razorpay checks the payment status.'
          }
          setBookingResult({ status: 'failure', eventName: eventItem.name, eventItem, tickets, message })
          await reloadEvents().catch((error) => setNotice(error.message))
          resolve()
        }
        const checkout = new window.Razorpay({
          key: order.key_id,
          amount: order.amount,
          currency: order.currency,
          name: 'Gather',
          description: `${tickets} ticket${tickets === 1 ? '' : 's'} for ${eventItem.name}`,
          order_id: order.order_id,
          prefill: { name: session.username },
          theme: { color: '#fa634d' },
          handler: async (paymentResponse) => {
            if (settled) return
            settled = true
            window.clearTimeout(checkoutTimeout)
            await confirmPayment(paymentResponse, eventItem, tickets)
            resolve()
          },
          modal: { ondismiss: () => { void failCheckout('Payment was cancelled. No ticket was booked.') } },
        })
        checkout.on('payment.failed', (response) => {
          const message = response?.error?.description || 'Razorpay rejected the payment. No ticket was booked.'
          void failCheckout(message)
        })
        checkoutTimeout = window.setTimeout(() => {
          void failCheckout('Checkout timed out. No ticket was booked.')
          checkout.close()
        }, Math.max(0, new Date(order.attempt_expires_at).getTime() - Date.now()))
        checkout.open()
      })
    } catch (error) {
      if (order?.order_id) {
        try {
          await api('/api/payments/cancel', {
            method: 'POST', token: session.access,
            body: JSON.stringify({ razorpay_order_id: order.order_id }),
          })
        } catch { /* The backend releases stale reservations after checking Razorpay. */ }
        await reloadEvents().catch((reloadError) => setNotice(reloadError.message))
      }
      setBookingResult({ status: 'failure', eventName: eventItem.name, eventItem, tickets, message: error.message })
    }
    finally { setBusy(false) }
  }

  /** Retry server-side verification when checkout completed but confirmation failed. */
  async function retryPaymentConfirmation() {
    if (!retryPayment || !bookingResult) return
    const eventItem = bookingResult.eventItem || { name: bookingResult.eventName }
    setBusy(true)
    try {
      await confirmPayment(retryPayment, eventItem, bookingResult.tickets)
    } finally { setBusy(false) }
  }

  /** Cancel a booking and refresh both the user's bookings and event inventory. */
  async function cancelBooking(booking) {
    setBusy(true); setNotice('')
    try {
      await api(`/api/bookings/${booking.id}/cancel`, { method: 'POST', token: session.access })
      setNotice('Booking cancelled and seats returned.')
      await Promise.all([reloadBookings(), reloadEvents()])
    } catch (error) { setNotice(error.message) }
    finally { setBusy(false) }
  }

  /** Populate the admin form from an event and switch into edit mode. */
  function startEdit(item) {
    setEditingId(item.id)
    setEventForm({
      event_code: item.event_code, name: item.name, venue: item.venue, category: item.category,
      starts_at: item.starts_at.slice(0, 16), ticket_price: item.ticket_price, seats_available: item.seats_available,
    })
    setActivePage('admin')
  }

  /** Convert form values to API types and create or update the selected event. */
  async function saveEvent(event) {
    event.preventDefault(); setBusy(true); setNotice('')
    const payload = { ...eventForm, starts_at: new Date(eventForm.starts_at).toISOString(), ticket_price: Number(eventForm.ticket_price), seats_available: Number(eventForm.seats_available) }
    try {
      await api(editingId ? `/api/events/${editingId}` : '/api/events', {
        method: editingId ? 'PUT' : 'POST', token: session.access, body: JSON.stringify(payload),
      })
      setNotice(editingId ? 'Event updated.' : 'Event published.')
      setEventForm(emptyEvent); setEditingId(null)
      await reloadEvents()
    } catch (error) { setNotice(error.message) }
    finally { setBusy(false) }
  }

  /** Confirm the action before asking the API to delete an event. */
  async function deleteEvent(item) {
    if (!window.confirm(`Delete “${item.name}”?`)) return
    setBusy(true)
    try {
      await api(`/api/events/${item.id}`, { method: 'DELETE', token: session.access })
      setNotice('Event deleted.'); await reloadEvents()
    } catch (error) { setNotice(error.message) }
    finally { setBusy(false) }
  }

  /** Prompt for a positive seat count and add it to the event inventory. */
  async function addSeats(item) {
    const seats = Number(window.prompt(`How many seats should be added to ${item.name}?`, '10'))
    if (!Number.isInteger(seats) || seats < 1) return
    setBusy(true)
    try {
      await api(`/api/events/${item.id}/add-seats`, { method: 'POST', token: session.access, body: JSON.stringify({ seats }) })
      setNotice(`${seats} seats added.`); await reloadEvents()
    } catch (error) { setNotice(error.message) }
    finally { setBusy(false) }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="#events" onClick={() => setActivePage('events')} aria-label="Gather home">
          <span className="brand-mark">g</span><span>gather<span className="brand-dot">.</span></span>
        </a>
        <nav className="main-nav" aria-label="Main navigation">
          <button className={activePage === 'events' ? 'nav-link active' : 'nav-link'} onClick={() => setActivePage('events')}>Explore events</button>
          {session && <button className={activePage === 'bookings' ? 'nav-link active' : 'nav-link'} onClick={() => setActivePage('bookings')}>My bookings <span className="nav-count">{confirmedCount}</span></button>}
          {session?.isStaff && <button className={activePage === 'admin' ? 'nav-link active' : 'nav-link'} onClick={() => { setEditingId(null); setEventForm(emptyEvent); setActivePage('admin') }}>Manage events</button>}
          {session?.isStaff && <button className={activePage === 'analytics' ? 'nav-link active' : 'nav-link'} onClick={() => setActivePage('analytics')}>Sales</button>}
        </nav>
        <div className="account-actions">
          <span className={`api-indicator ${backendOnline ? 'online' : ''}`}><i />{backendOnline ? 'API connected' : 'API offline'}</span>
          {session ? <><span className="user-label">{session.username}</span><button className="button button-quiet button-small" onClick={signOut}>Sign out</button></> : <button className="button button-dark button-small" onClick={() => setActivePage('account')}>Sign in</button>}
        </div>
      </header>

      <main>
        {activePage === 'events' && <>
          <section className="hero-section">
            <div className="hero-copy"><span className="eyebrow"><span className="eyebrow-line" /> MAKE ROOM FOR SOMETHING GOOD</span><h1>Go where the<br /><em>moment</em> is.</h1><p>Find your people, discover your next favorite thing, and make a night of it.</p></div>
            <div className="hero-art" aria-hidden="true"><div className="art-sun" /><div className="art-ring ring-one" /><div className="art-ring ring-two" /><div className="art-ticket"><span>ADMIT ONE</span><strong>GOOD<br />TIMES</strong><i>✳</i></div><span className="art-note">YOUR NEXT STORY<br />STARTS HERE ↗</span></div>
            <div className="hero-meta"><span>Curated for your calendar</span><span>01 — Discover</span></div>
          </section>

          <section className="events-section" id="events">
            <div className="section-heading"><div><span className="eyebrow">THE GOOD STUFF</span><h2>Find your next <em>thing.</em></h2></div><div className="results-summary">{Object.values(filters).some((value) => value.trim()) && <button type="button" className="clear-filter-button" disabled={loading} onClick={clearFilters}>Clear filters</button>}<span className="results-label">{events.length} upcoming {events.length === 1 ? 'event' : 'events'}</span></div></div>
            <form className="filter-panel" onSubmit={submitFilters}>
              <label className="filter-field"><span>I'm looking for</span><input maxLength="180" value={filters.name} onChange={(e) => setFilters({ ...filters, name: e.target.value })} placeholder="A concert, a meetup..." /></label>
              <label className="filter-field"><span>Where</span><input maxLength="180" value={filters.venue} onChange={(e) => setFilters({ ...filters, venue: e.target.value })} placeholder="Venue or city" /></label>
              <label className="filter-field filter-category"><span>Category</span><select value={filters.category} onChange={(e) => setFilters({ ...filters, category: e.target.value })}><option value="">Anything</option><option value="concert">Concert</option><option value="conference">Conference</option><option value="sports">Sports</option><option value="theatre">Theatre</option><option value="other">Other</option></select></label>
              <button className="button button-dark search-button" type="submit" disabled={loading}>{loading ? 'Searching…' : <>Search <span>↗</span></>}</button>
              <details className="more-filters"><summary>More filters</summary><div className="advanced-filters"><label>From<input type="date" max={filters.date_to || undefined} value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} /></label><label>To<input type="date" min={filters.date_from || undefined} value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} /></label><label>Min price<input type="number" min="0" max={filters.price_max || undefined} step="0.01" value={filters.price_min} onChange={(e) => setFilters({ ...filters, price_min: e.target.value })} placeholder="₹0" /></label><label>Max price<input type="number" min={filters.price_min || '0'} max="99999999.99" step="0.01" value={filters.price_max} onChange={(e) => setFilters({ ...filters, price_max: e.target.value })} placeholder="Any" /></label></div></details>
            </form>

            {notice && <div className="notice" role="status"><span>{notice}</span><button onClick={() => setNotice('')} aria-label="Dismiss">×</button></div>}
            {loading ? <div className="empty-state">Loading the good stuff…</div> : events.length ? <div className="event-grid">{events.map((item, index) => {
              const soldOut = item.seats_available === 0
              const photo = eventPhotos[item.category] || eventPhotos.other
              return <article className="event-card" key={item.id}>
                <div className={`event-art event-art-${index % 4}`}><img src={photo.src} alt={photo.alt} loading="lazy" /><span className="event-date-chip">{new Date(item.starts_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}</span></div>
                <div className="event-card-body"><div className="event-card-top"><span className="category-label">{item.category}</span><span className={soldOut ? 'seats sold' : 'seats'}>{soldOut ? 'Sold out' : `${item.seats_available} spots left`}</span></div><h3>{item.name}</h3><p className="event-venue">↗ {item.venue}</p><p className="event-time">{dateLabel(item.starts_at)}</p><div className="event-card-bottom"><strong>{money(item.ticket_price)}<small> / ticket</small></strong><div className="booking-actions">{!soldOut && <input aria-label={`Tickets for ${item.name}`} type="number" min="1" max={item.seats_available} step="1" value={ticketCounts[item.id] ?? 1} onChange={(e) => setTicketCounts({ ...ticketCounts, [item.id]: e.target.value })} />}{session?.isStaff && <button className="icon-button" onClick={() => startEdit(item)} aria-label={`Edit ${item.name}`}>✎</button>}{session?.isStaff && <button className="icon-button" onClick={() => addSeats(item)} aria-label={`Add seats to ${item.name}`}>＋</button>}{session?.isStaff && <button className="icon-button danger" onClick={() => deleteEvent(item)} aria-label={`Delete ${item.name}`}>×</button>}<button className="button button-dark book-button" disabled={busy || soldOut} onClick={() => book(item)}>{soldOut ? 'Sold out' : 'Book'} <span>↗</span></button></div></div></div>
              </article>
            })}</div> : <div className="empty-state"><span className="empty-icon">✳</span><h3>No events found just yet.</h3><p>Try another search, or clear a filter to see what's coming up.</p><button className="button button-outline" onClick={clearFilters}>Clear filters</button></div>}
          </section>
        </>}

        {activePage === 'account' && <section className="account-page"><div className="account-card"><span className="eyebrow">YOUR PEOPLE ARE HERE</span><h1>{authMode === 'login' ? 'Welcome back.' : 'Come on in.'}</h1><p>{authMode === 'login' ? 'Sign in to pick up where the good times left off.' : 'Create an account to save your plans and book your next outing.'}</p>{authError && <div className="form-error" role="alert">{authError}</div>}<form onSubmit={submitAuth} className="auth-form"><label>Username<input required autoComplete="username" value={authForm.username} onChange={(e) => setAuthForm({ ...authForm, username: e.target.value })} /></label>{authMode === 'register' && <label>Email<input type="email" required autoComplete="email" value={authForm.email} onChange={(e) => setAuthForm({ ...authForm, email: e.target.value })} /></label>}<label>Password<input required type="password" minLength="8" autoComplete={authMode === 'login' ? 'current-password' : 'new-password'} value={authForm.password} onChange={(e) => setAuthForm({ ...authForm, password: e.target.value })} /></label><button disabled={busy} className="button button-dark auth-submit">{busy ? 'One moment…' : authMode === 'login' ? 'Sign in' : 'Create account'} <span>↗</span></button></form><p className="switch-auth">{authMode === 'login' ? 'New around here?' : 'Already have an account?'} <button onClick={() => { setAuthError(''); setAuthMode(authMode === 'login' ? 'register' : 'login') }}>{authMode === 'login' ? 'Create an account' : 'Sign in'}</button></p></div></section>}

        {activePage === 'bookings' && <section className="content-page"><div className="section-heading"><div><span className="eyebrow">YOUR PLANS</span><h2>My <em>bookings.</em></h2></div><span className="results-label">{bookings.length} total</span></div>{notice && <div className="notice" role="status"><span>{notice}</span><button onClick={() => setNotice('')}>×</button></div>}{bookings.length ? <div className="booking-list">{bookings.map((booking) => { const cancellable = booking.status === 'confirmed' && new Date(booking.event_starts_at) > new Date(); return <article className="booking-row" key={booking.id}><div className="booking-date">{new Date(booking.event_starts_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}</div><div className="booking-info"><span className="category-label">{booking.status}</span><h3>{booking.event_name}</h3><p>{booking.venue} · {booking.tickets} ticket{booking.tickets === 1 ? '' : 's'} · {dateLabel(booking.event_starts_at)}</p></div><strong>{money(booking.total_price)}</strong>{cancellable && <button disabled={busy} className="button button-outline" onClick={() => cancelBooking(booking)}>Cancel booking</button>}</article>})}</div> : <div className="empty-state"><span className="empty-icon">✳</span><h3>Your calendar has room.</h3><p>Book an event and it’ll show up here.</p><button className="button button-dark" onClick={() => setActivePage('events')}>Explore events <span>↗</span></button></div>}</section>}

        {activePage === 'admin' && session?.isStaff && <section className="content-page admin-page"><div className="section-heading"><div><span className="eyebrow">HOST TOOLS</span><h2>{editingId ? 'Edit this' : 'Create a'} <em>moment.</em></h2></div></div>{notice && <div className="notice" role="status"><span>{notice}</span><button onClick={() => setNotice('')}>×</button></div>}<form className="event-form" onSubmit={saveEvent}><label>Event code<input required value={eventForm.event_code} onChange={(e) => setEventForm({ ...eventForm, event_code: e.target.value })} /></label><label>Event name<input required value={eventForm.name} onChange={(e) => setEventForm({ ...eventForm, name: e.target.value })} /></label><label>Venue<input required value={eventForm.venue} onChange={(e) => setEventForm({ ...eventForm, venue: e.target.value })} /></label><label>Category<select value={eventForm.category} onChange={(e) => setEventForm({ ...eventForm, category: e.target.value })}><option value="concert">Concert</option><option value="conference">Conference</option><option value="sports">Sports</option><option value="theatre">Theatre</option><option value="other">Other</option></select></label><label>Date and time<input required type="datetime-local" value={eventForm.starts_at} onChange={(e) => setEventForm({ ...eventForm, starts_at: e.target.value })} /></label><label>Ticket price<input required min="0" step="0.01" type="number" value={eventForm.ticket_price} onChange={(e) => setEventForm({ ...eventForm, ticket_price: e.target.value })} /></label><label>Available seats<input required min="0" step="1" type="number" value={eventForm.seats_available} onChange={(e) => setEventForm({ ...eventForm, seats_available: e.target.value })} /></label><div className="form-actions"><button disabled={busy} className="button button-dark">{editingId ? 'Save changes' : 'Publish event'} <span>↗</span></button>{editingId && <button type="button" className="button button-outline" onClick={() => { setEditingId(null); setEventForm(emptyEvent) }}>Stop editing</button>}</div></form></section>}
        {activePage === 'analytics' && session?.isStaff && <section className="content-page analytics-page">
          <div className="section-heading analytics-heading"><div><span className="eyebrow">GATHER FOR HOSTS</span><h2>Sales <em>overview</em></h2><p>Confirmed ticket sales and event performance at a glance.</p></div><button className="button button-outline" onClick={loadSalesAnalytics} disabled={analyticsLoading}>{analyticsLoading ? 'Refreshing...' : 'Refresh data'}</button></div>
          {analyticsError && <div className="form-error" role="alert">{analyticsError}</div>}
          {analyticsLoading && !salesAnalytics ? <div className="empty-state">Loading sales overview...</div> : salesAnalytics && <>
            <div className="analytics-metrics">
              <article className="metric-card featured-metric"><span>Gross revenue</span><strong>{money(salesAnalytics.summary.gross_revenue)}</strong><small>Confirmed bookings only</small></article>
              <article className="metric-card"><span>Tickets sold</span><strong>{salesAnalytics.summary.tickets_sold.toLocaleString()}</strong><small>Across all events</small></article>
              <article className="metric-card"><span>Confirmed orders</span><strong>{salesAnalytics.summary.confirmed_bookings.toLocaleString()}</strong><small>{money(salesAnalytics.summary.average_order_value)} average order</small></article>
              <article className="metric-card"><span>Upcoming events</span><strong>{salesAnalytics.summary.upcoming_events.toLocaleString()}</strong><small>{salesAnalytics.summary.cancelled_bookings.toLocaleString()} cancelled bookings</small></article>
            </div>
            <div className="analytics-grid">
              <section className="analytics-panel sales-trend-panel"><div className="panel-heading"><div><span className="eyebrow">LAST SIX MONTHS</span><h3>Revenue trend</h3></div><span className="trend-legend"><i /> Revenue</span></div><div className="sales-chart" role="img" aria-label="Monthly confirmed revenue over the last six months">{salesAnalytics.monthly_sales.map((month) => { const highest = Math.max(1, ...salesAnalytics.monthly_sales.map((item) => Number(item.revenue))); return <div className="chart-column" key={month.month}><span className="chart-value">{Number(month.revenue) ? money(month.revenue) : '-'}</span><div className="chart-track"><div className="chart-bar" style={{ height: `${Number(month.revenue) ? Math.max(5, Number(month.revenue) / highest * 100) : 2}%` }} /></div><span className="chart-month">{monthLabel(month.month)}</span></div> })}</div></section>
              <section className="analytics-panel insight-panel"><span className="eyebrow">EVENT INSIGHT</span><h3>Keep the good times going.</h3><p>Track which events bring in the most confirmed ticket revenue, then plan what to host next.</p><div className="insight-stat"><span>Confirmed revenue</span><strong>{money(salesAnalytics.summary.gross_revenue)}</strong></div><div className="insight-stat"><span>Tickets booked</span><strong>{salesAnalytics.summary.tickets_sold.toLocaleString()}</strong></div></section>
            </div>
            <section className="analytics-panel performance-panel"><div className="panel-heading"><div><span className="eyebrow">EVENT PERFORMANCE</span><h3>Sales by event</h3></div><span className="results-label">{salesAnalytics.events.length} events</span></div>{salesAnalytics.events.length ? <div className="table-scroll"><table className="performance-table"><thead><tr><th>Event</th><th>Tickets</th><th>Orders</th><th>Revenue</th><th>Seats left</th><th>Status</th></tr></thead><tbody>{salesAnalytics.events.map((event) => <tr key={event.id}><td><strong>{event.name}</strong><span>{event.category} · {dateLabel(event.starts_at)}</span></td><td>{event.tickets_sold.toLocaleString()}</td><td>{event.confirmed_bookings.toLocaleString()}</td><td className="revenue-cell">{money(event.revenue)}</td><td>{event.seats_available.toLocaleString()}</td><td><span className={new Date(event.starts_at) > new Date() ? 'event-status upcoming' : 'event-status completed'}>{new Date(event.starts_at) > new Date() ? 'Upcoming' : 'Completed'}</span></td></tr>)}</tbody></table></div> : <div className="empty-state">Publish an event to see its sales here.</div>}</section>
          </>}
        </section>}
      </main>
      {bookingResult && <div className="booking-result-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setBookingResult(null) }}>
        <section className={`booking-result-card ${bookingResult.status}`} role="dialog" aria-modal="true" aria-labelledby="booking-result-title">
          <button className="booking-result-close" aria-label="Close message" onClick={() => setBookingResult(null)}>×</button>
          <div className={`result-symbol ${bookingResult.status}`} aria-hidden="true">{bookingResult.status === 'success' ? '✓' : '!'}</div>
          <span className="eyebrow">{bookingResult.status === 'success' ? 'YOU’RE ALL SET' : retryPayment ? 'PAYMENT NEEDS CONFIRMATION' : 'PAYMENT NOT COMPLETED'}</span>
          <h2 id="booking-result-title">{bookingResult.status === 'success' ? 'Ticket booked.' : retryPayment ? 'We’re checking your payment.' : 'We couldn’t book that.'}</h2>
          <p>{bookingResult.status === 'success'
            ? `${bookingResult.tickets} ticket${bookingResult.tickets === 1 ? '' : 's'} for ${bookingResult.eventName} are confirmed.`
            : bookingResult.message}</p>
          {bookingResult.status === 'success'
            ? <button className="button button-dark result-action" onClick={() => { setBookingResult(null); setActivePage('bookings') }}>View my bookings <span>↗</span></button>
            : <div className="result-actions">
              {retryPayment && <button disabled={busy} className="button button-dark" onClick={retryPaymentConfirmation}>{busy ? 'Checking…' : 'Retry confirmation'}</button>}
              <button className="button button-outline" onClick={() => setBookingResult(null)}>Back to events</button>
            </div>}
        </section>
      </div>}
      <footer className="footer"><a className="brand" href="#events" onClick={() => setActivePage('events')}><span className="brand-mark">g</span><span>gather<span className="brand-dot">.</span></span></a><span>Make a little time for a lot of life.</span><span>© {new Date().getFullYear()} Gather</span></footer>
    </div>
  )
}

export default App
