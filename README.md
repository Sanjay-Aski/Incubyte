# Event Ticket Booking System

1. The Event Ticket Booking System is a full-stack web application designed to simplify the process of discovering events and booking tickets online. It provides users with an intuitive platform to explore upcoming events, view event details, reserve tickets, and manage their bookings.

2. The application is developed using React.js and Vite for the frontend and Python, Django REST Framework, and PostgreSQL for the backend and database. It uses JWT-based authentication to secure user accounts and protect booking operations.

3. The system focuses on implementing reliable ticket booking functionality by validating ticket quantities, checking event availability, preventing overbooking, maintaining booking records, and restoring ticket availability when bookings are cancelled. It also provides administrative functionality for authorized staff members to create and manage events.

4. In addition to the core application functionality, the project incorporates Docker for containerization and GitHub Actions for automating testing, frontend deployment, and Docker image publishing.

5. The primary objective of this project is to demonstrate practical full-stack development skills, including frontend and backend integration, REST API development, authentication, database management, business logic implementation, automated testing, and deployment automation while delivering a reliable event ticket booking experience.

## Features

- JWT registration, sign-in, token refresh, and current-user profile.
- Public upcoming-event discovery with name, venue, category, date, and price filters.
- Staff-only event creation, editing, deletion, and seat additions.
- Ticket quantity and availability validation, including protection against past-event bookings.
- Razorpay Standard Checkout. The backend creates the order and reserves seats; it verifies the callback signature and payment status before creating a confirmed booking.
- Checkout cancellation and failure feedback, with a retry path if payment confirmation is interrupted.
- Free-event booking without a payment, and price checks for Razorpay's minimum charge.
- My Bookings view and owner-only cancellation before an event starts.
- Responsive React interface with animated booking success and failure messages.

## Technology

| Area | Technology |
|---|---|
| Backend | Python 3.12, Django, Django REST Framework |
| Authentication | JSON Web Tokens with SimpleJWT |
| Database | PostgreSQL for Docker Compose; SQLite can be selected for local development |
| Frontend | React, Vite, Tailwind CSS, and responsive CSS |
| Payments | Razorpay Standard Checkout and server-side payment verification |
| Delivery | Docker Compose, GitHub Actions, GitHub Pages, and GHCR |

## API overview

All API routes use the `/api` prefix.

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Register an attendee |
| `POST` | `/auth/login` | Sign in and receive JWTs |
| `GET` | `/auth/me` | Get the signed-in user's profile |
| `GET` | `/events` | List upcoming events; accepts search and filter query parameters |
| `GET` | `/events/search` | Search upcoming events |
| `POST` | `/events` | Create an event (staff only) |
| `PUT` | `/events/{id}` | Update an event (staff only) |
| `DELETE` | `/events/{id}` | Delete an event (staff only, if it has no bookings) |
| `POST` | `/events/{id}/add-seats` | Add event seats (staff only) |
| `POST` | `/events/{id}/book` | Start checkout, or book a free event |
| `POST` | `/payments/verify` | Verify a payment and confirm its booking |
| `POST` | `/payments/cancel` | Release a safe-to-cancel checkout reservation |
| `GET` | `/bookings/me` | List the current user's bookings |
| `POST` | `/bookings/{id}/cancel` | Cancel an eligible booking owned by the user |
| `GET` | `/health` | Check API and database health |

Event filters include `name`, `venue`, `category`, `date_from`, `date_to`, `price_min`, and `price_max`. The backend calculates payment amounts from the event price and ticket count; client-supplied totals are not trusted.

## Feature demonstration

On the Explore Events page, an attendee can search upcoming events by name or venue and combine those text filters with category, date range, and price range. The React interface keeps all filters accessible on desktop and mobile, sends them to the API, and offers a clear-filters action. The Django endpoint validates supported filter names, rejects duplicates, overly long values, invalid categories, malformed dates, invalid prices, and reversed ranges, then combines valid filters. Matching is case-insensitive for text; date and price boundaries are inclusive, and past events never appear. Results show event details, remaining seats, date, and price, while an empty result prompts the attendee to adjust or clear filters. After signing in, the attendee chooses a whole-number ticket quantity. Sold-out events cannot be booked. For paid tickets, the server calculates the INR amount, creates a Razorpay order, and reserves seats. Checkout opens with that order. The backend verifies the signature and confirms the captured amount, currency, and order before creating the booking. A rejected or interrupted payment shows a failure message, with a retry path for uncertain confirmation. Successful bookings appear in My Bookings, where eligible reservations can be cancelled before the event begins, with seats restored exactly once.


