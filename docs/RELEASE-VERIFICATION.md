# Release verification

Checked 24 December 2026 (India time), against GitHub main at `fac0e2f`.

## Verified

- Backend: 37 pytest tests passed locally, including privacy and restart tests.
- Frontend: TypeScript check and production build passed. Vite reported a bundle size warning.
- GitHub Actions: [PolicyPilot checks](https://github.com/aditisingh60/PolicyPilot/actions/runs/50616466942) completed successfully for the merge commit.
- [Vercel](https://policypilot-eight.vercel.app) returned HTTP 200.
- [Render health](https://policypilot-api-9rna.onrender.com/api/health) returned HTTP 200 and reported a configured Gemini key.
- Render accepted the Vercel origin in the chat CORS preflight.
- The repository contains the persistent disk configuration and five local screenshots.

## Still required on the hosted services

- [ ] Configure Supabase on Render and Vercel as described in [the release checklist](RELEASE.md). `/api/ready` returned 503 with `auth_config: false`. Storage, embeddings and database checks passed. The documents endpoint returned 503 with `AUTH_CONFIG`.
- [ ] Confirm the paid Starter plan and 5 GB disk in Render. Back up existing PDFs before changing storage. Verify an upload and chat survive a service restart. The readiness response alone does not establish disk durability.
- [ ] Sign in with Google and verify upload, answer generation, citation viewing, conversation resume and deletion in the deployed app. Check account isolation with two users.
- [ ] Verify a real Gemini generation request. The health endpoint confirms key presence only. The prior release checklist reports a provider 403, so check the Google project and model access if it recurs.

Local integration checks on the earlier checkout used a test LLM response with the public NIST PDF. They exercised upload, citations, follow-up, session history and deletion. They do not establish hosted Gemini access.
