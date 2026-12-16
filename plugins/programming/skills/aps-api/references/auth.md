# Authentication and provisioning

All endpoints are on `https://developer.api.autodesk.com`. OAuth v2 only; v1
(`/authentication/v1/...`) has been retired.

## Which flow

| Flow | Use for | Token represents |
|---|---|---|
| 2-legged (client credentials) | App-owned OSS buckets, Design Automation, Model Derivative on your own files, hub data after provisioning | The app |
| 3-legged (authorization code, PKCE for public clients) | Web, desktop or mobile apps acting for a signed-in user; AEC Data Model | The user, limited by their permissions |
| Secure Service Account (SSA) | Servers and scheduled jobs that need user context without a person signing in | A service account user added to projects like a person |

Tokens last one hour (`expires_in: 3599`). Cache them and refresh shortly before expiry;
never request a new token per call.

## 2-legged

```http
POST /authentication/v2/token
Authorization: Basic base64(client_id:client_secret)
Content-Type: application/x-www-form-urlencoded

grant_type=client_credentials&scope=data:read bucket:read
```

`Basic` with a capital B; the id and secret go in the header, not the body.

## 3-legged

1. Send the user to `GET /authentication/v2/authorize?response_type=code&client_id=...&redirect_uri=...&scope=data:read&state=...`
   (public clients add `code_challenge` and `code_challenge_method=S256`).
2. Exchange the code: `POST /authentication/v2/token` with
   `grant_type=authorization_code&code=...&redirect_uri=...` (and `code_verifier` for PKCE).
   Confidential clients send the `Basic` header as above.
3. Refresh with `grant_type=refresh_token&refresh_token=...`; refresh tokens are single
   use, store the new one each time. Ask for `offline_access` where the docs require it
   to get a refresh token.
4. Revoke on sign-out: `POST /authentication/v2/revoke`.

The redirect URI must match the app settings exactly (scheme, host, port, path).

## Scopes

| Scope | Grants |
|---|---|
| `data:read` | Read hubs, projects, folders, items, versions, derivatives, properties |
| `data:write` | Change existing data (new versions, rename, metadata) |
| `data:create` | Create items, folders, storage locations |
| `data:search` | Search endpoints |
| `bucket:create`, `bucket:read`, `bucket:update`, `bucket:delete` | OSS buckets |
| `viewables:read` | Only what the Viewer needs; the scope to hand to browsers |
| `code:all` | Design Automation |
| `account:read`, `account:write` | Hub (account) administration |
| `user-profile:read` | The signed-in user's profile |

Ask for the fewest. A token is only as safe as its broadest scope.

## Provisioning in Forma (ACC) and BIM 360 hubs

A 2-legged token sees no hub until a **hub admin** (formerly account admin) adds the app:
*Hub Admin (Account Admin) > Custom Integrations > Add custom integration*, paste the client
id, choose the access (Document Management, Forma/ACC, BIM 360). For 3-legged apps the same
step is needed in most hubs, and the user must also be a member of the project. Changes can
take a few minutes to apply.

Some `/hq/v1` admin endpoints accept 2-legged tokens only; Autodesk enables 3-legged or SSA
access per client id on request.

## Secure Service Accounts (SSA)

Generally available since 4 September 2025 (APS blog "SSA goes GA"; the .NET and
TypeScript SSA SDKs were still beta in May 2026). Create a service account and an RSA key pair
through the SSA API, add the service account's email to hubs and projects like a user,
then sign a short-lived JWT with the private key and exchange it at `/authentication/v2/token`
for a 3-legged-style token (JWT bearer grant). Hub admins can restrict which projects the
service account sees. Follow the SSA developer guide for the exact claims; keep the private
key in a secret store.

## Secrets

Client secrets and private keys live in environment variables or a secret manager, never in
source, notebooks, browser code or logs. Rotate the secret in *My Apps* if it leaks.
