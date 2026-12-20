\# Secure Payment Processing API — Payment Gateway Simulator



A security-focused payment gateway simulator built with \*\*FastAPI, Python, PostgreSQL, SQLAlchemy and Docker Compose\*\*.



The project demonstrates how a payment processing backend can handle merchant authentication, simulated card payments, tokenisation, idempotency, refunds, daily settlements and audit logging.



> \*\*Important:\*\* This is an educational simulator. Use test card numbers only. Never submit real payment card information.



\## Features



\- Merchant registration and authentication using JWT.

\- API key authentication and key rotation.

\- Role-based access control for merchants and administrators.

\- Simulated approved and declined card transactions.

\- Card tokenisation using HMAC-SHA256.

\- Idempotent payment requests to prevent duplicate processing.

\- Full and partial refunds.

\- Daily merchant settlement calculations.

\- Audit logging for important application events.

\- Sensitive card-data redaction in application logs.

\- Request rate limiting.

\- Docker-based deployment with PostgreSQL.

\- Automated tests and GitHub Actions CI.



\## Technology stack



| Technology | Purpose |

|---|---|

| Python 3.11 / 3.12 | Application and test runtimes |

| FastAPI | REST API framework |

| PostgreSQL 16 | Persistent database |

| SQLAlchemy 2 | ORM and database access |

| PyJWT | JWT authentication |

| bcrypt | Password hashing |

| APScheduler | Scheduled settlement worker |

| Pytest | Automated testing |

| Docker Compose | Multi-container deployment |

| GitHub Actions | Continuous integration |



\*\*Runtime note:\*\* The Dockerfile uses Python 3.12. The local test environment and GitHub Actions workflow use Python 3.11.



\## Architecture



```mermaid

flowchart TB

&#x20;   Client\["Merchant / API Client"]

&#x20;   API\["FastAPI API Container"]

&#x20;   DB\[("PostgreSQL 16")]

&#x20;   Scheduler\["APScheduler Worker"]

&#x20;   Volume\[("Persistent PostgreSQL Volume")]

&#x20;   CI\["GitHub Actions"]

&#x20;   Tests\["Pytest Test Suite"]



&#x20;   Client --> API

&#x20;   API <--> DB

&#x20;   Scheduler --> DB

&#x20;   DB --- Volume

&#x20;   CI --> Tests

```



\### Docker services



| Service | Responsibility |

|---|---|

| `api` | Handles authentication, payments, refunds and API requests |

| `db` | Stores merchant, payment, refund, settlement and audit data |

| `scheduler` | Runs the daily settlement job independently of the API |



The scheduler runs daily at \*\*00:05 UTC\*\* and processes the previous UTC calendar day.



PostgreSQL data is stored in a persistent Docker volume named `pgdata`.



\## Quick start



\### Prerequisites



\- Python 3.11 or later

\- Docker Desktop

\- Docker Compose

\- Git



\### 1. Clone the repository



```bash

git clone https://github.com/Pankaj0028/payment-gateway-simulator.git

cd payment-gateway-simulator

```



\### 2. Generate environment configuration



```bash

python scripts/generate\_env.py

```



This creates a local `.env` file with generated secrets and configuration values.



\*\*Security:\*\* Keep `.env` private. Do not commit it to GitHub or share its contents. Store the generated administrator password securely.



\### 3. Start the application



```bash

docker compose up --build -d

```



Check the running containers:



```bash

docker compose ps

```



\### 4. Verify the API



Open:



\- Swagger documentation: http://localhost:8000/docs

\- Health endpoint: http://localhost:8000/health



The API should return a healthy status.



\### 5. View application logs



```bash

docker compose logs -f api

```



Scheduler logs:



```bash

docker compose logs -f scheduler

```



Database logs:



```bash

docker compose logs -f db

```



\## Try the API



The simulator provides two test card numbers:



| Test card number | Expected result |

|---|---|

| `4242424242424242` | Approved |

| `4000000000000002` | Declined |



These numbers are for simulation only.



\### 1. Register a merchant



```bash

curl -X POST http://localhost:8000/auth/register \\

&#x20; -H "Content-Type: application/json" \\

&#x20; -d '{"name":"Acme","email":"acme@example.com","password":"Passw0rdOK"}'

```



