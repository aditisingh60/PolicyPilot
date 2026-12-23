import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import App from "./App";
import { auth, localDemo, setToken } from "./auth";
import { ApiClientError, policyApi } from "./api/client";
import { LandingPage } from "./components/landing/LandingPage";

export function AccountGate() {
  const [account, setAccount] = useState("");
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(Boolean(auth));
  const [showUnavailable, setShowUnavailable] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!auth) return;
    let revision = 0;
    const { data } = auth.onAuthStateChange((_, session) => {
      const current = ++revision;
      setToken(session?.access_token ?? "");
      if (!session) {
        setAccount("");
        setPending(false);
        return;
      }
      setAccount(old => old === session.user.id ? old : "");
      setPending(true);
      async function verifyAccount() {
        for (let attempt = 0; attempt < 4; attempt++) {
          if (current !== revision) return;
          try {
            const { user_id } = await policyApi.account();
            if (current !== revision) return;
            if (user_id !== session!.user.id) {
              setMessage("Your session could not be matched. Sign out and sign in again.");
              setAccount("");
              return;
            }
            setAccount(user_id);
            setMessage("");
            return;
          } catch (error) {
            if (current !== revision) return;
            const transient = !(error instanceof ApiClientError) ||
              error.status >= 500 || error.status === 429;
            if (transient && attempt < 3) {
              await new Promise(resolve => setTimeout(resolve, 1500 * (attempt + 1)));
              continue;
            }
            setAccount("");
            setMessage(error instanceof ApiClientError && error.status === 401
              ? "Your session could not be verified. Sign out and sign in again."
              : "The API could not verify your session. Please retry.");
            return;
          }
        }
      }
      void verifyAccount().finally(() => { if (current === revision) setPending(false); });
    });
    return () => { revision++; data.subscription.unsubscribe(); setToken(""); };
  }, [retry]);

  if (localDemo) return <App />;
  if (account) return <App key={account} />;
  if (!auth) return <>
    <LandingPage
      apiConnected={false}
      onStartAsking={() => setShowUnavailable(true)}
      onOpenEvaluation={() => setShowUnavailable(true)}
    />
    {showUnavailable && <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-6">
      <section role="dialog" aria-modal="true" aria-labelledby="access-title" className="w-full max-w-md rounded-3xl bg-white p-8 text-slate-900 shadow-xl">
        <h2 id="access-title" className="text-2xl font-semibold">Workspace unavailable</h2>
        <p className="mt-3 text-sm leading-6 text-slate-600">Google sign-in hasn’t been configured for this deployment. The workspace will be available when the site administrator connects sign-in.</p>
        <button autoFocus onClick={() => setShowUnavailable(false)} className="mt-6 rounded-xl bg-slate-900 px-5 py-2.5 font-medium text-white">Back to PolicyPilot</button>
      </section>
    </div>}
  </>;

  async function login() {
    if (!auth) return;
    setPending(true);
    try {
      const { error } = await auth.signInWithOAuth({
        provider: "google", options: { redirectTo: window.location.origin + "/" },
      });
      if (error) throw error;
    } catch {
      setMessage("Google sign-in failed. Please try again.");
      setPending(false);
    }
  }

  return <main className="min-h-screen bg-pastel-ambient flex items-center justify-center p-6">
    <section className="w-full max-w-md rounded-3xl bg-white p-9 shadow-xl text-slate-900">
      <div className="flex gap-2 font-bold items-center"><ShieldCheck /> PolicyPilot</div>
      <h1 className="mt-10 text-3xl font-semibold tracking-tight">Your policy library</h1>
      <p className="mt-3 text-sm leading-6 text-slate-600">Sign in to access your PDFs, search policy passages and resume saved conversations.</p>
      {auth ? <button onClick={login} disabled={pending} className="mt-7 w-full rounded-xl bg-slate-900 py-3 text-white font-medium disabled:opacity-60">
        {pending ? "Checking your session…" : "Continue with Google"}
      </button> : <p className="mt-6 text-sm" role="alert">Google sign-in hasn’t been configured for this deployment.</p>}
      {message && <p role="alert" className="mt-4 text-sm text-rose-700">{message}</p>}
      {message && <div className="mt-3 flex gap-4 text-sm">
        <button className="underline" onClick={() => { setMessage(""); setPending(true); setRetry(n => n + 1); }}>Retry verification</button>
        <button className="underline" onClick={async () => {
          if (auth) {
            const { error } = await auth.signOut();
            if (error) { setMessage("Sign out failed. Please try again."); return; }
            setMessage(""); setPending(false);
          }
        }}>Sign out</button>
      </div>}
      <p className="mt-6 text-xs leading-5 text-slate-500">AI answers send your question, relevant passages and recent conversation context to Google Gemini. Only upload documents you’re authorized to share.</p>
    </section>
  </main>;
}
