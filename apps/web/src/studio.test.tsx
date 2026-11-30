// @vitest-environment jsdom
import { webcrypto } from "node:crypto";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Job } from "./api";
import { App } from "./studio";

const job: Job = {
  id: "a-test-job",
  prompt: "A mug next to a window",
  seed: "9223372036854775807",
  status: "COMPLETED",
  createdAt: "2026-11-29T12:00:00Z",
  updatedAt: "2026-11-29T12:02:00Z",
  completedAt: "2026-11-29T12:02:00Z",
  objectKey: "images/a-test-job.png",
  inferenceDurationMs: 120_000,
  error: null,
};
const link = "https://example.r2.cloudflarestorage.com/bucket/image.png?X-Amz-Signature=fixture";

function mount(mock: (path: string, init?: RequestInit) => Response) {
  const fetchMock = vi.fn(async (path: string, init?: RequestInit) => mock(path, init));
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal("crypto", webcrypto);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  render(<QueryClientProvider client={client}><App /></QueryClientProvider>);
  return fetchMock;
}

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("generation studio", () => {
  it("asks Inkling with a prompt and an optional image", async () => {
    const fetchMock = mount((path) => {
      if (path.startsWith("/api/jobs?")) return Response.json([]);
      if (path === "/api/inkling") return Response.json({ id: "test-ticket" }, { status: 202 });
      if (path === "/api/inkling/test-ticket") return Response.json({ status: "COMPLETED", text: "A blue mug." });
      return new Response(null, { status: 404 });
    });
    fireEvent.click(screen.getByRole("button", { name: "Ask Inkling" }));
    const workspace = within(screen.getByRole("main"));
    fireEvent.change(workspace.getByRole("textbox", { name: "Question" }), {
      target: { value: "What is in the image?" },
    });
    const file = new File(["fixture"], "mug.png", { type: "image/png" });
    fireEvent.change(workspace.getByLabelText("Image Optional"), { target: { files: [file] } });
    fireEvent.click(workspace.getByRole("button", { name: "Ask Inkling" }));
    await workspace.findByText("A blue mug.");
    const request = fetchMock.mock.calls.find(([path]) => path === "/api/inkling")?.[1];
    expect(JSON.parse(String(request?.body))).toEqual({
      prompt: "What is in the image?", imageBase64: "Zml4dHVyZQ==",
    });
  });

  it("queues one job and switches from polling to a signed preview", async () => {
    const pending: Job = { ...job, status: "PENDING", objectKey: null, completedAt: null, inferenceDurationMs: null };
    let submitted = false;
    const fetchMock = mount((path, init) => {
      if (path.startsWith("/api/jobs?")) return Response.json(submitted ? [pending] : []);
      if (path === "/api/jobs" && init?.method === "POST") {
        submitted = true;
        return Response.json(pending, { status: 202 });
      }
      if (path === "/api/jobs/a-test-job") return Response.json(job);
      if (path.endsWith("/image-url")) return Response.json({ imageUrl: link });
      return new Response(null, { status: 404 });
    });
    fireEvent.change(screen.getByLabelText("Prompt"), { target: { value: job.prompt } });
    fireEvent.change(screen.getByLabelText("Seed", { exact: false }), { target: { value: job.seed } });
    fireEvent.click(screen.getByRole("button", { name: "Generate image" }));
    const preview = await screen.findByRole("img", { name: job.prompt });
    expect(preview.getAttribute("src")).toBe(link);
    const post = fetchMock.mock.calls.find(([, input]) => input?.method === "POST")?.[1];
    expect(post?.body).toBe(JSON.stringify({ prompt: job.prompt, seed: job.seed }));
    expect(new Headers(post?.headers).get("Idempotency-Key")).toMatch(/^[a-f0-9-]{36}$/);
    expect(fetchMock.mock.calls.some(([path]) => path === "/api/jobs/a-test-job")).toBe(true);
  });

  it("reuses a confirmed job's settings and confirms deletion before sending it", async () => {
    let deleted = false;
    const fetchMock = mount((path, init) => {
      if (path.startsWith("/api/jobs?")) return Response.json(deleted ? [] : [job]);
      if (path.endsWith("/image-url")) return Response.json({ imageUrl: link });
      if (init?.method === "DELETE") {
        deleted = true;
        return new Response(null, { status: 204 });
      }
      return new Response(null, { status: 404 });
    });
    fireEvent.click(await screen.findByRole("button", { name: "Reuse settings" }));
    expect(screen.getByLabelText("Prompt")).toHaveProperty("value", job.prompt);
    expect(screen.getByLabelText("Seed", { exact: false })).toHaveProperty("value", job.seed);
    fireEvent.click(screen.getByRole("button", { name: "Delete job" }));
    const dialog = screen.getByRole("alertdialog", { name: "Delete job?" });
    const cancel = within(dialog).getByRole("button", { name: "Keep job" });
    await waitFor(() => expect(document.activeElement).toBe(cancel));
    fireEvent.keyDown(cancel, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("alertdialog")).toBeNull());
    expect(fetchMock.mock.calls.some(([, request]) => request?.method === "DELETE")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Delete job" }));
    fireEvent.click(within(screen.getByRole("alertdialog", { name: "Delete job?" })).getByRole("button", { name: "Delete job" }));
    await waitFor(() => expect(deleted).toBe(true));
    await screen.findByText("Your generated images and pending jobs will appear here.");
  });

  it("retains the same idempotency key when a submission has a transport failure", async () => {
    const keys: Array<string | null> = [];
    mount((path, init) => {
      if (path.startsWith("/api/jobs?")) return Response.json([]);
      if (init?.method === "POST") {
        keys.push(new Headers(init.headers).get("Idempotency-Key"));
        if (keys.length === 1) throw new TypeError("network unavailable");
        return Response.json({ ...job, status: "UNKNOWN" }, { status: 202 });
      }
      return Response.json({ ...job, status: "UNKNOWN" });
    });
    fireEvent.change(screen.getByLabelText("Prompt"), { target: { value: job.prompt } });
    fireEvent.click(screen.getByRole("button", { name: "Generate image" }));
    await screen.findByRole("alert");
    fireEvent.click(screen.getByRole("button", { name: "Generate image" }));
    await waitFor(() => expect(keys).toHaveLength(2));
    expect(keys[0]).toBeTruthy();
    expect(keys[1]).toBe(keys[0]);
  });
});