The API returns an API key. Save it securely because it is displayed only once.



\### 2. Create a payment



```bash

curl -X POST http://localhost:8000/payments \\

&#x20; -H "X-API-Key: YOUR\_TEST\_API\_KEY" \\

&#x20; -H "Idempotency-Key: order-1001" \\

&#x20; -H "Content-Type: application/json" \\

&#x20; -d '{

&#x20;   "card\_number":"4242424242424242",

&#x20;   "expiry\_month":12,

&#x20;   "expiry\_year":2035,

&#x20;   "cvv":"123",

&#x20;   "amount":2500,

&#x20;   "currency":"USD"

&#x20; }'

```



The amount is represented in minor currency units. For example, `2500` means USD 25.00.



\### 3. Refund a payment



Replace `PAYMENT\_ID` with the payment ID returned by the API.



```bash

curl -X POST http://localhost:8000/payments/PAYMENT\_ID/refund \\

&#x20; -H "X-API-Key: YOUR\_TEST\_API\_KEY" \\

&#x20; -H "Content-Type: application/json" \\

&#x20; -d '{"amount":1000,"reason":"Customer refund"}'

```



Partial and full refunds are supported, subject to the remaining refundable amount.



\## API endpoints



| Method | Endpoint | Access | Description |

|---|---|---|---|

| POST | `/auth/register` | Public | Register merchant |

| POST | `/auth/login` | Public | Merchant/admin login |

| GET | `/auth/me` | Authenticated | Get current profile |

| POST | `/auth/api-key/rotate` | Authenticated | Rotate API key |

| POST | `/payments` | Merchant | Create payment |

| GET | `/payments` | Merchant / Admin | List payments |

| GET | `/payments/{id}` | Merchant / Admin | Get payment details |

| POST | `/payments/{id}/refund` | Merchant | Refund payment |

| GET | `/settlements` | Merchant / Admin | View settlements |

| POST | `/settlements/run?day=YYYY-MM-DD` | Admin | Run settlement manually |

| GET | `/admin/audit-logs` | Admin | View audit history |

| GET | `/health` | Public | Health check |



Authentication supports:



\- `Authorization: Bearer YOUR\_JWT\_TOKEN`

\- `X-API-Key: YOUR\_TEST\_API\_KEY`



Merchants can access their own records. Administrative operations require an administrator account.



\## Important design decisions



\### 1. Card tokenisation



The application generates a card token using HMAC-SHA256 and the configured `CARD\_TOKEN\_KEY`.



The database stores the token, card brand and masked card number rather than the full PAN or CVV.



\### 2. Idempotency



Payment requests can include an `Idempotency-Key` header.



\- Same key and same request body: returns the original payment.

\- Same key and different request body: returns a conflict response.

\- Database uniqueness constraints help protect against duplicate requests under concurrent execution.



\### 3. Refund management



Refund processing protects against refunding more than the original payment amount.



The payment record is locked during refund processing, and the payment status transitions through approved, partially refunded and refunded states.



\### 4. Settlement processing



Settlement calculations are grouped by merchant and currency.



The scheduled worker processes the previous UTC calendar day at 00:05 UTC. The application also supports manual settlement execution through an administrator-only endpoint.



\### 5. Audit logging



Important application events are recorded with information such as actor, role, action, resource, timestamp and sanitised details.



Audit events are written in the same transaction as the operation they record.



\## Security controls implemented



| Area | Implementation |

|---|---|

| Card-data protection | PAN and CVV are not persisted |

| Card masking | Masked card numbers in payment records |

| Tokenisation | HMAC-SHA256 card token generation |

| Password security | bcrypt password hashing |

| API key security | API keys stored as hashes |

| Authentication | JWT and API key authentication |

| Authorisation | Merchant/admin role-based access control |

| Input validation | Pydantic request validation |

| Log protection | Sensitive-data redaction and no request-body logging |

| Rate limiting | In-memory sliding-window rate limiter |

| Security headers | Security-related HTTP response headers |

| Secret management | Environment-based configuration |



\### Rate-limit configuration



The application supports these environment variables:



```env

RATE\_LIMIT\_PER\_MINUTE=60

LOGIN\_RATE\_LIMIT\_PER\_MINUTE=10

```



