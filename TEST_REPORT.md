# Detailed Test Report

**Project:** Event Ticket Booking System  
**Run date:** 2026-12-13  
**Overall result:** **PASS** — all 27 backend tests passed; frontend lint and production build passed.

## 1. Results summary

| Area | Result | Run details |
|---|---|---|
| Django backend test suite | **PASS** | 27 tests; 0 failures, 0 errors; completed in 36.634 seconds. |
| Django system check | **PASS** | 0 issues identified during the test run. |
| Frontend lint | **PASS** | ESLint completed without errors. |
| Frontend production build | **PASS** | Vite built the production bundle successfully; 17 modules transformed. |

### Backend tests by module

| Test module | Tests | Result |
|---|---:|---|
| `users.tests` | 4 | **4 passed** |
| `events.tests` | 4 | **4 passed** |
| `bookings.tests` | 19 | **19 passed** |
| **Total** | **27** | **27 passed** |

## 2. Backend test case details

Every case listed below passed in the completed Django run.

### Health and authentication — `Backend/users/tests.py`

| Test | What it verifies | Result |
|---|---|---|
| `test_health_returns_ok` | The health route returns HTTP 200 and reports both the service and database as healthy. | **PASS** |
| `test_register_and_login_returns_jwt_pair` | Registration persists the user, stores a usable password hash, omits the password from the response, creates a non-staff account, and login returns access and refresh tokens. | **PASS** |
| `test_invalid_login_does_not_issue_a_token` | An incorrect password returns HTTP 401 and does not issue an access token. | **PASS** |
| `test_current_user_endpoint_requires_token_and_reports_staff_role` | The profile route rejects an unauthenticated request and returns the authenticated staff user's username and role. | **PASS** |

### Events — `Backend/events/tests.py`

| Test | What it verifies | Result |
|---|---|---|
| `test_admin_can_create_event_but_regular_user_cannot` | A regular user receives HTTP 403 and creates no event; a staff user can create the event successfully. | **PASS** |
| `test_duplicate_event_code_is_rejected_case_insensitively` | Creating an event with a duplicate code in different letter case is rejected, and no duplicate record is created. | **PASS** |
| `test_list_is_public_upcoming_only_and_searchable` | The public search route returns a matching upcoming event and excludes both a past event and a non-matching upcoming event. | **PASS** |
| `test_admin_can_add_seats_and_invalid_counts_do_not_change_inventory` | Staff can add seats; zero, negative, fractional, string, and boolean values are rejected without changing the seat count. | **PASS** |

### Bookings and payments — `Backend/bookings/tests.py`

