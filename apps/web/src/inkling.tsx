import { useMutation, useQuery } from "@tanstack/react-query";
import { ImagePlus, LoaderCircle } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

import { askInkling, readAttachment, readInklingStatus, type InklingExchange } from "./api";

const MAX_IMAGE_BYTES = 4 * 1024 * 1024;

interface Turn extends InklingExchange {
  ticket: string;
  filename?: string;
  truncated: boolean;
}

interface Draft {
  prompt: string;
  image: File | null;
}

function Composer({ waiting, onSend }: { waiting: boolean; onSend: (draft: Draft) => void }) {
  const [prompt, setPrompt] = useState("");
  const [image, setImage] = useState<File | null>(null);
  const [attachmentError, setAttachmentError] = useState("");
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (waiting || attachmentError || !prompt.trim()) return;
    onSend({ prompt: prompt.trim(), image });
  }

  return (
    <form className="control-panel" onSubmit={submit}>
      <h2 className="control-heading">Ask a question</h2>
      <div>
        <Label htmlFor="inkling-prompt">Question</Label>
        <Textarea
          id="inkling-prompt" value={prompt} onChange={(event) => setPrompt(event.target.value)}
          disabled={waiting} rows={5} required placeholder="What would you like to know?"
        />
      </div>
      <div>
        <Label htmlFor="inkling-image" className="attachment-label">
          <ImagePlus size={16} /> Image <span>Optional</span>
        </Label>
        <Input
          id="inkling-image" disabled={waiting} type="file" accept="image/jpeg,image/png,image/webp"
          aria-describedby="inkling-image-help"
          aria-invalid={Boolean(attachmentError)}
          onChange={(event) => {
            const file = event.target.files?.[0] ?? null;
            const oversized = file !== null && file.size > MAX_IMAGE_BYTES;
            setImage(oversized ? null : file);
            setAttachmentError(oversized ? "Choose an image no larger than 4 MiB." : "");
          }}
        />
        <p className="attachment-help" id="inkling-image-help">JPEG, PNG, or WebP up to 4 MiB.</p>
        {attachmentError ? <p className="field-error" role="alert">{attachmentError}</p> : null}
      </div>
      <div className="generate-action">
        <Button variant="primary" type="submit" disabled={!prompt.trim() || Boolean(attachmentError) || waiting}>
          {waiting ? <LoaderCircle aria-hidden="true" size={18} className="spinner" /> : null}
          {waiting ? "Waiting…" : "Send question"}
        </Button>
      </div>
    </form>
  );
}

function Conversation({ onReset }: { onReset: () => void }) {
  const submission = useMutation({
    mutationFn: async ({ draft, previous }: { draft: Draft; previous: Turn[] }) => {
      const question = { prompt: draft.prompt, imageBase64: draft.image ? await readAttachment(draft.image) : null };
      const ticket = await askInkling(question, previous.map(({ prompt, imageBase64, answer }) => ({
        prompt, imageBase64, answer,
      })));
      return { ...question, ticket, filename: draft.image?.name };
    },
    retry: false,
    gcTime: 0,
  });
  const current = submission.data;
  const status = useQuery({
    queryKey: ["inkling", current?.ticket],
    enabled: Boolean(current),
    queryFn: ({ signal }) => readInklingStatus(current?.ticket ?? "", signal),
    retry: false,
    gcTime: 0,
    staleTime: Infinity,
    refetchInterval: (query) => query.state.data?.status === "PENDING" && !query.state.error ? 3000 : false,
  });
  const result = status.data;
  const history = submission.variables?.previous ?? [];
  const completed: Turn[] = current && result?.status === "COMPLETED"
    ? [...history, { ...current, answer: result.text, truncated: result.truncated }]
    : history;
  const waiting = submission.isPending || Boolean(current && (!result || result.status === "PENDING"));
  const pendingDraft = submission.variables?.draft;

  return (
    <div className="workspace inkling-workspace">
      <Composer key={completed.length} waiting={waiting} onSend={(draft) => {
        submission.mutate({ draft, previous: completed });
      }} />
      <section className="preview-panel" aria-labelledby="inkling-conversation">
        <div className="preview-heading">
          <h2 id="inkling-conversation">Conversation</h2>
          {submission.status !== "idle" && (
            <Button variant="ghost" onClick={onReset}>New chat</Button>
          )}
        </div>
        <div className="inkling-answer" role="log" aria-label="Chat messages">
          {completed.map((turn) => (
            <div className="inkling-turn" key={turn.ticket}>
              <p className="font-semibold">You</p>
              <p className="inkling-answer-text">{turn.prompt}</p>
              {turn.filename && <p>Attached · {turn.filename}</p>}
              <p className="mt-3 font-semibold">Inkling</p>
              <p className="inkling-answer-text">{turn.answer}</p>
              {turn.truncated && <p className="mt-2 text-amber">Inkling reached its output limit. This answer is incomplete.</p>}
            </div>
          ))}
          {waiting && pendingDraft && <div className="inkling-turn">
            <p className="font-semibold">You</p>
            <p className="inkling-answer-text">{pendingDraft.prompt}</p>
            {pendingDraft.image && <p>Attached · {pendingDraft.image.name}</p>}
          </div>}
          {status.isError ? <div role="alert">
            <p>{status.error.message}</p>
            <Button className="mt-3" disabled={status.isFetching} onClick={() => void status.refetch()}>
              Check status
            </Button>
          </div>
            : submission.isError ? <p role="alert">{submission.error.message}</p>
            : waiting ? <p role="status">Waiting for the Inkling answer from Modal.</p>
            : result?.status === "FAILED" ? <p role="alert">{result.error}</p>
            : completed.length === 0 ? <p>Your conversation will appear here.</p> : null}
        </div>
      </section>
    </div>
  );
}

export function Inkling({ hidden }: { hidden: boolean }) {
  const [chat, setChat] = useState(0);
  return (
    <div id="analyze-workspace" hidden={hidden}>
      <Conversation key={chat} onReset={() => setChat((value) => value + 1)} />
    </div>
  );
}