The current limiter is in-memory and intended for a single application process. A shared Redis-backed limiter would be appropriate for multi-worker or multi-instance deployment.



\### HTTPS deployment



For deployment, place a TLS-terminating reverse proxy in front of the API.



Example Caddy configuration:



```caddy

payments.example.com {

&#x20;   reverse\_proxy api:8000

}

```



Do not expose the API directly to the public internet without an appropriate HTTPS and network-security configuration.



\## PCI DSS disclaimer and production limitations



This project demonstrates selected security practices relevant to payment applications. \*\*It is not PCI DSS certified or compliant by virtue of these implementations.\*\*



Tokenisation and avoiding storage of sensitive card data may reduce exposure, but do not automatically remove PCI DSS responsibilities. Scope must be assessed against the actual payment architecture and applicable requirements.



Before real-world payment processing, additional work would be required, including:



\- Integration with a certified payment service provider or appropriately secured card-data vault.

\- Formal PCI DSS scope assessment and compliance validation.

\- Centralised Redis-backed rate limiting.

\- Managed secrets and key rotation.

\- Database-level controls and stronger audit-log protection.

\- Database migrations using Alembic.

\- Secure reverse-proxy and trusted-proxy configuration.

\- Production monitoring, alerting, backups and recovery testing.



\## Automated testing



The project includes automated tests for authentication, RBAC, payments, idempotency, refunds, settlements, audit logs, logging security, rate limiting and security headers.



The test suite uses in-memory SQLite, so PostgreSQL and Docker are not required to run the tests.



\### Windows PowerShell



```powershell

python -m venv .venv



.\\.venv\\Scripts\\Activate.ps1



python -m pip install -r requirements.txt



python -m pytest -v

```



\### Linux / macOS



```bash

python -m venv .venv



source .venv/bin/activate



python -m pip install -r requirements.txt



python -m pytest -v

```



\*\*Current test result:\*\* 52 tests passed in the local test run.



\## Continuous integration



GitHub Actions automatically runs the test suite when code is pushed to the `main` branch or when a pull request targets `main`.



Workflow:



```text

.github/workflows/tests.yml

```



The workflow:



1\. Checks out the repository.

2\. Sets up Python 3.11.

3\. Installs project dependencies.

4\. Runs the automated pytest suite.



\## Project structure



```text

payment-gateway-simulator/

│

├── .github/

│   └── workflows/

│       └── tests.yml

│

├── app/

│   ├── routers/

│   │   ├── admin.py

│   │   ├── auth.py

│   │   ├── payments.py

│   │   └── settlements.py

│   │

│   ├── audit.py

│   ├── config.py

│   ├── database.py

│   ├── deps.py

│   ├── logging\_config.py

│   ├── luhn.py

│   ├── main.py

│   ├── models.py

│   ├── ratelimit.py

│   ├── scheduler.py

│   ├── schemas.py

│   ├── security.py

│   ├── settlement.py

│   └── tokenization.py

│

├── scripts/

│   └── generate\_env.py

│

├── sql/

│   └── schema.sql

│

├── tests/

│   ├── conftest.py

│   └── test\_\*.py

│

├── .env.example

├── .gitignore

├── docker-compose.yml

├── Dockerfile

├── pytest.ini

├── requirements.txt

└── README.md

```



\## Interview discussion points



\*\*Why use tokenisation?\*\*



Tokenisation avoids storing full card numbers in the application database and reduces exposure of sensitive payment data.



\*\*What is idempotency?\*\*



Idempotency makes repeated requests safe. If a client retries a payment request using the same key and payload, the API can return the original result instead of creating another payment.



\*\*Why use database transactions for refunds?\*\*



Transactions and row locking help prevent concurrent refund requests from exceeding the original payment amount.



\*\*Why use a separate scheduler container?\*\*



Separating scheduled settlement processing from the API keeps background jobs independent of incoming HTTP requests.



\*\*Why use GitHub Actions?\*\*



It automatically tests code changes and helps identify regressions before changes are merged or deployed.



\---



\## Repository



\*\*GitHub:\*\* https://github.com/Pankaj0028/payment-gateway-simulator



\*\*Project type:\*\* Backend Development / FinTech / Payment Systems



\*\*Status:\*\* Core implementation complete; automated tests passing and CI workflow verified.

