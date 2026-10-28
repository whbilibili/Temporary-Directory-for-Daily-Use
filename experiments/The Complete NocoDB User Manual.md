# NocoDB Complete Operator & Developer Manual
**Version:** 2.0 (Comprehensive Reference Guide)  
**Format:** Markdown Specification  

---

## Table of Contents
1. [Architecture & System Overview](#1-architecture--system-overview)
2. [Deployment & Production Setup](#2-deployment--production-setup)
3. [Database Connections & Schema Synchronization](#3-database-connections--schema-synchronization)
4. [Data Modeling: Tables, Fields & Relations](#4-data-modeling-tables-fields--relations)
5. [Views, Filters, Sorts & Grouping](#5-views-filters-sorts--grouping)
6. [Formulas, Rollups & Lookups Engine](#6-formulas-rollups--lookups-engine)
7. [Automations, Webhooks & Integrations](#7-automations-webhooks--integrations)
8. [Access Control, Permissions & Collaboration](#8-access-control-permissions--collaboration)
9. [Developer Guide: REST API & Scripting](#9-developer-guide-rest-api--scripting)
10. [Production Operations, Maintenance & Security](#10-production-operations-maintenance--security)
11. [Troubleshooting & Reference Appendices](#11-troubleshooting--reference-appendices)

---

## 1. Architecture & System Overview

### 1.1 What is NocoDB?
NocoDB is an open-source, no-code relational database platform that transforms any relational database into a smart spreadsheet interface. Unlike proprietary tools (e.g., Airtable), NocoDB operates directly on top of your production databases without requiring proprietary data storage formats, offering complete data sovereignty.

### 1.2 Core Architectural Principles
* **Non-Invasive Metadata Layer:** NocoDB creates its own metadata store (tracking views, formulas, field aliases, user permissions) while keeping your primary business data inside standard relational tables.
* **Dual Database Architecture:**
  * **Metadata Database (`NC_DB`):** Stores user sessions, view definitions, ACL rules, webhooks, audit trails, and virtual schema mappings.
  * **Project/Target Databases:** The actual relational databases (PostgreSQL, MySQL, MariaDB, SQL Server, SQLite) containing your transactional tables.
* **Stateless Application Server:** The NocoDB Node.js runtime is completely stateless, enabling horizontal scaling behind standard load balancers.

```
       +---------------------------------------------+
       |             Client (Browser / UI)           |
       +---------------------------------------------+
                              |
                       HTTPS / REST / WS
                              v
       +---------------------------------------------+
       |             NocoDB Engine (Node.js)         |
       |  - Auth & RBAC        - Formula Parser      |
       |  - Dynamic Schema API - Webhook Dispatcher  |
       +---------------------------------------------+
               /                              \
              /                                \
             v                                  v
+-----------------------+            +-----------------------+
|  NocoDB Metadata DB   |            |  Target Data Sources  |
|  (PG / MySQL / SQLite)|            |  (PG, MySQL, MSSQL)   |
+-----------------------+            +-----------------------+
```

### 1.3 Supported Data Sources
| Engine | Minimum Version | Notes |
| :--- | :--- | :--- |
| **PostgreSQL** | 10.x+ | Recommended for primary production & metadata |
| **MySQL** | 5.7+ / 8.0+ | Fully supported; ensure `utf8mb4` encoding |
| **MariaDB** | 10.3+ | Compatible with MySQL driver |
| **Microsoft SQL Server** | 2012+ | Supported for external business data connections |
| **SQLite** | 3.x | Default for single-node development only |

---

## 2. Deployment & Production Setup

### 2.1 Single-Node Docker Quickstart (Non-Production)
For rapid testing using local SQLite storage:
```bash
docker run -d \
  --name nocodb-quickstart \
  -v "$(pwd)/nocodb_data:/usr/app/data" \
  -p 8080:8080 \
  nocodb/nocodb:latest
```

### 2.2 Enterprise Production Setup (Docker Compose)
In production, run NocoDB backed by dedicated PostgreSQL instances for both metadata and application workloads.

Create `docker-compose.yml`:
```yaml
version: '3.8'

services:
  nocodb:
    image: nocodb/nocodb:latest
    container_name: nocodb-app
    restart: always
    ports:
      - "8080:8080"
    environment:
      - NC_DB=pg://meta-db:5432?u=noco_meta&p=MetaSecurePass123!&d=noco_meta_db
      - NC_AUTH_JWT_SECRET=c8f8b89d6e8b417e8fa134d17e651f89e53b47c617b
      - NC_PUBLIC_URL=https://nocodb.yourdomain.com
      - NC_ATTACHMENT_STORAGE=s3
      - NC_S3_BUCKET_NAME=my-nocodb-production-bucket
      - NC_S3_REGION=us-east-1
      - NC_S3_ACCESS_KEY=AKIAIOSFODNN7EXAMPLE
      - NC_S3_ACCESS_SECRET=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY
      - NC_REDIS_URL=redis://redis:6379
      - NC_WORKER_NUM=4
    depends_on:
      meta-db:
        condition: service_healthy
      redis:
        condition: service_started
    volumes:
      - ./storage:/usr/app/data

  meta-db:
    image: postgres:15-alpine
    container_name: nocodb-meta-db
    restart: always
    environment:
      POSTGRES_USER: noco_meta
      POSTGRES_PASSWORD: MetaSecurePass123!
      POSTGRES_DB: noco_meta_db
    volumes:
      - ./meta_pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U noco_meta -d noco_meta_db"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    container_name: nocodb-redis
    restart: always
    volumes:
      - ./redis_data:/data
```

### 2.3 Critical Environment Variables Reference
* `NC_DB`: Connection URI for NocoDB's internal metadata database.
* `NC_PUBLIC_URL`: Explicit canonical URL used for generating webhook callbacks, password reset tokens, and public asset URLs.
* `NC_AUTH_JWT_SECRET`: High-entropy string used to sign session tokens.
* `NC_ATTACHMENT_STORAGE`: Options: `local`, `s3`, `gcs`, `azure`. Defaults to `local`.
* `NC_REDIS_URL`: Enables distributed caching, event broker coordination, and rate-limiting.
* `NC_MAX_BODY_SIZE`: Maximum size allowed for uploads (e.g., `50mb`).

---

## 3. Database Connections & Schema Synchronization

NocoDB supports two operating modes:
1. **Managed Mode:** NocoDB creates and maintains tables internally within its default connected database.
2. **External Data Source Mode:** NocoDB connects to an existing, pre-populated production database, discovers the schema, and generates a spreadsheet interface without altering data integrity.

### 3.1 Connecting an Existing Database
1. Navigate to the left workspace navigation panel.
2. Select your Base -> Click **Sources** -> **Add Source**.
3. Select your driver (`PostgreSQL`, `MySQL`, etc.).
4. Input connection parameters:
   * **Host:** `db-internal.host.local`
   * **Port:** `5432`
   * **Database Name:** `analytics_prod`
   * **User:** `read_write_service_account`
   * **Password:** `••••••••••••`
   * **SSL:** Enable `Require` or `Verify-Full` depending on certificate chain configuration.
5. Click **Test Connection** followed by **Submit**.

### 3.2 Schema Metadata Synchronization
When schemas are modified directly on the database server (outside of NocoDB) via migration scripts (e.g., Flyway, Prisma, raw SQL):
* The changes are **not automatically pushed** in real time.
* You must invoke a schema synchronization:
  * Click on the contextual menu (`...`) next to the source name.
  * Click **Sync Metadata**.
* NocoDB reconciles:
  * Newly added tables and columns.
  * Altered column data types.
  * Added or removed foreign key constraints.

---

## 4. Data Modeling: Tables, Fields & Relations

### 4.1 Field Types & Database Representation

| Field Type (NocoDB) | Physical DB Type (PG / MySQL) | Notes |
| :--- | :--- | :--- |
| **SingleLineText** | `VARCHAR(255)` | Standard string representation |
| **LongText** | `TEXT` | Multiline, markdown-supported |
| **Number** | `INTEGER`, `NUMERIC`, `DOUBLE` | Configurable decimal precision |
| **Boolean** | `BOOLEAN` / `TINYINT(1)` | Displayed as a checkbox |
| **Date / DateTime** | `DATE`, `TIMESTAMP WITH TIME ZONE` | Timezone-aware handling |
| **SingleSelect** | `VARCHAR` / `ENUM` | Constrained choice with assigned color palette |
| **MultiSelect** | `TEXT` (JSON-encoded array) | Stores array serialized as string/JSON |
| **Attachment** | `JSONB` / `TEXT` | File metadata array pointing to storage bucket |
| **JSON** | `JSON` / `JSONB` | Native tree viewer for complex payloads |

### 4.2 Relational Modeling (Links)

NocoDB creates relational integrity natively within SQL:

#### 1. One-to-Many (`1:N` or Has Many / Belongs To)
* **Example:** `Departments` -> `Employees`
* **Implementation:** Adds a foreign key column (`department_id`) to the child table (`Employees`), referencing the primary key of `Departments`.

#### 2. Many-to-Many (`N:M`)
* **Example:** `Students` <-> `Courses`
* **Implementation:** NocoDB automatically creates or reuses an intermediate join (junction) table containing composite foreign keys (`student_id`, `course_id`).

#### 3. One-to-One (`1:1`)
* **Example:** `Users` <-> `Profiles`
* **Implementation:** Adds a unique foreign key in one of the tables referencing the parent table.

### 4.3 Virtual Schema vs Physical Schema
* **Physical Schema:** Columns that physically exist in the relational database engine.
* **Virtual Schema:** Fields that exist only in NocoDB’s metadata:
  * Formulas
  * Rollups
  * Lookups
  * Virtual Aliases (renaming a database column `usr_fname_v2` to `First Name` in the UI without triggering database migrations).

---

## 5. Views, Filters, Sorts & Grouping

A **View** in NocoDB is a virtual projection of an underlying database table. Views preserve custom configurations including visible fields, ordering, filtering conditions, grouping, and row heights without changing the underlying SQL table definition.

```
+-------------------------------------------------------------+
|                        Physical Table                       |
+-------------------------------------------------------------+
          |                         |                     |
          v                         v                     v
   +--------------+          +--------------+      +--------------+
   |  Grid View   |          | Kanban View  |      | Gallery View |
   | (Financials) |          |  (Pipeline)  |      |  (Catalog)   |
   +--------------+          +--------------+      +--------------+
```

### 5.1 View Types
1. **Grid View:** Standard tabular layout optimized for bulk editing, keyboard navigation, and high-density inspection.
2. **Gallery View:** Card-based presentation, ideal for tables containing primary media/attachment fields.
3. **Kanban View:** Columnar workflow lanes organized by a distinct `SingleSelect` field (e.g., status: `Backlog`, `In Progress`, `Done`).
4. **Calendar View:** Maps records along a timeline using one or two defined `DateTime` fields (e.g., Start Date, End Date).
5. **Form View:** Generates a publicly accessible or internal record submission form. Direct submissions map directly to new rows in the table.

### 5.2 Filter Logic
NocoDB supports nested boolean query builders:
* Operators: `is`, `is not`, `contains`, `does not contain`, `is empty`, `is not empty`, `is greater than`, `is less than`.
* Grouping: Build multi-tier queries using `AND` / `OR` conditional blocks.
* Relational Filtering: Filter parent records based on properties of related records (e.g., `Show Customers WHERE Orders.TotalAmount > 1000`).

### 5.3 Row Grouping & Summaries
* Grouping records by arbitrary categorical fields (e.g., `Country`, `Status`) introduces intermediate visual sections.
* Aggregate footers calculate:
  * `Count`, `Count Distinct`
  * `Sum`, `Average`, `Median`
  * `Min`, `Max`

---

## 6. Formulas, Rollups & Lookups Engine

### 6.1 Formula Field Engine
NocoDB uses an internal formula execution engine parsing syntax similar to standard spreadsheet environments.

#### Mathematical Functions
```excel
SUM({Subtotal}, {Tax})
ROUND({Price} * 1.0825, 2)
MOD({Counter}, 2)
```

#### String Manipulation
```excel
CONCATENATE({First Name}, " ", {Last Name})
UPPER(TRIM({Company Name}))
SUBSTRING({SKU}, 1, 3)
```

#### Logical Operations
```excel
IF({Score} >= 90, "A", IF({Score} >= 80, "B", "C"))
AND({IsActive}, {TotalSpend} > 500)
NOT({IsDeleted})
```

#### Date Calculations
```excel
DATEADD({CreatedTime}, 30, "days")
DATETIME_DIFF({EndDate}, {StartDate}, "hours")
YEAR({Birthdate})
```

### 6.2 Lookup Fields
A Lookup field reads and displays a specific column from a linked relational table.
* **Example:** In an `Invoices` table linked to `Customers`, define a lookup field targeting `Customers.TaxID`.
* Whenever the linked customer is changed, the lookup updates synchronously.

### 6.3 Rollup Fields
A Rollup field performs aggregate calculations across all linked records in a relationship.

* **Configuration Requirements:**
  1. Relational Link (e.g., `Orders` table linked to `OrderItems`).
  2. Target Column in the linked table (e.g., `ItemTotal`).
  3. Aggregation Function.
* **Available Functions:**
  * `sum(values)`
  * `count(values)`
  * `avg(values)`
  * `min(values)`
  * `max(values)`

---

## 7. Automations, Webhooks & Integrations

Automations execute defined action chains in response to database lifecycle events.

### 7.1 Architecture of an Automation
An automation requires two core components:
1. **Trigger:** Event condition monitoring changes.
2. **Action(s):** Workflows executed sequentially upon trigger condition satisfaction.

```
+--------------------------+
|         TRIGGER          |
| Record Inserted/Updated  |
+--------------------------+
             |
             v
+--------------------------+
|    FILTER / EVALUATION   |
| Status changed to 'Paid' |
+--------------------------+
             |
             v
+--------------------------+
|          ACTION          |
| Send Email / Call API    |
+--------------------------+
```

### 7.2 Automation Triggers
* **Record Created:** Fires immediately after a new record is inserted.
* **Record Updated:** Fires when any field (or specific monitored fields) are modified.
* **Record Deleted:** Fires before or after record deletion.
* **Form Submitted:** Triggered exclusively via external submissions from Form Views.

### 7.3 Native Actions
* **Send Email:** Sends a templated email using configured SMTP providers (SendGrid, AWS SES, or custom SMTP).
* **Slack / MS Teams Notification:** Posts formatted payload cards to predefined webhooks.
* **Call External Webhook:** Executes HTTP requests (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`) to external APIs.

### 7.4 Webhook Payload Example
When an automation calls an external webhook, NocoDB sends a JSON payload:

```json
{
  "event": "records.after.insert",
  "base": "CRM_Production",
  "table": "Leads",
  "user": "system@domain.com",
  "timestamp": "2026-10-13T10:15:30.123Z",
  "data": {
    "rows": [
      {
        "Id": 1042,
        "Email": "alex.doe@example.com",
        "LeadScore": 88,
        "Source": "Website Inbound",
        "CreatedAt": "2026-10-13T10:15:29.000Z"
      }
    ]
  }
}
```

---

## 8. Access Control, Permissions & Collaboration

### 8.1 RBAC Hierarchy (Role-Based Access Control)
NocoDB manages permissions across two tiers: **Workspace Level** and **Base Level**.

```
Workspace
  └── Base
       └── Table
            └── View / Row / Column (Enterprise)
```

### 8.2 Base Role Definitions

| Role | Read Data | Write Data | Modify Schema | Manage Collaborators | Drop Base |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Owner** | Yes | Yes | Yes | Yes | Yes |
| **Creator** | Yes | Yes | Yes | No | No |
| **Editor** | Yes | Yes | No | No | No |
| **Commenter**| Yes | Comments Only | No | No | No |
| **Viewer** | Yes | No | No | No | No |

### 8.3 Enterprise Granular Access Controls
In enterprise instances, permissions can be scoped down to:
* **Field Level Permissions:** Configure column-level access (Hidden, Read-Only, or Editable) based on user roles.
* **Row Level Security (RLS):** Construct declarative rules enforcing that users only query rows where `Owner_ID == Current_User.Id`.

### 8.4 Public Link Sharing
* **Public Views:** Views can be exported via unique, tokenized URLs.
* **Security Controls for Public Views:**
  * Password protection.
  * Access restriction by corporate email domains.
  * Enabling/disabling record exports to CSV/Excel.

---

## 9. Developer Guide: REST API & Scripting

NocoDB automatically creates openAPI-compliant REST APIs for every table connected to the platform.

### 9.1 Authentication & API Tokens
Access requires an API token passed in request headers.

1. Generate token: **User Settings** -> **API Tokens** -> **Create New Token**.
2. Pass the token via the `xc-token` header:
```bash
xc-token: YOUR_API_TOKEN_HERE
```

### 9.2 API Endpoints & CRUD Operations

#### 1. Fetch Records (Querying)
```http
GET /api/v2/tables/{tableId}/records?offset=0&limit=25&where=(Status,eq,Active)&sort=-CreatedAt
Host: nocodb.yourdomain.com
xc-token: YOUR_API_TOKEN_HERE
```

##### Query Parameters Reference:
* `offset`: Number of records to skip.
* `limit`: Page size (default: 25, max: 100).
* `where`: Logical expression string using format `(FieldName,operator,Value)`.
* `sort`: Prepend with `-` for descending sort, e.g., `-CreatedTime`.
* `fields`: Comma-separated list of columns to project.

#### 2. Create Record
```bash
curl -X POST "https://nocodb.yourdomain.com/api/v2/tables/m7b819f7b1/records" \
  -H "xc-token: YOUR_API_TOKEN_HERE" \
  -H "Content-Type: application/json" \
  -d '{
    "CustomerName": "Acme Industrial Corp",
    "AccountValue": 125000.50,
    "Status": "Active"
  }'
```

#### 3. Update Record (Partial Update)
```bash
curl -X PATCH "https://nocodb.yourdomain.com/api/v2/tables/m7b819f7b1/records" \
  -H "xc-token: YOUR_API_TOKEN_HERE" \
  -H "Content-Type: application/json" \
  -d '{
    "Id": 1042,
    "Status": "Churned"
  }'
```

#### 4. Delete Record
```bash
curl -X DELETE "https://nocodb.yourdomain.com/api/v2/tables/m7b819f7b1/records" \
  -H "xc-token: YOUR_API_TOKEN_HERE" \
  -H "Content-Type: application/json" \
  -d '[
    {"Id": 1042}
  ]'
```

### 9.3 Handling Relational Links via API
To link records through Many-to-Many or One-to-Many fields:

```http
POST /api/v2/tables/{tableId}/links/{linkFieldId}/{recordId}
Host: nocodb.yourdomain.com
xc-token: YOUR_API_TOKEN_HERE
Content-Type: application/json

[
  { "Id": 451 }
]
```

### 9.4 Python Automation Script Example
A common pattern is automating batch data ingestion using the REST API:

```python
import os
import requests
import json

NOCO_URL = os.getenv("NOCO_URL", "https://nocodb.yourdomain.com")
API_TOKEN = os.getenv("NOCO_TOKEN", "your_api_token_here")
TABLE_ID = "tbl_abcdef12345"

headers = {
    "xc-token": API_TOKEN,
    "Content-Type": "application/json"
}

def sync_data(payload_records):
    endpoint = f"{NOCO_URL}/api/v2/tables/{TABLE_ID}/records"
    
    # Process in batches of 50 to respect payload thresholds
    batch_size = 50
    for i in range(0, len(payload_records), batch_size):
        batch = payload_records[i:i + batch_size]
        response = requests.post(endpoint, headers=headers, data=json.dumps(batch))
        
        if response.status_code != 200:
            raise RuntimeError(f"Sync failed with code {response.status_code}: {response.text}")
            
    print(f"Successfully synced {len(payload_records)} records.")

if __name__ == "__main__":
    records = [{"CustomerName": f"Client-{i}", "AccountValue": i * 10.0} for i in range(100)]
    sync_data(records)
```

---

## 10. Production Operations, Maintenance & Security

### 10.1 Backup & Disaster Recovery
Because NocoDB uses standard relational databases, state backups follow standard database operation patterns.

#### 1. Metadata Backup (Mandatory)
```bash
# PostgreSQL metadata backup
pg_dump -U noco_meta -h localhost -d noco_meta_db -F c -b -v -f /backups/nocodb_meta_$(date +%Y%m%d_%H%M%S).dump
```

#### 2. Target Database Backup
Execute database backups for your connected databases according to your organizational recovery point objectives (RPO).

### 10.2 Upgrading NocoDB
NocoDB includes automatic migration logic inside the application container:
1. Stop the active container.
2. Pull the target release image:
   ```bash
   docker pull nocodb/nocodb:latest
   ```
3. Restart the container pointing to the existing metadata database.
4. NocoDB checks current metadata versions and executes internal migrations before serving HTTP traffic.

*Best Practice:* Always perform a point-in-time snapshot or dump of the metadata database before upgrading minor or major version tags.

### 10.3 Reverse Proxy & TLS Configuration (Nginx)
Do not expose NocoDB port 8080 directly to public networks. Terminate SSL using an enterprise reverse proxy:

```nginx
server {
    listen 80;
    server_name nocodb.yourdomain.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name nocodb.yourdomain.com;

    ssl_certificate /etc/letsencrypt/live/nocodb.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/nocodb.yourdomain.com/privkey.pem;

    client_max_body_size 50M;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_read_timeout 86400;
    }
}
```

### 10.4 Hardening & Security Checklist
* **Disable Registration:** Set `NC_DISABLE_TELEMETRY=true` and configure SSO or manually invite users to prevent public self-registration.
* **Internal Network Isolation:** Bind database containers strictly to internal Docker bridge networks (`127.0.0.1`), never exposing them on `0.0.0.0`.
* **Credential Rotation:** Rotate JWT secrets and API tokens periodically.
* **CORS Settings:** Restrict allowed origins using `NC_CORS_ORIGIN` if embedding views into third-party web domains.

---

## 11. Troubleshooting & Reference Appendices

### 11.1 Diagnostic Matrix

| Issue | Probable Cause | Corrective Action |
| :--- | :--- | :--- |
| `502 Bad Gateway` on long requests | Gateway proxy timeout or query exhaustion | Increase `proxy_read_timeout` in Nginx; inspect slow SQL query execution plans on target DB. |
| Schema changes missing in UI | Metadata out of sync with target DB | Run **Sync Metadata** in the base menu to update NocoDB's schema model. |
| File uploads returning `413 Payload Too Large` | Proxy or NocoDB file limit exceeded | Increase `client_max_body_size` in your proxy and update `NC_MAX_BODY_SIZE` in NocoDB. |
| `Invalid JWT Token` errors | Key rotation or invalid `NC_PUBLIC_URL` | Ensure `NC_PUBLIC_URL` matches browser domain; verify `NC_AUTH_JWT_SECRET` across cluster replicas. |
| Foreign Key mapping failures | Missing Primary Key on target table | Every table managed by NocoDB must have an explicitly defined Primary Key (`PK`). |

### 11.2 Formula Function Quick Reference

| Function Syntax | Input Types | Returns | Description |
| :--- | :--- | :--- | :--- |
| `IF(logical_test, val_true, val_false)` | Mixed | Mixed | Conditional evaluation |
| `CONCAT(str1, str2, ...)` | String | String | Merges strings into a single value |
| `DATETIME_DIFF(date1, date2, unit)` | Date, Date, String | Number | Difference between dates (`"years"`, `"months"`, `"days"`) |
| `ISNULL(val)` | Any | Boolean | Returns true if value is unset or null |
| `REGEX_MATCH(text, pattern)` | String, String | Boolean | Evaluates string against regular expressions |

### 11.3 Key NocoDB Environment Variables

| Variable Name | Default Value | Description |
| :--- | :--- | :--- |
| `PORT` | `8080` | HTTP port NocoDB listens on |
| `NC_DB` | `sqlite:...` | Connection string for metadata database |
| `NC_WORKER_NUM` | `1` | Number of worker processes for jobs and webhooks |
| `NC_ATTACHMENT_STORAGE` | `local` | Primary backend for file attachments (`local`, `s3`) |
| `NC_S3_BUCKET_NAME` | None | Amazon S3 bucket name (if S3 storage is enabled) |
| `NC_REDIS_URL` | None | Redis connection URL for clustering and caching |
| `NC_INVITE_ONLY_SIGNUP` | `true` | Restricts access by disabling self-registration |
| `NC_CONNECT_TIMEOUT` | `60000` | Database connection timeout in milliseconds |