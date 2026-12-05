import type { Draft, VideoDraft } from "./api";

const storageKey = "qwen-studio.pending-submission";
const maxSeed = 9223372036854775807n;

export function validSeed(seed: string): boolean {
  return !seed || (/^[0-9]{1,19}$/.test(seed) && BigInt(seed) <= maxSeed);
}

export async function submissionTicket(draft: Draft | VideoDraft) {
  const encoded = new TextEncoder().encode(JSON.stringify(draft));
  const digest = await crypto.subtle.digest("SHA-256", encoded);
  const fingerprint = Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
  const key = `${storageKey}.${fingerprint}`;
  let id = sessionStorage.getItem(key);
  if (!id) {
    id = crypto.randomUUID();
    sessionStorage.setItem(key, id);
  }
  return { id, acknowledge: () => sessionStorage.removeItem(key) };
}