| Test | What it verifies | Result |
|---|---|---|
| `test_booking_requires_authentication` | Booking without authentication returns HTTP 401 and creates no booking or payment attempt and does not reserve seats. | **PASS** |
| `test_invalid_ticket_counts_leave_no_booking_or_inventory_change` | Zero, negative, fractional, string, boolean, null, or missing ticket counts are rejected without creating a booking or reducing inventory. | **PASS** |
| `test_payment_order_reserves_seats_and_confirmed_booking_waits_for_verified_payment` | The server calculates the amount despite client-supplied totals, reserves seats while checkout is pending, confirms only after a valid captured payment, preserves the checkout-time price, and handles duplicate verification idempotently. | **PASS** |
| `test_invalid_payment_signature_does_not_confirm_booking_or_release_reserved_seats` | An invalid signature is rejected; no booking is created, and the pending checkout reservation remains intact. | **PASS** |
| `test_payment_with_wrong_amount_does_not_create_booking` | A captured payment with an amount different from the expected order is rejected without confirming a booking or releasing the reservation. | **PASS** |
| `test_uncaptured_payment_does_not_create_booking` | A correctly signed payment that is not captured cannot create a booking; the payment attempt and reservation remain pending. | **PASS** |
| `test_authorized_payment_is_captured_before_booking_is_confirmed` | An authorized payment is captured for the expected amount and currency before the booking is confirmed. | **PASS** |
| `test_captured_payment_can_be_recovered_if_checkout_callback_was_lost` | A captured payment can be recovered from the provider's order payment list when the checkout callback is missing. | **PASS** |
| `test_only_payment_order_owner_can_verify_or_cancel_checkout` | Another user cannot verify or cancel the checkout; the API returns not found without contacting the payment gateway or changing inventory. | **PASS** |
| `test_expired_attempt_with_only_failed_payments_releases_seats_once` | An expired checkout with only failed payments is marked expired, and a replacement checkout reserves inventory without double-releasing seats. | **PASS** |
| `test_cancelling_checkout_releases_seats_only_when_no_payment_is_active` | Checkout cancellation with no active payment marks the attempt failed and restores reserved seats without creating a booking. | **PASS** |
| `test_checkout_cannot_release_seats_while_payment_is_active` | Cancellation is rejected while a payment is authorized; the pending attempt and seat reservation remain unchanged. | **PASS** |
| `test_unconfigured_gateway_releases_seat_reservation_and_creates_no_booking` | Missing payment gateway configuration returns HTTP 503, creates no booking, marks the attempt failed, and restores seats. | **PASS** |
| `test_free_event_books_without_calling_payment_gateway` | A zero-price event can be booked without a payment attempt or gateway call, and inventory is reduced. | **PASS** |
| `test_paid_checkout_amount_below_razorpays_minimum_is_rejected_without_reserving_seats` | A paid order below the gateway minimum is rejected before a gateway call or inventory reservation. | **PASS** |
| `test_overbooking_and_past_event_are_rejected_without_side_effects` | Requests exceeding availability and requests for an event that has started are rejected without creating bookings or changing inventory. | **PASS** |
| `test_my_bookings_only_returns_current_users_records` | The bookings endpoint returns only records owned by the authenticated user. | **PASS** |
| `test_only_owner_can_cancel_and_cancellation_returns_seats_once` | A different user cannot cancel the booking; the owner can cancel it, seats are restored, and a repeated cancellation does not restore seats again. | **PASS** |
| `test_booking_cannot_be_cancelled_after_event_starts` | Cancellation after the event starts is rejected and leaves booking status and inventory unchanged. | **PASS** |

## 3. Frontend check details

| Command | Result | Details |
|---|---|---|
| `npm.cmd run lint` | **PASS** | ESLint completed with no reported errors. |
| `npm.cmd run build` | **PASS** | Vite 8.4.2 transformed 17 modules and emitted the production assets. |

Build output reported `dist/index.html` at 0.46 kB (0.30 kB gzipped), CSS at 21.64 kB (6.02 kB gzipped), and JavaScript at 242.68 kB (74.76 kB gzipped). The frontend currently has no browser-test suite, so client-side behavior in a real browser was not exercised by this run.

## 4. Test environment and exact commands

- Backend runtime: Python 3.13.9 and Django 6.1.4 from the repository's `myenv` virtual environment.
- Backend database: SQLite in-memory test database (`DB_ENGINE=sqlite`, `SQLITE_PATH=:memory:`).
- Frontend runtime: Node.js 24.22.2, npm 11.21.1, Vite 8.4.2.
- Frontend dependencies were already installed in `kata/node_modules`.
- Payment-provider HTTP calls in the payment tests are mocked; the suite did not contact a live Razorpay account.

From the `Backend` directory, the backend suite was run with:

```powershell
$env:DB_ENGINE = 'sqlite'
$env:SQLITE_PATH = ':memory:'
..\myenv\Scripts\python.exe manage.py test
```

From the `kata` directory, the frontend checks were run with:

```powershell
npm.cmd run lint
npm.cmd run build
```

## 5. Warnings and scope notes

- Django emitted a non-blocking warning that `Backend/staticfiles/` does not exist during the test run.
- The test run emitted a non-blocking warning that the configured development JWT signing key is shorter than the recommended 32 bytes.
- This local backend run used SQLite. The configured [backend workflow](.github/workflows/backend-docker.yml) runs Django checks, checks migration state, and runs the suite against PostgreSQL 16; that CI workflow was not run as part of this local report.
- The configured [frontend workflow](.github/workflows/frontend-pages.yml) runs `npm ci`, lint, and build. No browser automation was run locally.
