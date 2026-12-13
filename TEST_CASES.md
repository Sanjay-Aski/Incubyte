# Event Ticket Booking System — Test Case Guide

The cases describe expected behavior, not a required implementation or fixed HTTP status code. Once the API contract is written, pin each success/error response to its documented status and response shape. For every rejected state-changing request, check both the error and that persistent data did not change.

## 1. Human requirements from the brief

### Backend and data

- Use one of the allowed backend stacks and connect it to a persistent database; an in-memory database alone does not meet the brief.
- Register and log in users. Use token-based authentication to protect the endpoints that require it.
- Store events with a unique ID and event code, name, venue, category, date/time, ticket price, and available seats.
- Provide the listed event routes: create, list upcoming, search by name/venue/category/date/price, update, delete, and add seats. Creating, updating, deleting, and adding seats are admin-only.
- Provide the listed booking routes: initiate ticket checkout, list the current user's bookings, and cancel a booking. A user may cancel only their own booking.
- Event codes must be unique. Duplicate codes on create or update are rejected with a clear error.
- A booking request must contain a whole-number ticket count of at least one and no more than the available seats. Invalid requests are rejected clearly and do not change available seats.
- Past events cannot be booked.
- A paid booking is created only after the backend validates the Razorpay signature and confirms the captured amount, currency, and order. It records the user, event, ticket count, total price calculated using the ticket price at checkout time, booking date/time, and `confirmed` status.
- Checkout reserves the requested seats while payment is pending. Failed or safely cancelled checkout releases the reservation; a captured payment is never treated as a failed attempt.
- Free events can be booked without opening Razorpay Checkout. Paid orders below Razorpay's minimum amount are rejected without changing inventory.
- A booking may be cancelled only before the event starts. Cancellation sets its status to `cancelled`, restores its seats, and cannot be repeated.

### Frontend

- Provide registration and login forms, an upcoming-events home/dashboard, search/filter controls, and a My Bookings page.
- Each event has a booking control for selecting a ticket count. It is disabled when the event is sold out or has started.
- A booking that is still cancellable has a Cancel control.
- Admin users can use forms/UI to add, update, and delete events and add seats.
- The SPA uses React, HTML5, CSS3, and Tailwind, and is responsive and usable.

### Delivery and working practices

- Use TDD and show a Red–Green–Refactor pattern, especially for backend logic; maintain readable code and meaningful tests.
- Keep a fresh repository for the kata, with the first commit dated after receiving the assessment.
- The README must explain the project and local setup, include screenshots, a test report, and a **My AI Usage** section.
- Include the full AI chat history in the root `prompts/` folder in its original exported/saved form (credentials, personal information, and local paths may be redacted).
- Submit a public repository link or a verified Git bundle. Deployment is optional.

## 2. Test setup and shared expectations

- Use a real supported database in integration tests. A lightweight in-memory substitute can hide transaction and locking behavior; run those checks against the database intended for the application.
- Freeze or control the clock for date-boundary tests. Use explicit time zones and compare instants consistently.
- Seed separate ordinary-user and admin accounts, plus events that are upcoming, starting now, past, sold out, and low on seats.
- Test the API at more than one level: focused validation/business-rule tests and route-level tests that exercise authentication, permissions, persistence, and response serialization. For the UI, include browser-level checks for behavior that a backend test client cannot exercise.
- Treat an unsuccessful response's exact status and JSON shape as a contract decision. For all rejected create/update/book/cancel requests, also verify there was no unintended database change.
- Django's test client can exercise requests and responses without starting a web server; browser tests are still needed for real client-side behavior. Django also documents explicit transaction handling, which is relevant to booking and seat-count integrity ([testing tools](https://docs.djangoproject.com/en/stable/topics/testing/tools/), [database transactions](https://docs.djangoproject.com/en/stable/topics/db/transactions/)).

## 3. Generated test cases

