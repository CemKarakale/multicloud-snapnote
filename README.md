# SnapNote

SnapNote is a small photo and note board that runs on two clouds. You sign in with a Microsoft account, write a note, and attach a photo. The note goes into a database on Azure, the photo goes into a private bucket on AWS, and a function on AWS tells the Azure API when the upload has landed.

I picked it because it is small enough to finish alone but still needs the two clouds to talk to each other in both directions, which was the point of the assignment.

- Live app: https://polite-island-051e1180f.5.azurestaticapps.net/
- Demo video: https://youtu.be/TnZcFU4TwRM
- Author: Cem Karakale (solo project)

The live URLs may be down after submission. I run `terraform destroy` once the video and cost screenshots are final, to stop spending money.

## How it works

```mermaid
flowchart LR
    User[Browser] -->|1. sign in, MSAL.js| Entra[Microsoft Entra ID]
    User -->|2. load the page, GA4 events| SWA[Azure Static Web Apps]
    User -->|3. API calls with bearer token| API[Azure Container App, FastAPI]
    API -->|check token signature| Entra
    API -->|read secrets, managed identity| AKV[Azure Key Vault]
    API -->|4. save and list notes| Cosmos[(Cosmos DB)]
    API -->|5. presigned upload URL| User
    User -->|6. PUT photo| S3[(S3 private bucket)]
    S3 -->|7. ObjectCreated event| Lambda[AWS Lambda]
    Lambda -->|read API URL and webhook secret| ASM[AWS Secrets Manager]
    Lambda -->|8. POST /api/webhook/s3-processed| API
```

After sign-in, the browser sends the Entra access token with every API call. The API checks the token and saves the note in Cosmos DB. For a photo, the API hands the browser a short-lived presigned S3 URL, and the browser uploads straight to S3, so the file never goes through my server. S3 fires an event when the object appears, the Lambda wakes up, and it calls back to the Azure API. The API then sets the note's status to `PROCESSED_BY_AWS_LAMBDA`.

Right now the Lambda only reports metadata about the file (key, size, time). It does not transform the image.

## What runs where, and why

| Part | Service | Cloud | Why I used it |
| --- | --- | --- | --- |
| Frontend | Static Web Apps (Free) | Azure | Free static hosting with HTTPS. The app is plain HTML and JS. |
| Login | Entra ID, MSAL.js | Azure | Required by the assignment. The frontend signs in and the API checks the RS256 signature of the token. |
| API | Container Apps (scales to zero), FastAPI container | Azure | Runs my container and scales to zero when idle, so it costs almost nothing. Secrets come from Key Vault through the managed identity. |
| Database | Cosmos DB, free tier | Azure | Free tier, and a document store fits notes well. Database `snapnote-db`, container `notes`. |
| Secrets (Azure) | Key Vault | Azure | The API reads secrets through the user-assigned identity `id-snapnote-api`, which can only Get and List. |
| Photo storage | S3, private bucket | AWS | Public access is blocked. CORS is set so the browser can upload with a presigned URL. |
| Event function | Lambda, Python 3.12 | AWS | Runs on `s3:ObjectCreated:*`, so it is not an HTTP function. |
| Secrets (AWS) | Secrets Manager | AWS | Holds the Azure API URL and the shared webhook secret that the Lambda needs. |
| Analytics | Google Analytics 4 | Google | Page views plus a custom `upload_photo` event. |
| IaC | Terraform, two stacks | Both | `infra/azure` and `infra/aws`, each with remote state. |
| CI/CD | GitHub Actions with OIDC | Both | No cloud keys are stored in GitHub. |

Azure holds identity, data and the API, and AWS holds files and event processing. Each side has a job that the other side depends on. The API needs an AWS access key to sign presigned URLs. That key is stored in Azure Key Vault, never in code or in the repository.

## Repo layout

```
backend/     FastAPI app and Dockerfile
frontend/    static SPA (HTML and JS)
lambda/      the S3-triggered function
infra/aws/   Terraform for AWS
infra/azure/ Terraform for Azure
.github/workflows/   pr-plan.yml and deploy.yml
```

## Things I created by hand

Some things have to exist before Terraform can run, so I made them manually:

1. **Entra app registration (`SnapNote-Web-App`).** I needed the client ID and SPA redirect URIs before configuring the frontend.
2. **Terraform state storage.** The S3 bucket `snapnote-tfstate-989536520476` and the Azure storage account `stsnapnotetf83865`. They must exist before `terraform init`, and Terraform should not manage the place where its own state lives.
3. **GitHub OIDC trust.** The Azure service principal `sp-github-snapnote` and the AWS role `GitHubActions-SnapNote-Deploy`. The pipeline needs them to authenticate at all.
4. **GA4 property.** It sits outside both clouds. I created it to get the measurement ID.
5. **Budgets.** A USD 5 monthly alert on Azure and on AWS, created before I built anything else.

## Deploying it

You need an Azure subscription, an AWS account, a GA4 property, and a fork of this repo.

1. Create the manual items above.
2. Add their IDs to the repo under Settings → Secrets and variables → Actions (identifiers such as tenant ID, client ID and role ARN, not passwords). Names used: `AWS_ROLE_ARN`, `AZURE_CLIENT_ID`, `AZURE_SUBSCRIPTION_ID`, `AZURE_TENANT_ID`, `ENTRA_CLIENT_ID`, `GA4_MEASUREMENT_ID`
3. Open a pull request. `pr-plan.yml` runs a Python syntax check, `terraform fmt -check`, `terraform validate`, and `terraform plan` on both stacks.
4. Merge to `main`. `deploy.yml` builds the API image and pushes it to GitHub Container Registry, applies both Terraform stacks, syncs the cross-cloud secrets, and deploys the frontend.

Azure needs the S3 bucket name and AWS needs the API URL, which is why the pipeline syncs secrets between the clouds after applying the stacks.

To tear everything down:

```
cd infra/azure && terraform destroy
cd ../aws && terraform destroy
```

## Cost

Budget alerts of USD 5 per month are set on both Azure and AWS. At the time of the screenshots, both showed USD 0.00 spent. Billing data can lag by a day or more, so real figures may be slightly higher. The project is expected to stay far below the USD 30 limit.

| Item | Expected cost |
| --- | --- |
| Static Web Apps (Free), Cosmos DB (free tier) | 0 |
| API (Container App) | Scales to zero, so close to 0 when idle |
| S3, Lambda, Secrets Manager, Key Vault (tiny usage) | well under USD 1 |

Azure's Cost analysis page failed to load for my subscription (error screenshot below), so I used the budget page instead.

![Azure budget](docs/azure-budget.png)
![Azure cost analysis error](docs/azure-cost-error.png)
![AWS budget](docs/aws-budget.png)
![AWS budget history](docs/aws-budget-history.png)

## What I would change next

- Make the Lambda do something useful with the photo, like generating a thumbnail.
- Add real tests. The pipeline only does syntax checks and `terraform validate` today.
- Put a CDN in front of the images.
- Replace the stored AWS access key with a role-based setup, so there is no long-lived AWS key at all.

## Contribution

I did all of it myself: the app, the Terraform for both clouds, the pipelines, and this documentation.
