import { createClient } from "@supabase/supabase-js";

const url = import.meta.env.VITE_SUPABASE_URL;
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;
export const localDemo = import.meta.env.DEV && !url && !key;
export const auth = url && key
  ? createClient(url, key, { auth: { flowType: "pkce", detectSessionInUrl: true } }).auth
  : null;

let bearer = "";
export function setToken(value: string) { bearer = value; }
export function authHeaders(): Record<string, string> {
  if (localDemo) return {};
  if (!bearer) throw new Error("Sign in to continue.");
  return { Authorization: "Bearer " + bearer };
}