## Architecture diagram and workflow

```mermaid
flowchart LR
    people["Attendees and staff"] --> browser["React + Vite web app<br/>kata"]
    browser -->|"REST requests / JSON"| api["Django REST Framework API<br/>users · events · bookings"]
    browser <-->|"JWT sign-in and refresh"| auth["SimpleJWT"]
    api -->|"Django ORM"| database[("PostgreSQL or SQLite")]
    api -->|"Create order and verify payment"| razorpay["Razorpay Checkout"]
    razorpay -->|"Checkout callback"| browser
    staff["Staff dashboard"] -->|"Manage events and view sales"| browser
    actions["GitHub Actions"] -.->|"Build and publish"| browser
    actions -.->|"Build and publish"| api
```

### Workflow

1. Visitors browse upcoming events. The React app sends search, venue, category, date, and price filters to the public Django events API.
2. Attendees register or sign in. The API returns JWTs, and the frontend uses the access token for protected booking and account requests.
3. When an attendee books, the backend validates the event time, ticket quantity, and available seats, then reserves those seats. Free bookings are confirmed immediately. Paid bookings receive a Razorpay order and open hosted checkout.
4. Razorpay returns the checkout result to the frontend. The backend checks the payment signature, order, amount, currency, and captured status before creating the confirmed booking. Failed or abandoned attempts release their seat holds when it is safe to do so.
5. Attendees can view their bookings and cancel eligible future bookings. The backend marks the booking cancelled and returns its seats to the event inventory.
6. Staff can create, edit, and delete events, add seats, and open Sales analytics. The staff-only analytics API aggregates confirmed bookings into revenue, ticket totals, a six-month revenue trend, and per-event performance.

## Run locally

### Requirements

- Python 3.12
- Node.js 22 and npm
- Docker Desktop for the PostgreSQL setup, or SQLite for a lightweight local backend
- Razorpay test-mode API keys to exercise paid checkout

## Backend with SQLite

From the repository root, create and activate a virtual environment and install backend dependencies:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirement.txt
```

Start Django with SQLite and apply migrations:

```powershell
cd Backend
$env:DB_ENGINE = "sqlite"
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The API runs at `http://127.0.0.1:8000`. Django loads local settings from `Backend/.env` or the repository-root `.env`; process environment variables take precedence. Add the Razorpay test keys to one of those backend `.env` files if you want to test paid checkout.

### Start the frontend

In a second terminal from the repository root:

```powershell
cd kata
npm install
npm run dev
```

Open the local URL printed by Vite, usually `http://localhost:5173`. In development, Vite proxies `/api` requests to `http://127.0.0.1:8000`.

To try a test payment, sign in, choose a paid event and ticket count, then select **Book**. Razorpay opens its test Checkout; the ticket appears as confirmed only after the backend verifies the payment. Dismissing Checkout shows the failure state. Free events skip the payment modal.

For additional Docker, GitHub Pages, and GHCR instructions, see [DEPLOYMENT.md](DEPLOYMENT.md).

## Tests

Run the Django backend suite from the `Backend` directory with SQLite:

```powershell
$env:DB_ENGINE = 'sqlite'
$env:SQLITE_PATH = ':memory:'
python manage.py test
```

The backend suite currently contains 39 tests. The local SQLite run passes 33 and skips six concurrency tests because SQLite does not support row-level `SELECT FOR UPDATE`; the backend CI workflow runs the suite against PostgreSQL 16.

Run the React component tests, lint, and production build from `kata`:

```powershell
npm ci
npm run test
npm run lint
npm run build
```

The frontend suite has 28 Vitest, React Testing Library, and Jest DOM tests for event loading, combined filters, authentication and staff permissions, token refresh, ticket quantity validation, booking and payment confirmation, checkout cancellation, and booking cancellation. These run in jsdom; they do not replace a full browser end-to-end test. GitHub Actions runs tests, lint, and build on every push and pull request. See [TEST_REPORT.md](TEST_REPORT.md) for the latest run results and per-case details.

## Screenshots

### . Desktop landing Page
![Landing Page ](/images/imagex.png)

### . Mobile Landing Page
![Mobile](/images/imagey.png)

### . Login  Page
![alt text](/images/image-4.png)

### . Event Creation Admin only
![alt text](/images/image-5.png)

### . Sales Report 
![alt text](/images/image-11.png)

### . All Event with Search and Filters
![alt text](/images/image-2.png)
### . Razorpay Integration 
![alt text](/images/image-3.png)

