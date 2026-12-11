# SnapNote

SnapNote is a small photo and note board that runs on two clouds. You sign in with a Microsoft account, write a note, and attach a photo. The note goes into a database on Azure, the photo goes into a private bucket on AWS, and a function on AWS tells the Azure API when the upload has landed.

I picked it because it is small enough to finish alone but still needs the two clouds to talk to each other in both directions, which was the point of the assignment.
 
- Live app: https://polite-island-051e1180f.5.azurestaticapps.net/
- Demo video (about 9 min): _add link here_
- Author: Cem Karakale (solo project)

The live URLs may be down after submission. I run `terraform destroy` once the video and cost screenshots are final, to stop spending money.

## How it works

```mermaid
flowchart LR
    User[Browser] -->|1. sign in, MSAL.js| Entra[Microsoft Entra ID]
    User -->|2. load the page, GA4 events| SWA[Azure Static Web Apps]
    User -->|3. API calls with bearer token| API[Azure App Service, FastAPI]
    API -->|check token signature| Entra
    API -->|read secrets, managed identity| AKV[Azure Key Vault]
    API -->|4. save and list notes| Cosmos[(Cosmos DB)]
    API -->|5. presigned upload URL| User
    User -->|6. PUT photo| S3[(S3 private bucket)]
    S3 -->|7. ObjectCreated event| Lambda[AWS Lambda]
    Lambda -->|read API URL and webhook secret| ASM[AWS Secrets Manager]
    Lambda -->|8. POST /api/webhook/s3-processed| API
```

The flow in words: after sign-in, the browser sends the Entra access token with every API call. The API checks the token and saves the note in Cosmos DB. For a photo, the API hands the browser a short-lived presigned S3 URL, and the browser uploads straight to S3, so the file never goes through my server. S3 fires an event when the object appears, the Lambda wakes up, and it calls back to the Azure API. The API then sets the note's status to `PROCESSED_BY_AWS_LAMBDA`.

Right now the Lambda only reports metadata about the file (key, size, time). It does not transform the image.

## What runs where, and why

| Part | Service | Cloud | Why I used it |
| --- | --- | --- | --- |
| Frontend | Static Web Apps (Free) | Azure | Free static hosting with HTTPS. The app is plain HTML and JS, so nothing else is needed. |
| Login | Entra ID, MSAL.js | Azure | Required by the assignment. The frontend does the login and the API checks the RS256 signature of the token. |
| API | App Service B1 (Linux), FastAPI in a container | Azure | Easy to run a container and to use a managed identity with Key Vault. It is the only always-on resource I pay for. |
| Database | Cosmos DB, free tier | Azure | Free for good, and a document store fits notes well. Database `snapnote-db`, container `notes`. |
| Secrets (Azure) | Key Vault | Azure | The API reads secrets through the user-assigned identity `id-snapnote-api`, so there is no credential to store. |
| Photo storage | S3, private bucket | AWS | Public access is blocked. CORS is set so the browser can upload with a presigned URL. |
| Event function | Lambda, Python 3.12 | AWS | Runs on `s3:ObjectCreated:*`, so it is not an HTTP function. |
| Secrets (AWS) | Secrets Manager | AWS | Holds the Azure API URL and the shared webhook secret that the Lambda needs. |
| Analytics | Google Analytics 4 | Google | Page views plus a custom `upload_photo` event. |
| IaC | Terraform, two stacks | Both | `infra/azure` and `infra/aws`, each with remote state. |
| CI/CD | GitHub Actions with OIDC | Both | No cloud keys are stored in GitHub. |

I split the services this way on purpose: Azure holds identity, data and the API, and AWS holds files and the event processing. Each side has a job that the other side depends on.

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

Terraform can't create everything, mostly because some things have to exist before Terraform can run at all.

1. **Entra app registration (`SnapNote-Web-App`).** I needed the client ID and the SPA redirect URIs before the frontend could be configured.
2. **Terraform state storage.** The S3 bucket `snapnote-tfstate-989536520476` and the Azure storage account `stsnapnotetf83865`. They have to exist before `terraform init`, and Terraform can't safely manage the place where its own state lives.
3. **GitHub OIDC trust.** The Azure service principal `sp-github-snapnote` and the AWS role `GitHubActions-SnapNote-Deploy`. The pipeline needs this to authenticate in the first place.
4. **GA4 property.** It sits outside both clouds. I created it to get the measurement ID.
5. **Budgets.** A USD 5 monthly alert on Azure and on AWS, created before I built anything else.

## Deploying it

You need an Azure subscription, an AWS account, a GA4 property, and a fork of this repo.

1. Create the manual items above (Entra app registration, state storage, OIDC identities, budgets).
2. Add the IDs they produce to the repo as GitHub Actions secrets and variables. These are identifiers like tenant ID, client ID and role ARN, not passwords. _List the exact names you used here._
3. Open a pull request. `pr-plan.yml` runs a Python syntax check, `terraform fmt -check`, `terraform validate`, and `terraform plan` on both stacks, so you can read the plan before anything changes.
4. Merge to `main`. `deploy.yml` builds the API image and pushes it to GitHub Container Registry, applies the AWS and Azure stacks, copies the cross-cloud secrets into place, and deploys the frontend.

The two clouds depend on each other: Azure needs the S3 bucket name, and AWS needs the API URL. That is why the pipeline has a step that syncs secrets between them after the stacks are applied.

To tear everything down:

```
cd infra/azure && terraform destroy
cd ../aws && terraform destroy
```

## Cost

Estimated total for the project is under USD 1, against a budget of USD 30.

| Item | Cost |
| --- | --- |
| Static Web Apps (Free), Cosmos DB (free tier) | 0 |
| App Service B1, Key Vault, storage (the few days I kept it running) | about 0.50 |
| S3, Lambda, Secrets Manager | under 0.45 |

The B1 App Service plan is the only thing that costs money while it is up, because it runs all the time. If I left it running for a full month it would be the main cost, so the plan is to destroy the environment after the recording.

_Replace these with the real numbers, and add the screenshot:_

![Actual cost, Azure and AWS](docs/cost-screenshot.png)

## What I would change next

- Make the Lambda do something useful with the photo, like generating a thumbnail.
- Move the API to something that scales to zero, such as Container Apps, so it stops costing money when idle.
- Add real tests. The pipeline only does syntax checks and `terraform validate` today.
- Put a CDN in front of the images.

## Contribution

I did all of it myself: the app, the Terraform for both clouds, the pipelines, and this documentation.
