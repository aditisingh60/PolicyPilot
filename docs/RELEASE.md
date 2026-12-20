# PolicyPilot release checklist

## Week 1 · Stabilization and deployment

- [x] Lock the Python 3.12 ONNX runtime and verify tokenizer compatibility.
- [x] Configure persistent volumes and test indexing across process and container replacement.
- [x] Add screenshots, GitHub Actions, a readiness probe and a NIST smoke test.
- [ ] Push the branch and confirm the Actions checks in GitHub.
- [ ] Confirm the hosting plan and persistent disk before deploying. The Render blueprint requests paid Starter compute and a 5 GB disk. Save existing originals before changing deployments. Existing shared documents have no verified owner, so the new private accounts start empty.
- [ ] Verify Gemini generation. The existing demo retrieved the right NIST section but Google rejected the generation request with HTTP 403. Use an eligible Google project and check model availability, API access, quota and billing in [Google AI Studio](https://aistudio.google.com/). Put the key in the backend environment only. A configured key does not establish provider access.

## Week 2 · Authentication and privacy

- [x] Implement Supabase Auth with Google, sign-out and server-side session checks.
- [x] Derive the PDF directory, metadata, chat file and Chroma collection from the verified account ID. Only the bundled NIST reference and benchmark results are shared in the standard deployment.
- [x] Save conversations with citations, including clearly labeled source-only results.
- [x] Limit API requests, indexing, uploads and generation. Test isolation with two simulated accounts.
- [ ] Configure real Google OAuth and Supabase. Test with two Google users in staging, then deploy both services together. Do not use confidential documents on the existing public demo.
- [ ] Test the hosted disk after a restart. Verify PDF viewing, document removal, chat deletion, sign-out, rate limits and account switching.

### Connect Google and Supabase

1. In [Supabase](https://supabase.com/dashboard), create or select a project. Under Authentication, enable Google and copy the callback URL. Disable anonymous and unused sign-in methods. The API expects Google in the account’s verified providers.
2. Create a web OAuth client in Google Cloud. Use the Supabase callback as an authorized redirect URI, typically `https://<project-ref>.supabase.co/auth/v1/callback`. Configure the consent screen and any test users. Put the Google client ID and secret in the Google provider settings in Supabase.
3. In Supabase URL configuration, set the site URL to the frontend origin. Allow its exact callback path `https://policypilot-eight.vercel.app/` and, for development, `http://localhost:5173/`. Avoid wildcard redirects.
4. Set the following variables. Use the project publishable key. Never place a service-role key, Google OAuth secret or Gemini key in Vite.

| Backend / Render | Frontend / Vercel | Value |
|---|---|---|
| SUPABASE_URL | VITE_SUPABASE_URL | Same HTTPS Supabase project URL |
| SUPABASE_PUBLISHABLE_KEY | VITE_SUPABASE_PUBLISHABLE_KEY | Same publishable key |
| FRONTEND_URL | — | Exact Vercel origin |
| CORS_ORIGINS | — | Comma-separated approved origins |
| — | VITE_API_BASE_URL | HTTPS API origin without /api |
| — | VITE_API_PREFIX | /api |
| GEMINI_API_KEY | — | Provider key with generation access |
| ENVIRONMENT | — | production |
| DEBUG | — | false |

5. Deploy the API first. Check `/api/ready` and confirm unauthenticated `/api/documents` returns 401. Rebuild Vercel so Vite includes the new settings. The browser checks `/api/account` against its Supabase session before loading data.
6. Sign in, open Documents and index the public NIST reference with section-aware chunking. Ask “What are the four high-level functions that compose the AI RMF Core?” Expect GOVERN, MAP, MEASURE and MANAGE, with supporting citations. Open page 25. A source-search result alone fails this generation check. For a scripted check, set POLICYPILOT_ACCESS_TOKEN to a short-lived Supabase access token in a secure shell and run the README smoke test against your own API. Clear it afterward.

### Data handling and limits

Supabase provides identity. PDF originals, metadata, chat files and vectors stay on the backend volume. No Supabase database schema or storage bucket is required. Authenticated PDF requests use bearer headers and temporary browser object URLs. A server operator with disk access can read the files. Configure encrypted storage, backups and retention before using sensitive documents.

Removing a PDF deletes the original and its index. Earlier answers and excerpts persist in saved conversations until those chats are deleted. A session keeps the most recent 24 turns by default. Gemini receives questions, selected passages and recent context. Local personal demo mode requires ENVIRONMENT=development, LOCAL_DEMO=true and both Supabase variables empty. Bind it only to loopback. Production rejects missing authentication configuration.

Use a single API worker with this disk. The default per-minute limits are 120 API calls per account, 15 combined chat/query calls, five combined uploads/indexing/benchmark runs, and 40 other POST requests. HTTP 429 includes Retry-After. An additional IP limit protects authentication requests. These counters reset on restart. Behind a reverse proxy clients can share the same IP bucket. Use a trusted edge limiter and shared counters before scaling across instances.

## Week 3 · AI quality

- [ ] Compare policy versions and cite each difference.
- [ ] Add document summaries, OCR and reranking.
- [ ] Evaluate answer correctness, citation support and abstention across multiple documents.
- [ ] Add a live multi-question generation evaluation. The benchmark generation endpoint is still a placeholder.

## Week 4 · Release polish

- [ ] Test mobile layouts, accessibility and slow connections.
- [ ] Add streaming with final citation validation and a guided sample experience.
- [ ] Check restore procedures, monitoring and cost alerts.
- [ ] Record the demo and update the architecture diagram, published metrics and portfolio.