### . After Booking cancel Valid Till that Date
![After Booking](/images/image.png)

## What I'm proud of

I'm proud of the event filtering implementation in [` Search/Filters `](https://github.com/Sanjay-Aski/Incubyte/blob/main/Backend/events/views.py#L39). It keeps the public event list limited to upcoming events, validates supported query parameters and date/price ranges, and builds the corresponding database filters. I like that this turns a flexible search interface into explicit, predictable API behavior.

I'm also proud of the booking and payment integration, which aims to provide a smooth ticket reservation experience. It connects the ticket selection and booking process with payment handling, making the application closer to a real-world event booking platform.

The backend tests cover search validation, booking rules, payment failure paths, and inventory races. The initial frontend hardening added 15 tests; the current suite has 28 tests for filters, account forms and permissions, token refresh, ticket quantities, and booking/payment states. Next, I would move query validation into a dedicated serializer and review database indexes and pagination if the event catalogue grows.

I used AI assistance on parts of the project, but I chose the requirements and behavior, reviewed the implementation, and remain responsible for the final code.

## Test Report

See [TEST_REPORT.md](TEST_REPORT.md) for the detailed test results, exact commands, environment, and limitations. The original AI-assisted conversation history is included in [`Prompts/`](Prompts/).

## My AI Usage

AI tools were used throughout the development of this Event Ticket Booking System to support implementation, debugging, testing, documentation, and deployment configuration.

AI was used as a development assistant, while the generated code and suggestions were reviewed, integrated, and validated as part of the development process.

For this improvement pass, I used Codex to turn the evaluation feedback into frontend tests, add those tests to the CI workflow, review payment race scenarios, and correct the test documentation. The frontend suite now has 28 passing tests. The local SQLite backend run passed 33 tests and skipped six database-locking tests; the report records that limit and the PostgreSQL CI configuration. Payment-provider requests in the backend tests are mocked.

### 1. Areas Where AI Was Used

Application Development

Assisted in structuring the React frontend and Django backend.
Helped implement REST API integration between frontend and backend.
Assisted with authentication, event management, ticket booking, and cancellation functionality.
Helped identify edge cases in the booking workflow.

Testing

Assisted in identifying functional and boundary test scenarios.
Helped generate test cases for authentication, events, bookings, cancellations, and API validation.
Assisted in debugging failing automated tests.
Helped investigate the health endpoint test failure in the CI pipeline.

Docker and DevOps

Assisted in creating Docker configuration for the Django backend.
Helped configure Docker Compose with PostgreSQL and persistent database storage.
Assisted in configuring GitHub Actions for frontend deployment through GitHub Pages.
Helped configure automated Docker image building and publishing to GitHub Container Registry (GHCR).

Documentation

Assisted in preparing project setup instructions.
Helped document API functionality, Docker commands, and deployment procedures.
Assisted in preparing test documentation and the project README.
### 2. AI-Assisted Debugging

During development, the backend CI pipeline encountered a failing health endpoint test.

AI helped investigate the failure and identify that the test used SimpleTestCase even though the endpoint accessed the database.

The health endpoint issue was fixed by using `TestCase` because the endpoint reads from the database. The 15-test result recorded at that point was an earlier milestone; the current backend suite has 39 tests, with the latest results in [TEST_REPORT.md](TEST_REPORT.md).

AI also assisted in identifying configuration warnings and improving the CI workflow.

### 3. Human Review and Validation

AI-generated suggestions were not treated as automatically correct.

The development process included:

Reviewing generated code before integration.
Checking frontend and backend API compatibility.
Reviewing authentication and booking workflows.
Running frontend tests, linting, and production builds.
Running backend syntax checks and automated tests.
Reviewing Docker and GitHub Actions configurations.
Investigating and correcting CI failures.

### 4. AI Transparency

AI was used as a supporting development tool for brainstorming, implementation assistance, debugging, test-case generation, and documentation.

The final implementation was reviewed and validated through the development and testing process.

The original AI conversation histories used during this assessment are included in the repository's prompts/ directory, as required by the assessment submission guidelines.

### 5. AI Tools Used
OpenAI ChatGPT and Codex – Coding assistance, debugging, test-case generation, documentation, and deployment guidance.


## Delivery status

GitHub Actions is configured to publish the frontend to GitHub Pages and build/publish the backend Docker image to GHCR. Publishing the image does not run a public backend. A live demo requires deploying the backend to a reachable HTTPS host and configuring `VITE_API_BASE_URL`, CORS, and the backend payment secrets.
