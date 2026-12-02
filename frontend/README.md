# Attendance frontend

Angular 21 app (standalone components, zoneless, SCSS) for the attendance app.
Auth uses `aws-amplify` v6 (`aws-amplify/auth`) against the Cognito user pool:
email sign-in, SRP auth flow, and mandatory TOTP (authenticator app) MFA.

## Screens

| Route | What it does |
|---|---|
| `/signup` | Email + password + confirm password, then `signUp`. Goes to `/confirm?email=`. |
| `/confirm` | Email + code, then `confirmSignUp`. Has a "Resend code" button. Goes to `/login`. |
| `/login` | Email + password, then `signIn`. Handles TOTP setup (QR code + secret key) and TOTP code challenges. |
| `/dashboard` | Guarded. Shows the signed-in email, a Mark Attendance button, "My history" and Sign out. |

The default route and unknown routes go to `/dashboard` (which redirects to `/login` if you are not signed in).

## Runtime configuration

The app reads `/config.json` before it bootstraps and configures Amplify from it.
No pool IDs or URLs are hardcoded.

```json
{ "userPoolId": "...", "userPoolClientId": "...", "apiUrl": "https://.../prod" }
```

- The real file is `src/config.json`. It is **gitignored** and is generated from the
  deployed stack outputs (run the `/sync-frontend-config` Claude Code skill).
- `src/config.example.json` shows the shape with placeholder values.
- `angular.json` copies `src/config.json` to the build output root, so it is served at `/config.json`.
- If the file is missing or invalid, the app shows a "configuration missing" screen.
  `npx ng build` still works without it.

## Run locally

```bash
npm ci
# generate src/config.json (see above), then:
npx ng serve
```

Open http://localhost:4200. The API only accepts browser calls from its configured
CORS origin (`AllowedOrigin`), so that origin must be `http://localhost:4200` for local
development against the deployed API.

## API calls

The HTTP interceptor adds `Authorization: Bearer <Cognito ACCESS token>` (never the ID token)
only to requests whose URL starts with `apiUrl`.

- `POST {apiUrl}/attendance` with `{}` marks today's attendance (201, or 409 "Already marked today").
- `GET {apiUrl}/attendance/me` returns `{"items":[{"date","markedAt"}]}`, newest first.

## Build and test

```bash
npx ng build
npx ng test --watch=false
```
