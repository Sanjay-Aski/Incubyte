# Detailed Test Report

**Project:** Event Ticket Booking System  
**Run date:** 2026-12-14

**Overall result:** **PASS**; 33 backend tests passed and 6 row-lock concurrency tests were skipped on SQLite. All 28 frontend component tests passed; lint and production build passed.

## 1. Results summary

| Area | Result | Run details |
|---|---|---|
| Django backend test suite | **PASS** | 39 tests; 33 passed, 6 skipped, 0 failures, 0 errors; completed in 82.142 seconds. |
| Django system check | **PASS** | 0 issues identified during the test run. |
| Frontend component tests | **PASS** | 28 Vitest and React Testing Library tests passed in jsdom. |
| Frontend lint | **PASS** | ESLint completed without errors. |
| Frontend production build | **PASS** | Vite 8.4.2 built the production bundle successfully; 17 modules transformed. |

### Backend tests by module

| Test module | Tests | Result |
|---|---:|---|
| `users.tests` | 4 | **4 passed** |
| `events.tests` | 4 | **4 passed** |
| `bookings.tests` | 19 | **19 passed** |
| `bookings.test_payment_races` | 12 | **6 passed, 6 skipped** |
| **Total** | **39** | **33 passed, 6 skipped** |

## 2. Backend test case details

Cases marked **PASS** ran successfully. The parallel-request cases are marked **SKIP** because the local SQLite backend does not support `SELECT FOR UPDATE`; they require the PostgreSQL CI database to execute.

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

### Payment failure paths and races - `Backend/bookings/test_payment_races.py`

| Test | What it verifies | Result |
|---|---|---|
| `test_gateway_order_failure_releases_reserved_seats_and_marks_attempt_failed` | Provider failure and an order response without an order ID both fail safely, mark the attempt failed, and restore seats. | **PASS** |
| `test_captured_callback_after_checkout_was_cancelled_cannot_reopen_booking` | A late captured callback cannot create a booking after a safe cancellation or release inventory twice. | **PASS** |
| `test_gateway_verification_outage_keeps_pending_attempt_for_retry` | Provider outage during verification keeps the payment pending and seat hold intact for retry. | **PASS** |
| `test_payment_order_or_currency_mismatch_keeps_reservation_pending` | Wrong provider order or currency is rejected without confirming a booking or releasing seats. | **PASS** |
| `test_expired_attempt_with_active_payment_keeps_its_seat_hold` | Expiry cleanup does not release seats while Razorpay reports an active/captured payment. | **PASS** |
| `test_repeated_checkout_cancellation_does_not_release_seats_twice` | A repeated safe checkout cancellation reports no second release and leaves inventory unchanged. | **PASS** |
| `test_parallel_paid_checkouts_cannot_both_claim_the_last_seat` | Two simultaneous paid checkout requests cannot both reserve the final seat. | **SKIP** - SQLite has no row-level `SELECT FOR UPDATE`. |
| `test_parallel_duplicate_payment_callbacks_create_one_booking` | Concurrent duplicate captured-payment callbacks produce one booking and one seat reservation. | **SKIP** - SQLite has no row-level `SELECT FOR UPDATE`. |
| `test_parallel_checkout_cancellations_release_reserved_seats_once` | Concurrent safe cancellations release one pending payment hold once. | **SKIP** - SQLite has no row-level `SELECT FOR UPDATE`. |
| `test_cancel_racing_with_captured_payment_never_releases_seats` | Cancellation racing with captured-payment verification never returns sold seats to inventory. | **SKIP** - SQLite has no row-level `SELECT FOR UPDATE`. |
| `test_parallel_expiry_cleanup_and_new_checkouts_release_a_stale_hold_once` | Concurrent expiry cleanup and new checkouts release a failed stale hold once and preserve inventory totals. | **SKIP** - SQLite has no row-level `SELECT FOR UPDATE`. |
| `test_parallel_booking_cancellations_restore_inventory_once` | Concurrent duplicate booking cancellations restore seats only once. | **SKIP** - SQLite has no row-level `SELECT FOR UPDATE`. |

## 3. Frontend check details

