# SnapNote — Multi-Cloud Photo & Note Board

SnapNote is a multi-cloud web app where signed-in users create notes and upload photos. Note metadata is stored in **Azure Cosmos DB**, photos upload directly to a private **AWS S3** bucket via presigned URLs, and an event-driven **AWS Lambda** function triggers on upload to inspect the file and notify Azure via a secured webhook.

- **Live Web App:** https://polite-island-051e1180f.5.azurestaticapps.net/
- **Demo Video (Max 10 min):** _[Add unlisted YouTube / OneDrive / Google Drive link here]_

## Architecture Diagram

~~~mermaid
flowchart LR
    User[Browser User] -->|1. Sign in via MSAL.js| Entra[Microsoft Entra ID]
    User -->|2. UI & GA4 upload_photo event| SWA[Azure Static Web Apps]
    User -->|3. API calls with Bearer JWT| API[Azure App Service - FastAPI]
    API -->|Verify JWT| Entra
    API -->|Read secrets via Managed Identity| AKV[Azure Key Vault]
    API -->|4. Store/query notes| Cosmos[(Azure Cosmos DB)]
    User -->|5. PUT image via presigned URL| S3[(AWS S3 Private Bucket)]
    S3 -->|6. s3:ObjectCreated event| Lambda[AWS Lambda]
    Lambda -->|Read callback secret| ASM[AWS Secrets Manager]
    Lambda -->|7. POST /api/webhook/s3-processed| API
~~~

## Multi-Cloud Components & Rationale

| Requirement | Service | Cloud | Why Chosen |
| :--- | :--- | :--- | :--- |
| **Web Interface** | Azure Static Web Apps (Free) | Azure | Hosts SPA over HTTPS at USD 0/month. |
| **Authentication** | Microsoft Entra ID | Azure | OIDC login on client + RS256 JWT validation on API. |
| **Backend API** | Azure App Service (B1 Linux) | Azure | Runs containerized FastAPI and reads Key Vault secrets natively. |
| **Database** | Azure Cosmos DB (Free Tier) | Azure | Lifetime free tier (1,000 RU/s, 25 GB) for persistent notes. |
| **Secrets** | Azure Key Vault & AWS Secrets Manager | Both | Zero secrets in code, repo, or plain app settings. |
| **Object Storage** | Amazon S3 (Private Bucket) | AWS | Private bucket (BlockPublicAcls) with CORS for presigned uploads. |
| **Event Function** | AWS Lambda (Python 3.12) | AWS | Triggered by s3:ObjectCreated events (non-HTTP) to call back Azure. |
| **Analytics** | Google Analytics 4 | Google | Tracks page views plus custom upload_photo event. |
| **IaC & CI/CD** | Terraform + GitHub Actions (OIDC) | Both | Separate infra/azure & infra/aws stacks with remote state. |

## Manually Created Prerequisites (Listed & Justified)

1. **Entra ID App Registration (SnapNote-Web-App):** Required before Terraform to obtain a clientId and configure SPA redirect URIs.
2. **Terraform Remote State Backends (stsnapnotetf83865 & snapnote-tfstate-989536520476):** Must exist prior to terraform init to store remote state.
3. **GitHub OIDC Federation (sp-github-snapnote & GitHubActions-SnapNote-Deploy):** Bootstrap identity trust so GitHub Actions deploys without static cloud passwords.
4. **Google Analytics 4 Property:** External SaaS property created to obtain the Measurement ID.
5. **Cloud Billing Budgets (USD 5/month):** Created manually on Azure and AWS before provisioning any infrastructure.

## Deploy & Cleanup

- **PR Workflow (pr-plan.yml):** Runs Python syntax checks, terraform fmt -check, terraform validate, and terraform plan on both stacks.
- **Main Workflow (deploy.yml):** Builds the backend Docker image, applies AWS and Azure Terraform stacks, syncs cross-cloud secrets, and deploys the frontend.
- **Teardown:** Run terraform destroy -auto-approve inside both infra/azure and infra/aws after recording.

## Cost Estimate & Actual Cost

- **Azure Static Web Apps & Cosmos DB (Free Tier):** USD 0.00
- **Azure App Service (B1) + Key Vault + Storage (~24h demo window):** ~USD 0.50
- **AWS S3, Lambda & Secrets Manager:** < USD 0.45
- **Total Estimated Cost:** **< USD 1.00** (budget cap: USD 30.00)

### Actual Cost Screenshot
_[Insert screenshot of Azure Cost Management & AWS Billing Dashboard here]_

## Team Contribution

- **Cem Karakale (100%):** Full-stack application code, multi-cloud Terraform (infra/azure & infra/aws), GitHub Actions OIDC pipelines, and documentation.