Cases marked **Core** directly verify a stated brief requirement. Cases marked **Recommended** add useful validation, security, or robustness coverage. A recommended case may depend on a decision in [Open decisions](#5-open-decisions-to-set-before-finalizing-assertions).

### A. Registration, login, and permissions

| ID | Priority | Given / When | Expected result |
|---|---|---|---|
| AUTH-01 | Core | Submit valid registration details. | Account is created and can be found in the persistent database; response does not expose the stored password/hash. |
| AUTH-02 | Recommended | Register with a required field missing or blank. | Request is rejected with a field-level, understandable validation error; no account is created. |
| AUTH-03 | Recommended | Register using an email/username already in use. | Duplicate account is rejected; the existing account is unchanged. Decide whether registration reveals that the account exists. |
| AUTH-04 | Core | Log in with valid credentials. | Login succeeds and returns the documented token response; that token authenticates a protected request. |
| AUTH-05 | Core | Log in with an unknown account or wrong password. | Login is rejected and no usable token is issued. |
| AUTH-06 | Recommended | Call each protected route with no token, a malformed token, and an expired/invalid token. | Each request is denied consistently; no protected operation or state change occurs. |
| AUTH-07 | Core | A normal user calls create, update, delete, and add-seats routes. | Every admin-only action is denied and event data is unchanged. |
| AUTH-08 | Core | An admin calls each admin-only route with a valid token. | The operation is permitted when its request data is valid. |
| AUTH-09 | Recommended | Change a client-supplied `role`, `is_admin`, owner, or user ID field during registration/update. | The client cannot grant itself admin privileges or assign a booking to another user. |
| AUTH-10 | Recommended | Send credentials with boundary/invalid formats and attempt login for existing and nonexistent accounts. | Responses do not expose passwords or tokens in errors/log-facing payloads. Consider generic failure messages to reduce account enumeration, as recommended by [OWASP Authentication guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html). |

### B. Event creation, update, deletion, and seats

| ID | Priority | Given / When | Expected result |
|---|---|---|---|
| EVENT-01 | Core | Admin creates an event with all required fields and an unused event code. | Event is persisted with a generated unique ID and the submitted values. |
| EVENT-02 | Core | Create an event using an event code already assigned to another event. | Request is rejected with a clear duplicate-code error; no second event is created. |
| EVENT-03 | Core | Update an event and keep its own existing event code. | Update succeeds; an event must not conflict with itself. |
| EVENT-04 | Core | Update an event to use another event's code. | Request is rejected clearly; the original event remains unchanged. |
| EVENT-05 | Recommended | Create/update with each required event field absent, empty, malformed, or outside its accepted domain. | Invalid data is rejected with a useful field-level error; no partial update/create is persisted. Confirm the accepted domains in the API contract. |
| EVENT-06 | Recommended | Submit a negative or non-numeric price or seat count when creating/updating an event. | Request follows the documented validation policy and does not persist invalid values. Decide whether zero price/seats are allowed. |
| EVENT-07 | Core | Normal user attempts to create, update, or delete an event. | Each action is denied; event records are unchanged. |
| EVENT-08 | Core | Admin updates an existing event with valid details. | Only the intended event changes; its ID and unrelated event records remain unchanged. |
| EVENT-09 | Core | Admin deletes an existing event. | Event is removed or handled according to the documented deletion policy; response is clear. |
| EVENT-10 | Recommended | Update or delete using an unknown/malformed event ID. | A clear not-found/validation response is returned; no other event is affected. |
| EVENT-11 | Core | Admin adds a positive number of seats to an existing event. | Available seats increase by exactly that number. |
| EVENT-12 | Recommended | Add zero, negative, fractional, missing, or non-numeric seats. | Invalid input is rejected; available seats do not change. |
| EVENT-13 | Recommended | Add seats as a normal user, without a token, and with a malformed event ID. | Authorization or validation fails as appropriate; no seat count changes. |
| EVENT-14 | Recommended | Concurrently create events with the same event code. | At most one create succeeds; the database still contains no duplicate code. |

### C. Upcoming event list and search

| ID | Priority | Given / When | Expected result |
|---|---|---|---|
| SEARCH-01 | Core | Request the event list when records include future and past events. | The list contains upcoming events and excludes events whose start time has passed. |
| SEARCH-02 | Core | Search by a name that matches one or more events. | Only matching events are returned; non-matching events are excluded. |
| SEARCH-03 | Core | Search separately by venue and category. | Each filter returns the events matching that field. |
| SEARCH-04 | Core | Search using a date range. | Events in the requested range are returned according to the documented inclusive/exclusive boundary rules. |
| SEARCH-05 | Core | Search using a price range. | Events within the requested range are returned according to documented range boundaries. |
| SEARCH-06 | Recommended | Combine two or more supported filters. | Results satisfy all selected filters (or the documented combination rule); no filter is silently ignored. |
| SEARCH-07 | Recommended | Search with no match, empty query, whitespace, or unsupported filter value. | Empty/no-match behavior is stable and understandable; invalid filter values are handled per the API contract. |
| SEARCH-08 | Recommended | Test events exactly at the date/price range boundaries and at the current time boundary. | Inclusion/exclusion matches the documented boundary and timezone policy. |
| SEARCH-09 | Recommended | Search with case variations and URL-encoded names/venues. | Matching follows a documented case and encoding policy; the request is handled safely. |

### D. Booking and inventory

| ID | Priority | Given / When | Expected result |
|---|---|---|---|
| BOOK-01 | Core | Authenticated user completes payment for 1 ticket for an upcoming event with seats available. | After payment verification, booking is stored as confirmed, linked to that user/event, and available seats decrease by 1. |
| BOOK-02 | Core | Complete payment for multiple tickets, with enough seats available. | Booking records the requested whole-number count and seats decrease by exactly that count. |
| BOOK-03 | Core | Book exactly the number of seats remaining. | Booking succeeds and remaining seats become zero. |
| BOOK-04 | Core | Request 0, a negative number, a fraction, a string, null, or a missing ticket count. | Request is rejected clearly; no booking is created and seat count is unchanged. |
| BOOK-05 | Core | Request more tickets than remain, or book when sold out. | Request is rejected clearly; no booking is created and seats do not become negative/change. |
| BOOK-06 | Core | Try to book an event whose start time is in the past. | Booking is rejected and event seats remain unchanged. |
| BOOK-07 | Core | Try booking with no token or an invalid token. | Request is denied; no booking or inventory change occurs. |
| BOOK-08 | Core | Complete a booking when event price is `P` and ticket count is `N`. | Stored total is `P × N`, calculated using the price at booking time; booking timestamp and confirmed status are present. |
| BOOK-09 | Core | Change the event's ticket price after a booking. | The existing booking's recorded total stays the same; new bookings use the then-current price. |
| BOOK-10 | Recommended | Submit malformed JSON or an unexpected payload type to the booking endpoint. | Request fails safely; no booking or inventory change occurs. |
| BOOK-11 | Core | Two attendees concurrently request paid checkout for the last available seat. | At most one request reserves the seat and creates a pending payment attempt; the other fails cleanly, inventory never becomes negative, and no partial attempt is left. |
| BOOK-12 | Recommended | Repeat the same booking request after a timeout/retry. | Behavior follows the documented retry/idempotency contract; it must not silently create unintended duplicate bookings. |
| BOOK-13 | Recommended | Book two different events and inspect the resulting records. | Each booking has the correct user, event, count, total, timestamp, and status; records do not cross-link. |

#### Payment and checkout

| ID | Priority | Given / When | Expected result |
|---|---|---|---|
| PAY-01 | Core | Authenticated user requests checkout for a paid event. | Backend creates a Razorpay order using its own event price, stores a pending payment attempt, and reserves seats; no confirmed booking exists yet. Amount is sent in INR paise. |
| PAY-02 | Core | Create a paid checkout without authentication or with an invalid ticket count. | Request is denied; no Razorpay order, payment attempt, booking, or inventory change occurs. |
| PAY-03 | Core | Submit a valid Razorpay signature for a captured payment with the matching order, INR currency, and amount. | Backend creates exactly one confirmed booking with the checkout-time price; inventory reflects the reservation exactly once. Repeating verification returns the same booking without duplicating it. |
| PAY-04 | Core | Submit a missing or invalid Razorpay signature. | Verification is rejected; no confirmed booking is created and the pending seat reservation remains unchanged. |
| PAY-05 | Core | Submit a signed payment whose Razorpay order, amount, or currency does not match, or whose status is neither authorized nor captured. | Verification is rejected; no confirmed booking is created and no seats are released. An authorized payment is captured server-side before confirmation. |
| PAY-06 | Core | Razorpay keys are missing, or order creation fails. | User receives a clear failure; no booking is created and any seat reservation from the failed attempt is restored. |
| PAY-07 | Recommended | Cancel/dismiss checkout after Razorpay reports no active payment. | Pending attempt is marked failed and its seats are released exactly once. |
| PAY-08 | Recommended | Cancel checkout while Razorpay reports an authorized or captured payment. | Cancellation cannot release the reservation. A captured payment can be recovered and verified before booking. |
| PAY-09 | Recommended | A pending attempt expires with no payment or only failed payments recorded. | Seats are restored once; attempts with an active payment are left reserved. |
| PAY-10 | Recommended | Book a free event or request a paid total below INR 1.00. | Free booking succeeds without Razorpay; a below-minimum paid checkout is rejected without a reservation or provider request. |
| PAY-11 | Recommended | Razorpay captures payment but the browser callback is lost. The owner retries verification using the order ID. | Backend looks up that owner's order at Razorpay, confirms the captured payment details, and creates one booking; other users cannot use the recovery path. |
| PAY-12 | Core | Razorpay order creation fails, times out, or returns no order ID after seats were reserved. | API returns a controlled gateway error; no booking is created, the attempt is marked failed, and reserved seats are restored. |
| PAY-13 | Recommended | Razorpay is unavailable while the backend verifies a callback. The owner retries later. | Verification fails safely; the attempt remains pending and its seats stay held until a later verification or safe cancellation. |
| PAY-14 | Core | A validly signed callback is presented after the checkout attempt was safely cancelled and its seats released. | The late callback cannot reopen a failed attempt or create a booking; inventory is not released a second time. |
| PAY-15 | Core | Two identical valid captured-payment callbacks arrive concurrently for the same Razorpay order. | Exactly one confirmed booking is created; the other callback returns the existing booking, and inventory remains reserved once. |
| PAY-16 | Core | Two cancellation requests for the same pending checkout arrive concurrently while Razorpay reports no active payment. | Only one request marks the attempt failed and releases its seats; the other reports no release, with no duplicate inventory increment. |
| PAY-17 | Core | Checkout cancellation races with verification of a captured payment. | If payment is captured, the attempt ends paid with one booking; cancellation cannot release the reserved seats regardless of request order. |
| PAY-18 | Core | Two paid checkouts race for the event's final seat. | Only one checkout attempt succeeds; the losing request fails and event inventory never drops below zero. |
| PAY-19 | Core | Two new checkouts concurrently clean up the same expired attempt whose provider payments all failed. | Expiry cleanup restores the old hold exactly once before new reservations are applied; the final seat count matches remaining pending attempts. |
| PAY-20 | Recommended | A pending attempt expires but Razorpay reports an authorized or captured payment. | Expiry cleanup leaves the attempt pending and keeps its seat reservation until payment is verified or safely resolved. |
| PAY-21 | Recommended | Repeat checkout cancellation after the first cancellation already released its reservation. | The second request reports no release and does not increment event inventory again. |

### E. My bookings and cancellation

| ID | Priority | Given / When | Expected result |
|---|---|---|---|
| CANCEL-01 | Core | Authenticated user requests `/api/bookings/me`. | Only that user's bookings are returned. |
| CANCEL-02 | Recommended | User with no bookings requests `/api/bookings/me`. | An empty collection is returned in the documented response shape. |
| CANCEL-03 | Core | Owner cancels a confirmed booking before its event starts. | Booking becomes cancelled and the event's seats increase by exactly the booking ticket count. |
| CANCEL-04 | Core | Another user attempts to cancel that booking. | Request is denied or hidden according to the API contract; booking status and event seats remain unchanged. |
| CANCEL-05 | Core | Owner attempts cancellation at/after event start. | Cancellation is denied; booking remains confirmed and seats are not returned. Confirm the exact equality/timezone boundary in the contract. |
| CANCEL-06 | Core | Owner tries to cancel an already-cancelled booking. | Duplicate cancellation is rejected or safely reported as already cancelled; seats are not returned a second time. |
| CANCEL-07 | Recommended | Cancel an unknown/malformed booking ID or cancel without a valid token. | Request fails safely; no booking or event inventory changes. |
| CANCEL-08 | Recommended | Cancel a booking after the event's ticket price has changed. | Cancellation returns the tickets; it does not rewrite the historical booking total. |
| CANCEL-09 | Core | Race two cancellation requests for the same booking. | Only one transition returns seats; final status is cancelled and inventory is restored exactly once. |

### F. Frontend behavior

| ID | Priority | Given / When | Expected result |
|---|---|---|---|
| UI-01 | Core | Open registration and login views and submit valid/invalid input. | Forms submit to the correct API paths and show success or actionable validation feedback. |
| UI-02 | Core | Load the home/dashboard with upcoming events. | Events display relevant details and the UI handles loading, empty, and API-error states. |
| UI-03 | Core | Use name, venue, category, date, and price filters. | UI sends/combines the selected filters correctly and displays the matching results. |
| UI-04 | Core | View an upcoming event with seats remaining. | Book control is enabled; user can choose a ticket count and submit. |
| UI-05 | Core | View a sold-out event or an event that has started. | Book control is disabled and cannot submit a booking. |
| UI-06 | Core | Complete payment successfully or receive a booking/payment error. | UI shows the success animation only after backend verification; failures show a rejection message and never claim the ticket was booked. |
| UI-07 | Core | Open My Bookings as a logged-in user. | Only the current user's bookings appear, with correct ticket count/status/total as provided by the API. |
| UI-08 | Core | View a cancellable booking, then cancel it; also view a non-cancellable booking. | Cancel control is available only when allowed; after success the UI refreshes status and available seats. |
| UI-09 | Core | Sign in as admin and as a normal user; resize to narrow and wide viewports. | Admin management UI is available only to admins; layout and core actions remain usable responsively. |
| UI-10 | Core | Complete or fail Razorpay Checkout, dismiss it, and retry confirmation after a temporary API error. | Success/failure animation and message match the verified booking state; an uncertain captured payment can be retried without creating a duplicate booking. |

### G. Generated security and data-integrity checks

These are recommended checks inspired by OWASP's guidance to verify both role-level permissions and access to each individual object. In particular, try another user's booking ID and try admin functions with an ordinary user's token ([object-level authorization](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/), [function-level authorization](https://owasp.org/API-Security/editions/2023/en/0xa5-broken-function-level-authorization/)).

| ID | Priority | Given / When | Expected result |
|---|---|---|---|
| SEC-01 | Recommended | Change a booking/event ID in a request to another valid record's ID. | The caller cannot read/change another user's private booking or perform an unauthorized action on an event. |
| SEC-02 | Recommended | Send extra fields such as `total_price`, `status`, `user_id`, `available_seats`, or a client-supplied payment amount when booking. | Server-controlled fields cannot be forged; totals/status/ownership/inventory are set from trusted data and rules. |
| SEC-03 | Recommended | Submit HTML/script-like strings in event text fields and render them in the UI. | Content is safely rendered/escaped and does not execute as script. |
| SEC-04 | Recommended | Submit oversized strings, deeply malformed values, or unusual Unicode to text/search fields. | Request is validated safely; the service returns a controlled response and remains available. |
| SEC-05 | Recommended | Inspect registration/login/bookings responses and error payloads. | No password hash, secret key, raw token, or another user's private booking data is exposed. |
| SEC-06 | Recommended | Trigger a database/validation failure partway through booking or cancellation. | Operation is atomic: booking/status and seat count either both change or neither changes. |
| SEC-07 | Recommended | Run booking/cancellation inventory cases against the persistent test database with parallel requests. | Database constraints/transaction behavior preserve seat and booking invariants under contention. |
| SEC-08 | Core | Inspect frontend bundles, API responses, logs, and error payloads for payment credentials. | Razorpay key secret is only read by the backend and never returned to the browser or exposed in responses. |

## 4. Suggested TDD order

Start with tests that express one small business rule, observe the failure, implement the minimum behavior, then refactor while the test remains green. A practical order is:

1. Event code uniqueness and event validation.
2. Ticket-count validation and unchanged inventory for rejected bookings.
3. Successful booking persistence, price snapshot, and seat decrement.
4. Past-event rejection and cancellation ownership/time/status rules.
5. Authentication and admin permissions for each endpoint.
6. Search and upcoming-event boundaries.
7. Frontend flows and responsive behavior.
8. Transaction/concurrency and additional security checks.

Keep unit/business-rule tests fast, then add route/database integration tests for persistence and permissions. Capture the final test command and its actual result in the README test report; do not report planned cases as tests that have already passed.

## 5. Open decisions to set before finalizing assertions

The brief does not define all boundary and policy details. Record decisions in the API contract so implementation and tests agree:

- Are event listing and search public or token-protected? The brief groups event routes under “Events (Protected)” while specifically describing a public-facing upcoming-events experience.
- Which timezone defines event start, “past,” and date-range filters? Is an event starting exactly now considered started?
- Are search matches case-insensitive? Are date and price range endpoints inclusive? How do combined filters work?
- What event fields are required, which categories are accepted, and may price or initial seats be zero?
- Can an event's price/date/capacity change after bookings exist? Can seats be reduced, and what happens if capacity would fall below already booked seats?
- What happens to bookings if an event is deleted: reject deletion, cascade, or retain a cancelled/archived event?
- Are event codes unique case-sensitively or case-insensitively?
- What exact validation/error response and HTTP status does each endpoint use?
- How are admin accounts provisioned? Can registration ever create an admin?
- What password policy, token expiry/refresh behavior, and login throttling policy are required by this implementation?
- Are booking retries idempotent, or should each accepted request create a separate booking?
- Does My Bookings include cancelled bookings, and are results paginated?

Until these are decided, tests for those points should assert only the explicit brief requirements and keep the policy-dependent cases marked as pending contract decisions.

## 6. Research references

- [Django testing tools](https://docs.djangoproject.com/en/stable/topics/testing/tools/) — test client and request-level testing.
- [Django database transactions](https://docs.djangoproject.com/en/stable/topics/db/transactions/) — atomicity and transaction behavior for multi-step writes.
- [OWASP API Security Top 10: Broken Object Level Authorization](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/) — verify per-record authorization on routes that accept object IDs.
- [OWASP API Security Top 10: Broken Function Level Authorization](https://owasp.org/API-Security/editions/2023/en/0xa5-broken-function-level-authorization/) — verify admin-only functions reject ordinary users.
- [OWASP Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) — authentication error behavior and automated-attempt defenses.