| Command | Result | Details |
|---|---|---|
| `npm.cmd run test` | **PASS** | 28 tests passed in `src/App.test.jsx`; the suite exercises event discovery, filters, authentication and staff permissions, token refresh, ticket quantities, free and paid booking, checkout recovery/cancellation, and booking cancellation. |
| `npm.cmd run lint` | **PASS** | ESLint completed with no reported errors. |
| `npm.cmd run build` | **PASS** | Vite 8.4.2 transformed 17 modules and emitted the production assets. |

### Frontend cases

| Test | Result |
|---|---|
| Loads event details and API status; handles API errors and empty results. | **PASS** |
| Renders multiple events and updates the result count; clearing an empty search restores the event list. | **PASS** |
| Combines name, venue, category, date, and price filters; clears all filters. | **PASS** |
| Disables booking for sold-out events and prompts guests to sign in. | **PASS** |
| Submits registration and login; rejected login shows its error without saving a session; signing out clears private navigation and session data. | **PASS** |
| Uses the server profile for staff permissions and allows verified staff to publish an event. | **PASS** |
| Refreshes an expired access token and retries the original API request with the refreshed token. | **PASS** |
| Books free events without loading Razorpay. | **PASS** |
| Rejects zero, blank, fractional, and over-capacity ticket quantities before sending a booking; submits a valid maximum quantity. | **PASS** |
| Waits for backend payment verification before showing a paid booking as confirmed. | **PASS** |
| Offers payment verification retry after a temporary backend failure. | **PASS** |
| Releases checkout reservations after the customer dismisses Razorpay or a payment fails. | **PASS** |
| Shows a booking validation failure without claiming the ticket was booked. | **PASS** |
| Shows cancellation only for future bookings and refreshes the booking list after cancellation. | **PASS** |

The 28 frontend test cases include parameterized checks for invalid ticket quantities. They cover event rendering, API and empty states, combined name/venue/category/date/price filters, clearing filters, sold-out events, sign-in and registration, staff permissions and event publishing, token refresh, guest booking protection, free booking, payment verification before success, verification retry, checkout dismissal and failure, booking errors, and cancellation rules. The tests caught two frontend edge cases: invalid ticket quantities could reach the booking API, and a profile response could overwrite a refreshed token. The UI now validates ticket counts before sending a request and preserves the latest session tokens when updating the verified profile. The latest build emitted `dist/index.html` at 0.46 kB (0.29 kB gzipped), CSS at 25.28 kB (6.80 kB gzipped), and JavaScript at 249.17 kB (76.17 kB gzipped). Tests run in jsdom; a full browser end-to-end suite was not run.

The `Frontend Tests` GitHub Actions workflow runs `npm ci`, tests, lint, and build on every push and pull request. The Pages deployment workflow keeps its separate deployment trigger for `main`.

## 4. Test environment and exact commands

- Backend runtime: Python 3.13.9 and Django 6.1.4 from the repository's `myenv` virtual environment.
- Backend database: SQLite in-memory test database (`DB_ENGINE=sqlite`, `SQLITE_PATH=:memory:`).
- The six concurrent transaction tests are guarded by Django's `has_select_for_update` database feature check and are skipped by SQLite; they are intended to execute against the configured PostgreSQL CI database.
- Frontend runtime: Node.js 24.22.2, npm 11.21.1, Vite 8.4.2, Vitest 5.1.2, React Testing Library 16.3.3, Jest DOM 8.0.0, and jsdom 31.3.0.
- Frontend dependencies were installed from `kata/package-lock.json`.
- Payment-provider HTTP calls in the payment tests are mocked; the suite did not contact a live Razorpay account.

From the `Backend` directory, the backend suite was run with:

```powershell
$env:DB_ENGINE = 'sqlite'
$env:SQLITE_PATH = ':memory:'
..\myenv\Scripts\python.exe manage.py test
```

From the `kata` directory, the frontend checks were run with:

```powershell
npm.cmd run test
npm.cmd run lint
npm.cmd run build
```

## 5. Warnings and scope notes

- Django emitted a non-blocking warning that `Backend/staticfiles/` does not exist during the test run.
- The test run emitted a non-blocking warning that the configured development JWT signing key is shorter than the recommended 32 bytes.
- This local backend run used SQLite. The configured [backend workflow](.github/workflows/backend-docker.yml) runs Django checks, checks migration state, and runs the suite against PostgreSQL 16; that CI workflow was not run as part of this local report.
- The configured [frontend workflow](.github/workflows/frontend-pages.yml) runs `npm ci`, component tests, lint, and build. No full browser end-to-end automation was run locally.
