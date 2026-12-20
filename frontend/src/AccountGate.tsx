import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import App from "./App";
import { auth, localDemo, setToken } from "./auth";
import { policyApi } from "./api/client";

export function AccountGate() {
  const [account, setAccount] = useState("");
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(Boolean(auth));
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
      void policyApi.account().then(({ user_id }) => {
        if (current !== revision) return;
        if (user_id !== session.user.id) throw new Error();
        setAccount(user_id);
        setMessage("");
      }).catch(() => {
        if (current !== revision) return;
        setAccount("");
        setMessage("Private access could not be verified. Check the API connection and sign in again.");
      }).finally(() => { if (current === revision) setPending(false); });
    });
    return () => { revision++; data.subscription.unsubscribe(); setToken(""); };
  }, []);

  if (localDemo) return <App />;
  if (account) return <App key={account} />;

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
      <p className="mt-6 text-xs leading-5 text-slate-500">AI answers send your question, relevant passages and recent conversation context to Google Gemini. Only upload documents you’re authorized to share.</p>
    </section>
  </main>;
}
